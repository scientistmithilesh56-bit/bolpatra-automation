import json
import os
import traceback
from pathlib import Path

import aiohttp
import pandas as pd
import requests
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

API_URL = os.getenv("BOLPATRA_URL")
CLIENT_SECRET = os.getenv("BOLPATRA_KEY")

# Create a new router object
router = APIRouter(prefix="/api/v1", tags=["database"])
N8N_BASE_URL = "http://n8n:5678/webhook"


async def update_notice_core(notice: dict):
    if not notice.get("id"):
        raise HTTPException(status_code=500, detail="notice id not found")

    try:
        # Update Project Category
        response = requests.post(
            f"{N8N_BASE_URL}/update-notice-project-category",
            json={
                "notice_id": notice["id"],
                "project_category": notice.get("project_category", []),
            },
        )
        response.raise_for_status()

        # Update Project Category
        response = requests.post(f"{N8N_BASE_URL}/update-notice", json=notice)
        response.raise_for_status()

        if notice.get("notice_category") in [2, 3] and notice.get("works"):
            response = requests.post(
                f"{N8N_BASE_URL}/update-notice-works",
                json={
                    "notice_id": notice["id"],
                    "works": notice["works"],
                },
            )
            response.raise_for_status()
    except:
        raise HTTPException(status_code=500, detail="failed to update notice")


@router.post("/update-notice")
async def update_notice(notice: dict):
    return await update_notice_core(notice)


@router.post("/duplicate-notice")
async def duplicate_notice(notice: dict):
    if not notice.get("id"):
        raise HTTPException(status_code=500, detail="notice id not found")

    try:
        await update_notice(notice)
        response = requests.post(
            f"{N8N_BASE_URL}/duplicate-notice",
            json=notice,
        )
    except:
        raise HTTPException(
            status_code=500, detail="failed to duplicate notice"
        )


@router.post("/add-notice")
async def add_notice(newspaper: dict):
    source_id = newspaper.get("id")

    label = newspaper.get("label")

    num_of_images = newspaper.get("num_of_images", 1)

    apply_ai = newspaper.get("apply_ai", False)

    if not (source_id and label):
        raise HTTPException(
            status_code=500, detail="source id or label not found"
        )

    try:
        print(f"88: {newspaper = }")
        empty_page = requests.post(
            f"{N8N_BASE_URL}/add-empty-page",
            json=newspaper,
        )
        empty_page.raise_for_status()
        empty_page = empty_page.json()[0]

        page_id = empty_page["id"]
        daily_source_id = empty_page["daily_source_id"]

        date = newspaper["processing_date"]

        all_notices = requests.get(
            f"{N8N_BASE_URL}/get-notices-norm/?page_id={page_id}"
        )
        all_notices.raise_for_status()
        all_notices = all_notices.json()

        if len(all_notices) == 1 and not all_notices[0]:
            # no notice at this page
            print("No any notice at this page")
            current_count = 0
        else:
            current_count = len(all_notices)

        all_responses = []
        for i in range(1, num_of_images + 1):
            j = current_count + i

            notice_image_path = (
                f"/data/{date}/{label}/notices/{date}_{label}_0_{j}.jpg"
            )

            response = requests.post(
                f"{N8N_BASE_URL}/add-notice",
                json={
                    "page_id": page_id,
                    "daily_source_id": daily_source_id,
                    "notice_image_path": notice_image_path,
                    "processing_status": (
                        "PENDING" if apply_ai else "COMPLETED"
                    ),
                },
            )
            response.raise_for_status()
            response = response.json()
            all_responses.extend(response)
        print(all_responses)
        return all_responses

    except:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail="unable to add notice")


