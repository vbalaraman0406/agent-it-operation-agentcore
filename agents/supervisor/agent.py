"""
Supervisor Agent — Strands SDK Agent Definition

Central orchestrator for the IT Operations multi-agent monitoring system.
Delegates to Baseline and Deviation sub-agents using the "Agents as Tools" pattern
via AgentCore Runtime invocation.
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
# Configuration from environment variables (set by AgentCore Runtime)
# ---------------------------------------------------------------------------
BASELINE_AGENT_RUNTIME_ARN = os.environ.get("BASELINE_AGENT_RUNTIME_ARN", "")
DEVIATION_AGENT_RUNTIME_ARN = os.environ.get("DEVIATION_AGENT_RUNTIME_ARN", "")
MODEL_ID = os.environ.get(
    "MODEL_ID", "us.anthropic.claude-sonnet-4-5-20250929-v1:0"
)
AWS_REGION = os.environ.get("AWS_REGION", "us-east-1")

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
logger = logging.getLogger("supervisor-agent")


# ---------------------------------------------------------------------------
# Sub-agent tool definitions (Agents as Tools pattern)
# ---------------------------------------------------------------------------

def invoke_sub_agent(runtime_arn: str, payload: dict, jwt_token: str = None) -> dict:
    """Invoke a sub-agent via AgentCore Runtime."""
    import boto3

    client = boto3.client("bedrock-agent-runtime", region_name=AWS_REGION)

    invoke_params = {
        "agentRuntimeArn": runtime_arn,
        "inputText": json.dumps(payload),
    }

    # Propagate JWT for identity chain
    if jwt_token:
        invoke_params["sessionState"] = {
            "sessionAttributes": {"jwt_token": jwt_token}
        }

    try:
        response = client.invoke_agent(**invoke_params)

        # Collect streaming response
        result_text = ""
        for event in response.get("completion", []):
            if "chunk" in event:
                result_text += event["chunk"].get("bytes", b"").decode("utf-8")

        return {"status": "success", "result": result_text}
    except Exception as e:
        logger.error(f"Error invoking sub-agent {runtime_arn}: {e}")
        return {"status": "error", "error": str(e)}


# ---------------------------------------------------------------------------
# Strands tool functions (registered as tools the LLM can call)
# ---------------------------------------------------------------------------

@Agent.tool
def baseline_agent(request: str, jwt_token: str = None) -> str:
    """
    Invoke the Baseline Agent to collect or retrieve Dynatrace performance baselines.

    Args:
        request: Natural language request for the Baseline Agent
                 (e.g., "Collect baselines for service SERVICE-12345 using 7-day window")
        jwt_token: Optional JWT token for identity propagation

    Returns:
        Baseline Agent response as text
    """
    logger.info(f"Delegating to Baseline Agent: {request}")
    result = invoke_sub_agent(
        BASELINE_AGENT_RUNTIME_ARN,
        {"request": request},
        jwt_token,
    )
    return json.dumps(result)


@Agent.tool
def deviation_agent(request: str, jwt_token: str = None) -> str:
    """
    Invoke the Deviation Detection Agent to check for performance anomalies.

    Args:
        request: Natural language request for the Deviation Agent
                 (e.g., "Check for deviations on service SERVICE-12345")
        jwt_token: Optional JWT token for identity propagation

    Returns:
        Deviation Agent response as text
    """
    logger.info(f"Delegating to Deviation Agent: {request}")
    result = invoke_sub_agent(
        DEVIATION_AGENT_RUNTIME_ARN,
        {"request": request},
        jwt_token,
    )
    return json.dumps(result)


# ---------------------------------------------------------------------------
# Agent initialization
# ---------------------------------------------------------------------------

def create_supervisor_agent() -> Agent:
    """Create and configure the Supervisor Agent."""
    model = BedrockModel(
        model_id=MODEL_ID,
        region_name=AWS_REGION,
    )

    agent = Agent(
        model=model,
        system_prompt=SYSTEM_PROMPT,
        tools=[baseline_agent, deviation_agent],
    )

    logger.info("Supervisor Agent initialized")
    logger.info(f"  Model: {MODEL_ID}")
    logger.info(f"  Baseline Runtime: {BASELINE_AGENT_RUNTIME_ARN}")
    logger.info(f"  Deviation Runtime: {DEVIATION_AGENT_RUNTIME_ARN}")

    return agent


# ---------------------------------------------------------------------------
# AgentCore Runtime entry point
# ---------------------------------------------------------------------------

def handler(event: dict, context=None) -> dict:
    """
    AgentCore Runtime handler.

    Expected event format from Runtime:
    {
        "input_text": "Check health of my-service",
        "session_id": "...",
        "jwt_token": "..."
    }
    """
    logger.info(f"Supervisor received event: {json.dumps(event)}")

    input_text = event.get("input_text", event.get("inputText", ""))
    jwt_token = event.get("jwt_token", "")

    agent = create_supervisor_agent()

    # Run the agent
    response = agent(input_text)

    return {
        "status": "success",
        "response": str(response),
    }


if __name__ == "__main__":
    # Local testing
    if len(sys.argv) > 1:
        test_input = " ".join(sys.argv[1:])
    else:
        test_input = "Check if there are any performance deviations on our main service."

    result = handler({"input_text": test_input})
    print(json.dumps(result, indent=2))
