import logging
import traceback
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from worker.core.notice_extraction import extract_notices
from worker.core.ocr import extract_text
from worker.core.page_conversation import convert_pdf_to_images
from worker.core.scrapper.main import main as scrapper_main
from worker.core.notice_parsing import extract_details

date = datetime.now().strftime("%Y-%m-%d")
log_dir = Path("/data/logs/backend")
log_dir.mkdir(exist_ok=True, parents=True)

logging.basicConfig(
    filename=(log_dir / f"{date}.log"),
    level=logging.INFO,
    format="%(asctime)s - %(name)s  - %(levelname)s - (%(filename)s:%(lineno)d) - %(message)s",
)
logger = logging.getLogger("backend")


router = APIRouter(prefix="/api/v1/ai", tags=["ai"])


@router.post("/scrap")
def scrap(data: dict):
    try:
        pdf_path = scrapper_main(data)
        return {"pdf_file_path": pdf_path, "status_code": 200}
    except Exception as e:
        logger.exception(f"Error in /scrap:\n{traceback.format_exc()}")
        raise HTTPException(
            status_code=500, detail=traceback.format_exc()
        ) from e


@router.post("/pages-from-pdf")
def pdf_to_pages(data: dict):
    try:
        logger.info(f"Request received at /pdf-to-pages with {data = }")
        pages_paths = convert_pdf_to_images(data)
        logger.info(f"Request Completed at /pdf-to-pages with {data = }")
        return {"all_pages_paths": pages_paths, "status_code": 200}
    except Exception as e:
        logger.exception(f"Error in /pdf-to-pages:\n{traceback.format_exc()}")
        raise HTTPException(
            status_code=500, detail=traceback.format_exc()
        ) from e


@router.post("/notice-from-page")
def get_notice_from_page(data: dict):
    try:
        logger.info(f"Request received at /notice-from-page {data = }")
        notices = extract_notices(data)
        logger.info(f"Request Completed at /notice-from-page {data = }")
        return {"notices": notices, "status_code": 200}
        # return {"notice_image_path": notices, "status_code": 200}
    except Exception as e:
        logger.exception(
            f"Error in /notice-from-page:\n{traceback.format_exc()}"
        )
        raise HTTPException(
            status_code=500, detail=traceback.format_exc()
        ) from e


@router.post("/ocr")
def apply_ocr(data: dict):
    try:
        logger.info(f"Request received at /ocr {data = }")
        print(f"Request received at /ocr {data = }")
        ocr_data = extract_text(data)
        logger.info(f"Request Completed at /ocr {ocr_data = }")
        print(f"Request Completed at /ocr {ocr_data = }")
        return {"data": ocr_data, "status_code": 200}
    except Exception as e:
        logger.exception(f"Error in /ocr:\n{traceback.format_exc()}")
        raise HTTPException(
            status_code=500, detail=traceback.format_exc()
        ) from e


@router.post("/llm")
def apply_llm(data: dict):
    try:
        logger.info(f"Request received at /llm {data = }")
        print(f"Request received at /llm {data = }")
        llm_data = extract_details(data)
        logger.info(f"Request Completed at /llm {llm_data = }")
        print(f"Request Completed at /llm {llm_data = }")
        return {"data": llm_data, "status_code": 200}
    except Exception as e:
        logger.exception(f":\n{traceback.format_exc()}")
        print(f"Error at /llm {data = }")
        print(f":\n{traceback.format_exc()}")
        raise HTTPException(
            status_code=500, detail=traceback.format_exc()
        ) from e
