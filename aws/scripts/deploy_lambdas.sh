#!/bin/bash
# Deploy Lambda functions for College Compass
# Usage: ./deploy_lambdas.sh [dev|staging|prod]

set -e

ENVIRONMENT=${1:-dev}
REGION=${AWS_REGION:-us-east-1}
ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)

echo "🚀 Deploying Lambda functions to ${ENVIRONMENT}..."
echo "   Region: ${REGION}"
echo "   Account: ${ACCOUNT_ID}"

# Create deployment directory
DEPLOY_DIR=$(mktemp -d)
trap "rm -rf $DEPLOY_DIR" EXIT

# Function to package and deploy a Lambda
deploy_lambda() {
    local name=$1
    local handler_dir=$2
    
    echo ""
    echo "📦 Packaging ${name}..."
    
    # Create package directory
    local pkg_dir="${DEPLOY_DIR}/${name}"
    mkdir -p "${pkg_dir}"
    
    # Copy handler
    cp "${handler_dir}/handler.py" "${pkg_dir}/"
    
    # Install dependencies
    if [ -f "${handler_dir}/requirements.txt" ]; then
        pip install -r "${handler_dir}/requirements.txt" -t "${pkg_dir}/" --quiet
    fi
    
    # Common dependencies for all Lambdas
    pip install requests beautifulsoup4 -t "${pkg_dir}/" --quiet
    
    # Create zip
    local zip_file="${DEPLOY_DIR}/${name}.zip"
    (cd "${pkg_dir}" && zip -r "${zip_file}" . -x "*.pyc" -x "__pycache__/*" > /dev/null)
    
    echo "   Uploading to S3..."
    aws s3 cp "${zip_file}" "s3://college-compass-deployments-${ACCOUNT_ID}/${ENVIRONMENT}/${name}.zip"
    
    echo "   Updating Lambda function..."
    aws lambda update-function-code \
        --function-name "college-compass-${name}-${ENVIRONMENT}" \
        --s3-bucket "college-compass-deployments-${ACCOUNT_ID}" \
        --s3-key "${ENVIRONMENT}/${name}.zip" \
        --region "${REGION}" \
        > /dev/null
    
    echo "   ✅ ${name} deployed"
}

# Create deployment bucket if it doesn't exist
echo "Ensuring deployment bucket exists..."
aws s3 mb "s3://college-compass-deployments-${ACCOUNT_ID}" 2>/dev/null || true

# Deploy each Lambda
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
LAMBDA_DIR="${SCRIPT_DIR}/../lambda"

deploy_lambda "url-discovery" "${LAMBDA_DIR}/url_discovery"
deploy_lambda "scraper" "${LAMBDA_DIR}/scraper"
deploy_lambda "embedder" "${LAMBDA_DIR}/embedder"
deploy_lambda "query" "${LAMBDA_DIR}/query"

echo ""
echo "✅ All Lambda functions deployed successfully!"
echo ""
echo "📋 Next steps:"
echo "   1. Verify functions in AWS Console"
echo "   2. Test with: aws lambda invoke --function-name college-compass-query-${ENVIRONMENT} output.json"
