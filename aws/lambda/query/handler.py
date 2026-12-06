"""
Query Lambda Function

Handles semantic search queries against the indexed college insights.
Supports vector search + keyword filtering + re-ranking.

Trigger: API Gateway
Output: Relevant college insights
"""
import os
import json
import boto3
from datetime import datetime
from typing import List, Dict, Optional

# AWS clients
bedrock = boto3.client('bedrock-runtime')

# Environment variables
OPENSEARCH_ENDPOINT = os.environ.get('OPENSEARCH_ENDPOINT')
OPENSEARCH_INDEX = os.environ.get('OPENSEARCH_INDEX', 'college-insights')
EMBEDDING_MODEL = 'amazon.titan-embed-text-v2:0'


def handler(event, context):
    """
    Lambda handler for query API.
    
    Supports:
    - Semantic search (vector similarity)
    - Keyword filtering (college, page_type, etc.)
    - Hybrid search (semantic + keyword)
    """
    # Parse request
    if isinstance(event.get('body'), str):
        body = json.loads(event.get('body', '{}'))
    else:
        body = event.get('body', {}) or event
    
    query = body.get('query', '')
    college_name = body.get('college_name')
    page_type = body.get('page_type')
    top_k = body.get('top_k', 10)
    include_text = body.get('include_text', True)
    
    if not query:
        return {
            'statusCode': 400,
            'body': json.dumps({'error': 'Query is required'})
        }
    
    try:
        # Generate query embedding
        query_embedding = generate_embedding(query)
        
        # Search OpenSearch
        results = vector_search(
            query_embedding=query_embedding,
            query_text=query,
            college_name=college_name,
            page_type=page_type,
            top_k=top_k,
        )
        
        # Format results
        formatted_results = format_results(results, include_text)
        
        # Optional: Re-rank with LLM
        if body.get('rerank', False) and len(formatted_results) > 0:
            formatted_results = rerank_results(query, formatted_results[:20])
        
        return {
            'statusCode': 200,
            'headers': {
                'Content-Type': 'application/json',
                'Access-Control-Allow-Origin': '*',
            },
            'body': json.dumps({
                'query': query,
                'results': formatted_results,
                'total': len(formatted_results),
                'filters': {
                    'college_name': college_name,
                    'page_type': page_type,
                }
            })
        }
        
    except Exception as e:
        print(f"Query error: {e}")
        return {
            'statusCode': 500,
            'body': json.dumps({'error': str(e)})
        }


def generate_embedding(text: str) -> List[float]:
    """
    Generate embedding for query text using Bedrock.
    """
    try:
        response = bedrock.invoke_model(
            modelId=EMBEDDING_MODEL,
            body=json.dumps({'inputText': text[:8000]})
        )
        
        result = json.loads(response['body'].read())
        return result.get('embedding', [])
        
    except Exception as e:
        print(f"Embedding error: {e}")
        raise


def vector_search(
    query_embedding: List[float],
    query_text: str,
    college_name: Optional[str] = None,
    page_type: Optional[str] = None,
    top_k: int = 10,
) -> List[Dict]:
    """
    Perform vector search on OpenSearch.
    """
    if not OPENSEARCH_ENDPOINT:
        print("Warning: OpenSearch not configured, using S3 fallback")
        return search_s3_fallback(query_embedding, top_k)
    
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
            'aoss',
            session_token=credentials.token
        )
        
        client = OpenSearch(
            hosts=[{'host': OPENSEARCH_ENDPOINT, 'port': 443}],
            http_auth=awsauth,
            use_ssl=True,
            verify_certs=True,
            connection_class=RequestsHttpConnection,
        )
        
        # Build query
        query_body = build_search_query(
            query_embedding=query_embedding,
            query_text=query_text,
            college_name=college_name,
            page_type=page_type,
            top_k=top_k,
        )
        
        # Execute search
        response = client.search(
            index=OPENSEARCH_INDEX,
            body=query_body,
        )
        
        return response.get('hits', {}).get('hits', [])
        
    except ImportError:
        print("OpenSearch client not available")
        return []
    except Exception as e:
        print(f"OpenSearch search error: {e}")
        return []


def build_search_query(
    query_embedding: List[float],
    query_text: str,
    college_name: Optional[str],
    page_type: Optional[str],
    top_k: int,
) -> Dict:
    """
    Build OpenSearch query with vector search and filters.
    """
    # Base k-NN query
    knn_query = {
        'knn': {
            'embedding': {
                'vector': query_embedding,
                'k': top_k * 2,  # Get more for filtering
            }
        }
    }
    
    # Build filters
    filters = []
    
    if college_name:
        filters.append({
            'match': {'college_name': college_name}
        })
    
    if page_type:
        filters.append({
            'term': {'page_type': page_type}
        })
    
    # Combine k-NN with filters
    if filters:
        query_body = {
            'size': top_k,
            'query': {
                'bool': {
                    'must': [knn_query],
                    'filter': filters,
                }
            },
            '_source': {
                'excludes': ['embedding']  # Don't return large vectors
            }
        }
    else:
        query_body = {
            'size': top_k,
            'query': knn_query,
            '_source': {
                'excludes': ['embedding']
            }
        }
    
    # Add keyword boost for hybrid search
    query_body['query'] = {
        'bool': {
            'should': [
                knn_query,
                {
                    'multi_match': {
                        'query': query_text,
                        'fields': ['text^1', 'title^2', 'college_name^3'],
                        'boost': 0.3,
                    }
                }
            ],
            'filter': filters if filters else [],
        }
    }
    
    return query_body


