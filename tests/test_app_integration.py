import asyncio
import os
import tempfile
import unittest
from io import BytesIO
from zipfile import ZipFile

# Give the imported application an isolated temporary SQLite database.
_fd, _db_path = tempfile.mkstemp(prefix="credwatch-test-", suffix=".db")
os.close(_fd)
os.environ["CREDWATCH_DB_PATH"] = _db_path

import app
from fastapi.responses import StreamingResponse
from openpyxl import load_workbook


class ApplicationIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app.init_db()

    @classmethod
    def tearDownClass(cls):
        try:
            os.unlink(_db_path)
        except FileNotFoundError:
            pass

    def test_early_warning_route_is_registered(self):
        paths = {route.path for route in app.app.routes}
        self.assertIn("/api/early-warning", paths)
        self.assertIn("/api/early-warning/export.xlsx", paths)

    def test_early_warning_report_uses_all_six_issuers(self):
        report = app.early_warning()
        self.assertEqual(report["summary"]["issuer_count"], 6)
        self.assertEqual(len(report["companies"]), 6)
        for company in report["companies"]:
            self.assertGreaterEqual(company["ews_score"], 0)
            self.assertLessEqual(company["ews_score"], 100)
            self.assertIn("financial_points", company)
            self.assertIn("event_points", company)
            self.assertIn("ecri", company)

    def test_excel_export_contains_all_expected_sheets(self):
        response = app.export_early_warning()
        self.assertIsInstance(response, StreamingResponse)
        self.assertEqual(response.media_type, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

        async def collect():
            chunks = []
            async for chunk in response.body_iterator:
                chunks.append(chunk)
            return b"".join(chunks)

        payload = asyncio.run(collect())
        workbook = load_workbook(BytesIO(payload), read_only=True)
        self.assertEqual(
            workbook.sheetnames,
            ["Portfolio Summary", "Company EWS", "Analyst Action Queue", "Signal Detail", "Methodology & Limits"],
        )
        self.assertEqual(workbook["Company EWS"].max_row, 7)
        workbook.close()


if __name__ == "__main__":
    unittest.main()
