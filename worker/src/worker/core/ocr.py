import logging
from datetime import datetime
from pathlib import Path

import cv2
import pytesseract as tess


log_dir = Path("/data/logs/backend")
log_dir.mkdir(exist_ok=True, parents=True)
logging.basicConfig(
    filename=log_dir / f"{datetime.now():%Y-%m-%d}.log",
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - (%(filename)s:%(lineno)d) - %(message)s",
)
logger = logging.getLogger("backend")

MIN_LENGTH = 30


def deskew_image(gray_image):
    binary = cv2.threshold(
        gray_image, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU
    )[1]
    coordinates = cv2.findNonZero(binary)
    if coordinates is None or len(coordinates) < 20:
        return gray_image, False

    angle = cv2.minAreaRect(coordinates)[-1]
    angle = -(90 + angle) if angle < -45 else -angle
    if abs(angle) < 0.15 or abs(angle) > 15:
        return gray_image, False

    height, width = gray_image.shape
    matrix = cv2.getRotationMatrix2D((width / 2, height / 2), angle, 1.0)
    corrected = cv2.warpAffine(
        gray_image,
        matrix,
        (width, height),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_REPLICATE,
    )
    return corrected, True


def preprocess_image(image):
    if image is None or image.size == 0:
        raise ValueError("Notice image could not be decoded")

    gray_image = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    gray_image, deskewed = deskew_image(gray_image)
    enhanced = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(
        gray_image
    )
    return enhanced, deskewed


def extract_text(json_data):
    image_path = Path(json_data["notice_image_path"])
    image = cv2.imread(str(image_path))
    if image is None:
        raise FileNotFoundError(f"Unable to read notice image: {image_path}")

    processed_image, deskewed = preprocess_image(image)
    result = tess.image_to_data(
        processed_image,
        lang="eng+nep",
        config="--psm 6",
        output_type=tess.Output.DICT,
        timeout=180,
    )
    words = [
        word.strip()
        for word in result["text"]
        if word and word.strip()
    ]
    confidences = [
        float(confidence)
        for word, confidence in zip(result["text"], result["conf"])
        if word and word.strip() and float(confidence) >= 0
    ]
    text = " ".join(words)

    json_data["ocr_text"] = text
    json_data["char_count"] = len(text)
    json_data["ocr_confidence"] = (
        round(sum(confidences) / len(confidences) / 100, 4)
        if confidences
        else 0.0
    )
    json_data["ocr_preprocessing"] = {
        "contrast_enhanced": True,
        "deskewed": deskewed,
    }

    if len(text) < MIN_LENGTH:
        json_data["verification_status"] = "REJECTED"
        json_data["reviewed_by"] = "AI"

    return json_data
