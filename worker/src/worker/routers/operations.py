import asyncio
import hashlib
import inspect
import logging
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo

import requests
from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel, Field, HttpUrl, field_validator

from worker.core import scrapper
from worker.core.operations_store import OperationsStore

logger = logging.getLogger("backend.operations")
router = APIRouter(prefix="/api/v1")
store = OperationsStore()
executor = ThreadPoolExecutor(
    max_workers=max(1, int(os.getenv("SCRAPER_CONCURRENCY", "4"))),
    thread_name_prefix="scraper",
)
LOCAL_TIMEZONE = ZoneInfo("Asia/Kathmandu")
SCHEDULE_TIME = re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d$")


class SourceInput(BaseModel):
    label: str = Field(min_length=1, max_length=255)
    base_url: HttpUrl
    scrapper_function: str = Field(min_length=1)
    enabled: bool = False
    schedule_time: str = "05:00"
    schedule_days: list[int] = Field(default_factory=lambda: list(range(7)))
    max_retries: int = Field(default=2, ge=0, le=10)

    @field_validator("schedule_time")
    @classmethod
    def validate_schedule_time(cls, value: str) -> str:
        if not SCHEDULE_TIME.fullmatch(value):
            raise ValueError("schedule_time must use HH:MM in 24-hour time")
        return value

    @field_validator("schedule_days")
    @classmethod
    def validate_schedule_days(cls, value: list[int]) -> list[int]:
        if len(set(value)) != len(value) or any(day not in range(7) for day in value):
            raise ValueError("schedule_days must contain unique weekdays from 0 to 6")
        return sorted(value)


class BackfillInput(BaseModel):
    source_id: int
    from_date: date
    to_date: date


def _scraper_functions() -> list[str]:
    return sorted(
        name
        for name, function in inspect.getmembers(scrapper, inspect.isfunction)
        if function.__module__ == scrapper.__name__
    )


def _execute_run(run_id: str, source: dict, processing_date: str) -> None:
    from worker.core.scrapper.main import main as scrape

    last_error = None
    attempts = source["max_retries"] + 1
    for attempt in range(1, attempts + 1):
        store.update_run_attempt(run_id, attempt)
        try:
            pdf_path = scrape({**source, "processing_date": processing_date})
            if not pdf_path:
                raise RuntimeError("The scraper did not return a PDF path")

            path = Path(pdf_path)
            if not path.is_file():
                raise FileNotFoundError(f"Downloaded PDF was not created: {path}")

            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            duplicate_of = store.find_duplicate(digest, run_id)
            run_status = "DUPLICATE" if duplicate_of else "SUCCESS"
            store.finish_run(
                run_id,
                status=run_status,
                pdf_path=str(path),
                sha256=digest,
                duplicate_of=duplicate_of,
            )
            return
        except Exception as error:
            last_error = f"{type(error).__name__}: {error}"
            logger.exception(
                "Scrape failed for source %s on attempt %s/%s",
                source["id"],
                attempt,
                attempts,
            )

    store.finish_run(run_id, status="FAILED", error_message=last_error)


def _queue_run(source: dict, processing_date: date, trigger_type: str) -> str:
    run_id = store.create_run(
        source["id"], processing_date.isoformat(), trigger_type
    )
    executor.submit(_execute_run, run_id, source, processing_date.isoformat())
    return run_id


async def scheduled_scraper_loop() -> None:
    while True:
        now = datetime.now(LOCAL_TIMEZONE)
        today = now.date()
        current_time = now.strftime("%H:%M")

        for source in store.list_sources():
            if (
                not source["enabled"]
                or now.weekday() not in source["schedule_days"]
                or source["schedule_time"] > current_time
                or store.has_run(source["id"], today.isoformat())
            ):
                continue
            _queue_run(source, today, "scheduled")

        await asyncio.sleep(30)


@router.get("/operations/health")
def operations_health():
    return {"status": "ok", "timezone": "Asia/Kathmandu"}


@router.get("/operations/scraper-functions")
def scraper_functions():
    return _scraper_functions()


@router.get("/operations/sources")
def list_sources():
    return store.list_sources()


@router.post("/operations/sources", status_code=status.HTTP_201_CREATED)
def create_source(source: SourceInput):
    if source.scrapper_function not in _scraper_functions():
        raise HTTPException(
            status_code=422,
            detail=f"Unknown scraper function: {source.scrapper_function}",
        )
    try:
        return store.create_source(
            {**source.model_dump(), "base_url": str(source.base_url)}
        )
    except Exception as error:
        if "UNIQUE constraint failed" in str(error):
            raise HTTPException(
                status_code=409, detail="A source with this name already exists"
            ) from error
        raise


@router.put("/operations/sources/{source_id}")
def update_source(source_id: int, source: SourceInput):
    if source.scrapper_function not in _scraper_functions():
        raise HTTPException(
            status_code=422,
            detail=f"Unknown scraper function: {source.scrapper_function}",
        )
    try:
        updated = store.update_source(
            source_id,
            {**source.model_dump(), "base_url": str(source.base_url)},
        )
    except Exception as error:
        if "UNIQUE constraint failed" in str(error):
            raise HTTPException(
                status_code=409, detail="A source with this name already exists"
            ) from error
        raise
    if updated is None:
        raise HTTPException(status_code=404, detail="Source not found")
    return updated


