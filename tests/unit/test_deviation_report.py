"""
Unit Tests — Deviation Report Lambda

Tests the deviation report MCP tool Lambda handler with mocked DynamoDB.
"""

import json
import os
import unittest
from unittest.mock import patch, MagicMock

os.environ["DEVIATIONS_TABLE_NAME"] = "itops-deviations-test"


class TestDeviationReportHandler(unittest.TestCase):
    """Tests for the Deviation Report Lambda handler."""

    SAMPLE_DEVIATIONS = [
        {
            "metric_key": "builtin:service.response.time",
            "baseline_value": 150.2,
            "current_value": 380.5,
            "deviation_pct": 153.3,
            "z_score": 5.1,
            "severity": "CRITICAL",
        },
        {
            "metric_key": "builtin:service.errors.total.rate",
            "baseline_value": 0.5,
            "current_value": 2.3,
            "deviation_pct": 360.0,
            "z_score": 8.2,
            "severity": "CRITICAL",
        },
    ]

    @patch("handler.table")
    def test_deviation_write_success(self, mock_table):
        """Test writing a deviation report."""
        mock_table.put_item.return_value = {}

        from handler import lambda_handler

        event = {
            "tool_name": "deviation_report_write",
            "parameters": {
                "service_id": "SERVICE-12345",
                "deviations": self.SAMPLE_DEVIATIONS,
                "analysis_summary": "Critical response time and error rate increase detected.",
                "overall_severity": "CRITICAL",
                "correlated_events": [
                    {"type": "CUSTOM_DEPLOYMENT", "timestamp": "2024-01-15T10:00:00Z"}
                ],
            },
        }

        result = lambda_handler(event, None)

        self.assertEqual(result["statusCode"], 200)
        body = json.loads(result["body"])
        self.assertEqual(body["status"], "success")
        self.assertIn("deviation_id", body)
        self.assertEqual(body["severity"], "CRITICAL")
        mock_table.put_item.assert_called_once()

    @patch("handler.table")
    def test_deviation_write_no_events(self, mock_table):
        """Test writing deviation report without correlated events."""
        mock_table.put_item.return_value = {}

        from handler import lambda_handler

        event = {
            "tool_name": "deviation_report_write",
            "parameters": {
                "service_id": "SERVICE-12345",
                "deviations": [],
                "analysis_summary": "All metrics within normal range.",
                "overall_severity": "INFO",
            },
        }

        result = lambda_handler(event, None)

        self.assertEqual(result["statusCode"], 200)
        body = json.loads(result["body"])
        self.assertEqual(body["severity"], "INFO")

    def test_unknown_tool(self):
        """Test unknown tool returns 400."""
        from handler import lambda_handler

        event = {"tool_name": "bad_tool", "parameters": {}}
        result = lambda_handler(event, None)
        self.assertEqual(result["statusCode"], 400)


if __name__ == "__main__":
    unittest.main()
