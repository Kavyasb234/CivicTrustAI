


import tempfile
import unittest
import sqlite3
from pathlib import Path

import database


class TestCivicTrustDatabase(unittest.TestCase):

    def setUp(self):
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

    def test_save_and_retrieve_resolution_evidence(self):
        complaint_id = self.create_complaint()

        evidence_id = database.save_resolution_evidence(
            complaint_id,
            "uploads/resolved_pothole.jpg",
        )

        evidence = database.get_evidence_for_complaint(
            complaint_id
        )["resolution_evidence"]

        self.assertEqual(len(evidence), 1)
        self.assertEqual(evidence[0]["id"], evidence_id)
        self.assertEqual(
            evidence[0]["image_path"],
            "uploads/resolved_pothole.jpg",
        )
        self.assertEqual(evidence[0]["review_status"], "Pending")

    def test_save_and_retrieve_followup_evidence(self):
        complaint_id = self.create_complaint()

        evidence_id = database.save_followup_evidence(
            complaint_id,
            "uploads/followup_pothole.jpg",
            comparison_results={"similarity": 0.85},
        )

        evidence = database.get_evidence_for_complaint(
            complaint_id
        )["followup_evidence"]

        self.assertEqual(len(evidence), 1)
        self.assertEqual(evidence[0]["id"], evidence_id)
        self.assertEqual(
            evidence[0]["image_path"],
            "uploads/followup_pothole.jpg",
        )
        self.assertEqual(
            evidence[0]["comparison_results"],
            '{"similarity": 0.85}',
        )

    def test_get_evidence_returns_empty_lists(self):
        complaint_id = self.create_complaint()

        evidence = database.get_evidence_for_complaint(
            complaint_id
        )

        self.assertEqual(evidence["resolution_evidence"], [])
        self.assertEqual(evidence["followup_evidence"], [])

    def test_reject_evidence_for_unknown_complaint(self):
        with self.assertRaises(ValueError):
            database.save_resolution_evidence(
                99999, "uploads/unknown.jpg"
            )

        with self.assertRaises(ValueError):
            database.save_followup_evidence(
                99999, "uploads/unknown.jpg"
            )

    def test_reject_empty_evidence_image_path(self):
        complaint_id = self.create_complaint()

        with self.assertRaises(ValueError):
            database.save_resolution_evidence(
                complaint_id, " "
            )

        with self.assertRaises(ValueError):
            database.save_followup_evidence(
                complaint_id, ""
            )

    def test_database_enforces_foreign_keys(self):
        with database.get_connection() as connection:
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute("""
                    INSERT INTO resolution_evidence (
                        complaint_id, image_path
                    )
                    VALUES (?, ?)
                """, (99999, "uploads/invalid.jpg"))

    def test_evidence_persists_after_reopening_database(self):
        complaint_id = self.create_complaint()

        database.save_resolution_evidence(
            complaint_id, "uploads/persistent.jpg"
        )

        # The next database call opens a fresh connection.
        evidence = database.get_evidence_for_complaint(
            complaint_id
        )["resolution_evidence"]

        self.assertEqual(len(evidence), 1)
        self.assertEqual(
            evidence[0]["image_path"],
            "uploads/persistent.jpg",
        )


if __name__ == "__main__":
    unittest.main()
