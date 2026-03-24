"""
Baseline Agent — Strands SDK Agent Definition

Collects Dynatrace performance metrics and computes statistical baselines.
Uses MCP tools via AgentCore Gateway for Dynatrace API and DynamoDB access.
"""

import json
import logging
import os
import sys

from strands import Agent
from strands.models.bedrock import BedrockModel
from strands.tools.mcp import MCPClient

from system_prompt import SYSTEM_PROMPT

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
MODEL_ID = os.environ.get(
    "MODEL_ID", "global.anthropic.claude-haiku-4-5-20251001-v1:0"
)
AWS_REGION = os.environ.get("AWS_REGION", "us-east-1")
DYNATRACE_TOOL_GATEWAY_URL = os.environ.get("DYNATRACE_TOOL_GATEWAY_URL", "")
BASELINE_STORE_GATEWAY_URL = os.environ.get("BASELINE_STORE_GATEWAY_URL", "")

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
logger = logging.getLogger("baseline-agent")


# ---------------------------------------------------------------------------
# MCP Tool wrappers
# These are invoked by the LLM via Strands tool calling
# ---------------------------------------------------------------------------

@Agent.tool
def dynatrace_get_metrics(
    metric_selector: str,
    entity_selector: str = None,
    from_time: str = "now-7d",
    to_time: str = "now",
    resolution: str = "1h",
) -> str:
    """
    Query Dynatrace for timeseries metric data.

    Args:
        metric_selector: Dynatrace metric selector (e.g., "builtin:service.response.time")
        entity_selector: Optional entity filter (e.g., 'type("SERVICE"),entityName("my-svc")')
        from_time: Start time (default "now-7d" for baseline collection)
        to_time: End time (default "now")
        resolution: Data resolution (default "1h")

    Returns:
        JSON string with Dynatrace metric data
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
def dynatrace_get_entities(
    entity_selector: str,
    fields: str = "+properties,+tags",
) -> str:
    """
    List Dynatrace monitored entities (services, hosts, process groups).

    Args:
        entity_selector: Entity selector (e.g., 'type("SERVICE")')
        fields: Additional fields to include

    Returns:
        JSON string with entity list
    """
    import boto3
    client = boto3.client("lambda", region_name=AWS_REGION)

    response = client.invoke(
        FunctionName="itops-dynatrace-metrics-tool",
        InvocationType="RequestResponse",
        Payload=json.dumps({
            "tool_name": "dynatrace_get_entities",
            "parameters": {
                "entity_selector": entity_selector,
                "fields": fields,
            },
        }),
    )

    result = json.loads(response["Payload"].read())
    return json.dumps(result, indent=2)


@Agent.tool
def baseline_store_write(
    service_id: str,
    metric_key: str,
    timeframe: str,
    baseline_data: dict,
    collection_id: str = None,
) -> str:
    """
    Save a computed metric baseline to the store.

    Args:
        service_id: Dynatrace service entity ID
        metric_key: Metric identifier (e.g., "builtin:service.response.time")
        timeframe: Baseline timeframe (e.g., "7d")
        baseline_data: Statistical values (mean, median, p95, p99, std_dev, min, max, sample_count, unit)
        collection_id: Optional batch collection ID

    Returns:
        Confirmation of stored baseline
    """
    import boto3
    client = boto3.client("lambda", region_name=AWS_REGION)

    payload = {
        "tool_name": "baseline_store_write",
        "parameters": {
            "service_id": service_id,
            "metric_key": metric_key,
            "timeframe": timeframe,
            "baseline_data": baseline_data,
        },
    }
    if collection_id:
        payload["parameters"]["collection_id"] = collection_id

    response = client.invoke(
        FunctionName="itops-baseline-store-tool",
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
    Retrieve baselines from the store.

    Args:
        service_id: Dynatrace service entity ID
        metric_key: Optional metric filter
        timeframe: Optional timeframe filter

    Returns:
        JSON string with matching baselines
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
def baseline_store_list(service_id: str = None) -> str:
    """
    List all stored baselines.

    Args:
        service_id: Optional filter by service

    Returns:
        JSON string with baseline summaries
    """
    import boto3
    client = boto3.client("lambda", region_name=AWS_REGION)

    payload = {
        "tool_name": "baseline_store_list",
        "parameters": {},
    }
    if service_id:
        payload["parameters"]["service_id"] = service_id

    response = client.invoke(
        FunctionName="itops-baseline-store-tool",
        InvocationType="RequestResponse",
        Payload=json.dumps(payload),
    )

    result = json.loads(response["Payload"].read())
    return json.dumps(result, indent=2)


# ---------------------------------------------------------------------------
# Agent initialization
# ---------------------------------------------------------------------------

def create_baseline_agent() -> Agent:
    """Create and configure the Baseline Agent."""
    model = BedrockModel(
        model_id=MODEL_ID,
        region_name=AWS_REGION,
    )

    agent = Agent(
        model=model,
        system_prompt=SYSTEM_PROMPT,
        tools=[
            dynatrace_get_metrics,
            dynatrace_get_entities,
            baseline_store_write,
            baseline_store_read,
            baseline_store_list,
        ],
    )

    logger.info(f"Baseline Agent initialized with model {MODEL_ID}")
    return agent


# ---------------------------------------------------------------------------
# AgentCore Runtime entry point
# ---------------------------------------------------------------------------

def handler(event: dict, context=None) -> dict:
    """AgentCore Runtime handler."""
    logger.info(f"Baseline Agent received event: {json.dumps(event)}")

    input_text = event.get("input_text", event.get("inputText", ""))
    agent = create_baseline_agent()
    response = agent(input_text)

    return {
        "status": "success",
        "response": str(response),
    }


if __name__ == "__main__":
    if len(sys.argv) > 1:
        test_input = " ".join(sys.argv[1:])
    else:
        test_input = "List all services monitored in Dynatrace."

    result = handler({"input_text": test_input})
    print(json.dumps(result, indent=2))
