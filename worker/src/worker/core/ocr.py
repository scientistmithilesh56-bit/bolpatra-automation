import json
import logging
from datetime import datetime
from pathlib import Path
import traceback

import cv2
import pytesseract as tess


# Configure logging
date = datetime.now().strftime("%Y-%m-%d")
log_dir = Path("/data/logs/backend")
log_dir.mkdir(exist_ok=True, parents=True)
logging.basicConfig(
    filename=(log_dir / f"{date}.log"),
    level=logging.INFO,
    format="%(asctime)s - %(name)s  - %(levelname)s - (%(filename)s:%(lineno)d) - %(message)s",
)
logger = logging.getLogger("backend")

MIN_LENGTH = 30


def draw_rectangles(img, rectangles, color=(255, 0, 0)):
    img_copy = img.copy()
    for x, y, w, h in rectangles:
        cv2.rectangle(
            img_copy,
            (x, y),
            (x + w, y + h),
            color,
            8,
        )
    return img_copy


def extract_text(json_data):

    img_name = json_data["notice_image_path"]
    image = cv2.imread(str(img_name))
    text = tess.image_to_string(image, lang="eng+nep", timeout=180)
    
    json_data["ocr_text"] = text
    json_data['char_count'] = len(text)
    
    if len(text) < MIN_LENGTH:
        json_data["verification_status"] = "REJECTED"
        json_data["reviewed_by"] = "AI"
    
    return json_data

