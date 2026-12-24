import logging
import traceback
from datetime import datetime
from pathlib import Path

import fitz

DPI = 200
PAGE_FORMAT = "jpeg"


# Configure logging
log_dir = Path("/data/logs/backend")
log_dir.mkdir(exist_ok=True, parents=True)
logging.basicConfig(
    filename=(log_dir / f"{datetime.now().strftime("%Y-%m-%d")}.log"),
    level=logging.INFO,
    format="%(asctime)s - %(name)s  - %(levelname)s - (%(filename)s:%(lineno)d) - %(message)s",
)
logger = logging.getLogger("backend")


def pdf_to_images(pdf_path: Path):
    with fitz.open(pdf_path) as doc:

        output_path = pdf_path.parent / "pages"
        output_path.mkdir(parents=True, exist_ok=True)

        all_pages = []

        for i in range(0, doc.page_count):
            print(f"Page: {i}")
            page = doc.load_page(i)
            pix = page.get_pixmap(dpi=DPI)

            name = f"{pdf_path.stem}_{i+1}.{PAGE_FORMAT}"
            mark_name = f"{pdf_path.stem}_{i+1}_M.{PAGE_FORMAT}"

            output = output_path / name
            marK_output = output_path / mark_name

            pix.save(output)
            all_pages.append(
                {
                    "page_image_path": str(output),
                    "page_number": i + 1,
                    "marked_page_image_path": str(marK_output),
                }
            )
    return all_pages


def convert_pdf_to_images(pdf_path: str):
    pdf_path = Path(pdf_path["pdf_file_path"])

    try:
        logger.info(f"Converting pdf to images for {pdf_path}")
        pages = pdf_to_images(pdf_path)

        logger.info(f"Converted pdf to images for {pdf_path}")
        return pages
    except Exception as e:
        logger.error(
            f"Error in converting pdf to images for {pdf_path}: {e}"
            f"{traceback.format_exc()}"
        )
        traceback.print_exc()
        return []