def format_results(hits: List[Dict], include_text: bool = True) -> List[Dict]:
    """
    Format search results for API response.
    """
    results = []
    
    for hit in hits:
        source = hit.get('_source', {})
        
        result = {
            'id': hit.get('_id', ''),
            'score': hit.get('_score', 0),
            'college_name': source.get('college_name', ''),
            'title': source.get('title', ''),
            'url': source.get('url', ''),
            'page_type': source.get('page_type', ''),
            'domain': source.get('domain', ''),
            'crawl_time': source.get('crawl_time', ''),
            'keywords': source.get('keywords', []),
        }
        
        if include_text:
            result['text'] = source.get('text', '')[:1000]  # Limit text size
        
        results.append(result)
    
    return results


def rerank_results(query: str, results: List[Dict]) -> List[Dict]:
    """
    Re-rank results using Bedrock LLM for relevance.
    """
    if len(results) <= 1:
        return results
    
    try:
        # Build prompt for ranking
        prompt = f"""Given the query: "{query}"

Rank these college information snippets by relevance (most relevant first).
Return only the indices in order, comma-separated.

Snippets:
"""
        for i, r in enumerate(results[:10]):
            snippet = r.get('text', '')[:200]
            prompt += f"\n{i}. [{r.get('college_name', '')}] {snippet}..."
        
        prompt += "\n\nRanking (indices only, comma-separated):"
        
        # Call Bedrock Claude for ranking
        response = bedrock.invoke_model(
            modelId='anthropic.claude-3-haiku-20240307-v1:0',
            body=json.dumps({
                'anthropic_version': 'bedrock-2023-05-31',
                'max_tokens': 100,
                'messages': [{'role': 'user', 'content': prompt}],
                'temperature': 0,
            })
        )
        
        result = json.loads(response['body'].read())
        ranking_text = result['content'][0]['text'].strip()
        
        # Parse ranking
        indices = [int(i.strip()) for i in ranking_text.split(',') if i.strip().isdigit()]
        
        # Reorder results
        reranked = []
        for idx in indices:
            if 0 <= idx < len(results):
                reranked.append(results[idx])
        
        # Add any missed results
        for r in results:
            if r not in reranked:
                reranked.append(r)
        
        return reranked
        
    except Exception as e:
        print(f"Rerank error: {e}")
        return results


def search_s3_fallback(query_embedding: List[float], top_k: int) -> List[Dict]:
    """
    Fallback search using S3-stored embeddings.
    Simple cosine similarity search.
    """
    # This is a simplified fallback - in production, use a proper vector DB
    import numpy as np
    
    s3 = boto3.client('s3')
    bucket = os.environ.get('CONTENT_BUCKET', 'college-compass-content')
    
    try:
        # List embedding files
        response = s3.list_objects_v2(
            Bucket=bucket,
            Prefix='embeddings/',
            MaxKeys=1000,
        )
        
        results = []
        query_vec = np.array(query_embedding)
        query_norm = np.linalg.norm(query_vec)
        
        for obj in response.get('Contents', []):
            try:
                # Load embedding
                doc_response = s3.get_object(Bucket=bucket, Key=obj['Key'])
                doc = json.loads(doc_response['Body'].read())
                
                # Calculate cosine similarity
                doc_vec = np.array(doc.get('embedding', []))
                if len(doc_vec) == len(query_vec):
                    similarity = np.dot(query_vec, doc_vec) / (query_norm * np.linalg.norm(doc_vec))
                    
                    results.append({
                        '_id': doc.get('id', ''),
                        '_score': float(similarity),
                        '_source': doc,
                    })
            except:
                continue
        
        # Sort by score and return top k
        results.sort(key=lambda x: x['_score'], reverse=True)
        return results[:top_k]
        
    except Exception as e:
        print(f"S3 fallback search error: {e}")
        return []


# Additional endpoints

def get_college_insights(event, context):
    """
    Get all insights for a specific college.
    """
    college_name = event.get('pathParameters', {}).get('college_name', '')
    
    if not college_name:
        return {
            'statusCode': 400,
            'body': json.dumps({'error': 'College name required'})
        }
    
    # Search for all chunks from this college
    results = vector_search(
        query_embedding=[0] * 1024,  # Dummy embedding
        query_text=college_name,
        college_name=college_name,
        top_k=50,
    )
    
    # Group by page type
    insights = {}
    for hit in results:
        source = hit.get('_source', {})
        page_type = source.get('page_type', 'general')
        
        if page_type not in insights:
            insights[page_type] = []
        
        insights[page_type].append({
            'title': source.get('title', ''),
            'text': source.get('text', ''),
            'url': source.get('url', ''),
        })
    
    return {
        'statusCode': 200,
        'headers': {'Content-Type': 'application/json'},
        'body': json.dumps({
            'college_name': college_name,
            'insights': insights,
        })
    }