@router.post("/add-cropped-notice")
async def add_cropped_notice(notice: dict):
    daily_source_id = notice.get("daily_source_id")
    page_id = notice.get("page_id")

    if not (daily_source_id and page_id):
        raise HTTPException(
            status_code=500, detail="page_id or daily_source_id not found"
        )

    try:
        all_notices = requests.get(
            f"{N8N_BASE_URL}/get-notices-norm/?page_id={page_id}"
        )
        all_notices.raise_for_status()
        all_notices = all_notices.json()

        if len(all_notices) == 1 and not all_notices[0]:
            # no notice at this page
            print("No any notice at this page")
            all_pages = requests.get(
                f"{N8N_BASE_URL}/get-pages/?daily_source_id={daily_source_id}"
            ).json()
            page_image_path = next(
                filter(lambda x: x["id"] == page_id, all_pages)
            )["page_image_path"]
            page_image_path = Path(page_image_path)

            image_id = page_image_path.stem
            notices_path = page_image_path.parent.parent.parent / "notices"

            notice_image_path = str(notices_path / f"{image_id}_1.jpg")
        else:
            print(f"There are {len(all_notices)} notices in this page")
            other_notice_image_path = Path(all_notices[0]["notice_image_path"])
            notices_path = other_notice_image_path.parent
            image_id = other_notice_image_path.stem.rsplit("_", 1)[0]

            notice_image_path = str(
                notices_path / f"{image_id}_{len(all_notices)+1}.jpg"
            )

        response = requests.post(
            f"{N8N_BASE_URL}/add-notice",
            json={
                "page_id": page_id,
                "daily_source_id": daily_source_id,
                "notice_image_path": notice_image_path,
                "processing_status": "COMPLETED",
            },
        )
        response.raise_for_status()
        return response.json()

    except:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail="unable to add notice")


@router.post("/merge-notices")
async def merge_notices(data: dict):
    all_notices = data["all_notices"]
    selected_page_id = data["selected_page_id"]
    selected_page_num = data["selected_page_num"]

    new_notice = {
        "daily_source_id": all_notices[0]["daily_source_id"],
        "page_id": selected_page_id,
        "processing_status": "COMPLETED",
        "verification_status": "PENDING_REVIEW",
        "public_entity_name": None,
        "publishing_date": None,
        "submission_date": None,
        "organization_category": None,
        "district": None,
        "public_entity_group": None,
        "notice_category": None,
        "ocr_text": "",
        "work_locations": [],
    }
    new_project_categories = []
    old_notice_ids = []

    for row in all_notices:
        old_notice_ids.append(row.get("id"))

        if not new_notice["public_entity_name"]:
            new_notice["public_entity_name"] = row.get("public_entity_name")

        if not new_notice["publishing_date"]:
            new_notice["publishing_date"] = row.get("publishing_date")

        if not new_notice["submission_date"]:
            new_notice["submission_date"] = row.get("submission_date")

        if not new_notice["organization_category"]:
            new_notice["organization_category"] = row.get(
                "organization_category"
            )

        if not new_notice["district"]:
            new_notice["district"] = row.get("district")

        if not new_notice["public_entity_group"]:
            new_notice["public_entity_group"] = row.get("public_entity_group")

        if not new_notice["notice_category"]:
            new_notice["notice_category"] = row.get("notice_category")

        new_notice["ocr_text"] = (
            new_notice["ocr_text"] + "\n---\n" + row.get("ocr_text")
        )

        new_notice["work_locations"] = list(
            set(new_notice["work_locations"] + row.get("work_locations"))
        )

        project_categories = row.get("project_category")
        if isinstance(project_categories, str):
            project_categories = json.loads(project_categories)

        for pc in project_categories:
            if pc["id"] not in new_project_categories:
                new_project_categories.append(pc["id"])

    all_notices = requests.get(
        f"{N8N_BASE_URL}/get-notices-norm-by-daily-source-id/?daily_source_id={new_notice['daily_source_id']}"
    )
    all_notices.raise_for_status()
    all_notices = all_notices.json()

    if len(all_notices) == 1 and not all_notices[0]:
        # no notice at this page
        print("No any notice at this page")
        cc = 0
    else:
        cc = len(all_notices)

    iamge_path = Path(all_notices[0]["notice_image_path"])

    new_iamge_dir = iamge_path.parent
    new_iamge_lbls = iamge_path.stem.split("_", 2)
    new_iamge_lbl = (
        new_iamge_lbls[0]
        + f"_{selected_page_num}"
        + f"_{cc+1}{iamge_path.suffix}"
    )

    new_notice["notice_image_path"] = str(new_iamge_dir / new_iamge_lbl)

    new_notice_response = requests.post(
        f"{N8N_BASE_URL}/add-notice",
        json=new_notice,
    )

    new_notice_response.raise_for_status()
    new_notice_response = new_notice_response.json()
    if isinstance(new_notice_response, list):
        new_notice_response = new_notice_response[0]

    new_notice_id = new_notice_response["id"]

    for pc in new_project_categories:
        pc_response = requests.post(
            f"{N8N_BASE_URL}/add-project-category",
            json={"notice_id": new_notice_id, "project_category_id": pc},
        )

    for old_id in old_notice_ids:
        nw_response = requests.post(
            f"{N8N_BASE_URL}/remap-notice-work",
            json={
                "new_notice_id": new_notice_id,
                "old_notice_id": old_id,
            },
        )

    return new_notice_response


