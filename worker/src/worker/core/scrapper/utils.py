import logging
import os
from datetime import datetime
from pathlib import Path

import requests
from dotenv import load_dotenv

load_dotenv()
IS_DOCKER = bool(os.getenv("INSIDE_DOCKER", False))

# Configure logging
date = datetime.now().strftime("%Y-%m-%d")
log_dir = (
    Path("/data/logs/scrapper") if IS_DOCKER else Path("./data/logs/scrapper")
)
log_dir.mkdir(parents=True, exist_ok=True)
logging.basicConfig(
    filename=(log_dir / f"{date}.log"),
    level=logging.DEBUG,
    format="%(asctime)s - %(name)s  - %(levelname)s - (%(filename)s:%(lineno)d) - %(message)s",
)
logger = logging.getLogger("scrapper")

def downloader(page, element=None, link=None):
    with page.expect_download() as d_info:
        if not element == None:
            page.query_selector(element).click()
            page.wait_for_load_state()

        elif not link == None:
            page.goto(link)
            page.wait_for_load_state()
    download = d_info.value
    return download


def download_pdf(pdf_link, pdf_name, spoof=False):
    if spoof:
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/85.0.4183.121 Safari/537.36"  # noqa
        }
        page_response = requests.get(pdf_link, headers=headers)
    else:
        page_response = requests.get(pdf_link)

    if page_response.status_code == 200:
        with open(pdf_name, "wb") as pdf_file:
            logger.debug(f"Downloading {pdf_name}")
            pdf_file.write(page_response.content)

    else:
        logger.error(f"Failed to download {pdf_name}")
        logger.debug(f"Status Code: {page_response.status_code}")
        logger.debug(f"PDF Link: {pdf_link}")
        logger.debug(f"PDF Name: {pdf_name}")
        logger.debug(f"Response: {page_response.text}")


def send_marker(name: str, date: str, marker: str, msg: str = ""):
    valaidation_marker = {
        "newspaper": name,
        "marker": marker,
        "msg": msg,
        "date": date,
    }

    response = requests.post(
        "http://backend:8500//api/backend/validation_marker",
        json=valaidation_marker,
    )
    return response.json()
