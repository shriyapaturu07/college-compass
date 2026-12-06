"""
OpenSearch Serverless Setup Script

Creates and configures an OpenSearch Serverless collection with k-NN
index for college insights vector search.

Usage:
    python setup_opensearch.py --create-collection
    python setup_opensearch.py --create-index
    python setup_opensearch.py --test
"""
import os
import sys
import json
import time
import argparse
from typing import Optional

import boto3
from dotenv import load_dotenv

load_dotenv()

# Configuration
REGION = os.getenv('AWS_REGION', 'us-east-1')
COLLECTION_NAME = os.getenv('OPENSEARCH_COLLECTION_NAME', 'college-compass')
INDEX_NAME = 'college-insights'
EMBEDDING_DIM = 1024  # Titan v2 dimension


def create_serverless_collection():
    """
    Create an OpenSearch Serverless collection with vector search capability.
    """
    client = boto3.client('opensearchserverless', region_name=REGION)
    account_id = boto3.client('sts').get_caller_identity()['Account']
    
    print(f"🚀 Creating OpenSearch Serverless collection: {COLLECTION_NAME}")
    
    # 1. Create encryption policy
    print("  Creating encryption policy...")
    try:
        encryption_policy = {
            "Rules": [
                {
                    "ResourceType": "collection",
                    "Resource": [f"collection/{COLLECTION_NAME}"]
                }
            ],
            "AWSOwnedKey": True
        }
        
        client.create_security_policy(
            name=f"{COLLECTION_NAME}-encryption",
            type='encryption',
            policy=json.dumps(encryption_policy),
            description="Encryption policy for College Compass"
        )
        print("  ✓ Encryption policy created")
    except client.exceptions.ConflictException:
        print("  ⚠ Encryption policy already exists")
    
    # 2. Create network policy (public access for simplicity)
    print("  Creating network policy...")
    try:
        network_policy = [
            {
                "Rules": [
                    {
                        "ResourceType": "collection",
                        "Resource": [f"collection/{COLLECTION_NAME}"]
                    },
                    {
                        "ResourceType": "dashboard",
                        "Resource": [f"collection/{COLLECTION_NAME}"]
                    }
                ],
                "AllowFromPublic": True
            }
        ]
        
        client.create_security_policy(
            name=f"{COLLECTION_NAME}-network",
            type='network',
            policy=json.dumps(network_policy),
            description="Network policy for College Compass"
        )
        print("  ✓ Network policy created")
    except client.exceptions.ConflictException:
        print("  ⚠ Network policy already exists")
    
    # 3. Create data access policy
    print("  Creating data access policy...")
    try:
        # Get current IAM user/role
        iam = boto3.client('iam')
        
        data_access_policy = [
            {
                "Rules": [
                    {
                        "ResourceType": "index",
                        "Resource": [f"index/{COLLECTION_NAME}/*"],
                        "Permission": [
                            "aoss:CreateIndex",
                            "aoss:DeleteIndex",
                            "aoss:UpdateIndex",
                            "aoss:DescribeIndex",
                            "aoss:ReadDocument",
                            "aoss:WriteDocument"
                        ]
                    },
                    {
                        "ResourceType": "collection",
                        "Resource": [f"collection/{COLLECTION_NAME}"],
                        "Permission": [
                            "aoss:CreateCollectionItems",
                            "aoss:DeleteCollectionItems",
                            "aoss:UpdateCollectionItems",
                            "aoss:DescribeCollectionItems"
                        ]
                    }
                ],
                "Principal": [
                    f"arn:aws:iam::{account_id}:root"
                ]
            }
        ]
        
        client.create_access_policy(
            name=f"{COLLECTION_NAME}-data-access",
            type='data',
            policy=json.dumps(data_access_policy),
            description="Data access policy for College Compass"
        )
        print("  ✓ Data access policy created")
    except client.exceptions.ConflictException:
        print("  ⚠ Data access policy already exists")
    
    # 4. Create the collection
    print("  Creating collection...")
    try:
        response = client.create_collection(
            name=COLLECTION_NAME,
            type='VECTORSEARCH',
            description="College Compass vector search collection"
        )
        
        collection_id = response['createCollectionDetail']['id']
        print(f"  ✓ Collection created: {collection_id}")
        
        # Wait for collection to be active
        print("  Waiting for collection to become active...")
        while True:
            status_response = client.batch_get_collection(ids=[collection_id])
            collection = status_response['collectionDetails'][0]
            status = collection['status']
            
            if status == 'ACTIVE':
                endpoint = collection['collectionEndpoint']
                print(f"  ✓ Collection active!")
                print(f"\n📍 OpenSearch Endpoint: {endpoint}")
                print(f"\n💡 Add this to your .env file:")
                print(f"   AWS_OPENSEARCH_ENDPOINT={endpoint.replace('https://', '')}")
                return endpoint
            elif status == 'FAILED':
                print(f"  ✗ Collection creation failed")
                return None
            else:
                print(f"    Status: {status}...")
                time.sleep(30)
                
    except client.exceptions.ConflictException:
        print("  ⚠ Collection already exists, fetching endpoint...")
        response = client.batch_get_collection(names=[COLLECTION_NAME])
        if response['collectionDetails']:
            endpoint = response['collectionDetails'][0]['collectionEndpoint']
            print(f"\n📍 OpenSearch Endpoint: {endpoint}")
            return endpoint
        return None


