"""
Unit Tests — Dynatrace Tools Lambda

Tests the Dynatrace API MCP tool Lambda handler with mocked HTTP responses.
"""

import json
import os
import unittest
from unittest.mock import patch, MagicMock

# Set environment variable before importing handler
os.environ["DYNATRACE_SECRET_ARN"] = "arn:aws:secretsmanager:us-east-1:123456789012:secret:test"


class TestDynatraceToolsHandler(unittest.TestCase):
    """Tests for the Dynatrace Tools Lambda handler."""

    MOCK_SECRET = {
        "api_url": "https://test-env.live.dynatrace.com",
        "api_token": "dt0c01.TEST_TOKEN",
    }

    MOCK_METRICS_RESPONSE = {
        "totalCount": 1,
        "nextPageKey": None,
        "resolution": "1h",
        "result": [
            {
                "metricId": "builtin:service.response.time",
                "dataPointCountRatio": 0.5,
                "dimensionCountRatio": 1.0,
                "data": [
                    {
                        "dimensions": ["SERVICE-12345"],
                        "dimensionMap": {"dt.entity.service": "SERVICE-12345"},
                        "timestamps": [1700000000000, 1700003600000],
                        "values": [150200.0, 148500.0],
                    }
                ],
            }
        ],
    }

    MOCK_ENTITIES_RESPONSE = {
        "totalCount": 2,
        "entities": [
            {
                "entityId": "SERVICE-12345",
                "displayName": "my-web-service",
                "type": "SERVICE",
            },
            {
                "entityId": "SERVICE-67890",
                "displayName": "my-api-service",
                "type": "SERVICE",
            },
        ],
    }

    @patch("handler.boto3.client")
    def _get_handler_with_mocked_secret(self, mock_boto_client):
        """Helper to import handler with mocked secret."""
        # Mock Secrets Manager
        mock_sm = MagicMock()
        mock_sm.get_secret_value.return_value = {
            "SecretString": json.dumps(self.MOCK_SECRET)
        }
        mock_boto_client.return_value = mock_sm

        # Reset cached config
        import handler
        handler._cached_config = None
        return handler

    @patch("handler._dynatrace_request")
    def test_get_metrics_success(self, mock_request):
        """Test successful metric query."""
        mock_request.return_value = self.MOCK_METRICS_RESPONSE

        from handler import lambda_handler

        event = {
            "tool_name": "dynatrace_get_metrics",
            "parameters": {
                "metric_selector": "builtin:service.response.time",
                "entity_selector": 'type("SERVICE"),entityName("my-web-service")',
                "from_time": "now-7d",
                "to_time": "now",
                "resolution": "1h",
            },
        }

        result = lambda_handler(event, None)

        self.assertEqual(result["statusCode"], 200)
        body = json.loads(result["body"])
        self.assertIn("result", body)
        self.assertEqual(len(body["result"]), 1)

    @patch("handler._dynatrace_request")
    def test_get_entities_success(self, mock_request):
        """Test successful entity listing."""
        mock_request.return_value = self.MOCK_ENTITIES_RESPONSE

        from handler import lambda_handler

        event = {
            "tool_name": "dynatrace_get_entities",
            "parameters": {
                "entity_selector": 'type("SERVICE")',
            },
        }

        result = lambda_handler(event, None)

        self.assertEqual(result["statusCode"], 200)
        body = json.loads(result["body"])
        self.assertEqual(body["totalCount"], 2)

    def test_unknown_tool_returns_400(self):
        """Test that an unknown tool name returns 400."""
        from handler import lambda_handler

        event = {
            "tool_name": "nonexistent_tool",
            "parameters": {},
        }

        result = lambda_handler(event, None)

        self.assertEqual(result["statusCode"], 400)
        body = json.loads(result["body"])
        self.assertIn("error", body)
        self.assertIn("Unknown tool", body["error"])

    def test_missing_tool_name_returns_400(self):
        """Test that missing tool_name returns 400."""
        from handler import lambda_handler

        result = lambda_handler({"parameters": {}}, None)

        self.assertEqual(result["statusCode"], 400)

    @patch("handler._dynatrace_request")
    def test_get_metrics_error_handling(self, mock_request):
        """Test error handling when Dynatrace API fails."""
        mock_request.side_effect = Exception("Connection timeout")

        from handler import lambda_handler

        event = {
            "tool_name": "dynatrace_get_metrics",
            "parameters": {
                "metric_selector": "builtin:service.response.time",
            },
        }

        result = lambda_handler(event, None)

        self.assertEqual(result["statusCode"], 500)
        body = json.loads(result["body"])
        self.assertIn("Connection timeout", body["error"])


if __name__ == "__main__":
    unittest.main()
