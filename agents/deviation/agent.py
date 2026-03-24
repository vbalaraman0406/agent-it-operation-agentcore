"""
Deviation Detection Agent — Strands SDK Agent Definition

Compares current Dynatrace metrics against stored baselines to detect
performance anomalies and stores deviation reports.
"""

import json
import logging
import os
import sys

from strands import Agent
from strands.models.bedrock import BedrockModel

from system_prompt import SYSTEM_PROMPT

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
MODEL_ID = os.environ.get(
    "MODEL_ID", "global.anthropic.claude-haiku-4-5-20251001-v1:0"
)
AWS_REGION = os.environ.get("AWS_REGION", "us-east-1")

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
logger = logging.getLogger("deviation-agent")


# ---------------------------------------------------------------------------
# MCP Tool wrappers
# ---------------------------------------------------------------------------

@Agent.tool
def dynatrace_get_metrics(
    metric_selector: str,
    entity_selector: str = None,
    from_time: str = "now-1h",
    to_time: str = "now",
    resolution: str = "5m",
) -> str:
    """
    Query current Dynatrace metric values for deviation comparison.

    Args:
        metric_selector: Dynatrace metric selector
        entity_selector: Optional entity filter
        from_time: Start time (default "now-1h" for deviation checks)
        to_time: End time
        resolution: Data resolution (default "5m" for granular checks)

    Returns:
        JSON string with current metric data
    """
    import boto3
    client = boto3.client("lambda", region_name=AWS_REGION)

    payload = {
        "tool_name": "dynatrace_get_metrics",
        "parameters": {
            "metric_selector": metric_selector,
            "from_time": from_time,
            "to_time": to_time,
            "resolution": resolution,
        },
    }
    if entity_selector:
        payload["parameters"]["entity_selector"] = entity_selector

    response = client.invoke(
        FunctionName="itops-dynatrace-metrics-tool",
        InvocationType="RequestResponse",
        Payload=json.dumps(payload),
    )

    result = json.loads(response["Payload"].read())
    return json.dumps(result, indent=2)


@Agent.tool
def dynatrace_get_events(
    event_selector: str = None,
    from_time: str = "now-6h",
    to_time: str = "now",
) -> str:
    """
    Query Dynatrace for recent deployment and config change events.

    Args:
        event_selector: Event type filter
        from_time: Start time (default "now-6h" to catch recent deployments)
        to_time: End time

    Returns:
        JSON string with event list
    """
    import boto3
    client = boto3.client("lambda", region_name=AWS_REGION)

    payload = {
        "tool_name": "dynatrace_get_events",
        "parameters": {
            "from_time": from_time,
            "to_time": to_time,
        },
    }
    if event_selector:
        payload["parameters"]["event_selector"] = event_selector

    response = client.invoke(
        FunctionName="itops-dynatrace-metrics-tool",
        InvocationType="RequestResponse",
        Payload=json.dumps(payload),
    )

    result = json.loads(response["Payload"].read())
    return json.dumps(result, indent=2)


@Agent.tool
def baseline_store_read(
    service_id: str,
    metric_key: str = None,
    timeframe: str = None,
) -> str:
    """
    Retrieve stored baselines for comparison.

    Args:
        service_id: Dynatrace service entity ID
        metric_key: Optional metric filter
        timeframe: Optional timeframe filter

    Returns:
        JSON string with baseline data
    """
    import boto3
    client = boto3.client("lambda", region_name=AWS_REGION)

    payload = {
        "tool_name": "baseline_store_read",
        "parameters": {"service_id": service_id},
    }
    if metric_key:
        payload["parameters"]["metric_key"] = metric_key
    if timeframe:
        payload["parameters"]["timeframe"] = timeframe

    response = client.invoke(
        FunctionName="itops-baseline-store-tool",
        InvocationType="RequestResponse",
        Payload=json.dumps(payload),
    )

    result = json.loads(response["Payload"].read())
    return json.dumps(result, indent=2)


@Agent.tool
def deviation_report_write(
    service_id: str,
    deviations: list,
    analysis_summary: str,
    overall_severity: str = "INFO",
    correlated_events: list = None,
) -> str:
    """
    Store a deviation analysis report.

    Args:
        service_id: Dynatrace service entity ID
        deviations: List of detected deviations with metric, values, severity
        analysis_summary: LLM-generated analysis text
        overall_severity: Overall severity (INFO, LOW, MEDIUM, HIGH, CRITICAL)
        correlated_events: Related deployment/config events

    Returns:
        Confirmation of stored report
    """
    import boto3
    client = boto3.client("lambda", region_name=AWS_REGION)

    payload = {
        "tool_name": "deviation_report_write",
        "parameters": {
            "service_id": service_id,
            "deviations": deviations,
            "analysis_summary": analysis_summary,
            "overall_severity": overall_severity,
        },
    }
    if correlated_events:
        payload["parameters"]["correlated_events"] = correlated_events

    response = client.invoke(
        FunctionName="itops-deviation-report-tool",
        InvocationType="RequestResponse",
        Payload=json.dumps(payload),
    )

    result = json.loads(response["Payload"].read())
    return json.dumps(result, indent=2)


# ---------------------------------------------------------------------------
# Agent initialization
# ---------------------------------------------------------------------------

def create_deviation_agent() -> Agent:
    """Create and configure the Deviation Detection Agent."""
    model = BedrockModel(
        model_id=MODEL_ID,
        region_name=AWS_REGION,
    )

    agent = Agent(
        model=model,
        system_prompt=SYSTEM_PROMPT,
        tools=[
            dynatrace_get_metrics,
            dynatrace_get_events,
            baseline_store_read,
            deviation_report_write,
        ],
    )

    logger.info(f"Deviation Agent initialized with model {MODEL_ID}")
    return agent


# ---------------------------------------------------------------------------
# AgentCore Runtime entry point
# ---------------------------------------------------------------------------

def handler(event: dict, context=None) -> dict:
    """AgentCore Runtime handler."""
    logger.info(f"Deviation Agent received event: {json.dumps(event)}")

    input_text = event.get("input_text", event.get("inputText", ""))
    agent = create_deviation_agent()
    response = agent(input_text)

    return {
        "status": "success",
        "response": str(response),
    }


if __name__ == "__main__":
    if len(sys.argv) > 1:
        test_input = " ".join(sys.argv[1:])
    else:
        test_input = "Check for deviations on service SERVICE-12345."

    result = handler({"input_text": test_input})
    print(json.dumps(result, indent=2))
