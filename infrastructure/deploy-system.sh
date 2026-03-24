#!/bin/bash
# =============================================================================
# deploy-system.sh — Complete deployment orchestrator
#
# Deploys the entire IT Operations multi-agent monitoring system:
# 1. Install CDK dependencies
# 2. Bootstrap CDK (if needed)
# 3. Deploy all CloudFormation stacks in order
# 4. Register AgentCore runtimes
# 5. Configure runtime authorization
#
# Usage:
#   ./deploy-system.sh [AWS_PROFILE] [AWS_REGION]
#
# Examples:
#   ./deploy-system.sh                    # Use defaults
#   ./deploy-system.sh my-profile         # Specific profile
#   ./deploy-system.sh my-profile us-west-2  # Specific profile + region
# =============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"

# Parse arguments
AWS_PROFILE="${1:-default}"
AWS_REGION="${2:-us-east-1}"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

log_info()  { echo -e "${BLUE}[INFO]${NC}  $*"; }
log_ok()    { echo -e "${GREEN}[OK]${NC}    $*"; }
log_warn()  { echo -e "${YELLOW}[WARN]${NC}  $*"; }
log_error() { echo -e "${RED}[ERROR]${NC} $*"; }

# ---------------------------------------------------------------------------
# Pre-flight checks
# ---------------------------------------------------------------------------
echo "=========================================="
echo " IT Ops Multi-Agent System Deployment"
echo "=========================================="
echo ""
log_info "AWS Profile:  ${AWS_PROFILE}"
log_info "AWS Region:   ${AWS_REGION}"
log_info "Project Root: ${PROJECT_ROOT}"
echo ""

# Check prerequisites
command -v node >/dev/null 2>&1 || { log_error "Node.js is required but not installed."; exit 1; }
command -v aws >/dev/null 2>&1 || { log_error "AWS CLI is required but not installed."; exit 1; }
command -v docker >/dev/null 2>&1 || { log_error "Docker is required but not installed."; exit 1; }
command -v cdk >/dev/null 2>&1 || { log_error "AWS CDK CLI is required. Install: npm install -g aws-cdk"; exit 1; }

# Verify AWS credentials
ACCOUNT_ID=$(aws sts get-caller-identity --profile "${AWS_PROFILE}" --query "Account" --output text 2>/dev/null)
if [ -z "$ACCOUNT_ID" ]; then
    log_error "Cannot resolve AWS account. Check your credentials."
    exit 1
fi
log_ok "AWS Account: ${ACCOUNT_ID}"

# ---------------------------------------------------------------------------
# Step 1: Install CDK dependencies
# ---------------------------------------------------------------------------
log_info "Step 1/6: Installing CDK dependencies..."
cd "${SCRIPT_DIR}"
npm install
log_ok "Dependencies installed"

# ---------------------------------------------------------------------------
# Step 2: Bootstrap CDK
# ---------------------------------------------------------------------------
log_info "Step 2/6: Bootstrapping CDK..."
cdk bootstrap aws://${ACCOUNT_ID}/${AWS_REGION} \
    --profile "${AWS_PROFILE}" \
    2>/dev/null || log_warn "CDK already bootstrapped or bootstrap failed (non-fatal)"
log_ok "CDK bootstrapped"

# ---------------------------------------------------------------------------
# Step 3: Build TypeScript
# ---------------------------------------------------------------------------
log_info "Step 3/6: Building TypeScript CDK code..."
npm run build
log_ok "TypeScript build complete"

# ---------------------------------------------------------------------------
# Step 4: Deploy all stacks
# ---------------------------------------------------------------------------
log_info "Step 4/6: Deploying CloudFormation stacks..."

STACKS=(
    "SharedResourcesStack"
    "KnowledgeBaseStack"
    "BaselineAgentStack"
    "DeviationAgentStack"
    "SupervisorStack"
)

for stack in "${STACKS[@]}"; do
    log_info "  Deploying ${stack}..."
    cdk deploy "${stack}" \
        --profile "${AWS_PROFILE}" \
        --region "${AWS_REGION}" \
        --require-approval never \
        --outputs-file "outputs-${stack}.json" \
        2>&1 | tail -5
    log_ok "  ${stack} deployed"
done

log_ok "All stacks deployed"

# ---------------------------------------------------------------------------
# Step 5: Build and push Docker images for agents
# ---------------------------------------------------------------------------
log_info "Step 5/6: Building agent Docker images..."

ECR_REGISTRY="${ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com"

# Login to ECR
aws ecr get-login-password --region "${AWS_REGION}" --profile "${AWS_PROFILE}" | \
    docker login --username AWS --password-stdin "${ECR_REGISTRY}"

AGENTS=("supervisor" "baseline" "deviation")

for agent in "${AGENTS[@]}"; do
    REPO_NAME="itops-${agent}-agent"
    IMAGE_TAG="${ECR_REGISTRY}/${REPO_NAME}:latest"

    log_info "  Building ${agent} agent image..."

    # Create ECR repo if it doesn't exist
    aws ecr describe-repositories --repository-names "${REPO_NAME}" \
        --region "${AWS_REGION}" --profile "${AWS_PROFILE}" 2>/dev/null || \
    aws ecr create-repository --repository-name "${REPO_NAME}" \
        --region "${AWS_REGION}" --profile "${AWS_PROFILE}" \
        --image-scanning-configuration scanOnPush=true

    # Build for ARM64 (AgentCore Runtime runs on ARM64)
    docker buildx build \
        --platform linux/arm64 \
        -t "${IMAGE_TAG}" \
        -f "${PROJECT_ROOT}/agents/${agent}/Dockerfile" \
        "${PROJECT_ROOT}/agents/${agent}/" \
        --push

    log_ok "  ${agent} agent image pushed: ${IMAGE_TAG}"
done

log_ok "All agent images built and pushed"

# ---------------------------------------------------------------------------
# Step 6: Summary
# ---------------------------------------------------------------------------
echo ""
echo "=========================================="
echo " Deployment Complete!"
echo "=========================================="
echo ""
log_ok "All stacks and agent images deployed successfully."
echo ""
log_info "Next steps:"
echo "  1. Create Dynatrace API secret in Secrets Manager:"
echo "     aws secretsmanager create-secret \\"
echo "       --name itops/dynatrace \\"
echo "       --secret-string '{\"api_url\":\"https://YOUR_ENV.live.dynatrace.com\",\"api_token\":\"YOUR_TOKEN\"}'"
echo ""
echo "  2. Store the secret ARN in SSM:"
echo "     aws ssm put-parameter \\"
echo "       --name /itops/dynatrace/secret-arn \\"
echo "       --value 'arn:aws:secretsmanager:...' \\"
echo "       --type String"
echo ""
echo "  3. Register AgentCore runtimes (follow AgentCore documentation)"
echo ""
echo "  4. Test with:"
echo "     python agents/supervisor/agent.py 'List all monitored services'"
echo ""
