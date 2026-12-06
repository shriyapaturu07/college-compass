"""
URL Discovery Lambda Function

Searches for college admission URLs using SerpAPI/Google Search
and queues them for scraping.

Trigger: EventBridge (scheduled) or API Gateway
Output: URLs written to SQS queue + DynamoDB
"""
import os
import json
import boto3
import hashlib
import requests
from datetime import datetime, timedelta
from urllib.parse import urlparse, urljoin
from typing import List, Dict, Optional

# AWS clients
sqs = boto3.client('sqs')
dynamodb = boto3.resource('dynamodb')

# Environment variables
QUEUE_URL = os.environ.get('CRAWL_QUEUE_URL')
URL_TABLE = os.environ.get('URL_TABLE_NAME', 'college-compass-urls')
SERPAPI_KEY = os.environ.get('SERPAPI_KEY')

# URL patterns we're looking for
ADMISSION_URL_PATTERNS = [
    '/admission', '/admissions', '/apply', '/undergraduate-admission',
    '/freshman', '/first-year', '/prospective-students',
    '/student-life', '/campus-life', '/clubs', '/organizations',
    '/research', '/academics', '/financial-aid'
]


def handler(event, context):
    """
    Lambda handler for URL discovery.
    
    Event can contain:
    - college_names: List of colleges to search for
    - refresh: Boolean to force refresh of existing URLs
    """
    college_names = event.get('college_names', [])
    refresh = event.get('refresh', False)
    
    if not college_names:
        # Default: get colleges from DynamoDB that need URL discovery
        college_names = get_colleges_needing_urls()
    
    discovered_urls = []
    
    for college_name in college_names:
        urls = discover_urls_for_college(college_name, refresh)
        discovered_urls.extend(urls)
    
    # Queue URLs for scraping
    queued_count = queue_urls_for_scraping(discovered_urls)
    
    return {
        'statusCode': 200,
        'body': json.dumps({
            'colleges_processed': len(college_names),
            'urls_discovered': len(discovered_urls),
            'urls_queued': queued_count
        })
    }


def discover_urls_for_college(college_name: str, refresh: bool = False) -> List[Dict]:
    """
    Discover admission-related URLs for a college.
    """
    urls = []
    
    # Search queries to find relevant pages
    search_queries = [
        f"{college_name} undergraduate admissions requirements",
        f"{college_name} what we look for applicants",
        f"{college_name} student clubs organizations",
        f"{college_name} extracurricular activities",
        f"{college_name} application deadlines 2025 2026",
        f"{college_name} freshman profile class statistics",
    ]
    
    for query in search_queries:
        search_results = search_google(query, num_results=5)
        
        for result in search_results:
            url = result.get('link', '')
            
            # Filter to only relevant URLs
            if is_relevant_url(url, college_name):
                url_data = {
                    'url': normalize_url(url),
                    'college_name': college_name,
                    'source': 'serpapi',
                    'query': query,
                    'title': result.get('title', ''),
                    'snippet': result.get('snippet', ''),
                    'discovered_at': datetime.utcnow().isoformat(),
                    'priority': calculate_priority(url, result),
                }
                
                # Check if we should add this URL
                if refresh or not url_exists_in_db(url_data['url']):
                    urls.append(url_data)
                    save_url_to_db(url_data)
    
    return urls


def search_google(query: str, num_results: int = 10) -> List[Dict]:
    """
    Search Google via SerpAPI.
    """
    if not SERPAPI_KEY:
        print("Warning: SERPAPI_KEY not set, using fallback")
        return []
    
    try:
        params = {
            'q': query,
            'api_key': SERPAPI_KEY,
            'num': num_results,
            'engine': 'google',
        }
        
        response = requests.get(
            'https://serpapi.com/search',
            params=params,
            timeout=30
        )
        response.raise_for_status()
        data = response.json()
        
        results = []
        for result in data.get('organic_results', [])[:num_results]:
            results.append({
                'title': result.get('title', ''),
                'link': result.get('link', ''),
                'snippet': result.get('snippet', ''),
            })
        
        # Also include knowledge graph if available
        if 'knowledge_graph' in data:
            kg = data['knowledge_graph']
            if kg.get('website'):
                results.append({
                    'title': f"Official: {kg.get('title', '')}",
                    'link': kg['website'],
                    'snippet': kg.get('description', ''),
                })
        
        return results
        
    except Exception as e:
        print(f"SerpAPI error: {e}")
        return []


