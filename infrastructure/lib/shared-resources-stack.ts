import * as cdk from "aws-cdk-lib";
import * as dynamodb from "aws-cdk-lib/aws-dynamodb";
import * as kms from "aws-cdk-lib/aws-kms";
import * as ssm from "aws-cdk-lib/aws-ssm";
import { Construct } from "constructs";

/**
 * SharedResourcesStack
 *
 * Creates DynamoDB tables for baselines, deviations, and alerts,
 * a KMS key for encryption, and SSM parameters for cross-stack references.
 * Dynatrace API credentials are expected in Secrets Manager (created externally).
 */
export class SharedResourcesStack extends cdk.Stack {
  public readonly baselinesTable: dynamodb.ITable;
  public readonly deviationsTable: dynamodb.ITable;
  public readonly alertsTable: dynamodb.ITable;
  public readonly encryptionKey: kms.IKey;
  public readonly dynatraceSecretArn: string;

  constructor(scope: Construct, id: string, props?: cdk.StackProps) {
    super(scope, id, props);

    // ---------------------------------------------------------------
    // KMS encryption key for all data at rest
    // ---------------------------------------------------------------
    this.encryptionKey = new kms.Key(this, "ItOpsEncryptionKey", {
      alias: "itops-multi-agent",
      description: "Encryption key for IT Operations multi-agent system",
      enableKeyRotation: true,
      removalPolicy: cdk.RemovalPolicy.RETAIN,
    });

    // ---------------------------------------------------------------
    // DynamoDB: Baselines table
    // Stores computed metric baselines per service/metric/timeframe
    // ---------------------------------------------------------------
    this.baselinesTable = new dynamodb.Table(this, "BaselinesTable", {
      tableName: "itops-baselines",
      partitionKey: { name: "pk", type: dynamodb.AttributeType.STRING }, // SERVICE#<service-id>
      sortKey: { name: "sk", type: dynamodb.AttributeType.STRING },     // METRIC#<metric-key>#<timeframe>
      billingMode: dynamodb.BillingMode.PAY_PER_REQUEST,
      encryption: dynamodb.TableEncryption.CUSTOMER_MANAGED,
      encryptionKey: this.encryptionKey,
      pointInTimeRecoverySpecification: { pointInTimeRecoveryEnabled: true },
      removalPolicy: cdk.RemovalPolicy.RETAIN,
      timeToLiveAttribute: "ttl",
    });

    // GSI to query baselines by collection timestamp
    this.baselinesTable.addGlobalSecondaryIndex({
      indexName: "by-collection-time",
      partitionKey: { name: "collection_id", type: dynamodb.AttributeType.STRING },
      sortKey: { name: "collected_at", type: dynamodb.AttributeType.STRING },
    });

    // ---------------------------------------------------------------
    // DynamoDB: Deviations table
    // Stores detected deviations with severity and analysis
    // ---------------------------------------------------------------
    this.deviationsTable = new dynamodb.Table(this, "DeviationsTable", {
      tableName: "itops-deviations",
      partitionKey: { name: "pk", type: dynamodb.AttributeType.STRING }, // SERVICE#<service-id>
      sortKey: { name: "sk", type: dynamodb.AttributeType.STRING },     // DEVIATION#<timestamp>
      billingMode: dynamodb.BillingMode.PAY_PER_REQUEST,
      encryption: dynamodb.TableEncryption.CUSTOMER_MANAGED,
      encryptionKey: this.encryptionKey,
      pointInTimeRecoverySpecification: { pointInTimeRecoveryEnabled: true },
      removalPolicy: cdk.RemovalPolicy.DESTROY,
      timeToLiveAttribute: "ttl",
    });

    this.deviationsTable.addGlobalSecondaryIndex({
      indexName: "by-severity",
      partitionKey: { name: "severity", type: dynamodb.AttributeType.STRING },
      sortKey: { name: "detected_at", type: dynamodb.AttributeType.STRING },
    });

    // ---------------------------------------------------------------
    // DynamoDB: Alerts table (used in Phase 2, created now for readiness)
    // ---------------------------------------------------------------
    this.alertsTable = new dynamodb.Table(this, "AlertsTable", {
      tableName: "itops-alerts",
      partitionKey: { name: "pk", type: dynamodb.AttributeType.STRING },
      sortKey: { name: "sk", type: dynamodb.AttributeType.STRING },
      billingMode: dynamodb.BillingMode.PAY_PER_REQUEST,
      encryption: dynamodb.TableEncryption.CUSTOMER_MANAGED,
      encryptionKey: this.encryptionKey,
      removalPolicy: cdk.RemovalPolicy.DESTROY,
      timeToLiveAttribute: "ttl",
    });

    // ---------------------------------------------------------------
    // Dynatrace Secret ARN
    // The actual secret must be pre-created in Secrets Manager with:
    //   { "api_url": "https://<env>.live.dynatrace.com", "api_token": "<token>" }
    // ---------------------------------------------------------------
    this.dynatraceSecretArn = ssm.StringParameter.valueForStringParameter(
      this,
      "/itops/dynatrace/secret-arn"
    );

    // ---------------------------------------------------------------
    // SSM Parameters for cross-stack references
    // ---------------------------------------------------------------
    new ssm.StringParameter(this, "BaselinesTableNameParam", {
      parameterName: "/itops/tables/baselines",
      stringValue: this.baselinesTable.tableName,
    });

    new ssm.StringParameter(this, "DeviationsTableNameParam", {
      parameterName: "/itops/tables/deviations",
      stringValue: this.deviationsTable.tableName,
    });

    new ssm.StringParameter(this, "AlertsTableNameParam", {
      parameterName: "/itops/tables/alerts",
      stringValue: this.alertsTable.tableName,
    });

    // ---------------------------------------------------------------
    // Outputs
    // ---------------------------------------------------------------
    new cdk.CfnOutput(this, "BaselinesTableArn", {
      value: this.baselinesTable.tableArn,
      description: "ARN of the baselines DynamoDB table",
    });

    new cdk.CfnOutput(this, "DeviationsTableArn", {
      value: this.deviationsTable.tableArn,
      description: "ARN of the deviations DynamoDB table",
    });

    new cdk.CfnOutput(this, "EncryptionKeyArn", {
      value: this.encryptionKey.keyArn,
      description: "ARN of the shared KMS encryption key",
    });
  }
}
