
import unittest

import database


class TestCivicTrustDatabase(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        database.initialize_database()

    def test_save_and_retrieve_complaint(self):
        complaint_id = database.save_complaint(
            citizen_name="Test Citizen",
            category="Pothole",
            description="Test complaint for database verification",
            location="Test Location",
        )

        complaints = database.get_all_complaints()

        saved_complaint = next(
            complaint
            for complaint in complaints
            if complaint["id"] == complaint_id
        )

        self.assertEqual(saved_complaint["category"], "Pothole")
        self.assertEqual(saved_complaint["status"], "Pending")

    def test_update_complaint_status(self):
        complaint_id = database.save_complaint(
            citizen_name="Test Citizen",
            category="Garbage",
            description="Test status update",
            location="Test Location",
        )

        updated = database.update_complaint_status(
            complaint_id,
            "In Progress",
        )

        self.assertTrue(updated)

    def test_reject_invalid_status(self):
        with self.assertRaises(ValueError):
            database.update_complaint_status(1, "Unknown Status")


if __name__ == "__main__":
    unittest.main()
