#!/usr/bin/env node
import "source-map-support/register";
import * as cdk from "aws-cdk-lib";
import { SharedResourcesStack } from "../lib/shared-resources-stack";
import { SupervisorStack } from "../lib/supervisor-stack";
import { BaselineAgentStack } from "../lib/baseline-agent-stack";
import { DeviationAgentStack } from "../lib/deviation-agent-stack";
import { KnowledgeBaseStack } from "../lib/knowledge-base-stack";

const app = new cdk.App();

const env = {
  account: process.env.CDK_DEFAULT_ACCOUNT,
  region: process.env.CDK_DEFAULT_REGION || "us-east-1",
};

// ------------------------------------------------------------------
// Stack 1: Shared resources (DynamoDB, KMS, SSM params)
// ------------------------------------------------------------------
const sharedStack = new SharedResourcesStack(app, "SharedResourcesStack", {
  env,
  description:
    "Shared resources for IT Operations multi-agent system (DynamoDB, KMS, SSM)",
});

// ------------------------------------------------------------------
// Stack 2: Knowledge Base (OpenSearch Serverless + Bedrock KB)
// ------------------------------------------------------------------
const kbStack = new KnowledgeBaseStack(app, "KnowledgeBaseStack", {
  env,
  description: "Bedrock Knowledge Base for runbooks and postmortems",
});

// ------------------------------------------------------------------
// Stack 3: Baseline Agent Runtime + Gateway
// ------------------------------------------------------------------
const baselineStack = new BaselineAgentStack(app, "BaselineAgentStack", {
  env,
  description: "Baseline Agent – establishes Dynatrace metric baselines",
  baselinesTable: sharedStack.baselinesTable,
  dynatraceSecretArn: sharedStack.dynatraceSecretArn,
});
baselineStack.addDependency(sharedStack);

// ------------------------------------------------------------------
// Stack 4: Deviation Detection Agent Runtime + Gateway
// ------------------------------------------------------------------
const deviationStack = new DeviationAgentStack(app, "DeviationAgentStack", {
  env,
  description: "Deviation Agent – detects anomalies vs baselines",
  baselinesTable: sharedStack.baselinesTable,
  deviationsTable: sharedStack.deviationsTable,
  dynatraceSecretArn: sharedStack.dynatraceSecretArn,
});
deviationStack.addDependency(sharedStack);

// ------------------------------------------------------------------
// Stack 5: Supervisor Agent + Cognito + Memory
// ------------------------------------------------------------------
const supervisorStack = new SupervisorStack(app, "SupervisorStack", {
  env,
  description:
    "Supervisor Agent – orchestrates sub-agents for IT Operations monitoring",
  baselineAgentRuntimeArn: baselineStack.runtimeArn,
  deviationAgentRuntimeArn: deviationStack.runtimeArn,
});
supervisorStack.addDependency(baselineStack);
supervisorStack.addDependency(deviationStack);

app.synth();