def create_index(endpoint: str):
    """
    Create k-NN index for college insights.
    """
    print(f"\n📊 Creating index: {INDEX_NAME}")
    
    try:
        from opensearchpy import OpenSearch, RequestsHttpConnection
        from requests_aws4auth import AWS4Auth
        
        session = boto3.Session()
        credentials = session.get_credentials()
        
        awsauth = AWS4Auth(
            credentials.access_key,
            credentials.secret_key,
            REGION,
            'aoss',
            session_token=credentials.token
        )
        
        # Remove https:// from endpoint if present
        host = endpoint.replace('https://', '').replace('http://', '')
        
        client = OpenSearch(
            hosts=[{'host': host, 'port': 443}],
            http_auth=awsauth,
            use_ssl=True,
            verify_certs=True,
            connection_class=RequestsHttpConnection,
        )
        
        # Index mapping with k-NN
        index_body = {
            "settings": {
                "index": {
                    "knn": True,
                    "knn.algo_param.ef_search": 512
                }
            },
            "mappings": {
                "properties": {
                    "id": {"type": "keyword"},
                    "doc_id": {"type": "keyword"},
                    "chunk_index": {"type": "integer"},
                    "url": {"type": "keyword"},
                    "college_name": {
                        "type": "text",
                        "fields": {
                            "keyword": {"type": "keyword"}
                        }
                    },
                    "domain": {"type": "keyword"},
                    "title": {"type": "text"},
                    "page_type": {"type": "keyword"},
                    "text": {"type": "text"},
                    "embedding": {
                        "type": "knn_vector",
                        "dimension": EMBEDDING_DIM,
                        "method": {
                            "name": "hnsw",
                            "space_type": "cosinesimil",
                            "engine": "nmslib",
                            "parameters": {
                                "ef_construction": 512,
                                "m": 16
                            }
                        }
                    },
                    "crawl_time": {"type": "date"},
                    "indexed_at": {"type": "date"},
                    "keywords": {"type": "keyword"}
                }
            }
        }
        
        # Create index
        if client.indices.exists(index=INDEX_NAME):
            print(f"  ⚠ Index {INDEX_NAME} already exists")
            # Optionally delete and recreate
            # client.indices.delete(index=INDEX_NAME)
        else:
            client.indices.create(index=INDEX_NAME, body=index_body)
            print(f"  ✓ Index {INDEX_NAME} created")
        
        return True
        
    except ImportError:
        print("  ✗ Error: opensearch-py and requests-aws4auth required")
        print("    pip install opensearch-py requests-aws4auth")
        return False
    except Exception as e:
        print(f"  ✗ Error creating index: {e}")
        return False


