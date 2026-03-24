"""
Baseline Store MCP Tool — Lambda Handler

Provides MCP-compatible tool functions for managing metric baselines in DynamoDB:
  - baseline_store_write: Persist a computed baseline snapshot
  - baseline_store_read: Retrieve baselines for a service/metric
  - baseline_store_list: List all baselines for a service
  - baseline_store_delete: Remove a baseline entry
"""

import json
import logging
import os
import uuid
from datetime import datetime, timezone
from decimal import Decimal

import boto3
from boto3.dynamodb.conditions import Key

logger = logging.getLogger()
logger.setLevel(logging.INFO)

dynamodb = boto3.resource("dynamodb")
table = dynamodb.Table(os.environ["BASELINES_TABLE_NAME"])


class DecimalEncoder(json.JSONEncoder):
    """JSON encoder that handles Decimal types from DynamoDB."""
    def default(self, obj):
        if isinstance(obj, Decimal):
            return float(obj)
        return super().default(obj)


def baseline_store_write(
    service_id: str,
    metric_key: str,
    timeframe: str,
    baseline_data: dict,
    collection_id: str = None,
    ttl_days: int = 90,
) -> dict:
    """
    Write a computed baseline to DynamoDB.

    Args:
        service_id: Dynatrace service entity ID
        metric_key: Metric identifier (e.g., "builtin:service.response.time")
        timeframe: Baseline timeframe (e.g., "7d", "30d")
        baseline_data: Statistical baseline values:
            {
                "mean": 150.2,
                "median": 142.0,
                "p50": 142.0,
                "p95": 280.5,
                "p99": 450.0,
                "std_dev": 45.3,
                "min": 50.0,
                "max": 600.0,
                "sample_count": 1440,
                "unit": "MicroSecond"
            }
        collection_id: Batch collection ID (optional, auto-generated if not provided)
        ttl_days: Days before this baseline expires

    Returns:
        The stored baseline record
    """
    now = datetime.now(timezone.utc)
    if not collection_id:
        collection_id = f"COLL#{now.strftime('%Y%m%d_%H%M%S')}#{uuid.uuid4().hex[:8]}"

    ttl_epoch = int((now.timestamp()) + (ttl_days * 86400))

    item = {
        "pk": f"SERVICE#{service_id}",
        "sk": f"METRIC#{metric_key}#{timeframe}",
        "collection_id": collection_id,
        "collected_at": now.isoformat(),
        "service_id": service_id,
        "metric_key": metric_key,
        "timeframe": timeframe,
        "baseline": json.loads(json.dumps(baseline_data), parse_float=Decimal),
        "ttl": ttl_epoch,
    }

    table.put_item(Item=item)
    logger.info(f"Stored baseline: {item['pk']} / {item['sk']}")

    return {"status": "success", "pk": item["pk"], "sk": item["sk"]}


def baseline_store_read(
    service_id: str,
    metric_key: str = None,
    timeframe: str = None,
) -> dict:
    """
    Read baselines from DynamoDB.

    Args:
        service_id: Dynatrace service entity ID
        metric_key: Optional metric filter
        timeframe: Optional timeframe filter

    Returns:
        List of matching baseline records
    """
    pk = f"SERVICE#{service_id}"

    if metric_key and timeframe:
        sk = f"METRIC#{metric_key}#{timeframe}"
        response = table.get_item(Key={"pk": pk, "sk": sk})
        item = response.get("Item")
        return {"baselines": [item] if item else []}

    elif metric_key:
        sk_prefix = f"METRIC#{metric_key}#"
        response = table.query(
            KeyConditionExpression=Key("pk").eq(pk) & Key("sk").begins_with(sk_prefix)
        )
    else:
        response = table.query(
            KeyConditionExpression=Key("pk").eq(pk)
        )

    return {"baselines": response.get("Items", [])}


def baseline_store_list(service_id: str = None) -> dict:
    """
    List all baselines, optionally filtered by service.

    Args:
        service_id: Optional service filter

    Returns:
        List of baseline summaries
    """
    if service_id:
        return baseline_store_read(service_id)

    # Scan (use sparingly, only for admin/debug)
    response = table.scan(
        ProjectionExpression="pk, sk, collected_at, metric_key, timeframe",
        Limit=100,
    )
    return {"baselines": response.get("Items", [])}


def baseline_store_delete(service_id: str, metric_key: str, timeframe: str) -> dict:
    """
    Delete a baseline entry.

    Args:
        service_id: Dynatrace service entity ID
        metric_key: Metric identifier
        timeframe: Baseline timeframe

    Returns:
        Deletion result
    """
    pk = f"SERVICE#{service_id}"
    sk = f"METRIC#{metric_key}#{timeframe}"

    table.delete_item(Key={"pk": pk, "sk": sk})
    logger.info(f"Deleted baseline: {pk} / {sk}")

    return {"status": "deleted", "pk": pk, "sk": sk}


# -----------------------------------------------------------------------
# Lambda handler
# -----------------------------------------------------------------------

TOOL_REGISTRY = {
    "baseline_store_write": baseline_store_write,
    "baseline_store_read": baseline_store_read,
    "baseline_store_list": baseline_store_list,
    "baseline_store_delete": baseline_store_delete,
}


def lambda_handler(event: dict, context) -> dict:
    """Lambda handler for AgentCore Gateway MCP tool invocations."""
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
            "body": json.dumps(result, cls=DecimalEncoder),
        }
    except Exception as e:
        logger.exception(f"Error executing {tool_name}")
        return {
            "statusCode": 500,
            "body": json.dumps({"error": str(e)}),
        }
