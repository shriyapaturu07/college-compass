"""
Embedding Lambda Function

Processes scraped content from S3, chunks it, generates embeddings
using Amazon Bedrock, and indexes to OpenSearch.

Trigger: SQS Queue (to_embed)
Output: Embeddings indexed to OpenSearch Serverless
"""
import os
import json
import boto3
import hashlib
from datetime import datetime
from typing import List, Dict, Tuple, Optional

# AWS clients
s3 = boto3.client('s3')
bedrock = boto3.client('bedrock-runtime')
dynamodb = boto3.resource('dynamodb')

# OpenSearch client (initialized lazily)
opensearch_client = None

# Environment variables
S3_BUCKET = os.environ.get('CONTENT_BUCKET', 'college-compass-content')
OPENSEARCH_ENDPOINT = os.environ.get('OPENSEARCH_ENDPOINT')
OPENSEARCH_INDEX = os.environ.get('OPENSEARCH_INDEX', 'college-insights')
URL_TABLE = os.environ.get('URL_TABLE_NAME', 'college-compass-urls')

# Embedding settings
EMBEDDING_MODEL = 'amazon.titan-embed-text-v2:0'
CHUNK_SIZE = 512  # tokens (approximately)
CHUNK_OVERLAP = 50  # tokens
MAX_BATCH_SIZE = 25  # Bedrock batch limit


def handler(event, context):
    """
    Lambda handler for embedding.
    Processes SQS messages containing documents to embed.
    """
    records = event.get('Records', [])
    results = {
        'processed': 0,
        'embedded': 0,
        'chunks_created': 0,
        'skipped': 0,
        'errors': 0,
    }
    
    # Batch documents for efficient embedding
    documents_to_embed = []
    
    for record in records:
        try:
            message = json.loads(record['body'])
            doc_id = message.get('doc_id')
            s3_key = message.get('s3_key')
            
            if not doc_id or not s3_key:
                results['skipped'] += 1
                continue
            
            # Load document from S3
            doc = load_document(s3_key)
            if not doc:
                results['errors'] += 1
                continue
            
            documents_to_embed.append({
                'doc_id': doc_id,
                's3_key': s3_key,
                'doc': doc,
                'message': message,
            })
            results['processed'] += 1
            
        except Exception as e:
            print(f"Error processing record: {e}")
            results['errors'] += 1
    
    # Process all documents
    for doc_data in documents_to_embed:
        try:
            embed_result = embed_document(doc_data['doc'], doc_data['message'])
            results['chunks_created'] += embed_result['chunks']
            results['embedded'] += 1
            
            # Update metadata
            update_embed_status(doc_data['doc']['url'], embed_result)
            
        except Exception as e:
            print(f"Error embedding document: {e}")
            results['errors'] += 1
    
    return {
        'statusCode': 200,
        'body': json.dumps(results)
    }


def load_document(s3_key: str) -> Optional[Dict]:
    """
    Load document from S3.
    """
    try:
        response = s3.get_object(Bucket=S3_BUCKET, Key=s3_key)
        content = response['Body'].read().decode('utf-8')
        return json.loads(content)
    except Exception as e:
        print(f"Error loading document from S3: {e}")
        return None


def embed_document(doc: Dict, metadata: Dict) -> Dict:
    """
    Chunk and embed a document.
    """
    text = doc.get('text', '')
    doc_id = doc.get('doc_id')
    
    if not text:
        return {'chunks': 0, 'success': False}
    
    # Create chunks
    chunks = create_chunks(text, doc.get('title', ''))
    
    if not chunks:
        return {'chunks': 0, 'success': False}
    
    # Generate embeddings in batches
    all_embeddings = []
    
    for i in range(0, len(chunks), MAX_BATCH_SIZE):
        batch = chunks[i:i + MAX_BATCH_SIZE]
        batch_texts = [c['text'] for c in batch]
        
        embeddings = generate_embeddings_batch(batch_texts)
        all_embeddings.extend(embeddings)
    
    # Prepare documents for indexing
    index_docs = []
    for i, (chunk, embedding) in enumerate(zip(chunks, all_embeddings)):
        chunk_id = f"{doc_id}#chunk_{i:03d}"
        
        index_doc = {
            'id': chunk_id,
            'doc_id': doc_id,
            'chunk_index': i,
            'url': doc.get('url', ''),
            'college_name': doc.get('college_name', metadata.get('college_name', '')),
            'domain': doc.get('domain', ''),
            'title': doc.get('title', ''),
            'page_type': doc.get('page_type', metadata.get('page_type', 'general')),
            'text': chunk['text'],
            'embedding': embedding,
            'crawl_time': doc.get('crawl_time', ''),
            'indexed_at': datetime.utcnow().isoformat(),
        }
        
        # Extract keywords for filtering
        index_doc['keywords'] = extract_keywords(chunk['text'])
        
        index_docs.append(index_doc)
    
    # Index to OpenSearch
    index_to_opensearch(index_docs)
    
    return {
        'chunks': len(chunks),
        'success': True,
        'doc_id': doc_id,
    }


