import * as cdk from "aws-cdk-lib";
import * as dynamodb from "aws-cdk-lib/aws-dynamodb";
import * as iam from "aws-cdk-lib/aws-iam";
import * as lambda from "aws-cdk-lib/aws-lambda";
import * as ssm from "aws-cdk-lib/aws-ssm";
import * as logs from "aws-cdk-lib/aws-logs";
import { Construct } from "constructs";

export interface BaselineAgentStackProps extends cdk.StackProps {
  baselinesTable: dynamodb.ITable;
  dynatraceSecretArn: string;
}

/**
 * BaselineAgentStack
 *
 * Creates the Baseline Agent runtime resources, including:
 * - IAM role for the agent
 * - Lambda functions for Dynatrace API and baseline store MCP tools
 * - CloudWatch log group
 * - AgentCore Gateway configuration parameters
 */
export class BaselineAgentStack extends cdk.Stack {
  public readonly runtimeArn: string;

  constructor(scope: Construct, id: string, props: BaselineAgentStackProps) {
    super(scope, id, props);

    // ---------------------------------------------------------------
    // IAM Role for Baseline Agent
    // ---------------------------------------------------------------
    const agentRole = new iam.Role(this, "BaselineAgentRole", {
      roleName: "itops-baseline-agent",
      assumedBy: new iam.ServicePrincipal("bedrock.amazonaws.com"),
      description: "Role for IT Ops Baseline Agent in AgentCore Runtime",
    });

    // Bedrock model invocation (Haiku 4.5 for sub-agents)
    agentRole.addToPolicy(
      new iam.PolicyStatement({
        sid: "InvokeBedrockModels",
        effect: iam.Effect.ALLOW,
        actions: ["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"],
        resources: [
          `arn:aws:bedrock:${this.region}::foundation-model/global.anthropic.claude-haiku-4-5-20251001-v1:0`,
        ],
      })
    );

    // ---------------------------------------------------------------
    // Lambda: Dynatrace Metrics MCP Tool
    // Queries Dynatrace API v2 for timeseries metrics and entities
    // ---------------------------------------------------------------
    const dynatraceToolLambda = new lambda.Function(this, "DynatraceMetricsTool", {
      functionName: "itops-dynatrace-metrics-tool",
      description: "MCP tool: Query Dynatrace API v2 for metrics and entities",
      runtime: lambda.Runtime.PYTHON_3_13,
      handler: "handler.lambda_handler",
      code: lambda.Code.fromAsset("../lambda/dynatrace-tools"),
      timeout: cdk.Duration.seconds(30),
      memorySize: 256,
      environment: {
        DYNATRACE_SECRET_ARN: props.dynatraceSecretArn,
      },
      logRetention: logs.RetentionDays.TWO_WEEKS,
    });

    // Grant Lambda access to Dynatrace secret
    dynatraceToolLambda.addToRolePolicy(
      new iam.PolicyStatement({
        sid: "ReadDynatraceSecret",
        effect: iam.Effect.ALLOW,
        actions: ["secretsmanager:GetSecretValue"],
        resources: [props.dynatraceSecretArn],
      })
    );

    // ---------------------------------------------------------------
    // Lambda: Baseline Store MCP Tool
    // CRUD operations on DynamoDB baselines table
    // ---------------------------------------------------------------
    const baselineStoreLambda = new lambda.Function(this, "BaselineStoreTool", {
      functionName: "itops-baseline-store-tool",
      description: "MCP tool: Read/write metric baselines to DynamoDB",
      runtime: lambda.Runtime.PYTHON_3_13,
      handler: "handler.lambda_handler",
      code: lambda.Code.fromAsset("../lambda/baseline-store"),
      timeout: cdk.Duration.seconds(15),
      memorySize: 256,
      environment: {
        BASELINES_TABLE_NAME: props.baselinesTable.tableName,
      },
      logRetention: logs.RetentionDays.TWO_WEEKS,
    });

    // Grant Lambda CRUD access to baselines table
    props.baselinesTable.grantReadWriteData(baselineStoreLambda);

    // ---------------------------------------------------------------
    // CloudWatch Log Group for Baseline Agent
    // ---------------------------------------------------------------
    new logs.LogGroup(this, "BaselineAgentLogGroup", {
      logGroupName: "/itops/agents/baseline",
      retention: logs.RetentionDays.ONE_MONTH,
      removalPolicy: cdk.RemovalPolicy.DESTROY,
    });

    // ---------------------------------------------------------------
    // SSM Parameters
    // ---------------------------------------------------------------
    new ssm.StringParameter(this, "BaselineRoleArnParam", {
      parameterName: "/itops/agents/baseline/role-arn",
      stringValue: agentRole.roleArn,
    });

    new ssm.StringParameter(this, "DynatraceToolArnParam", {
      parameterName: "/itops/agents/baseline/dynatrace-tool-arn",
      stringValue: dynatraceToolLambda.functionArn,
    });

    new ssm.StringParameter(this, "BaselineStoreToolArnParam", {
      parameterName: "/itops/agents/baseline/baseline-store-tool-arn",
      stringValue: baselineStoreLambda.functionArn,
    });

    // Runtime ARN placeholder
    const runtimeArnParam = new ssm.StringParameter(this, "BaselineRuntimeArnParam", {
      parameterName: "/itops/agents/baseline/runtime-arn",
      stringValue: "PENDING_RUNTIME_CREATION",
    });

    this.runtimeArn = runtimeArnParam.stringValue;

    // ---------------------------------------------------------------
    // Outputs
    // ---------------------------------------------------------------
    new cdk.CfnOutput(this, "BaselineAgentRoleArn", {
      value: agentRole.roleArn,
    });

    new cdk.CfnOutput(this, "DynatraceToolLambdaArn", {
      value: dynatraceToolLambda.functionArn,
    });

    new cdk.CfnOutput(this, "BaselineStoreToolLambdaArn", {
      value: baselineStoreLambda.functionArn,
    });
  }
}
