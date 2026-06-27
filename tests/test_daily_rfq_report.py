import datetime as dt
import unittest

from scripts.daily_rfq_report import build_analysis, days_until, sample_data


class DailyRfqReportTests(unittest.TestCase):
    def test_days_until_classification(self):
        today = dt.date(2026, 6, 27)
        self.assertEqual(days_until("2026-06-27", today), 0)
        self.assertEqual(days_until("2026-06-28", today), 1)
        self.assertEqual(days_until("2026-06-26", today), -1)
        self.assertIsNone(days_until("", today))

    def test_sample_analysis_detects_urgent_and_followups(self):
        today = dt.datetime.now(dt.timezone.utc).date()
        analysis = build_analysis(sample_data(), today)
        urgent_rfqs = {row["rfq_number"] for row in analysis["urgent_rows"]}
        followup_rfqs = {row["rfq_number"] for row in analysis["follow_ups"]}
        self.assertIn("1104198001", urgent_rfqs)
        self.assertIn("1104198003", urgent_rfqs)
        self.assertIn("1104198001", followup_rfqs)
        self.assertIn("1104198003", followup_rfqs)

    def test_pipeline_metrics(self):
        today = dt.datetime.now(dt.timezone.utc).date()
        analysis = build_analysis(sample_data(), today)
        self.assertEqual(analysis["total_rfqs"], 3)
        self.assertEqual(analysis["quoted_rfqs"], 1)
        self.assertEqual(analysis["open_rfqs"], 3)
        self.assertGreater(analysis["pipeline_value"], 0)


if __name__ == "__main__":
    unittest.main()
