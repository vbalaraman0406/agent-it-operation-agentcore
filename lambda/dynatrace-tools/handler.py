"""
Dynatrace API v2 MCP Tool — Lambda Handler

Provides MCP-compatible tool functions for querying Dynatrace:
  - get_metrics: Query timeseries metrics (response time, error rate, throughput, etc.)
  - get_entities: List monitored services, hosts, process groups
  - get_events: Fetch deployment and config change events
  - get_problems: Fetch active/recent problems with root cause data

Credentials are loaded from AWS Secrets Manager.
"""

import json
import logging
import os
from datetime import datetime, timedelta, timezone

import boto3
import urllib3

logger = logging.getLogger()
logger.setLevel(logging.INFO)

http = urllib3.PoolManager()

# Cache secret to avoid repeated Secrets Manager calls within the same invocation
_cached_config = None


def _get_dynatrace_config() -> dict:
    """Load Dynatrace API URL and token from Secrets Manager."""
    global _cached_config
    if _cached_config:
        return _cached_config

    secret_arn = os.environ["DYNATRACE_SECRET_ARN"]
    client = boto3.client("secretsmanager")
    response = client.get_secret_value(SecretId=secret_arn)
    _cached_config = json.loads(response["SecretString"])
    return _cached_config


def _dynatrace_request(method: str, path: str, params: dict = None, body: dict = None) -> dict:
    """Make an authenticated request to Dynatrace API v2."""
    config = _get_dynatrace_config()
    api_url = config["api_url"].rstrip("/")
    api_token = config["api_token"]

    url = f"{api_url}/api/v2/{path}"

    headers = {
        "Authorization": f"Api-Token {api_token}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }

    if method == "GET":
        response = http.request(method, url, headers=headers, fields=params)
    else:
        response = http.request(
            method, url, headers=headers, body=json.dumps(body) if body else None
        )

    if response.status >= 400:
        logger.error(f"Dynatrace API error: {response.status} - {response.data.decode()}")
        raise Exception(f"Dynatrace API returned {response.status}: {response.data.decode()}")

    return json.loads(response.data.decode())


def get_metrics(metric_selector: str, entity_selector: str = None,
                from_time: str = "now-2h", to_time: str = "now",
                resolution: str = "1h") -> dict:
    """
    Query Dynatrace metrics API v2.

    Args:
        metric_selector: Dynatrace metric selector (e.g., "builtin:service.response.time")
        entity_selector: Filter by entity (e.g., 'type("SERVICE"),entityName("my-service")')
        from_time: Start time (ISO 8601 or relative like "now-2h")
        to_time: End time
        resolution: Data point resolution (e.g., "1h", "15m", "1d")

    Returns:
        Dict with metric data points
    """
    params = {
        "metricSelector": metric_selector,
        "from": from_time,
        "to": to_time,
        "resolution": resolution,
    }
    if entity_selector:
        params["entitySelector"] = entity_selector

    return _dynatrace_request("GET", "metrics/query", params=params)


def get_entities(entity_selector: str, fields: str = "+properties,+tags") -> dict:
    """
    Query Dynatrace entities API v2.

    Args:
        entity_selector: Entity selector (e.g., 'type("SERVICE")')
        fields: Additional fields to include

    Returns:
        Dict with entity list
    """
    params = {
        "entitySelector": entity_selector,
        "fields": fields,
        "pageSize": "100",
    }
    return _dynatrace_request("GET", "entities", params=params)


def get_events(event_selector: str = None, from_time: str = "now-24h",
               to_time: str = "now") -> dict:
    """
    Query Dynatrace events API v2 for deployment and config change events.

    Args:
        event_selector: Event type filter (e.g., 'eventType("CUSTOM_DEPLOYMENT")')
        from_time: Start time
        to_time: End time

    Returns:
        Dict with event list
    """
    params = {
        "from": from_time,
        "to": to_time,
    }
    if event_selector:
        params["eventSelector"] = event_selector

    return _dynatrace_request("GET", "events", params=params)


def get_problems(problem_selector: str = None, from_time: str = "now-24h",
                 to_time: str = "now") -> dict:
    """
    Query Dynatrace problems API v2.

    Args:
        problem_selector: Problem filter (e.g., 'status("OPEN")')
        from_time: Start time
        to_time: End time

    Returns:
        Dict with problem list including root cause information
    """
    params = {
        "from": from_time,
        "to": to_time,
        "fields": "+evidenceDetails,+impactAnalysis,+recentComments",
    }
    if problem_selector:
        params["problemSelector"] = problem_selector

    return _dynatrace_request("GET", "problems", params=params)


# -----------------------------------------------------------------------
# Lambda handler — routes MCP tool calls to the appropriate function
# -----------------------------------------------------------------------

TOOL_REGISTRY = {
    "dynatrace_get_metrics": get_metrics,
    "dynatrace_get_entities": get_entities,
    "dynatrace_get_events": get_events,
    "dynatrace_get_problems": get_problems,
}


def lambda_handler(event: dict, context) -> dict:
    """
    Lambda handler for AgentCore Gateway MCP tool invocations.

    Expected event format:
    {
        "tool_name": "dynatrace_get_metrics",
        "parameters": { "metric_selector": "...", ... }
    }
    """
    logger.info(f"Received event: {json.dumps(event)}")

    tool_name = event.get("tool_name", "")
    parameters = event.get("parameters", {})

    if tool_name not in TOOL_REGISTRY:
        return {
            "statusCode": 400,
            "body": json.dumps({
                "error": f"Unknown tool: {tool_name}",
                "available_tools": list(TOOL_REGISTRY.keys()),
            }),
        }

    try:
        result = TOOL_REGISTRY[tool_name](**parameters)
        return {
            "statusCode": 200,
            "body": json.dumps(result, default=str),
        }
    except Exception as e:
        logger.exception(f"Error executing {tool_name}")
        return {
            "statusCode": 500,
            "body": json.dumps({"error": str(e)}),
        }
