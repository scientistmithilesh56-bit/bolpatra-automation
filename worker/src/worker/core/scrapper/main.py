from playwright.sync_api import sync_playwright, BrowserContext, Page

import os
import worker.core.scrapper.scrappers as scrappers
from pathlib import Path
from datetime import datetime
import logging

IS_DOCKER = bool(os.getenv("INSIDE_DOCKER", False))


paper_dir = Path("/data") if IS_DOCKER else Path("./data")


# Configure logging
log_dir = (
    Path("/data/logs/scrapper") if IS_DOCKER else Path("./data/logs/scrapper")
)
logging.basicConfig(
    filename=(log_dir / f"{datetime.now().strftime("%Y-%m-%d")}.log"),
    level=logging.DEBUG,
    format="%(asctime)s - %(name)s  - %(levelname)s - (%(filename)s:%(lineno)d) - %(message)s",
)
logger = logging.getLogger("scrapper")


def main(source: dict):
    logger.info(f"{IS_DOCKER = }")
    date = source.get(
        "processing_date", datetime.now().strftime("%Y-%m-%d")
    )
    logger.info(f"Date: {date}")

    label = source["label"]
    base_url = source["base_url"]
    scrapper_function = source["scrapper_function"]

    if not paper_dir.exists():
        paper_dir.mkdir()
        logger.info(f"Created {paper_dir}")

    today_dir = paper_dir.joinpath(date)
    
    if not today_dir.exists():
        today_dir.mkdir()
        logger.info(f"Created {today_dir}")

    date_token = scrappers.set_processing_date(date)
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=IS_DOCKER,
                slow_mo=50,
            )
            try:
                context = browser.new_context()
                page = context.new_page()
                logger.info(f"Scraping {label}")

                func = getattr(scrappers, scrapper_function)
                pdf_path = func(page, context, label, base_url)

                logger.info(f"Scrapped {label}")
            finally:
                browser.close()
    finally:
        scrappers.reset_processing_date(date_token)

    return pdf_path
