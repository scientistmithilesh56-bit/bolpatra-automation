import tempfile
import unittest
from pathlib import Path

from worker.core.operations_store import OperationsStore


class OperationsStoreTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.store = OperationsStore(
            Path(self.temporary_directory.name) / "operations.sqlite3"
        )

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_source_crud_preserves_schedule_settings(self):
        source = self.store.create_source(
            {
                "label": "Test newspaper",
                "base_url": "https://example.test/epaper",
                "scrapper_function": "gorkhapatra",
                "enabled": True,
                "schedule_time": "06:30",
                "schedule_days": [0, 2, 4],
                "max_retries": 3,
            }
        )

        self.assertTrue(source["enabled"])
        self.assertEqual(source["schedule_days"], [0, 2, 4])
        self.assertEqual(source["max_retries"], 3)

        updated = self.store.update_source(
            source["id"],
            {
                "label": "Test newspaper",
                "base_url": "https://example.test/new",
                "scrapper_function": "gorkhapatra",
                "enabled": False,
                "schedule_time": "07:00",
                "schedule_days": [1, 3],
                "max_retries": 1,
            },
        )

        self.assertEqual(updated["base_url"], "https://example.test/new")
        self.assertEqual(updated["schedule_days"], [1, 3])
        self.assertFalse(updated["enabled"])
        self.assertTrue(self.store.delete_source(source["id"]))
        self.assertIsNone(self.store.get_source(source["id"]))

    def test_run_history_records_retries_and_duplicate_hashes(self):
        source = self.store.create_source(
            {
                "label": "Test newspaper",
                "base_url": "https://example.test",
                "scrapper_function": "gorkhapatra",
                "enabled": True,
                "schedule_time": "05:00",
                "schedule_days": list(range(7)),
                "max_retries": 2,
            }
        )

        first_run = self.store.create_run(
            source["id"], "2026-12-24", "scheduled"
        )
        self.store.update_run_attempt(first_run, 1)
        self.store.finish_run(
            first_run,
            status="SUCCESS",
            pdf_path="/data/test.pdf",
            sha256="same-content",
        )

        second_run = self.store.create_run(
            source["id"], "2026-12-25", "backfill"
        )
        self.assertEqual(
            self.store.find_duplicate("same-content", second_run), first_run
        )
        self.assertTrue(self.store.has_run(source["id"], "2026-12-24"))
        self.assertTrue(
            self.store.has_successful_run(source["id"], "2026-12-24")
        )
        self.assertFalse(
            self.store.has_successful_run(source["id"], "2026-12-25")
        )


if __name__ == "__main__":
    unittest.main()
