"""
Unit Tests — Baseline Store Lambda

Tests the baseline store MCP tool Lambda handler with mocked DynamoDB.
"""

import json
import os
import unittest
from unittest.mock import patch, MagicMock
from decimal import Decimal

os.environ["BASELINES_TABLE_NAME"] = "itops-baselines-test"


class TestBaselineStoreHandler(unittest.TestCase):
    """Tests for the Baseline Store Lambda handler."""

    SAMPLE_BASELINE = {
        "mean": 150.2,
        "median": 142.0,
        "p50": 142.0,
        "p95": 280.5,
        "p99": 450.0,
        "std_dev": 45.3,
        "min": 50.0,
        "max": 600.0,
        "sample_count": 168,
        "unit": "MicroSecond",
    }

    @patch("handler.table")
    def test_baseline_write_success(self, mock_table):
        """Test writing a baseline record."""
        mock_table.put_item.return_value = {}

        from handler import lambda_handler

        event = {
            "tool_name": "baseline_store_write",
            "parameters": {
                "service_id": "SERVICE-12345",
                "metric_key": "builtin:service.response.time",
                "timeframe": "7d",
                "baseline_data": self.SAMPLE_BASELINE,
            },
        }

        result = lambda_handler(event, None)

        self.assertEqual(result["statusCode"], 200)
        body = json.loads(result["body"])
        self.assertEqual(body["status"], "success")
        self.assertIn("pk", body)
        self.assertIn("sk", body)
        mock_table.put_item.assert_called_once()

    @patch("handler.table")
    def test_baseline_read_specific(self, mock_table):
        """Test reading a specific baseline."""
        mock_table.get_item.return_value = {
            "Item": {
                "pk": "SERVICE#SERVICE-12345",
                "sk": "METRIC#builtin:service.response.time#7d",
                "baseline": {k: Decimal(str(v)) for k, v in self.SAMPLE_BASELINE.items()
                             if isinstance(v, (int, float))},
            }
        }

        from handler import lambda_handler

        event = {
            "tool_name": "baseline_store_read",
            "parameters": {
                "service_id": "SERVICE-12345",
                "metric_key": "builtin:service.response.time",
                "timeframe": "7d",
            },
        }

        result = lambda_handler(event, None)

        self.assertEqual(result["statusCode"], 200)
        body = json.loads(result["body"])
        self.assertEqual(len(body["baselines"]), 1)

    @patch("handler.table")
    def test_baseline_read_not_found(self, mock_table):
        """Test reading a non-existent baseline returns empty list."""
        mock_table.get_item.return_value = {}

        from handler import lambda_handler

        event = {
            "tool_name": "baseline_store_read",
            "parameters": {
                "service_id": "SERVICE-NONEXISTENT",
                "metric_key": "builtin:service.response.time",
                "timeframe": "7d",
            },
        }

        result = lambda_handler(event, None)

        self.assertEqual(result["statusCode"], 200)
        body = json.loads(result["body"])
        self.assertEqual(len(body["baselines"]), 0)

    @patch("handler.table")
    def test_baseline_delete(self, mock_table):
        """Test deleting a baseline."""
        mock_table.delete_item.return_value = {}

        from handler import lambda_handler

        event = {
            "tool_name": "baseline_store_delete",
            "parameters": {
                "service_id": "SERVICE-12345",
                "metric_key": "builtin:service.response.time",
                "timeframe": "7d",
            },
        }

        result = lambda_handler(event, None)

        self.assertEqual(result["statusCode"], 200)
        body = json.loads(result["body"])
        self.assertEqual(body["status"], "deleted")

    def test_unknown_tool(self):
        """Test unknown tool returns 400."""
        from handler import lambda_handler

        event = {
            "tool_name": "unknown_tool",
            "parameters": {},
        }

        result = lambda_handler(event, None)
        self.assertEqual(result["statusCode"], 400)


if __name__ == "__main__":
    unittest.main()
