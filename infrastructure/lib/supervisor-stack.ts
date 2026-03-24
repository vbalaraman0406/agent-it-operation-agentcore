import * as cdk from "aws-cdk-lib";
import * as cognito from "aws-cdk-lib/aws-cognito";
import * as iam from "aws-cdk-lib/aws-iam";
import * as ssm from "aws-cdk-lib/aws-ssm";
import * as logs from "aws-cdk-lib/aws-logs";
import { Construct } from "constructs";

export interface SupervisorStackProps extends cdk.StackProps {
  baselineAgentRuntimeArn: string;
  deviationAgentRuntimeArn: string;
}

/**
 * SupervisorStack
 *
 * Creates the Supervisor Agent runtime, Cognito user pool for authentication,
 * AgentCore Memory namespace, and the IAM roles needed for the supervisor
 * to invoke sub-agent runtimes.
 *
 * The Supervisor Agent orchestrates Baseline and Deviation sub-agents using
 * the Strands SDK "Agents as Tools" pattern.
 *
 * NOTE: AgentCore Runtime and Memory are managed services. The CDK constructs
 * below create the supporting resources (IAM, Cognito, Logs). The actual
 * runtime registration is done via the deploy-system.sh script using the
 * AgentCore CLI / SDK.
 */
export class SupervisorStack extends cdk.Stack {
  public readonly runtimeArn: string;

  constructor(scope: Construct, id: string, props: SupervisorStackProps) {
    super(scope, id, props);

    // ---------------------------------------------------------------
    // Cognito User Pool for SRE / Operations team authentication
    // ---------------------------------------------------------------
    const userPool = new cognito.UserPool(this, "ItOpsUserPool", {
      userPoolName: "itops-multi-agent",
      selfSignUpEnabled: false,
      signInAliases: { email: true },
      autoVerify: { email: true },
      passwordPolicy: {
        minLength: 12,
        requireUppercase: true,
        requireLowercase: true,
        requireDigits: true,
        requireSymbols: true,
      },
      accountRecovery: cognito.AccountRecovery.EMAIL_ONLY,
      removalPolicy: cdk.RemovalPolicy.DESTROY,
    });

    const userPoolClient = new cognito.UserPoolClient(this, "ItOpsAppClient", {
      userPool,
      userPoolClientName: "itops-app",
      authFlows: {
        userPassword: true,
        userSrp: true,
      },
      generateSecret: false,
      accessTokenValidity: cdk.Duration.hours(1),
      idTokenValidity: cdk.Duration.hours(1),
      refreshTokenValidity: cdk.Duration.days(30),
    });

    // ---------------------------------------------------------------
    // IAM Role for Supervisor Agent Runtime
    // Permissions to invoke sub-agent runtimes and access Memory
    // ---------------------------------------------------------------
    const supervisorRole = new iam.Role(this, "SupervisorAgentRole", {
      roleName: "itops-supervisor-agent",
      assumedBy: new iam.ServicePrincipal("bedrock.amazonaws.com"),
      description: "Role for IT Ops Supervisor Agent in AgentCore Runtime",
    });

    // Allow invoking sub-agent runtimes
    supervisorRole.addToPolicy(
      new iam.PolicyStatement({
        sid: "InvokeSubAgentRuntimes",
        effect: iam.Effect.ALLOW,
        actions: [
          "bedrock:InvokeAgent",
          "bedrock:InvokeAgentRuntime",
        ],
        resources: [
          props.baselineAgentRuntimeArn,
          props.deviationAgentRuntimeArn,
        ],
      })
    );

    // Allow Bedrock model invocation (Claude Sonnet 4.5 for Supervisor)
    supervisorRole.addToPolicy(
      new iam.PolicyStatement({
        sid: "InvokeBedrockModels",
        effect: iam.Effect.ALLOW,
        actions: ["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"],
        resources: [
          `arn:aws:bedrock:${this.region}::foundation-model/us.anthropic.claude-sonnet-4-5-20250929-v1:0`,
          `arn:aws:bedrock:${this.region}::foundation-model/global.anthropic.claude-haiku-4-5-20251001-v1:0`,
        ],
      })
    );

    // Allow AgentCore Memory access
    supervisorRole.addToPolicy(
      new iam.PolicyStatement({
        sid: "AgentCoreMemory",
        effect: iam.Effect.ALLOW,
        actions: [
          "bedrock:CreateMemory",
          "bedrock:GetMemory",
          "bedrock:UpdateMemory",
          "bedrock:DeleteMemory",
          "bedrock:SearchMemory",
        ],
        resources: ["*"], // Scoped to account by default
      })
    );

    // ---------------------------------------------------------------
    // CloudWatch Log Group for Supervisor Agent
    // ---------------------------------------------------------------
    new logs.LogGroup(this, "SupervisorLogGroup", {
      logGroupName: "/itops/agents/supervisor",
      retention: logs.RetentionDays.ONE_MONTH,
      removalPolicy: cdk.RemovalPolicy.DESTROY,
    });

    // ---------------------------------------------------------------
    // SSM Parameters for runtime configuration
    // ---------------------------------------------------------------
    new ssm.StringParameter(this, "SupervisorRoleArnParam", {
      parameterName: "/itops/agents/supervisor/role-arn",
      stringValue: supervisorRole.roleArn,
    });

    // Runtime ARN will be set after AgentCore runtime creation
    const runtimeArnParam = new ssm.StringParameter(this, "SupervisorRuntimeArnParam", {
      parameterName: "/itops/agents/supervisor/runtime-arn",
      stringValue: "PENDING_RUNTIME_CREATION",
      description: "AgentCore Runtime ARN — update after runtime is created",
    });

    this.runtimeArn = runtimeArnParam.stringValue;

    // ---------------------------------------------------------------
    // Outputs
    // ---------------------------------------------------------------
    new cdk.CfnOutput(this, "UserPoolId", {
      value: userPool.userPoolId,
      description: "Cognito User Pool ID for IT Ops authentication",
    });

    new cdk.CfnOutput(this, "UserPoolClientId", {
      value: userPoolClient.userPoolClientId,
      description: "Cognito App Client ID",
    });

    new cdk.CfnOutput(this, "SupervisorRoleArn", {
      value: supervisorRole.roleArn,
      description: "IAM Role ARN for Supervisor Agent",
    });
  }
}
