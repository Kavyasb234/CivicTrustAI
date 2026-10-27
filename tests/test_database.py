

import tempfile
import unittest
from pathlib import Path

import database


class TestCivicTrustDatabase(unittest.TestCase):

    def setUp(self):
        # Give each test its own temporary database.
        self.temp_dir = tempfile.TemporaryDirectory()
        self.original_db_path = database.DB_PATH
        database.DB_PATH = Path(self.temp_dir.name) / "test.db"
        database.initialize_database()

    def tearDown(self):
        database.DB_PATH = self.original_db_path
        self.temp_dir.cleanup()

    def create_complaint(self):
        return database.save_complaint(
            citizen_name="Test Citizen",
            category="Pothole",
            description="Test complaint",
            location="Test Location",
        )

    def test_save_and_retrieve_complaint(self):
        complaint_id = self.create_complaint()

        complaint = database.get_complaint_by_id(complaint_id)

        self.assertIsNotNone(complaint)
        self.assertEqual(complaint["category"], "Pothole")
        self.assertEqual(complaint["status"], "Pending")

    def test_update_complaint_status(self):
        complaint_id = self.create_complaint()

        updated = database.update_complaint_status(
            complaint_id, "In Progress"
        )

        self.assertTrue(updated)
        self.assertEqual(
            database.get_complaint_by_id(complaint_id)["status"],
            "In Progress",
        )

    def test_reject_invalid_status(self):
        complaint_id = self.create_complaint()

        with self.assertRaises(ValueError):
            database.update_complaint_status(
                complaint_id, "Unknown Status"
            )

    def test_add_and_retrieve_followup(self):
        complaint_id = self.create_complaint()

        followup_id = database.add_followup(
            complaint_id, "The repair team has been notified."
        )

        followups = database.get_followups(complaint_id)

        self.assertEqual(len(followups), 1)
        self.assertEqual(followups[0]["id"], followup_id)
        self.assertEqual(
            followups[0]["message"],
            "The repair team has been notified.",
        )

    def test_update_resolution_details(self):
        complaint_id = self.create_complaint()

        updated = database.update_resolution_details(
            complaint_id, "Pothole repaired."
        )

        self.assertTrue(updated)
        self.assertEqual(
            database.get_complaint_by_id(
                complaint_id
            )["resolution_details"],
            "Pothole repaired.",
        )

    def test_dashboard_stats(self):
        self.create_complaint()

        stats = database.get_dashboard_stats()

        self.assertEqual(stats["total"], 1)
        self.assertEqual(stats["Pending"], 1)


if __name__ == "__main__":
    unittest.main()
