import logging
from datetime import datetime
from pathlib import Path

import cv2

THRESH_VALUE = 100
MIN_FACTOR = 0.05
MAX_FACTOR = 0.8


# Configure logging
log_dir = Path("/data/logs/backend")
log_dir.mkdir(exist_ok=True, parents=True)
logging.basicConfig(
    filename=(log_dir / f"{datetime.now().strftime("%Y-%m-%d")}.log"),
    level=logging.INFO,
    format="%(asctime)s - %(name)s  - %(levelname)s - (%(filename)s:%(lineno)d) - %(message)s",
)
logger = logging.getLogger("backend")


def extract_rect(img, resize_factor=1):
    if img is None or img.size == 0:
        raise ValueError("Page image could not be decoded")
    if resize_factor <= 0:
        raise ValueError("resize_factor must be greater than zero")

    h, w, _ = img.shape
    img = cv2.resize(img, (int(w * resize_factor), int(h * resize_factor)))
    nh, nw, _ = img.shape
    img_gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    ret, thresh = cv2.threshold(
        img_gray, THRESH_VALUE, 255, cv2.THRESH_BINARY_INV
    )
    contours, hierarchy = cv2.findContours(
        thresh, cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE
    )
    if hierarchy is None:
        return []
    rectangles = []

    for idx, (contour, hier) in enumerate(zip(contours, hierarchy[0])):
        if hier[3] != -1:
            continue
        x, y, w, h = cv2.boundingRect(contour)

        # check if the recatangle area is less than 10% of the image area
        if w < MIN_FACTOR * nw or h < MIN_FACTOR * nh:
            continue

        # check if the recatangle area is greater than 80% of the image area
        if w * h > MAX_FACTOR * nh * nw:
            continue

        (x, y, w, h) = (
            int(x // resize_factor),
            int(y // resize_factor),
            int(w // resize_factor),
            int(h // resize_factor),
        )
        rectangles.append((x, y, w, h))
    return rectangles


def remove_duplicate_rectangles(rectangles, threshold=50):
    # List to store the filtered rectangles
    filtered_rectangles = []

    # Iterate over each rectangle
    for rect1 in rectangles:
        is_duplicate = False

        # Compare the current rectangle with each rectangle already in the filtered list
        for rect2 in filtered_rectangles:
            # Check if the rectangles are similar in both position and size (within the threshold)
            if (
                abs(rect1[0] - rect2[0]) <= threshold  # x difference
                and abs(rect1[1] - rect2[1]) <= threshold  # y difference
                and abs(rect1[2] - rect2[2]) <= threshold  # length difference
                and abs(rect1[3] - rect2[3]) <= threshold
            ):  # breadth difference
                is_duplicate = True
                break

        # If it's not a duplicate, add it to the filtered list
        if not is_duplicate:
            filtered_rectangles.append(rect1)

    return filtered_rectangles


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


def _extract_ROI(img):
    all_rectangles = []

    r1 = extract_rect(img, 1)
    r2 = extract_rect(img, 2)
    r3 = extract_rect(img, 0.5)
    r4 = extract_rect(img, 0.25)

    all_rectangles.extend(r1)
    all_rectangles.extend(r2)
    all_rectangles.extend(r3)
    all_rectangles.extend(r4)

    all_rectangles = remove_duplicate_rectangles(all_rectangles)

    r1_filter = set(all_rectangles) & set(r1)
    r2_filter = set(all_rectangles) & set(r2)
    r3_filter = set(all_rectangles) & set(r3)
    r4_filter = set(all_rectangles) & set(r4)

    # Crop ROI before drawing rectangles
    images = {}
    for x, y, w, h in all_rectangles:
        images[f"{x}:{y}-{w}:{h}"] = img[y : y + h, x : x + w]

    # Draw rectangles on the image
    img = draw_rectangles(img, r1_filter, (0, 255, 0))
    img = draw_rectangles(img, r2_filter, (0, 0, 255))
    img = draw_rectangles(img, r3_filter, (255, 0, 0))
    img = draw_rectangles(img, r4_filter, (0, 255, 255))

    # Scale down the image
    img = cv2.resize(img, (int(img.shape[1] / 2), int(img.shape[0] / 2)))

    return list(images.values()), img


def extract_ROI(img):
    all_rectangles = []

    r1 = extract_rect(img, 1)
    r2 = extract_rect(img, 2)
    r3 = extract_rect(img, 0.5)
    r4 = extract_rect(img, 0.25)

    all_rectangles.extend(r1)
    all_rectangles.extend(r2)
    all_rectangles.extend(r3)
    all_rectangles.extend(r4)

    all_rectangles = remove_duplicate_rectangles(all_rectangles)

    r1_filter = set(all_rectangles) & set(r1)
    r2_filter = set(all_rectangles) & set(r2)
    r3_filter = set(all_rectangles) & set(r3)
    r4_filter = set(all_rectangles) & set(r4)

    # Crop ROI before drawing rectangles
    images = []
    for x, y, w, h in all_rectangles:
        # images[f"{x}:{y}-{w}:{h}"] = img[y : y + h, x : x + w]
        images.append(
            {
                "img": img[y : y + h, x : x + w],
                "x": x,
                "y": y,
                "w": w,
                "h": h,
            }
        )

    # Mark Img
    img = draw_rectangles(img, r1_filter, (0, 255, 0))
    img = draw_rectangles(img, r2_filter, (0, 0, 255))
    img = draw_rectangles(img, r3_filter, (255, 0, 0))
    img = draw_rectangles(img, r4_filter, (0, 255, 255))

    img = cv2.resize(img, (int(img.shape[1] / 2), int(img.shape[0] / 2)))

    return images, img


# page_path: /data/2025-11-13/Adarsha Samaj/raw/pages/2025-11-13_Adarsha Samaj_1.jpeg
def extract_notices(
    data: dict,
):
    # example page_path: /data/2025-11-13/Adarsha Samaj/raw/pages/2025-11-13_Adarsha Samaj_1.jpeg
    page_path = Path(data["page_image_path"])
    marked_page_path = data.get("marked_page_image_path", None)
    

    logger.info(f"Extracting notice from {page_path.stem}")

    # example dest_path: /data/2025-11-13/Adarsha Samaj/notices
    dest_path = page_path.parent.parent.parent / "notices"
    dest_path.mkdir(exist_ok=True)

    img = cv2.imread(str(page_path))
    if img is None:
        raise FileNotFoundError(f"Unable to read page image: {page_path}")
    images, marked_img = extract_ROI(img)

    if marked_page_path and not cv2.imwrite(str(marked_page_path), marked_img):
        raise OSError(f"Unable to save marked page image: {marked_page_path}")

    page_id = page_path.stem
    relative_dest_path = dest_path.relative_to("/data")
    all_notices_path = []

    for idx, image in enumerate(images, start=1):
        notice_path = str(dest_path / f"{page_id}_{idx}.jpg")
        if not cv2.imwrite(notice_path, image["img"]):
            raise OSError(f"Unable to save detected notice: {notice_path}")

        image.pop("img")
        image["image_path"] = str(relative_dest_path / f"{page_id}_{idx}.jpg")
        image["notice_image_path"] = notice_path
        all_notices_path.append(image)

    logger.info("Extracted %s notices from %s", len(all_notices_path), page_id)
    return all_notices_path