def test_connection(endpoint: str):
    """
    Test OpenSearch connection and basic operations.
    """
    print(f"\n🧪 Testing OpenSearch connection...")
    
    try:
        from opensearchpy import OpenSearch, RequestsHttpConnection
        from requests_aws4auth import AWS4Auth
        
        session = boto3.Session()
        credentials = session.get_credentials()
        
        awsauth = AWS4Auth(
            credentials.access_key,
            credentials.secret_key,
            REGION,
            'aoss',
            session_token=credentials.token
        )
        
        host = endpoint.replace('https://', '').replace('http://', '')
        
        client = OpenSearch(
            hosts=[{'host': host, 'port': 443}],
            http_auth=awsauth,
            use_ssl=True,
            verify_certs=True,
            connection_class=RequestsHttpConnection,
        )
        
        # Test 1: Check cluster health
        print("  Testing cluster info...")
        info = client.info()
        print(f"    ✓ Cluster: {info.get('cluster_name', 'N/A')}")
        
        # Test 2: List indices
        print("  Checking indices...")
        indices = client.cat.indices(format='json')
        print(f"    ✓ Found {len(indices)} indices")
        
        # Test 3: Index a test document
        print("  Testing document indexing...")
        test_doc = {
            "id": "test-001",
            "doc_id": "test",
            "college_name": "Test University",
            "title": "Test Document",
            "text": "This is a test document for OpenSearch.",
            "embedding": [0.1] * EMBEDDING_DIM,
            "page_type": "test",
            "indexed_at": "2024-01-01T00:00:00Z",
        }
        
        response = client.index(
            index=INDEX_NAME,
            id="test-001",
            body=test_doc,
        )
        print(f"    ✓ Test document indexed: {response.get('result')}")
        
        # Test 4: Vector search
        print("  Testing k-NN search...")
        query_body = {
            "size": 5,
            "query": {
                "knn": {
                    "embedding": {
                        "vector": [0.1] * EMBEDDING_DIM,
                        "k": 5
                    }
                }
            }
        }
        
        search_response = client.search(index=INDEX_NAME, body=query_body)
        hits = search_response.get('hits', {}).get('total', {}).get('value', 0)
        print(f"    ✓ Search returned {hits} hits")
        
        # Cleanup test document
        client.delete(index=INDEX_NAME, id="test-001")
        print("    ✓ Test document cleaned up")
        
        print("\n✅ All tests passed! OpenSearch is ready.")
        return True
        
    except Exception as e:
        print(f"  ✗ Test failed: {e}")
        return False


def main():
    parser = argparse.ArgumentParser(description='Setup OpenSearch Serverless')
    parser.add_argument('--create-collection', action='store_true',
                        help='Create OpenSearch Serverless collection')
    parser.add_argument('--create-index', action='store_true',
                        help='Create k-NN index')
    parser.add_argument('--test', action='store_true',
                        help='Test OpenSearch connection')
    parser.add_argument('--endpoint', type=str,
                        help='OpenSearch endpoint (required for --create-index and --test)')
    parser.add_argument('--all', action='store_true',
                        help='Run all setup steps')
    
    args = parser.parse_args()
    
    if not any([args.create_collection, args.create_index, args.test, args.all]):
        parser.print_help()
        return
    
    endpoint = args.endpoint or os.getenv('AWS_OPENSEARCH_ENDPOINT')
    
    if args.all or args.create_collection:
        endpoint = create_serverless_collection()
        if not endpoint:
            print("Failed to create collection")
            return
    
    if args.all or args.create_index:
        if not endpoint:
            print("Error: --endpoint required for --create-index")
            return
        create_index(endpoint)
    
    if args.all or args.test:
        if not endpoint:
            print("Error: --endpoint required for --test")
            return
        test_connection(endpoint)


if __name__ == '__main__':
    main()