def is_relevant_url(url: str, college_name: str) -> bool:
    """
    Check if URL is relevant for college admission scraping.
    """
    if not url:
        return False
    
    url_lower = url.lower()
    
    # Skip non-relevant domains
    skip_domains = [
        'wikipedia.org', 'facebook.com', 'twitter.com', 'linkedin.com',
        'youtube.com', 'instagram.com', 'reddit.com', 'quora.com',
        'niche.com', 'usnews.com', 'collegeboard.org', 'commonapp.org'
    ]
    
    for domain in skip_domains:
        if domain in url_lower:
            return False
    
    # Check for relevant URL patterns
    has_relevant_pattern = any(
        pattern in url_lower 
        for pattern in ADMISSION_URL_PATTERNS
    )
    
    # Check if it's likely the official college site
    college_words = college_name.lower().split()
    is_official = any(word in url_lower for word in college_words if len(word) > 3)
    
    return has_relevant_pattern or (is_official and '.edu' in url_lower)


def normalize_url(url: str) -> str:
    """
    Normalize URL to avoid duplicates.
    """
    parsed = urlparse(url)
    
    # Remove tracking parameters
    clean_path = parsed.path.rstrip('/')
    
    # Reconstruct clean URL
    normalized = f"{parsed.scheme}://{parsed.netloc}{clean_path}"
    
    return normalized


def calculate_priority(url: str, result: Dict) -> int:
    """
    Calculate crawl priority (1 = highest).
    """
    url_lower = url.lower()
    
    # Highest priority: admission pages
    if any(p in url_lower for p in ['/admission', '/apply', '/freshman']):
        return 1
    
    # High priority: what they look for
    if 'what-we-look' in url_lower or 'selection' in url_lower:
        return 1
    
    # Medium priority: student life, clubs
    if any(p in url_lower for p in ['/student-life', '/clubs', '/organizations']):
        return 2
    
    # Lower priority: general pages
    return 3


def url_exists_in_db(url: str) -> bool:
    """
    Check if URL already exists in DynamoDB.
    """
    try:
        table = dynamodb.Table(URL_TABLE)
        url_hash = hashlib.md5(url.encode()).hexdigest()
        
        response = table.get_item(Key={'url_hash': url_hash})
        return 'Item' in response
    except Exception as e:
        print(f"DynamoDB error: {e}")
        return False


def save_url_to_db(url_data: Dict):
    """
    Save URL to DynamoDB.
    """
    try:
        table = dynamodb.Table(URL_TABLE)
        
        item = {
            'url_hash': hashlib.md5(url_data['url'].encode()).hexdigest(),
            'url': url_data['url'],
            'college_name': url_data['college_name'],
            'source': url_data['source'],
            'title': url_data.get('title', ''),
            'priority': url_data.get('priority', 3),
            'discovered_at': url_data['discovered_at'],
            'status': 'pending',
            'last_crawled_at': None,
            'content_hash': None,
        }
        
        table.put_item(Item=item)
        
    except Exception as e:
        print(f"Error saving URL to DynamoDB: {e}")


def queue_urls_for_scraping(urls: List[Dict]) -> int:
    """
    Add URLs to SQS queue for scraping.
    """
    if not QUEUE_URL:
        print("Warning: CRAWL_QUEUE_URL not set")
        return 0
    
    queued = 0
    
    # Sort by priority
    urls.sort(key=lambda x: x.get('priority', 3))
    
    for url_data in urls:
        try:
            message = {
                'url': url_data['url'],
                'college_name': url_data['college_name'],
                'priority': url_data.get('priority', 3),
                'discovered_at': url_data['discovered_at'],
            }
            
            # Add delay for lower priority items
            delay_seconds = (url_data.get('priority', 1) - 1) * 60
            
            sqs.send_message(
                QueueUrl=QUEUE_URL,
                MessageBody=json.dumps(message),
                DelaySeconds=min(delay_seconds, 900),  # Max 15 min delay
                MessageAttributes={
                    'college_name': {
                        'StringValue': url_data['college_name'],
                        'DataType': 'String'
                    },
                    'priority': {
                        'StringValue': str(url_data.get('priority', 3)),
                        'DataType': 'Number'
                    }
                }
            )
            queued += 1
            
        except Exception as e:
            print(f"Error queueing URL: {e}")
    
    return queued


def get_colleges_needing_urls() -> List[str]:
    """
    Get list of colleges that need URL discovery.
    """
    # This would query your colleges table for ones without recent URLs
    # For now, return a default list
    return [
        "Massachusetts Institute of Technology",
        "Stanford University",
        "Harvard University",
        "Yale University",
        "Princeton University",
    ]
