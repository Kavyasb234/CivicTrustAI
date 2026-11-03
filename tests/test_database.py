
import tempfile
import unittest
import sqlite3
from pathlib import Path

import database


class TestCivicTrustDatabase(unittest.TestCase):

    # --------------------------------------------------
    # SETUP AND CLEANUP
    # --------------------------------------------------

    def setUp(self):
        """Create a separate temporary database for each test."""

        self.temp_dir = tempfile.TemporaryDirectory()

        self.original_db_path = database.DB_PATH

        database.DB_PATH = Path(self.temp_dir.name) / "test.db"

        # Create a temporary folder for evidence images.
        self.uploads_dir = Path(self.temp_dir.name) / "uploads"
        self.uploads_dir.mkdir()

        database.initialize_database()

    def tearDown(self):
        """Restore the original database path and remove test files."""

        database.DB_PATH = self.original_db_path
        self.temp_dir.cleanup()

    # --------------------------------------------------
    # HELPER FUNCTIONS
    # --------------------------------------------------

    def create_complaint(self):
        """Create a sample complaint for testing."""

        return database.save_complaint(
            citizen_name="Test Citizen",
            category="Road",
            description="Pothole on the road",
            location="Bengaluru"
        )

    def create_test_image(self, filename):
        """Create a temporary image file for evidence testing."""

        image_path = self.uploads_dir / filename
        image_path.write_bytes(b"test image content")

        return str(image_path)

    # --------------------------------------------------
    # COMPLAINT TESTS
    # --------------------------------------------------

    def test_save_and_retrieve_complaint(self):
        """Check whether a complaint can be saved and retrieved."""

        complaint_id = self.create_complaint()

        complaint = database.get_complaint_by_id(complaint_id)

        self.assertIsNotNone(complaint)
        self.assertEqual(complaint["citizen_name"], "Test Citizen")
        self.assertEqual(complaint["category"], "Road")
        self.assertEqual(complaint["description"], "Pothole on the road")
        self.assertEqual(complaint["location"], "Bengaluru")
        self.assertEqual(complaint["status"], "Pending")

    def test_get_all_complaints(self):
        """Check whether all complaints can be retrieved."""

        first_id = self.create_complaint()

        second_id = database.save_complaint(
            citizen_name="Another Citizen",
            category="Garbage",
            description="Garbage not collected",
            location="Mysuru"
        )

        complaints = database.get_all_complaints()

        self.assertEqual(len(complaints), 2)

        complaint_ids = [complaint["id"] for complaint in complaints]

        self.assertIn(first_id, complaint_ids)
        self.assertIn(second_id, complaint_ids)

    def test_get_complaint_with_invalid_id(self):
        """Check whether an invalid complaint ID is handled safely."""

        self.assertIsNone(database.get_complaint_by_id(9999))
        self.assertIsNone(database.get_complaint_by_id(-1))
        self.assertIsNone(database.get_complaint_by_id(0))
        self.assertIsNone(database.get_complaint_by_id("invalid"))

    def test_update_complaint_status(self):
        """Check whether complaint status can be updated."""

        complaint_id = self.create_complaint()

        result = database.update_complaint_status(
            complaint_id,
            "In Progress"
        )

        complaint = database.get_complaint_by_id(complaint_id)

        self.assertTrue(result)
        self.assertEqual(complaint["status"], "In Progress")

    def test_reject_invalid_status(self):
        """Check whether invalid complaint statuses are rejected."""

        complaint_id = self.create_complaint()

        with self.assertRaises(ValueError):
            database.update_complaint_status(
                complaint_id,
                "Invalid Status"
            )

    def test_resolved_timestamp_is_updated(self):
        """Check whether resolved_at is set when a complaint is resolved."""

        complaint_id = self.create_complaint()

        result = database.update_complaint_status(
            complaint_id,
            "Resolved"
        )

        complaint = database.get_complaint_by_id(complaint_id)

        self.assertTrue(result)
        self.assertEqual(complaint["status"], "Resolved")
        self.assertIsNotNone(complaint["resolved_at"])

    def test_resolved_timestamp_is_cleared_when_reopened(self):
        """Check whether resolved_at is cleared when status changes."""

        complaint_id = self.create_complaint()

        database.update_complaint_status(complaint_id, "Resolved")

        database.update_complaint_status(complaint_id, "In Progress")

        complaint = database.get_complaint_by_id(complaint_id)

        self.assertEqual(complaint["status"], "In Progress")
        self.assertIsNone(complaint["resolved_at"])

    def test_invalid_complaint_id_for_status_update(self):
        """Check whether invalid IDs are handled during status updates."""

        self.assertFalse(
            database.update_complaint_status(9999, "Resolved")
        )

        self.assertFalse(
            database.update_complaint_status(-1, "Resolved")
        )

    # --------------------------------------------------
    # FOLLOW-UP TESTS
    # --------------------------------------------------

    def test_add_and_retrieve_followup(self):
        """Check whether follow-up messages can be saved and retrieved."""

        complaint_id = self.create_complaint()

        followup_id = database.add_followup(
            complaint_id,
            "The pothole is still present."
        )

        followups = database.get_followups(complaint_id)

        self.assertIsNotNone(followup_id)
        self.assertEqual(len(followups), 1)
        self.assertEqual(
            followups[0]["message"],
            "The pothole is still present."
        )

    def test_reject_empty_followup(self):
        """Check whether empty follow-up messages are rejected."""

        complaint_id = self.create_complaint()

        with self.assertRaises(ValueError):
            database.add_followup(complaint_id, "   ")

    def test_reject_followup_for_invalid_complaint(self):
        """Check whether follow-ups for invalid complaints are rejected."""

        with self.assertRaises(ValueError):
            database.add_followup(
                9999,
                "This complaint does not exist."
            )

    # --------------------------------------------------
    # RESOLUTION DETAILS TESTS
    # --------------------------------------------------

    def test_update_resolution_details(self):
        """Check whether resolution details can be saved."""

        complaint_id = self.create_complaint()

        result = database.update_resolution_details(
            complaint_id,
            "The pothole has been repaired."
        )

        complaint = database.get_complaint_by_id(complaint_id)

        self.assertTrue(result)

        self.assertEqual(
            complaint["resolution_details"],
            "The pothole has been repaired."
        )

    # --------------------------------------------------
    # DASHBOARD STATISTICS TESTS
    # --------------------------------------------------

    def test_dashboard_stats(self):
        """Check whether dashboard complaint statistics are correct."""

        first_id = self.create_complaint()

        second_id = self.create_complaint()

        database.update_complaint_status(first_id, "Resolved")

        database.update_complaint_status(second_id, "In Progress")

        stats = database.get_dashboard_stats()

        self.assertEqual(stats["total"], 2)
        self.assertEqual(stats["Resolved"], 1)
        self.assertEqual(stats["In Progress"], 1)
        self.assertEqual(stats["Pending"], 0)

    # --------------------------------------------------
    # RESOLUTION EVIDENCE TESTS
    # --------------------------------------------------

    def test_save_and_retrieve_resolution_evidence(self):
        """Check whether resolution evidence can be saved and retrieved."""

        complaint_id = self.create_complaint()

        image_path = self.create_test_image("resolved_pothole.jpg")

        evidence_id = database.save_resolution_evidence(
            complaint_id,
            image_path
        )

        evidence = database.get_evidence_for_complaint(complaint_id)

        self.assertIsNotNone(evidence_id)

        self.assertEqual(
            len(evidence["resolution_evidence"]),
            1
        )

        self.assertEqual(
            evidence["resolution_evidence"][0]["image_path"],
            image_path
        )

        self.assertEqual(
            evidence["resolution_evidence"][0]["review_status"],
            "Pending"
        )

    # --------------------------------------------------
    # FOLLOW-UP EVIDENCE TESTS
    # --------------------------------------------------

    def test_save_and_retrieve_followup_evidence(self):
        """Check whether follow-up evidence can be saved and retrieved."""

        complaint_id = self.create_complaint()

        image_path = self.create_test_image("followup_pothole.jpg")

        comparison_results = {
            "similarity": 85,
            "change_detected": True
        }

        evidence_id = database.save_followup_evidence(
            complaint_id,
            image_path,
            comparison_results
        )

        evidence = database.get_evidence_for_complaint(complaint_id)

        self.assertIsNotNone(evidence_id)

        self.assertEqual(
            len(evidence["followup_evidence"]),
            1
        )

        saved_results = evidence["followup_evidence"][0][
            "comparison_results"
        ]

        self.assertEqual(
            saved_results,
            '{"similarity": 85, "change_detected": true}'
        )

        self.assertEqual(
            evidence["followup_evidence"][0]["review_status"],
            "Pending"
        )

    # --------------------------------------------------
    # EVIDENCE VALIDATION TESTS
    # --------------------------------------------------

    def test_get_evidence_returns_empty_lists(self):
        """Check whether a complaint without evidence returns empty lists."""

        complaint_id = self.create_complaint()

        evidence = database.get_evidence_for_complaint(complaint_id)

        self.assertEqual(evidence["resolution_evidence"], [])
        self.assertEqual(evidence["followup_evidence"], [])

    def test_reject_evidence_for_unknown_complaint(self):
        """Check whether evidence for an unknown complaint is rejected."""

        image_path = self.create_test_image("unknown_complaint.jpg")

        with self.assertRaises(ValueError):
            database.save_resolution_evidence(
                9999,
                image_path
            )

    def test_reject_empty_evidence_image_path(self):
        """Check whether empty evidence image paths are rejected."""

        complaint_id = self.create_complaint()

        with self.assertRaises(ValueError):
            database.save_resolution_evidence(
                complaint_id,
                ""
            )

    def test_reject_missing_evidence_image(self):
        """Check whether nonexistent evidence image files are rejected."""

        complaint_id = self.create_complaint()

        missing_image = self.uploads_dir / "missing.jpg"

        with self.assertRaises(FileNotFoundError):
            database.save_resolution_evidence(
                complaint_id,
                str(missing_image)
            )

    def test_reject_invalid_evidence_review_status(self):
        """Check whether invalid evidence review statuses are rejected."""

        complaint_id = self.create_complaint()

        image_path = self.create_test_image("invalid_status.jpg")

        with self.assertRaises(ValueError):
            database.save_resolution_evidence(
                complaint_id,
                image_path,
                review_status="Invalid"
            )

        with self.assertRaises(ValueError):
            database.save_followup_evidence(
                complaint_id,
                image_path,
                review_status="Invalid"
            )

    # --------------------------------------------------
    # DATABASE RELATIONSHIP TESTS
    # --------------------------------------------------

    def test_database_enforces_foreign_keys(self):
        """Check whether foreign key constraints are enabled."""

        with database.get_connection() as connection:

            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute("""
                    INSERT INTO followups (complaint_id, message)
                    VALUES (?, ?)
                """, (
                    9999,
                    "Invalid complaint follow-up"
                ))

    # --------------------------------------------------
    # EVIDENCE PERSISTENCE TEST
    # --------------------------------------------------

    def test_evidence_persists_after_reopening_database(self):
        """Check whether saved evidence remains after reopening the DB."""

        complaint_id = self.create_complaint()

        image_path = self.create_test_image("persistent.jpg")

        database.save_resolution_evidence(
            complaint_id,
            image_path
        )

        # Reopen the database and retrieve the evidence.
        with database.database_connection() as connection:

            row = connection.execute("""
                SELECT *
                FROM resolution_evidence
                WHERE complaint_id = ?
            """, (complaint_id,)).fetchone()

        self.assertIsNotNone(row)
        self.assertEqual(row["image_path"], image_path)


if __name__ == "__main__":
    unittest.main()
