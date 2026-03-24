# IT Operations Multi-Agent System on AWS Bedrock AgentCore

> Intelligent, automated IT Operations monitoring and incident analysis powered by **Amazon Bedrock AgentCore** and **Strands Agents SDK**. The system monitors Dynatrace for application performance baselines, automatically detects deviations after changes, sends alerts, and analyzes incidents for root cause — all orchestrated by a multi-agent architecture.

[![AWS](https://img.shields.io/badge/AWS-Bedrock%20AgentCore-FF9900?style=flat&logo=amazon-aws)](https://aws.amazon.com/bedrock/agentcore/)
[![Python](https://img.shields.io/badge/Python-3.13-3776AB?style=flat&logo=python)](https://www.python.org/)
[![CDK](https://img.shields.io/badge/AWS%20CDK-TypeScript-3178C6?style=flat&logo=typescript)](https://aws.amazon.com/cdk/)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

---

## Table of Contents

1. [Overview](#overview)
2. [Architecture](#architecture)
3. [Agent Definitions](#agent-definitions)
4. [Project Structure](#project-structure)
5. [Prerequisites](#prerequisites)
6. [Step-by-Step Setup Guide](#step-by-step-setup-guide)
   - [Step 1: Clone the Repository](#step-1-clone-the-repository)
   - [Step 2: Configure AWS Credentials](#step-2-configure-aws-credentials)
   - [Step 3: Enable Bedrock Model Access](#step-3-enable-bedrock-model-access)
   - [Step 4: Create Dynatrace API Credentials](#step-4-create-dynatrace-api-credentials)
   - [Step 5: Bootstrap AWS CDK](#step-5-bootstrap-aws-cdk)
   - [Step 6: Install CDK Dependencies](#step-6-install-cdk-dependencies)
   - [Step 7: Deploy Infrastructure](#step-7-deploy-infrastructure)
   - [Step 8: Build and Push Agent Docker Images](#step-8-build-and-push-agent-docker-images)
   - [Step 9: Register AgentCore Runtimes](#step-9-register-agentcore-runtimes)
   - [Step 10: Configure EventBridge Schedules](#step-10-configure-eventbridge-schedules)
   - [Step 11: Verify Deployment](#step-11-verify-deployment)
7. [Usage Guide](#usage-guide)
8. [MCP Tool Reference](#mcp-tool-reference)
9. [Phased Implementation Roadmap](#phased-implementation-roadmap)
10. [Cost Estimates](#cost-estimates)
11. [Security](#security)
12. [Troubleshooting](#troubleshooting)
13. [Cleanup](#cleanup)
14. [Contributing](#contributing)
15. [License](#license)

---

## Overview

Traditional IT Operations monitoring relies on static thresholds that generate excessive noise and miss contextual anomalies. This project uses a **multi-agent AI system** to bring intelligence to monitoring:

| Capability | Description |
|------------|-------------|
| **Baseline Collection** | Automatically establishes statistical performance baselines from Dynatrace (mean, P50, P95, P99, std dev) |
| **Deviation Detection** | Compares current metrics against baselines using z-score analysis to detect anomalies |
| **Intelligent Alerting** | Context-aware alerts that correlate deviations with deployment events *(Phase 2)* |
| **Root Cause Analysis** | Analyzes incidents using Dynatrace problems API + knowledge base of runbooks *(Phase 3)* |
| **Automated Remediation** | Executes runbook actions with human-approval workflow *(Phase 4)* |

### Key Technologies

- **[Amazon Bedrock AgentCore](https://aws.amazon.com/bedrock/agentcore/)** — Secure, serverless runtime for AI agents with session isolation (microVMs), memory, gateway (MCP), identity, and observability
- **[Strands Agents SDK](https://strandsagents.com/)** — Python SDK for building agents with minimal code using decorators and tool integrations
- **[Dynatrace API v2](https://docs.dynatrace.com/docs/dynatrace-api/environment-api)** — Observability platform providing metrics, entities, events, and problems data
- **AWS CDK** — Infrastructure as Code for all AWS resources

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                        Users & Triggers                             │
│  ┌──────────────┐  ┌──────────────────┐  ┌───────────────────┐     │
│  │ SRE / Ops    │  │ EventBridge      │  │ Dynatrace         │     │
│  │ Engineer     │  │ Scheduled Rules  │  │ Webhooks          │     │
│  └──────┬───────┘  └────────┬─────────┘  └─────────┬─────────┘     │
└─────────┼──────────────────┼───────────────────────┼───────────────┘
          │                  │                       │
          ▼                  ▼                       ▼
┌─────────────────────────────────────────────────────────────────────┐
│                   AWS Bedrock AgentCore                              │
│                                                                     │
│  ┌─────────────────────────────────────────────────────────────┐   │
│  │              AgentCore Runtime (Serverless microVMs)         │   │
│  │                                                             │   │
│  │  ┌─────────────────┐     "Agents as Tools" Pattern          │   │
│  │  │   Supervisor    │─────────────────────────────┐          │   │
│  │  │   Agent         │──────────────┐              │          │   │
│  │  │ (Claude Sonnet) │              │              │          │   │
│  │  └─────────────────┘              │              │          │   │
│  │          │                        │              │          │   │
│  │          ▼                        ▼              ▼          │   │
│  │  ┌──────────────┐  ┌──────────────────┐  ┌────────────┐   │   │
│  │  │  Baseline    │  │    Deviation     │  │  Incident  │   │   │
│  │  │  Agent       │  │    Agent         │  │  Agent     │   │   │
│  │  │ (Haiku 4.5)  │  │  (Haiku 4.5)    │  │ (Haiku4.5) │   │   │
│  │  └──────┬───────┘  └────────┬─────────┘  └─────┬──────┘   │   │
│  └─────────┼──────────────────┼───────────────────┼───────────┘   │
│            │                  │                   │               │
│  ┌─────────┼──────────────────┼───────────────────┼───────────┐   │
│  │         ▼      AgentCore Gateway (MCP Tools)   ▼           │   │
│  └─────────┼──────────────────┼───────────────────┼───────────┘   │
│            │                  │                   │               │
│  ┌─────────┼──────────────────┼───────────────────┼───────────┐   │
│  │  AgentCore Memory    AgentCore Observability   AgentCore   │   │
│  │  (Short+Long Term)   (OpenTelemetry+CW)        Identity   │   │
│  └────────────────────────────────────────────────────────────┘   │
└─────────────────────────────┬─────────────────────────────────────┘
                              │
          ┌───────────────────┼───────────────────┐
          ▼                   ▼                   ▼
┌──────────────────┐ ┌──────────────────┐ ┌──────────────────┐
│  Lambda:         │ │  Lambda:         │ │  Lambda:         │
│  Dynatrace API   │ │  Baseline Store  │ │  Deviation       │
│  Tools           │ │  (DynamoDB)      │ │  Reports         │
│  - get_metrics   │ │  - write         │ │  - write         │
│  - get_entities  │ │  - read          │ │  - read          │
│  - get_events    │ │  - list          │ │                  │
│  - get_problems  │ │  - delete        │ │                  │
└────────┬─────────┘ └────────┬─────────┘ └────────┬─────────┘
         │                    │                    │
         ▼                    ▼                    ▼
┌──────────────────┐ ┌──────────────────┐ ┌──────────────────┐
│   Dynatrace      │ │   DynamoDB       │ │   DynamoDB       │
│   API v2         │ │   Baselines      │ │   Deviations     │
│   (External)     │ │   Table          │ │   Table          │
└──────────────────┘ └──────────────────┘ └──────────────────┘
```

### Agent Orchestration Flow

```
SRE Request: "Check health of my-web-service"
        │
        ▼
┌─ Supervisor Agent ──────────────────────────────────────────────┐
│  1. Analyzes request → needs baseline check + deviation check   │
│  2. Invokes Baseline Agent: "Get baselines for SERVICE-12345"   │
│  3. Invokes Deviation Agent: "Check deviations for SERVICE-..." │
│  4. Aggregates results → returns structured report              │
└─────────────────────────────────────────────────────────────────┘
        │                           │
        ▼                           ▼
┌─ Baseline Agent ────┐   ┌─ Deviation Agent ─────────────────┐
│ → dynatrace_metrics │   │ → baseline_store_read (get baseline)│
│ → baseline_store    │   │ → dynatrace_metrics (get current)  │
│ → Returns baselines │   │ → Compute z-scores & deviations    │
└─────────────────────┘   │ → deviation_report_write           │
                          │ → Returns analysis report          │
                          └────────────────────────────────────┘
```

---

## Agent Definitions

### 1. Supervisor Agent (Orchestrator)
| Property | Value |
|----------|-------|
| **Model** | `us.anthropic.claude-sonnet-4-5-20250929-v1:0` |
| **Role** | Central coordinator — receives requests, delegates to sub-agents, aggregates responses |
| **Pattern** | [Agents as Tools](https://strandsagents.com/latest/documentation/docs/user-guide/concepts/multi-agent/agents-as-tools/) |
| **Source** | `agents/supervisor/` |

### 2. Baseline Agent
| Property | Value |
|----------|-------|
| **Model** | `global.anthropic.claude-haiku-4-5-20251001-v1:0` |
| **Role** | Collects Dynatrace metrics, computes statistical baselines (mean, P50/P95/P99, std dev), stores in DynamoDB |
| **MCP Tools** | `dynatrace_get_metrics`, `dynatrace_get_entities`, `baseline_store_*` |
| **Source** | `agents/baseline/` |

### 3. Deviation Detection Agent
| Property | Value |
|----------|-------|
| **Model** | `global.anthropic.claude-haiku-4-5-20251001-v1:0` |
| **Role** | Compares current metrics vs baselines using z-score/percentage thresholds, flags anomalies |
| **Severity Levels** | INFO (<20%), LOW (20–50%), MEDIUM (50–100%), HIGH (100–200%), CRITICAL (>200%) |
| **Source** | `agents/deviation/` |

---

## Project Structure

```
agent-it-operation-agentcore/
│
├── README.md                          ← This file
├── LICENSE
├── .gitignore
│
├── agents/                            ← Strands SDK Agent source code
│   ├── supervisor/
│   │   ├── agent.py                   ← Supervisor agent (orchestrator)
│   │   ├── system_prompt.py           ← System prompt for the LLM
│   │   ├── Dockerfile                 ← Container for AgentCore Runtime
│   │   └── requirements.txt
│   ├── baseline/
│   │   ├── agent.py                   ← Baseline collection agent
│   │   ├── system_prompt.py
│   │   ├── Dockerfile
│   │   └── requirements.txt
│   └── deviation/
│       ├── agent.py                   ← Deviation detection agent
│       ├── system_prompt.py
│       ├── Dockerfile
│       └── requirements.txt
│
├── infrastructure/                    ← AWS CDK (TypeScript)
│   ├── bin/
│   │   └── app.ts                     ← CDK app entry point
│   ├── lib/
│   │   ├── shared-resources-stack.ts  ← DynamoDB, KMS, SSM
│   │   ├── knowledge-base-stack.ts    ← S3 for runbooks (Phase 3)
│   │   ├── baseline-agent-stack.ts    ← Baseline agent infra
│   │   ├── deviation-agent-stack.ts   ← Deviation agent infra
│   │   └── supervisor-stack.ts        ← Supervisor + Cognito + Memory
│   ├── deploy-system.sh               ← One-command deployment script
│   ├── package.json
│   ├── tsconfig.json
│   └── cdk.json
│
├── lambda/                            ← Lambda MCP tool backends
│   ├── dynatrace-tools/
│   │   ├── handler.py                 ← Dynatrace API v2 queries
│   │   └── requirements.txt
│   ├── baseline-store/
│   │   ├── handler.py                 ← DynamoDB baseline CRUD
│   │   └── requirements.txt
│   └── deviation-report/
│       ├── handler.py                 ← Deviation analysis storage
│       └── requirements.txt
│
└── tests/                             ← Unit and integration tests
    ├── unit/
    │   ├── test_dynatrace_tools.py
    │   ├── test_baseline_store.py
    │   └── test_deviation_report.py
    └── integration/
```

---

## Prerequisites

Before starting, ensure you have the following installed and configured.

### Required Software

| Tool | Minimum Version | Installation |
|------|-----------------|-------------|
| **Node.js** | v22.x | [nvm](https://github.com/nvm-sh/nvm) (recommended) or [nodejs.org](https://nodejs.org/) |
| **Python** | 3.13 | [python.org](https://www.python.org/downloads/) |
| **AWS CLI** | v2 | [Install guide](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html) |
| **AWS CDK CLI** | v2.220.0+ | `npm install -g aws-cdk` |
| **Docker** | Latest | [docker.com](https://www.docker.com/products/docker-desktop/) |
| **Git** | Latest | [git-scm.com](https://git-scm.com/) |

### Verify installations

```bash
node --version       # Should print v22.x.x
python3 --version    # Should print 3.13.x
aws --version        # Should print aws-cli/2.x.x
cdk --version        # Should print 2.220.0 or later
docker --version     # Should print Docker version 2x.x.x
git --version        # Should print git version 2.x.x
```

### AWS Account Requirements

> ⚠️ **Important**: You need an AWS account with permissions to create the resources listed below. Using an IAM user or role with `AdministratorAccess` is recommended for the initial deployment.

**Required IAM permissions to create:**
- Amazon Bedrock AgentCore resources (runtimes, memory, gateways)
- Amazon Bedrock model invocation (Claude Sonnet 4.5, Claude Haiku 4.5, Titan Embed v2)
- Amazon DynamoDB tables
- AWS Lambda functions
- Amazon Cognito user pools
- Amazon S3 buckets
- AWS KMS keys
- AWS Systems Manager Parameter Store
- Amazon ECR repositories
- Amazon CloudWatch log groups
- IAM roles and policies

### Dynatrace Requirements

| Item | Details |
|------|---------|
| **Dynatrace Environment** | SaaS or Managed (ActiveGate) |
| **API Token** | With scopes: `metrics.read`, `entities.read`, `events.read`, `problems.read` |
| **API URL** | Format: `https://{your-environment-id}.live.dynatrace.com` (SaaS) or `https://{your-domain}/e/{your-environment-id}` (Managed) |

### Supported AWS Regions

AgentCore is available in these regions as of 2026:
- **US East (N. Virginia)** — `us-east-1`
- **US West (Oregon)** — `us-west-2`

---

## Step-by-Step Setup Guide

### Step 1: Clone the Repository

```bash
git clone https://github.com/vbalaraman0406/agent-it-operation-agentcore.git
cd agent-it-operation-agentcore
```

---

### Step 2: Configure AWS Credentials

Ensure your AWS CLI is configured with credentials that have sufficient permissions.

**Option A: Named profile (recommended)**
```bash
aws configure --profile itops
```
Enter your Access Key ID, Secret Access Key, and default region (`us-east-1`).

**Option B: Default profile**
```bash
aws configure
```

**Verify access:**
```bash
# Replace 'itops' with your profile name, or omit --profile for default
aws sts get-caller-identity --profile itops
```

Expected output:
```json
{
    "UserId": "AIDACKCEVSQ6C2EXAMPLE",
    "Account": "123456789012",
    "Arn": "arn:aws:iam::123456789012:user/your-user"
}
```

---

### Step 3: Enable Bedrock Model Access

You must enable access to the following models in the Amazon Bedrock console **before deployment**.

1. Open the [Amazon Bedrock Console](https://console.aws.amazon.com/bedrock/)
2. Navigate to **Model access** in the left sidebar
3. Click **Manage model access**
4. Enable access for the following models:

| Model | Model ID | Used By |
|-------|----------|---------|
| **Claude Sonnet 4.5** | `us.anthropic.claude-sonnet-4-5-20250929-v1:0` | Supervisor Agent |
| **Claude Haiku 4.5** | `global.anthropic.claude-haiku-4-5-20251001-v1:0` | Baseline, Deviation, Incident Agents |
| **Titan Embed Text v2** | `amazon.titan-embed-text-v2:0` | Knowledge Base embeddings (Phase 3) |

5. Click **Save changes** and wait for access to be granted

> ⚠️ **Cross-Region Inference**: For `global.*` model IDs, ensure [cross-region inference](https://docs.aws.amazon.com/bedrock/latest/userguide/global-cross-region-inference.html) is enabled in your account.

**Verify model access:**
```bash
aws bedrock list-foundation-models \
  --region us-east-1 \
  --profile itops \
  --query "modelSummaries[?contains(modelId,'claude')].{ID:modelId,Name:modelName}" \
  --output table
```

---

### Step 4: Create Dynatrace API Credentials

Store your Dynatrace API credentials securely in AWS Secrets Manager and reference them via SSM Parameter Store.

#### 4a. Generate a Dynatrace API Token

1. Open your Dynatrace environment
2. Navigate to **Settings** → **Integration** → **Dynatrace API**
3. Click **Generate token**
4. Name it: `itops-multi-agent-readonly`
5. Grant these scopes:
   - `metrics.read` — Read metrics
   - `entities.read` — Read entity data
   - `events.read` — Read events
   - `problems.read` — Read problems
   - `DataExport` — Export data (for timeseries queries)
6. Click **Generate** and **copy the token**

#### 4b. Store credentials in AWS Secrets Manager

```bash
# Replace with YOUR values
DYNATRACE_URL="https://abc12345.live.dynatrace.com"
DYNATRACE_TOKEN="dt0c01.YOUR_TOKEN_HERE"

aws secretsmanager create-secret \
  --name "itops/dynatrace-api-credentials" \
  --description "Dynatrace API credentials for IT Ops multi-agent system" \
  --secret-string "{\"api_url\":\"${DYNATRACE_URL}\",\"api_token\":\"${DYNATRACE_TOKEN}\"}" \
  --region us-east-1 \
  --profile itops
```

Expected output:
```json
{
    "ARN": "arn:aws:secretsmanager:us-east-1:123456789012:secret:itops/dynatrace-api-credentials-AbCdEf",
    "Name": "itops/dynatrace-api-credentials"
}
```

#### 4c. Store the Secret ARN in SSM Parameter Store

```bash
# Copy the ARN from the previous command output
SECRET_ARN="arn:aws:secretsmanager:us-east-1:123456789012:secret:itops/dynatrace-api-credentials-AbCdEf"

aws ssm put-parameter \
  --name "/itops/dynatrace/secret-arn" \
  --value "${SECRET_ARN}" \
  --type "String" \
  --description "ARN of the Dynatrace API credentials secret" \
  --region us-east-1 \
  --profile itops
```

**Verify:**
```bash
aws ssm get-parameter \
  --name "/itops/dynatrace/secret-arn" \
  --region us-east-1 \
  --profile itops \
  --query "Parameter.Value" \
  --output text
```

---

### Step 5: Bootstrap AWS CDK

CDK Bootstrap prepares your AWS environment for CDK deployments by creating an S3 bucket and IAM roles.

```bash
# Get your account ID
ACCOUNT_ID=$(aws sts get-caller-identity --profile itops --query "Account" --output text)
REGION="us-east-1"

# Bootstrap CDK
cdk bootstrap aws://${ACCOUNT_ID}/${REGION} --profile itops
```

Expected output should end with:
```
 ✅  Environment aws://123456789012/us-east-1 bootstrapped.
```

---

### Step 6: Install CDK Dependencies

```bash
cd infrastructure
npm install
```

This installs `aws-cdk-lib`, `constructs`, and TypeScript dependencies.

**Build the TypeScript code:**
```bash
npm run build
```

Verify no compilation errors appear.

---

### Step 7: Deploy Infrastructure

Deploy all 5 CloudFormation stacks in the correct dependency order.

#### Option A: Automated deployment (recommended)

```bash
chmod +x deploy-system.sh
./deploy-system.sh itops us-east-1
```

This script will:
1. Install dependencies
2. Bootstrap CDK (if needed)
3. Build TypeScript
4. Deploy all 5 stacks in order
5. Build and push Docker images

#### Option B: Manual stack-by-stack deployment

If you prefer to deploy stacks individually:

```bash
# 1. Shared Resources (DynamoDB, KMS, SSM)
cdk deploy SharedResourcesStack --profile itops --region us-east-1 --require-approval never

# 2. Knowledge Base (S3 bucket)
cdk deploy KnowledgeBaseStack --profile itops --region us-east-1 --require-approval never

# 3. Baseline Agent (IAM, Lambda tools)
cdk deploy BaselineAgentStack --profile itops --region us-east-1 --require-approval never

# 4. Deviation Agent (IAM, Lambda tool)
cdk deploy DeviationAgentStack --profile itops --region us-east-1 --require-approval never

# 5. Supervisor Agent (Cognito, IAM, Memory)
cdk deploy SupervisorStack --profile itops --region us-east-1 --require-approval never
```

**Verify stacks:**
```bash
aws cloudformation list-stacks \
  --stack-status-filter CREATE_COMPLETE \
  --profile itops \
  --region us-east-1 \
  --query "StackSummaries[?contains(StackName,'itops') || contains(StackName,'Baseline') || contains(StackName,'Deviation') || contains(StackName,'Supervisor') || contains(StackName,'Shared') || contains(StackName,'Knowledge')].{Name:StackName,Status:StackStatus}" \
  --output table
```

---

### Step 8: Build and Push Agent Docker Images

AgentCore Runtime runs containers on ARM64 architecture. Build and push Docker images to Amazon ECR.

```bash
ACCOUNT_ID=$(aws sts get-caller-identity --profile itops --query "Account" --output text)
REGION="us-east-1"
ECR_REGISTRY="${ACCOUNT_ID}.dkr.ecr.${REGION}.amazonaws.com"

# Login to ECR
aws ecr get-login-password --region ${REGION} --profile itops | \
  docker login --username AWS --password-stdin ${ECR_REGISTRY}

# Build and push each agent
for AGENT in supervisor baseline deviation; do
  REPO_NAME="itops-${AGENT}-agent"

  # Create ECR repository (if it doesn't exist)
  aws ecr create-repository \
    --repository-name ${REPO_NAME} \
    --region ${REGION} \
    --profile itops \
    --image-scanning-configuration scanOnPush=true \
    2>/dev/null || echo "Repository ${REPO_NAME} already exists"

  # Build for ARM64 and push
  docker buildx build \
    --platform linux/arm64 \
    -t ${ECR_REGISTRY}/${REPO_NAME}:latest \
    -f agents/${AGENT}/Dockerfile \
    agents/${AGENT}/ \
    --push

  echo "✅ ${AGENT} agent image pushed to ${ECR_REGISTRY}/${REPO_NAME}:latest"
done
```

> 💡 **Tip**: If you're on an x86 machine (Intel/AMD), the ARM64 build may take 15–20 minutes per image due to emulation. On Apple Silicon (M1/M2/M3), it takes 5–10 minutes.

**Verify images in ECR:**
```bash
for AGENT in supervisor baseline deviation; do
  echo "--- itops-${AGENT}-agent ---"
  aws ecr describe-images \
    --repository-name "itops-${AGENT}-agent" \
    --region ${REGION} \
    --profile itops \
    --query "imageDetails[0].{Tag:imageTags[0],Size:imageSizeInBytes,Pushed:imagePushedAt}" \
    --output table
done
```

---

### Step 9: Register AgentCore Runtimes

Register each agent as an AgentCore Runtime. This creates the serverless microVM endpoints.

> 📖 **Reference**: [AgentCore Runtime documentation](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/runtime.html)

```bash
ACCOUNT_ID=$(aws sts get-caller-identity --profile itops --query "Account" --output text)
REGION="us-east-1"

# Get role ARNs from SSM
SUPERVISOR_ROLE=$(aws ssm get-parameter --name /itops/agents/supervisor/role-arn --profile itops --region ${REGION} --query "Parameter.Value" --output text)
BASELINE_ROLE=$(aws ssm get-parameter --name /itops/agents/baseline/role-arn --profile itops --region ${REGION} --query "Parameter.Value" --output text)
DEVIATION_ROLE=$(aws ssm get-parameter --name /itops/agents/deviation/role-arn --profile itops --region ${REGION} --query "Parameter.Value" --output text)

# Register runtimes using AWS CLI / Bedrock AgentCore API
# (Exact CLI syntax depends on the AgentCore SDK version)

# Example using boto3 (run this from Python):
python3 -c "
import boto3
client = boto3.client('bedrock-agent', region_name='${REGION}')

# Register each agent runtime...
# Refer to: https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/runtime-create.html
print('Refer to AgentCore documentation for runtime registration commands')
print('Role ARNs:')
print(f'  Supervisor: ${SUPERVISOR_ROLE}')
print(f'  Baseline:   ${BASELINE_ROLE}')
print(f'  Deviation:  ${DEVIATION_ROLE}')
"
```

After creating runtimes, update the SSM parameters with the Runtime ARNs:

```bash
# Replace with actual runtime ARNs from the registration step
aws ssm put-parameter --name /itops/agents/supervisor/runtime-arn \
  --value "arn:aws:bedrock:us-east-1:123456789012:agent-runtime/SUPERVISOR_RUNTIME_ID" \
  --type String --overwrite --profile itops --region us-east-1

aws ssm put-parameter --name /itops/agents/baseline/runtime-arn \
  --value "arn:aws:bedrock:us-east-1:123456789012:agent-runtime/BASELINE_RUNTIME_ID" \
  --type String --overwrite --profile itops --region us-east-1

aws ssm put-parameter --name /itops/agents/deviation/runtime-arn \
  --value "arn:aws:bedrock:us-east-1:123456789012:agent-runtime/DEVIATION_RUNTIME_ID" \
  --type String --overwrite --profile itops --region us-east-1
```

---

### Step 10: Configure EventBridge Schedules

Set up automated baseline collection and deviation monitoring.

#### Baseline Collection (every 6 hours)

```bash
aws events put-rule \
  --name "itops-baseline-collection" \
  --schedule-expression "rate(6 hours)" \
  --state ENABLED \
  --description "Trigger baseline collection from Dynatrace" \
  --profile itops \
  --region us-east-1

# Add the Supervisor Runtime as the target
# (Replace with your actual Supervisor Runtime ARN)
aws events put-targets \
  --rule "itops-baseline-collection" \
  --targets '[{
    "Id": "supervisor-baseline",
    "Arn": "SUPERVISOR_RUNTIME_ARN",
    "Input": "{\"input_text\": \"Collect baselines for all monitored services using a 7-day window.\"}"
  }]' \
  --profile itops \
  --region us-east-1
```

#### Deviation Monitoring (every 15 minutes)

```bash
aws events put-rule \
  --name "itops-deviation-monitoring" \
  --schedule-expression "rate(15 minutes)" \
  --state ENABLED \
  --description "Check for performance deviations" \
  --profile itops \
  --region us-east-1

aws events put-targets \
  --rule "itops-deviation-monitoring" \
  --targets '[{
    "Id": "supervisor-deviation",
    "Arn": "SUPERVISOR_RUNTIME_ARN",
    "Input": "{\"input_text\": \"Run a monitoring sweep: check for deviations on all baselined services.\"}"
  }]' \
  --profile itops \
  --region us-east-1
```

---

### Step 11: Verify Deployment

#### 11a. Test Dynatrace connectivity

```bash
# Invoke the Dynatrace tools Lambda directly
aws lambda invoke \
  --function-name itops-dynatrace-metrics-tool \
  --payload '{"tool_name": "dynatrace_get_entities", "parameters": {"entity_selector": "type(\"SERVICE\")"}}' \
  --cli-binary-format raw-in-base64-out \
  --profile itops \
  --region us-east-1 \
  /tmp/dynatrace-test-output.json

# Check the output
cat /tmp/dynatrace-test-output.json | python3 -m json.tool
```

#### 11b. Test baseline store

```bash
aws lambda invoke \
  --function-name itops-baseline-store-tool \
  --payload '{"tool_name": "baseline_store_list", "parameters": {}}' \
  --cli-binary-format raw-in-base64-out \
  --profile itops \
  --region us-east-1 \
  /tmp/baseline-test-output.json

cat /tmp/baseline-test-output.json | python3 -m json.tool
```

#### 11c. Monitor agent logs

```bash
# Watch Supervisor Agent logs
aws logs tail /itops/agents/supervisor --follow --profile itops --region us-east-1

# Watch Baseline Agent logs
aws logs tail /itops/agents/baseline --follow --profile itops --region us-east-1

# Watch Deviation Agent logs
aws logs tail /itops/agents/deviation --follow --profile itops --region us-east-1
```

#### 11d. Run unit tests

```bash
cd tests/unit
pip install boto3 pytest
python -m pytest -v
```

---

## Usage Guide

### Interact with the Supervisor Agent

The Supervisor Agent can be invoked directly for ad-hoc queries:

```python
# Example: Python script to invoke the Supervisor
import boto3
import json

client = boto3.client('bedrock-agent-runtime', region_name='us-east-1')

response = client.invoke_agent(
    agentRuntimeArn='YOUR_SUPERVISOR_RUNTIME_ARN',
    inputText='Check health of all monitored services',
)

for event in response.get('completion', []):
    if 'chunk' in event:
        print(event['chunk']['bytes'].decode('utf-8'), end='')
```

### Example Queries

| Query | What Happens |
|-------|-------------|
| "List all services monitored in Dynatrace" | Supervisor → Baseline Agent → `dynatrace_get_entities` |
| "Establish baselines for SERVICE-12345" | Supervisor → Baseline Agent → queries 7-day metrics → computes stats → stores in DynamoDB |
| "Check for deviations on my-web-service" | Supervisor → Deviation Agent → reads baselines → queries current metrics → computes z-scores → writes report |
| "Run a full monitoring sweep" | Supervisor → Baseline Agent (list services) → Deviation Agent (check each) → aggregated report |

---

## MCP Tool Reference

### Dynatrace Tools (`lambda/dynatrace-tools/`)

| Tool Name | Description | Key Parameters |
|-----------|-------------|----------------|
| `dynatrace_get_metrics` | Query timeseries metric data | `metric_selector`, `entity_selector`, `from_time`, `to_time`, `resolution` |
| `dynatrace_get_entities` | List monitored entities | `entity_selector`, `fields` |
| `dynatrace_get_events` | Fetch deployment and config events | `event_selector`, `from_time`, `to_time` |
| `dynatrace_get_problems` | Get active/recent problems with root cause | `problem_selector`, `from_time`, `to_time` |

### Baseline Store Tools (`lambda/baseline-store/`)

| Tool Name | Description |
|-----------|-------------|
| `baseline_store_write` | Persist a computed baseline (mean, P50/95/99, std_dev) |
| `baseline_store_read` | Retrieve baselines for a service/metric |
| `baseline_store_list` | List all stored baselines |
| `baseline_store_delete` | Remove a baseline entry |

### Deviation Report Tools (`lambda/deviation-report/`)

| Tool Name | Description |
|-----------|-------------|
| `deviation_report_write` | Store deviation analysis with severity classification |
| `deviation_report_read` | Query deviation history |

---

## Phased Implementation Roadmap

| Phase | Status | Description | Timeline |
|-------|--------|-------------|----------|
| **Phase 1** | ✅ Complete | Foundation — Supervisor + Baseline + Deviation agents, Dynatrace integration, DynamoDB storage | Weeks 1–3 |
| **Phase 2** | 🔲 Planned | Alerting — Alert Agent, SNS/Slack/PagerDuty notifications, Jira ticket creation, deduplication | Weeks 4–5 |
| **Phase 3** | 🔲 Planned | Incident RCA — Incident Analysis Agent, Bedrock Knowledge Base with runbooks and postmortems | Weeks 6–8 |
| **Phase 4** | 🔲 Planned | Guided Remediation — Remediation Agent, Step Functions approval workflow, SSM runbook execution | Weeks 9–11 |
| **Phase 5** | 🔲 Planned | Autonomous Ops — Auto-remediation policies, confidence scoring, learning loop, A2A protocol | Week 12+ |

---

## Cost Estimates

Estimated monthly costs for Phase 1 deployment (US East region):

| AWS Service | Usage | Est. Monthly Cost |
|-------------|-------|-------------------|
| Bedrock AgentCore Runtime | 3 runtimes, ~5 active hours/day | ~$300 |
| Bedrock Model Invocation | Claude Sonnet 4.5 + Haiku 4.5 | ~$200–500 |
| DynamoDB | Baselines + Deviations (on-demand) | ~$25 |
| Lambda | MCP tool invocations | ~$10 |
| CloudWatch | Logs, metrics, traces | ~$30 |
| KMS | Encryption key usage | ~$5 |
| ECR | Container image storage | ~$5 |
| **Total (Phase 1)** | | **~$575–875/mo** |

> 💡 Create a [Budget](https://docs.aws.amazon.com/cost-management/latest/userguide/budgets-managing-costs.html) to monitor costs.

---

## Security

### Credentials Management
- ✅ Dynatrace API token stored in **AWS Secrets Manager** (never hardcoded)
- ✅ Secret ARN referenced via **SSM Parameter Store**
- ✅ Lambda functions access secrets via IAM role (least-privilege)

### Data Encryption
- ✅ DynamoDB tables encrypted with **customer-managed KMS key** (auto-rotated)
- ✅ S3 bucket encrypted with **SSE-S3**
- ✅ Point-in-time recovery enabled on baselines table

### Identity & Access
- ✅ Cognito user pool with strong password policy (12+ chars, uppercase, lowercase, digits, symbols)
- ✅ JWT validation at every AgentCore Runtime boundary
- ✅ Per-agent IAM roles with least-privilege policies
- ✅ AgentCore Runtime session isolation (dedicated microVMs)

### Network
- ✅ No public-facing endpoints (agents accessed via AgentCore Runtime ARN)
- ✅ S3 bucket blocks all public access
- ✅ ECR image scanning enabled on push

---

## Troubleshooting

### Common Issues

| Issue | Solution |
|-------|---------|
| `cdk deploy` fails with "Unable to resolve AWS account" | Run `aws sts get-caller-identity --profile itops` to verify credentials |
| Lambda invocation returns "Access Denied" for Secrets Manager | Check the Lambda execution role has `secretsmanager:GetSecretValue` permission on the specific secret ARN |
| Dynatrace returns 401 Unauthorized | Verify the API token in Secrets Manager has the correct scopes and hasn't expired |
| Docker build fails on ARM64 | Ensure Docker Desktop has "Use Rosetta" disabled and `docker buildx` is available |
| Model access denied error from Bedrock | Enable model access in the Bedrock console (Step 3) and verify cross-region inference |
| CDK bootstrap fails | You may need `AdministratorAccess` or specific bootstrap permissions. Try `cdk bootstrap --trust YOUR_ACCOUNT_ID` |
| DynamoDB "ResourceNotFoundException" | Ensure the `SharedResourcesStack` is deployed first (it creates the tables) |

### Viewing Logs

```bash
# Real-time log streaming
aws logs tail /itops/agents/supervisor --follow --profile itops --region us-east-1

# Search for errors in the last hour
aws logs filter-log-events \
  --log-group-name /itops/agents/supervisor \
  --start-time $(date -d '1 hour ago' +%s000) \
  --filter-pattern "ERROR" \
  --profile itops \
  --region us-east-1
```

---

## Cleanup

To remove all deployed resources and avoid ongoing charges:

```bash
cd infrastructure

# Destroy stacks in reverse order
cdk destroy SupervisorStack --profile itops --region us-east-1 --force
cdk destroy DeviationAgentStack --profile itops --region us-east-1 --force
cdk destroy BaselineAgentStack --profile itops --region us-east-1 --force
cdk destroy KnowledgeBaseStack --profile itops --region us-east-1 --force
cdk destroy SharedResourcesStack --profile itops --region us-east-1 --force

# Delete ECR repositories
for AGENT in supervisor baseline deviation; do
  aws ecr delete-repository \
    --repository-name "itops-${AGENT}-agent" \
    --force \
    --profile itops \
    --region us-east-1
done

# Delete the Dynatrace secret
aws secretsmanager delete-secret \
  --secret-id "itops/dynatrace-api-credentials" \
  --force-delete-without-recovery \
  --profile itops \
  --region us-east-1

# Delete SSM parameters
aws ssm delete-parameters \
  --names "/itops/dynatrace/secret-arn" \
  --profile itops \
  --region us-east-1

# Delete EventBridge rules
aws events remove-targets --rule itops-baseline-collection --ids supervisor-baseline --profile itops --region us-east-1
aws events delete-rule --name itops-baseline-collection --profile itops --region us-east-1
aws events remove-targets --rule itops-deviation-monitoring --ids supervisor-deviation --profile itops --region us-east-1
aws events delete-rule --name itops-deviation-monitoring --profile itops --region us-east-1
```

> ⚠️ **Note**: The KMS key and baselines DynamoDB table have `RETAIN` removal policy to prevent accidental data loss. Delete them manually from the AWS Console if desired.

---

## Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/alert-agent`)
3. Commit your changes (`git commit -am 'Add Alert Agent for Phase 2'`)
4. Push to your branch (`git push origin feature/alert-agent`)
5. Create a Pull Request

---

## License

This project is released under the [MIT License](LICENSE).

---

## Acknowledgments

- **[AWS Guidance for Multi-Agent Orchestration using Bedrock AgentCore](https://github.com/aws-solutions-library-samples/guidance-for-multi-agent-orchestration-using-bedrock-agentcore-on-aws)** — Reference architecture that inspired this implementation
- **[Strands Agents SDK](https://strandsagents.com/)** — Agent development framework
- **[Dynatrace](https://www.dynatrace.com/)** — Observability platform
