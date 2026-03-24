import * as cdk from "aws-cdk-lib";
import * as s3 from "aws-cdk-lib/aws-s3";
import * as ssm from "aws-cdk-lib/aws-ssm";
import { Construct } from "constructs";

/**
 * KnowledgeBaseStack
 *
 * Creates the S3 bucket for runbooks/postmortems and the SSM parameters
 * needed for Bedrock Knowledge Base integration.
 *
 * NOTE: As of 2026-03, Bedrock Knowledge Base + OpenSearch Serverless
 * L2 constructs in CDK are still evolving. The actual KB creation may
 * need to be done via custom resource or CLI. This stack provisions the
 * data source (S3) and configuration parameters.
 */
export class KnowledgeBaseStack extends cdk.Stack {
  public readonly kbBucket: s3.IBucket;

  constructor(scope: Construct, id: string, props?: cdk.StackProps) {
    super(scope, id, props);

    // ---------------------------------------------------------------
    // S3 Bucket for knowledge base documents
    // (runbooks, postmortems, troubleshooting guides)
    // ---------------------------------------------------------------
    this.kbBucket = new s3.Bucket(this, "KnowledgeBaseBucket", {
      bucketName: `itops-knowledge-base-${this.account}-${this.region}`,
      encryption: s3.BucketEncryption.S3_MANAGED,
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      versioned: true,
      removalPolicy: cdk.RemovalPolicy.RETAIN,
      lifecycleRules: [
        {
          id: "archive-old-versions",
          noncurrentVersionExpiration: cdk.Duration.days(90),
        },
      ],
    });

    // ---------------------------------------------------------------
    // SSM Parameters for KB configuration
    // ---------------------------------------------------------------
    new ssm.StringParameter(this, "KBBucketParam", {
      parameterName: "/itops/knowledge-base/bucket-name",
      stringValue: this.kbBucket.bucketName,
    });

    // Placeholder: The actual Bedrock KB ID will be set after KB creation
    new ssm.StringParameter(this, "KBIdParam", {
      parameterName: "/itops/knowledge-base/kb-id",
      stringValue: "PENDING_KB_CREATION",
      description: "Bedrock Knowledge Base ID — update after KB is created",
    });

    // ---------------------------------------------------------------
    // Outputs
    // ---------------------------------------------------------------
    new cdk.CfnOutput(this, "KnowledgeBaseBucketName", {
      value: this.kbBucket.bucketName,
      description: "S3 bucket for IT Operations knowledge base documents",
    });
  }
}
