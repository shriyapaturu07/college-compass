# AWS Architecture for College Compass

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────────────────────────────────┐
│                            COLLEGE COMPASS AWS ARCHITECTURE                              │
└─────────────────────────────────────────────────────────────────────────────────────────┘

┌──────────────┐    ┌──────────────┐    ┌──────────────┐    ┌──────────────┐
│   Search     │───▶│   SQS Queue  │───▶│   Lambda     │───▶│     S3       │
│   (SerpAPI)  │    │ (urls_to_    │    │  (Scraper)   │    │  (Raw HTML   │
│              │    │   crawl)     │    │              │    │  + Clean)    │
└──────────────┘    └──────────────┘    └──────────────┘    └──────┬───────┘
                                                                   │
┌──────────────┐    ┌──────────────┐    ┌──────────────┐           │
│  DynamoDB    │◀───│   Lambda     │◀───│   SQS Queue  │◀──────────┘
│  (Metadata   │    │  (Embedder)  │    │ (to_embed)   │
│  + Hashes)   │    │              │    │              │
└──────────────┘    └──────┬───────┘    └──────────────┘
                           │
                           │ Bedrock Titan Embeddings
                           ▼
                    ┌──────────────┐    ┌──────────────┐
                    │  OpenSearch  │───▶│   API        │
                    │  Serverless  │    │  Gateway     │
                    │  (k-NN)      │    │  + Lambda    │
                    └──────────────┘    └──────────────┘
```

## Components

1. **URL Discovery** (`lambda/url_discovery/`) - SerpAPI/Google search for college admission pages
2. **URL Queue** - SQS with per-domain rate limiting
3. **Scraper** (`lambda/scraper/`) - Lambda functions with HTML cleaning
4. **Storage** - S3 for content, DynamoDB for metadata
5. **Embeddings** (`lambda/embedder/`) - Bedrock Titan or custom SageMaker
6. **Vector Search** - OpenSearch Serverless with k-NN
7. **API** (`lambda/query/`) - API Gateway + Lambda for querying

## Quick Start

### 1. Deploy Infrastructure

```bash
# Using CloudFormation
aws cloudformation deploy \
    --template-file cloudformation.yaml \
    --stack-name college-compass \
    --capabilities CAPABILITY_NAMED_IAM \
    --parameter-overrides Environment=dev SerpApiKey=your-key
```

### 2. Set Up OpenSearch

```bash
# Install dependencies
pip install boto3 opensearch-py requests-aws4auth

# Create collection and index
python scripts/setup_opensearch.py --all
```

### 3. Deploy Lambda Code

```bash
chmod +x scripts/deploy_lambdas.sh
./scripts/deploy_lambdas.sh dev
```

### 4. Configure Environment

Add outputs to your `.env` file:

```bash
USE_AWS=true
AWS_REGION=us-east-1
AWS_CONTENT_BUCKET=college-compass-content-dev-123456789
AWS_CRAWL_QUEUE_URL=https://sqs.us-east-1.amazonaws.com/...
AWS_EMBED_QUEUE_URL=https://sqs.us-east-1.amazonaws.com/...
AWS_OPENSEARCH_ENDPOINT=your-collection.us-east-1.aoss.amazonaws.com
AWS_API_ENDPOINT=https://abc123.execute-api.us-east-1.amazonaws.com/dev
```

### 5. Test

```bash
# Test Lambda
aws lambda invoke \
    --function-name college-compass-query-dev \
    --payload '{"query": "What does MIT look for?"}' \
    output.json

# Or use the Streamlit Admin panel
streamlit run frontend/streamlit_app.py
```

## Cost Estimate (Monthly)

| Service | Usage | Cost |
|---------|-------|------|
| Lambda | 100K invocations | ~$5 |
| SQS | 1M messages | ~$0.50 |
| S3 | 10GB storage | ~$0.25 |
| DynamoDB | 1GB + queries | ~$2 |
| Bedrock | 1M tokens | ~$15 |
| OpenSearch | 2 OCU | ~$35 |
| **Total** | | **~$60/month** |

## Local Development

The `aws_client.py` provides fallbacks for local development:

```python
from backend.data_sources.aws_client import get_aws_client

# Automatically uses local processing if AWS not configured
client = get_aws_client()
client.scrape_college("MIT", "https://mit.edu")
client.search("What does Stanford look for in applicants?")
```

## Pipeline Optimizations

### 1. Rate Limiting
- Per-domain rate limits stored in DynamoDB
- SQS delay for backoff
- Respects robots.txt

### 2. Change Detection
- Content hashes stored in DynamoDB
- ETag/Last-Modified headers honored
- Skip unchanged pages

### 3. Chunking Strategy
- 512 token chunks with 50 token overlap
- Sentence-boundary aware splitting
- Batch embedding (25 chunks per request)

### 4. Vector Indexing
- HNSW algorithm for approximate nearest neighbor
- Keyword filters for hybrid search
- Optional LLM re-ranking

## Monitoring

Set up CloudWatch dashboards for:
- SQS queue depth
- Lambda duration/errors
- OpenSearch latency
- Bedrock token usage

```bash
# View logs
aws logs tail /aws/lambda/college-compass-scraper-dev --follow
```