@router.delete("/operations/sources/{source_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_source(source_id: int):
    if not store.delete_source(source_id):
        raise HTTPException(status_code=404, detail="Source not found")


@router.post("/operations/sources/{source_id}/run", status_code=status.HTTP_202_ACCEPTED)
def run_source(
    source_id: int,
    processing_date: date = Query(default_factory=date.today, alias="date"),
    trigger_type: Literal["manual", "backfill"] = "manual",
):
    source = store.get_source(source_id)
    if source is None:
        raise HTTPException(status_code=404, detail="Source not found")
    if processing_date > date.today():
        raise HTTPException(
            status_code=422, detail="Cannot backfill a future date"
        )
    run_id = _queue_run(source, processing_date, trigger_type)
    return {"run_id": run_id, "status": "QUEUED"}


@router.post("/operations/backfill", status_code=status.HTTP_202_ACCEPTED)
def backfill_sources(request: BackfillInput):
    source = store.get_source(request.source_id)
    if source is None:
        raise HTTPException(status_code=404, detail="Source not found")
    if request.to_date < request.from_date:
        raise HTTPException(
            status_code=422, detail="to_date must be on or after from_date"
        )
    if request.to_date > date.today():
        raise HTTPException(
            status_code=422, detail="Cannot backfill a future date"
        )
    if (request.to_date - request.from_date).days > 30:
        raise HTTPException(
            status_code=422, detail="A single backfill is limited to 31 days"
        )

    run_ids = []
    processing_date = request.from_date
    while processing_date <= request.to_date:
        run_ids.append(
            _queue_run(source, processing_date, "backfill")
        )
        processing_date = date.fromordinal(processing_date.toordinal() + 1)
    return {"run_ids": run_ids, "queued": len(run_ids)}


@router.get("/operations/history")
def scrape_history(
    limit: int = Query(default=100, ge=1, le=500),
    processing_date: date | None = None,
):
    return store.list_runs(
        limit=limit,
        processing_date=processing_date.isoformat() if processing_date else None,
    )


@router.get("/operations/health-checks")
def health_history(limit: int = Query(default=100, ge=1, le=500)):
    return store.list_health(limit=limit)


@router.get("/operations/model-usage")
def model_usage(limit: int = Query(default=100, ge=1, le=500)):
    return store.list_model_usage(limit=limit)


@router.post("/operations/health-checks")
def check_source_health(source_id: int | None = None):
    sources = (
        [store.get_source(source_id)]
        if source_id is not None
        else store.list_sources()
    )
    if source_id is not None and sources[0] is None:
        raise HTTPException(status_code=404, detail="Source not found")

    results = []
    for source in sources:
        started = time.monotonic()
        status_code = None
        error_message = None
        try:
            response = requests.get(
                source["base_url"], timeout=10, stream=True
            )
            status_code = response.status_code
            response.close()
            is_healthy = status_code < 500
            if not is_healthy:
                error_message = f"HTTP {status_code}"
        except requests.RequestException as error:
            is_healthy = False
            error_message = f"{type(error).__name__}: {error}"

        results.append(
            store.record_health(
                source["id"],
                is_healthy=is_healthy,
                status_code=status_code,
                latency_ms=round((time.monotonic() - started) * 1000),
                error_message=error_message,
            )
        )
    return results


@router.get("/operations/missing-editions")
def missing_editions(processing_date: date = Query(default_factory=date.today, alias="date")):
    now = datetime.now(LOCAL_TIMEZONE)
    scheduled_time = now.strftime("%H:%M") if processing_date == now.date() else "23:59"
    missing = []
    for source in store.list_sources():
        if (
            source["enabled"]
            and processing_date.weekday() in source["schedule_days"]
            and source["schedule_time"] <= scheduled_time
            and not store.has_successful_run(
                source["id"], processing_date.isoformat()
            )
        ):
            missing.append(source)
    return missing


@router.get("/source")
@router.get("/scrap-source/")
@router.get("/source/")
def legacy_sources():
    return store.list_sources()


@router.get("/project-category")
@router.get("/notice-category")
@router.get("/estimated-cost")
@router.get("/public-entity-groups")
def empty_dimensions():
    return []


@router.get("/daily-source-status/")
def daily_source_status(processing_date: date = Query(default_factory=date.today, alias="date")):
    sources_by_id = {source["id"]: source for source in store.list_sources()}
    runs = store.list_runs(processing_date=processing_date.isoformat())
    latest_by_source = {}
    for run in runs:
        latest_by_source.setdefault(run["source_id"], run)

    result = []
    for source_id, source in sources_by_id.items():
        run = latest_by_source.get(source_id)
        if run is None:
            continue
        status_map = {
            "QUEUED": "PENDING",
            "RUNNING": "PROCESSING",
            "SUCCESS": "UNVERIFIED",
            "DUPLICATE": "UNVERIFIED",
            "FAILED": "FAILED",
        }
        result.append(
            {
                "id": run["id"],
                "source_id": source_id,
                "status": status_map[run["status"]],
            }
        )
    return result


@router.post("/manual-trigger", status_code=status.HTTP_202_ACCEPTED)
def legacy_manual_trigger(data: dict):
    source_id = data.get("id")
    source = store.get_source(source_id) if isinstance(source_id, int) else None
    if source is None:
        raise HTTPException(status_code=404, detail="Source not found")
    processing_date = data.get("processing_date", date.today().isoformat())
    try:
        requested_date = date.fromisoformat(processing_date)
    except (TypeError, ValueError) as error:
        raise HTTPException(status_code=422, detail="Invalid processing date") from error
    run_id = _queue_run(source, requested_date, "manual")
    return {"run_id": run_id, "status": "QUEUED"}


def close_executor() -> None:
    executor.shutdown(wait=False, cancel_futures=True)
