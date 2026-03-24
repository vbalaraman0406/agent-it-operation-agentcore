"""
Deviation Report MCP Tool — Lambda Handler

Provides MCP tool for writing deviation analysis results to DynamoDB.
"""

import json
import logging
import os
import uuid
from datetime import datetime, timezone
from decimal import Decimal

import boto3

logger = logging.getLogger()
logger.setLevel(logging.INFO)

dynamodb = boto3.resource("dynamodb")
table = dynamodb.Table(os.environ["DEVIATIONS_TABLE_NAME"])


class DecimalEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, Decimal):
            return float(obj)
        return super().default(obj)


def deviation_report_write(
    service_id: str,
    deviations: list,
    analysis_summary: str,
    overall_severity: str = "INFO",
    correlated_events: list = None,
    ttl_days: int = 30,
) -> dict:
    """
    Write a deviation analysis report to DynamoDB.

    Args:
        service_id: Dynatrace service entity ID
        deviations: List of detected deviations:
            [
                {
                    "metric_key": "builtin:service.response.time",
                    "baseline_value": 150.2,
                    "current_value": 380.5,
                    "deviation_pct": 153.3,
                    "z_score": 5.1,
                    "severity": "HIGH"
                }
            ]
        analysis_summary: LLM-generated analysis of the deviations
        overall_severity: Overall severity (INFO, LOW, MEDIUM, HIGH, CRITICAL)
        correlated_events: Related deployment/config events
        ttl_days: Days before this record expires

    Returns:
        The stored deviation report
    """
    now = datetime.now(timezone.utc)
    deviation_id = f"DEV#{now.strftime('%Y%m%d_%H%M%S')}#{uuid.uuid4().hex[:8]}"
    ttl_epoch = int(now.timestamp() + (ttl_days * 86400))

    item = {
        "pk": f"SERVICE#{service_id}",
        "sk": f"DEVIATION#{now.isoformat()}",
        "deviation_id": deviation_id,
        "detected_at": now.isoformat(),
        "service_id": service_id,
        "severity": overall_severity,
        "deviations": json.loads(json.dumps(deviations), parse_float=Decimal),
        "analysis_summary": analysis_summary,
        "correlated_events": correlated_events or [],
        "status": "DETECTED",
        "ttl": ttl_epoch,
    }

    table.put_item(Item=item)
    logger.info(f"Stored deviation report: {deviation_id} severity={overall_severity}")

    return {
        "status": "success",
        "deviation_id": deviation_id,
        "severity": overall_severity,
    }


def deviation_report_read(
    service_id: str = None,
    severity: str = None,
    from_time: str = None,
) -> dict:
    """
    Read deviation reports from DynamoDB.

    Args:
        service_id: Filter by service
        severity: Filter by severity (uses GSI)
        from_time: Only return deviations after this time

    Returns:
        List of matching deviation reports
    """
    from boto3.dynamodb.conditions import Key

    if severity:
        # Use GSI
        response = table.query(
            IndexName="by-severity",
            KeyConditionExpression=Key("severity").eq(severity),
            Limit=50,
            ScanIndexForward=False,
        )
    elif service_id:
        kce = Key("pk").eq(f"SERVICE#{service_id}") & Key("sk").begins_with("DEVIATION#")
        if from_time:
            kce = Key("pk").eq(f"SERVICE#{service_id}") & Key("sk").gte(f"DEVIATION#{from_time}")
        response = table.query(
            KeyConditionExpression=kce,
            Limit=50,
            ScanIndexForward=False,
        )
    else:
        response = table.scan(Limit=50)

    return {"deviations": response.get("Items", [])}


TOOL_REGISTRY = {
    "deviation_report_write": deviation_report_write,
    "deviation_report_read": deviation_report_read,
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
