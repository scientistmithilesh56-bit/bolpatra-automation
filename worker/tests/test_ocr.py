import unittest
from unittest.mock import patch

import numpy as np
from fastapi import HTTPException
from pydantic import ValidationError

from worker.core.ocr import extract_text, preprocess_image
from worker.core.notice_parsing import NoticeData, validate_submission_date
from worker.routers.ai import apply_ocr


class OcrTests(unittest.TestCase):
    def test_extract_text_returns_average_word_confidence(self):
        image = np.full((80, 120, 3), 255, dtype=np.uint8)
        result = {
            "text": ["Tender", "Notice", "Document", ""],
            "conf": ["80", "60", "100", "-1"],
        }
        payload = {"notice_image_path": "/data/notice.jpg"}

        with (
            patch("worker.core.ocr.cv2.imread", return_value=image),
            patch(
                "worker.core.ocr.tess.image_to_data",
                return_value=result,
            ),
        ):
            response = extract_text(payload)

        self.assertEqual(response["ocr_text"], "Tender Notice Document")
        self.assertEqual(response["ocr_confidence"], 0.8)
        self.assertEqual(response["char_count"], len("Tender Notice Document"))
        self.assertEqual(response["verification_status"], "REJECTED")

    def test_preprocess_rejects_an_empty_image(self):
        with self.assertRaisesRegex(ValueError, "could not be decoded"):
            preprocess_image(None)

    def test_extract_text_reports_unreadable_image(self):
        with patch("worker.core.ocr.cv2.imread", return_value=None):
            with self.assertRaisesRegex(FileNotFoundError, "notice.jpg"):
                extract_text({"notice_image_path": "/data/notice.jpg"})

    def test_ocr_endpoint_returns_a_server_error_when_ocr_fails(self):
        with patch(
            "worker.routers.ai.extract_text",
            side_effect=RuntimeError("OCR engine is unavailable"),
        ):
            with self.assertRaises(HTTPException) as raised:
                apply_ocr({})
        self.assertEqual(raised.exception.status_code, 500)

    def test_submission_date_rejects_unconverted_bikram_sambat_year(self):
        self.assertIsNone(
            validate_submission_date("2082-08-18", "2025-12-04")
        )
        self.assertEqual(
            validate_submission_date("2026-01-05", "2025-12-04"),
            "2026-01-05",
        )

    def test_field_confidence_must_be_between_zero_and_one(self):
        with self.assertRaises(ValidationError):
            NoticeData(field_confidence={"summary": 1.2})


if __name__ == "__main__":
    unittest.main()
