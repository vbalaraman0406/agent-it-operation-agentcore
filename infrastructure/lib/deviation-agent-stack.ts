import * as cdk from "aws-cdk-lib";
import * as dynamodb from "aws-cdk-lib/aws-dynamodb";
import * as iam from "aws-cdk-lib/aws-iam";
import * as lambda from "aws-cdk-lib/aws-lambda";
import * as ssm from "aws-cdk-lib/aws-ssm";
import * as logs from "aws-cdk-lib/aws-logs";
import { Construct } from "constructs";

export interface DeviationAgentStackProps extends cdk.StackProps {
  baselinesTable: dynamodb.ITable;
  deviationsTable: dynamodb.ITable;
  dynatraceSecretArn: string;
}

/**
 * DeviationAgentStack
 *
 * Creates the Deviation Detection Agent runtime resources.
 * This agent compares current Dynatrace metrics against stored baselines
 * and writes detected deviations to DynamoDB.
 */
export class DeviationAgentStack extends cdk.Stack {
  public readonly runtimeArn: string;

  constructor(scope: Construct, id: string, props: DeviationAgentStackProps) {
    super(scope, id, props);

    // ---------------------------------------------------------------
    // IAM Role for Deviation Agent
    // ---------------------------------------------------------------
    const agentRole = new iam.Role(this, "DeviationAgentRole", {
      roleName: "itops-deviation-agent",
      assumedBy: new iam.ServicePrincipal("bedrock.amazonaws.com"),
      description: "Role for IT Ops Deviation Detection Agent",
    });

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
    // Lambda: Deviation Report MCP Tool
    // Computes deviations and writes to DynamoDB
    // ---------------------------------------------------------------
    const deviationReportLambda = new lambda.Function(this, "DeviationReportTool", {
      functionName: "itops-deviation-report-tool",
      description: "MCP tool: Write deviation analysis results to DynamoDB",
      runtime: lambda.Runtime.PYTHON_3_13,
      handler: "handler.lambda_handler",
      code: lambda.Code.fromAsset("../lambda/deviation-report"),
      timeout: cdk.Duration.seconds(15),
      memorySize: 256,
      environment: {
        DEVIATIONS_TABLE_NAME: props.deviationsTable.tableName,
      },
      logRetention: logs.RetentionDays.TWO_WEEKS,
    });

    props.deviationsTable.grantReadWriteData(deviationReportLambda);

    // The deviation agent also needs to read baselines and query Dynatrace.
    // It reuses the Lambda functions from the Baseline Agent stack (cross-stack).
    // The MCP Gateway endpoints are shared via SSM parameters.

    // ---------------------------------------------------------------
    // CloudWatch Log Group
    // ---------------------------------------------------------------
    new logs.LogGroup(this, "DeviationAgentLogGroup", {
      logGroupName: "/itops/agents/deviation",
      retention: logs.RetentionDays.ONE_MONTH,
      removalPolicy: cdk.RemovalPolicy.DESTROY,
    });

    // ---------------------------------------------------------------
    // SSM Parameters
    // ---------------------------------------------------------------
    new ssm.StringParameter(this, "DeviationRoleArnParam", {
      parameterName: "/itops/agents/deviation/role-arn",
      stringValue: agentRole.roleArn,
    });

    new ssm.StringParameter(this, "DeviationReportToolArnParam", {
      parameterName: "/itops/agents/deviation/deviation-report-tool-arn",
      stringValue: deviationReportLambda.functionArn,
    });

    const runtimeArnParam = new ssm.StringParameter(this, "DeviationRuntimeArnParam", {
      parameterName: "/itops/agents/deviation/runtime-arn",
      stringValue: "PENDING_RUNTIME_CREATION",
    });

    this.runtimeArn = runtimeArnParam.stringValue;

    // ---------------------------------------------------------------
    // Outputs
    // ---------------------------------------------------------------
    new cdk.CfnOutput(this, "DeviationAgentRoleArn", {
      value: agentRole.roleArn,
    });

    new cdk.CfnOutput(this, "DeviationReportToolLambdaArn", {
      value: deviationReportLambda.functionArn,
    });
  }
}
