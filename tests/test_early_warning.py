import unittest
from datetime import datetime, timezone

from risk_engine import assess_financial_warnings, build_early_warning_report


def sample_company():
    return {
        "symbol": "NCC",
        "name": "NCC Limited",
        "history": [
            {"year": "FY24", "revenue": 20845, "pat": 740, "cfo": 1359, "operating_margin": 8.48,
             "working_capital_days": 45, "debtor_days": 55, "borrowings": 980, "total_equity": 6640,
             "source": "https://example.com/history"},
            {"year": "FY25", "revenue": 22199, "pat": 868, "cfo": 742, "operating_margin": 8.64,
             "working_capital_days": 48, "debtor_days": 55, "borrowings": 1594, "total_equity": 7324,
             "source": "https://example.com/history"},
            {"year": "FY26", "revenue": 20823, "pat": 724, "cfo": -459, "operating_margin": 8.82,
             "working_capital_days": 81, "debtor_days": 66, "borrowings": 3457, "total_equity": 7869,
             "source": "https://example.com/history"},
        ],
        "h1": {"cfo": -99.92, "working_capital": "",
               "scope_caveat": "Standalone working-capital detail must not be mixed with consolidated H1 results."},
        "rating": {"agency": "India Ratings", "long_term": "IND AA- / Stable", "url": "https://example.com/rating"},
        "epc_disclosures": {"scope": "Standalone borrower view",
                            "note": "Standalone / consolidated CFO reversal requires reconciliation.",
                            "url": "https://example.com/annual"},
        "quality_signals": {"scope_note": "Standalone for receivable concentration; consolidated CFO/PAT. Not a single-scope ratio."},
        "score": {"total": 67.3, "band": "High", "confidence": 58, "confidence_label": "Low"},
        "decision": {"action": "Structure by legal borrower; ring-fence group risk"},
    }


class EarlyWarningTests(unittest.TestCase):
    def test_negative_cfo_and_working_capital_deterioration_are_detected(self):
        result = assess_financial_warnings(sample_company())
        keys = {s["key"] for s in result["signals"]}
        self.assertIn("negative_cfo", keys)
        self.assertIn("cfo_pat_negative", keys)
        self.assertIn("working_capital_deterioration", keys)
        self.assertIn("h1_negative_cfo", keys)
        self.assertGreaterEqual(result["financial_points"], 40)

    def test_scope_reconciliation_is_visible_but_zero_point(self):
        result = assess_financial_warnings(sample_company())
        scope = next(s for s in result["signals"] if s["key"] == "scope_reconciliation")
        self.assertEqual(scope["points"], 0)
        self.assertIn("reconciliation", scope["title"].lower())

    def test_same_category_events_are_not_double_counted(self):
        issuer = sample_company()
        events = [
            {"id": "1", "company_symbols": ["NCC"], "category": "Board / management change",
             "severity": "medium", "published_at": "2026-12-02T10:00:00+00:00",
             "title": "Resignation of senior management",
             "credit_impact": {"review_priority": 58, "direction": "Governance watch"}},
            {"id": "2", "company_symbols": ["NCC"], "category": "Board / management change",
             "severity": "medium", "published_at": "2026-12-02T10:00:00+00:00",
             "title": "Resignation of director",
             "credit_impact": {"review_priority": 58, "direction": "Governance watch"}},
        ]
        report = build_early_warning_report({"as_of": "02-Dec-2026", "companies": [issuer]}, events,
                                           {"status": "success"}, datetime(2026, 12, 2, tzinfo=timezone.utc))
        company = report["companies"][0]
        self.assertEqual(company["event_points"], 9)
        self.assertEqual(sum(e["score_contribution"] for e in company["events"]), 9)
        self.assertEqual(sum(1 for e in company["events"] if e["counted_in_ews"]), 1)

    def test_positive_event_does_not_add_adverse_ews_points(self):
        issuer = sample_company()
        event = {"id": "upgrade", "company_symbols": ["NCC"], "category": "Rating action",
                 "severity": "high", "published_at": "2026-12-02T10:00:00+00:00",
                 "title": "Rating upgrade",
                 "credit_impact": {"review_priority": 42, "direction": "Potentially positive"}}
        report = build_early_warning_report({"companies": [issuer]}, [event], {},
                                           datetime(2026, 12, 2, tzinfo=timezone.utc))
        self.assertEqual(report["companies"][0]["event_points"], 0)

    def test_missing_financial_data_is_not_treated_as_zero(self):
        result = assess_financial_warnings({"symbol": "EMPTY", "history": [], "h1": {}})
        self.assertEqual(result["financial_points"], 0)
        self.assertEqual(result["signals"], [])

    def test_report_has_separate_ecri_and_ews_fields(self):
        report = build_early_warning_report({"as_of": "02-Dec-2026", "companies": [sample_company()]}, [], {})
        company = report["companies"][0]
        self.assertEqual(company["ecri"], 67.3)
        self.assertNotEqual(company["ews_score"], company["ecri"])
        self.assertIn("guardrail", report["model"])


if __name__ == "__main__":
    unittest.main()