@router.post("/send-notice-to-bolpatra")
async def send_notice_to_bolpatra(data: dict):
    dss_id = data.get("daily_source_id")

    if not id:
        raise HTTPException(
            status_code=500, detail="daily source id not found"
        )
    print(f"Sending Notice for {dss_id = }")
    approved_notices = requests.get(
        f"{N8N_BASE_URL}/get-accepted-notices?daily_source_id={dss_id}"
    ).json()
    approved_notices = approved_notices[0]["notice_data"]
    print(f"Sending Notice for {approved_notices = }")

    approved_notices_mapped = []
    image_files = []
    updated_notices = []

    for notice in approved_notices:
        map_notice = notice.copy()
        nid = map_notice.pop("id")
        updated_notices.append({"id": nid, "verification_status": "SENT"})

        img_path = map_notice.pop("notice_image_path")
        image_files.append(Path(img_path))

        map_notice['organization_category'] = "government_sector"

        approved_notices_mapped.append(map_notice)

    form_data = aiohttp.FormData()
    form_data.add_field(
        "data",
        json.dumps(approved_notices_mapped),
        content_type="application/json",
    )
    print(f"Sending Notice for {form_data = }")

    for img_path in image_files:
        form_data.add_field(
            "files[]",
            open(img_path, "rb"),
            filename=img_path.name,
            content_type="image/*",
        )

    async def _mark_as_sent(notices):
        for notice in notices:
            requests.post(
                f"{N8N_BASE_URL}/update-notice", json=notice
            ).raise_for_status()

    headers = {"X-CLIENT-SECRET": CLIENT_SECRET}
    async with aiohttp.ClientSession() as session:
        try:
            async with session.post(
                API_URL, headers=headers, data=form_data
            ) as resp:
                text = await resp.text()

                if 200 <= resp.status < 300:
                    print(f"Batch upload successful for {dss_id = }: {resp.status}")
                    await _mark_as_sent(updated_notices)

                    try:
                        requests.patch(
                            f"{N8N_BASE_URL}/daily-source-status",
                            json={
                                "id": dss_id,
                                "status": "VERIFIED"
                            }
                        )
                    except:
                        pass

                    return {
                        "status": "success",
                        "code": resp.status,
                        "response": text,
                        "dss_id": dss_id,
                    }
                else:
                    print(f"Batch upload failed for {dss_id = }: {resp.status} {text}")
                    return {
                        "status": "failed",
                        "code": resp.status,
                        "response": text,
                        "dss_id": dss_id,
                    }

        except Exception as e:
            print(f"Batch upload error: {e}")
            return {"status": "error", "error": str(e), "dss_id": dss_id}
