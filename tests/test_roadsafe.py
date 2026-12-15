import unittest
import tempfile
from pathlib import Path

from app import create_app


class RoadSafeTests(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()

        self.app = create_app()
        self.app.config["TESTING"] = True

        self.database = self.app.extensions["roadsafe_db"]
        self.database.db_path = (
            Path(self.temp_dir.name) / "test_roadsafe.db"
        )
        self.database.initialize()

        self.client = self.app.test_client()

    def tearDown(self):
        self.temp_dir.cleanup()

    def add_sample_record(self):
        return self.client.post("/records/add", data={
            "state": "Lagos",
            "accident_date": "2026-12-14",
            "accident_type": "Vehicle collision",
            "fatalities": "2",
            "injuries": "4",
            "data_source": "Test record"
        })

    def test_dashboard_loads(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)

    def test_records_page_loads(self):
        response = self.client.get("/records")
        self.assertEqual(response.status_code, 200)

    def test_health_api(self):
        response = self.client.get("/api/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["status"], "online")

    def test_add_record(self):
        self.add_sample_record()

        records = self.database.get_all_accidents()
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["state"], "Lagos")

    def test_reject_negative_fatalities(self):
        self.client.post("/records/add", data={
            "state": "Lagos",
            "accident_date": "2026-12-14",
            "fatalities": "-2",
            "injuries": "0"
        })

        self.assertEqual(len(self.database.get_all_accidents()), 0)

    def test_reject_invalid_date(self):
        self.client.post("/records/add", data={
            "state": "Lagos",
            "accident_date": "invalid-date",
            "fatalities": "0",
            "injuries": "0"
        })

        self.assertEqual(len(self.database.get_all_accidents()), 0)

    def test_edit_record(self):
        self.add_sample_record()
        record_id = self.database.get_all_accidents()[0]["id"]

        self.client.post(f"/records/edit/{record_id}", data={
            "state": "Oyo",
            "accident_date": "2026-12-14",
            "fatalities": "1",
            "injuries": "3",
            "data_source": "Updated test"
        })

        record = self.database.get_all_accidents()[0]
        self.assertEqual(record["state"], "Oyo")
        self.assertEqual(record["fatalities"], 1)

    def test_delete_record(self):
        self.add_sample_record()
        record_id = self.database.get_all_accidents()[0]["id"]

        self.client.post(f"/records/delete/{record_id}")

        self.assertEqual(len(self.database.get_all_accidents()), 0)



    def test_reject_negative_injuries(self):
        self.client.post("/records/add", data={
            "state": "Lagos",
            "accident_date": "2026-12-14",
            "fatalities": "0",
            "injuries": "-3"
        })
        self.assertEqual(len(self.database.get_all_accidents()), 0)

    def test_reject_missing_state(self):
        self.client.post("/records/add", data={
            "state": "",
            "accident_date": "2026-12-14"
        })
        self.assertEqual(len(self.database.get_all_accidents()), 0)

    def test_reject_missing_date(self):
        self.client.post("/records/add", data={
            "state": "Lagos",
            "accident_date": ""
        })
        self.assertEqual(len(self.database.get_all_accidents()), 0)

    def test_edit_nonexistent_record(self):
        response = self.client.get("/records/edit/99999")
        self.assertEqual(response.status_code, 404)

    def test_analysis_api(self):
        response = self.client.get("/api/analysis")
        self.assertEqual(response.status_code, 200)
        self.assertIn("historical_trends", response.json)


    def test_filtered_records_api(self):
        self.add_sample_record()
        response = self.client.get("/api/accidents?state=lag")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json), 1)
        response = self.client.get("/api/accidents?state=oyo")
        self.assertEqual(response.json, [])

    def test_csv_export(self):
        self.add_sample_record()
        response = self.client.get("/records/export.csv")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Lagos", response.data)

    def test_excel_export(self):
        self.add_sample_record()
        response = self.client.get("/records/export.xlsx")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data.startswith(b"PK"))

    def test_quarterly_api_empty_dataset(self):
        response = self.client.get("/api/quarterly?year=2024")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["records"], [])

    def test_invalid_quarterly_year(self):
        response = self.client.get("/api/quarterly?year=twenty")
        self.assertEqual(response.status_code, 400)

    def test_admin_routes_require_login(self):
        self.app.testing = False
        response = self.client.get("/records/add")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/admin/login", response.location)
        self.app.testing = True

    def test_prediction_api(self):
        response = self.client.get("/api/predictions")
        self.assertEqual(response.status_code, 200)
        self.assertIn("forecasts", response.json)

if __name__ == "__main__":
    unittest.main()