def create_chunks(text: str, title: str = "") -> List[Dict]:
    """
    Split text into overlapping chunks.
    
    Uses approximate word-based chunking (4 chars ≈ 1 token).
    """
    # Approximate tokens (1 token ≈ 4 characters)
    char_chunk_size = CHUNK_SIZE * 4
    char_overlap = CHUNK_OVERLAP * 4
    
    # Prepend title to first chunk
    if title:
        text = f"{title}\n\n{text}"
    
    chunks = []
    start = 0
    
    while start < len(text):
        end = start + char_chunk_size
        
        # Try to break at sentence boundary
        if end < len(text):
            # Look for sentence end within last 20% of chunk
            search_start = end - int(char_chunk_size * 0.2)
            search_text = text[search_start:end]
            
            # Find last sentence boundary
            for sep in ['. ', '.\n', '! ', '!\n', '? ', '?\n']:
                last_sep = search_text.rfind(sep)
                if last_sep != -1:
                    end = search_start + last_sep + len(sep)
                    break
        
        chunk_text = text[start:end].strip()
        
        if chunk_text and len(chunk_text) > 50:  # Minimum chunk size
            chunks.append({
                'text': chunk_text,
                'start': start,
                'end': end,
            })
        
        # Move start with overlap
        start = end - char_overlap
        
        # Prevent infinite loop
        if start >= len(text) - 50:
            break
    
    return chunks


def generate_embeddings_batch(texts: List[str]) -> List[List[float]]:
    """
    Generate embeddings for a batch of texts using Bedrock.
    """
    embeddings = []
    
    for text in texts:
        try:
            # Bedrock Titan Embeddings
            response = bedrock.invoke_model(
                modelId=EMBEDDING_MODEL,
                body=json.dumps({
                    'inputText': text[:8000],  # Titan limit
                })
            )
            
            result = json.loads(response['body'].read())
            embedding = result.get('embedding', [])
            embeddings.append(embedding)
            
        except Exception as e:
            print(f"Bedrock embedding error: {e}")
            # Return zero vector on error
            embeddings.append([0.0] * 1024)  # Titan v2 dimension
    
    return embeddings


def extract_keywords(text: str) -> List[str]:
    """
    Extract keywords from text for filtering.
    """
    # Simple keyword extraction based on college-specific terms
    keyword_patterns = {
        'admission': ['admission', 'apply', 'application', 'requirements'],
        'academic': ['gpa', 'sat', 'act', 'test', 'scores', 'academic'],
        'extracurricular': ['extracurricular', 'activities', 'clubs', 'leadership'],
        'research': ['research', 'laboratory', 'undergraduate research'],
        'financial': ['financial', 'scholarship', 'tuition', 'aid'],
        'deadline': ['deadline', 'date', 'early', 'regular'],
    }
    
    text_lower = text.lower()
    found_keywords = []
    
    for category, patterns in keyword_patterns.items():
        if any(p in text_lower for p in patterns):
            found_keywords.append(category)
    
    return found_keywords


def index_to_opensearch(documents: List[Dict]):
    """
    Index documents to OpenSearch Serverless.
    """
    if not OPENSEARCH_ENDPOINT:
        print("Warning: OpenSearch endpoint not configured")
        # Fallback: save to S3
        save_embeddings_to_s3(documents)
        return
    
    try:
        from opensearchpy import OpenSearch, RequestsHttpConnection
        from requests_aws4auth import AWS4Auth
        
        # Get AWS credentials
        session = boto3.Session()
        credentials = session.get_credentials()
        region = os.environ.get('AWS_REGION', 'us-east-1')
        
        awsauth = AWS4Auth(
            credentials.access_key,
            credentials.secret_key,
            region,
            'aoss',  # OpenSearch Serverless
            session_token=credentials.token
        )
        
        # Create client
        client = OpenSearch(
            hosts=[{'host': OPENSEARCH_ENDPOINT, 'port': 443}],
            http_auth=awsauth,
            use_ssl=True,
            verify_certs=True,
            connection_class=RequestsHttpConnection,
        )
        
        # Bulk index
        bulk_body = []
        for doc in documents:
            bulk_body.append({'index': {'_index': OPENSEARCH_INDEX, '_id': doc['id']}})
            bulk_body.append(doc)
        
        if bulk_body:
            response = client.bulk(body=bulk_body)
            
            if response.get('errors'):
                print(f"Bulk index errors: {response}")
            else:
                print(f"Indexed {len(documents)} documents to OpenSearch")
                
    except ImportError:
        print("OpenSearch client not available, saving to S3")
        save_embeddings_to_s3(documents)
    except Exception as e:
        print(f"OpenSearch indexing error: {e}")
        save_embeddings_to_s3(documents)


def save_embeddings_to_s3(documents: List[Dict]):
    """
    Fallback: save embeddings to S3 if OpenSearch not available.
    """
    for doc in documents:
        try:
            key = f"embeddings/{doc['doc_id']}/{doc['id']}.json"
            s3.put_object(
                Bucket=S3_BUCKET,
                Key=key,
                Body=json.dumps(doc).encode('utf-8'),
                ContentType='application/json',
            )
        except Exception as e:
            print(f"Error saving embedding to S3: {e}")


def update_embed_status(url: str, result: Dict):
    """
    Update embedding status in DynamoDB.
    """
    try:
        table = dynamodb.Table(URL_TABLE)
        url_hash = hashlib.md5(url.encode()).hexdigest()
        
        table.update_item(
            Key={'url_hash': url_hash},
            UpdateExpression='SET embedded_at = :time, chunk_count = :chunks, embed_status = :status',
            ExpressionAttributeValues={
                ':time': datetime.utcnow().isoformat(),
                ':chunks': result.get('chunks', 0),
                ':status': 'embedded' if result.get('success') else 'embed_error',
            }
        )
    except Exception as e:
        print(f"Error updating embed status: {e}")
