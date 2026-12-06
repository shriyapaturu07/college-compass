"""
Scraper Lambda Function

Processes URLs from SQS queue, scrapes content, and stores in S3.
Implements rate limiting per domain and content change detection.

Trigger: SQS Queue (urls_to_crawl)
Output: Raw HTML + cleaned text to S3, metadata to DynamoDB
"""
import os
import re
import json
import boto3
import hashlib
import requests
from datetime import datetime, timedelta
from urllib.parse import urlparse
from typing import Dict, Optional, Tuple
from bs4 import BeautifulSoup

# AWS clients
s3 = boto3.client('s3')
dynamodb = boto3.resource('dynamodb')
sqs = boto3.client('sqs')

# Environment variables
S3_BUCKET = os.environ.get('CONTENT_BUCKET', 'college-compass-content')
URL_TABLE = os.environ.get('URL_TABLE_NAME', 'college-compass-urls')
DOMAIN_TABLE = os.environ.get('DOMAIN_TABLE_NAME', 'college-compass-domains')
EMBED_QUEUE_URL = os.environ.get('EMBED_QUEUE_URL')

# Rate limiting: seconds between requests to same domain
DOMAIN_RATE_LIMIT = 2.0

# Request settings
REQUEST_TIMEOUT = 15
USER_AGENT = 'CollegeCompassBot/1.0 (+https://github.com/your-repo; educational research)'


def handler(event, context):
    """
    Lambda handler for scraping.
    Processes SQS messages containing URLs to scrape.
    """
    records = event.get('Records', [])
    results = {
        'processed': 0,
        'scraped': 0,
        'skipped': 0,
        'errors': 0,
        'rate_limited': 0,
    }
    
    for record in records:
        try:
            message = json.loads(record['body'])
            url = message.get('url')
            college_name = message.get('college_name', 'Unknown')
            
            if not url:
                results['skipped'] += 1
                continue
            
            # Check domain rate limit
            domain = urlparse(url).netloc
            if not can_crawl_domain(domain):
                # Re-queue with delay
                requeue_url(message, delay_seconds=int(DOMAIN_RATE_LIMIT * 2))
                results['rate_limited'] += 1
                continue
            
            # Check robots.txt (simplified)
            if not is_allowed_by_robots(url):
                results['skipped'] += 1
                update_url_status(url, 'robots_blocked')
                continue
            
            # Scrape the page
            scrape_result = scrape_page(url, college_name)
            
            if scrape_result['success']:
                results['scraped'] += 1
                
                # Queue for embedding if content changed
                if scrape_result.get('content_changed', True):
                    queue_for_embedding(scrape_result)
            else:
                results['errors'] += 1
            
            results['processed'] += 1
            
            # Update domain rate limit
            update_domain_rate_limit(domain)
            
        except Exception as e:
            print(f"Error processing record: {e}")
            results['errors'] += 1
    
    return {
        'statusCode': 200,
        'body': json.dumps(results)
    }


def scrape_page(url: str, college_name: str) -> Dict:
    """
    Scrape a single page and store the content.
    """
    result = {
        'success': False,
        'url': url,
        'college_name': college_name,
        'content_changed': False,
    }
    
    try:
        # Fetch the page
        headers = {
            'User-Agent': USER_AGENT,
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.5',
            'Accept-Encoding': 'gzip, deflate',
            'Connection': 'keep-alive',
        }
        
        # Check for cached version (ETag/Last-Modified)
        cached_headers = get_cached_headers(url)
        if cached_headers:
            if cached_headers.get('etag'):
                headers['If-None-Match'] = cached_headers['etag']
            if cached_headers.get('last_modified'):
                headers['If-Modified-Since'] = cached_headers['last_modified']
        
        response = requests.get(url, headers=headers, timeout=REQUEST_TIMEOUT)
        
        # Handle 304 Not Modified
        if response.status_code == 304:
            result['success'] = True
            result['content_changed'] = False
            update_url_status(url, 'unchanged')
            return result
        
        response.raise_for_status()
        
        # Parse HTML
        soup = BeautifulSoup(response.text, 'html.parser')
        
        # Extract content
        raw_html = response.text
        cleaned_data = extract_clean_content(soup, url)
        
        # Calculate content hash
        content_hash = hashlib.sha256(cleaned_data['text'].encode()).hexdigest()
        
        # Check if content changed
        previous_hash = get_previous_content_hash(url)
        content_changed = (previous_hash != content_hash)
        
        # Generate document ID
        doc_id = hashlib.md5(url.encode()).hexdigest()
        run_date = datetime.utcnow().strftime('%Y-%m-%d')
        
        # Store raw HTML
        raw_key = f"raw/html/{run_date}/{doc_id}.html"
        s3.put_object(
            Bucket=S3_BUCKET,
            Key=raw_key,
            Body=raw_html.encode('utf-8'),
            ContentType='text/html',
            Metadata={
                'url': url,
                'college_name': college_name,
                'crawl_time': datetime.utcnow().isoformat(),
            }
        )
        
        # Store cleaned content
        clean_doc = {
            'doc_id': doc_id,
            'url': url,
            'college_name': college_name,
            'domain': urlparse(url).netloc,
            'title': cleaned_data['title'],
            'text': cleaned_data['text'],
            'page_type': cleaned_data['page_type'],
            'crawl_time': datetime.utcnow().isoformat(),
            'content_hash': content_hash,
            'word_count': len(cleaned_data['text'].split()),
            'links': cleaned_data.get('links', [])[:50],
        }
        
        clean_key = f"clean/text/{run_date}/{doc_id}.json"
        s3.put_object(
            Bucket=S3_BUCKET,
            Key=clean_key,
            Body=json.dumps(clean_doc).encode('utf-8'),
            ContentType='application/json',
        )
        
        # Update metadata in DynamoDB
        update_url_metadata(url, {
            'status': 'scraped',
            'last_crawled_at': datetime.utcnow().isoformat(),
            'content_hash': content_hash,
            'doc_id': doc_id,
            's3_raw_key': raw_key,
            's3_clean_key': clean_key,
            'word_count': clean_doc['word_count'],
            'page_type': cleaned_data['page_type'],
            'etag': response.headers.get('ETag'),
            'last_modified': response.headers.get('Last-Modified'),
        })
        
        result['success'] = True
        result['content_changed'] = content_changed
        result['doc_id'] = doc_id
        result['s3_key'] = clean_key
        result['page_type'] = cleaned_data['page_type']
        result['word_count'] = clean_doc['word_count']
        
    except requests.exceptions.HTTPError as e:
        status_code = e.response.status_code if e.response else 0
        update_url_status(url, f'http_error_{status_code}')
        print(f"HTTP error for {url}: {e}")
        
    except requests.exceptions.Timeout:
        update_url_status(url, 'timeout')
        print(f"Timeout for {url}")
        
    except Exception as e:
        update_url_status(url, 'error')
        print(f"Error scraping {url}: {e}")
    
    return result


def extract_clean_content(soup: BeautifulSoup, url: str) -> Dict:
    """
    Extract and clean content from HTML.
    """
    # Remove unwanted elements
    for element in soup(['script', 'style', 'nav', 'footer', 'header',
                         'aside', 'form', 'iframe', 'noscript', 'svg']):
        element.decompose()
    
    # Extract title
    title = ""
    if soup.title:
        title = soup.title.string or ""
    elif soup.find('h1'):
        title = soup.find('h1').get_text(strip=True)
    
    # Try to find main content
    main_content = None
    for selector in ['main', 'article', '[role="main"]', '.content', 
                     '#content', '.main-content', '#main']:
        main_content = soup.select_one(selector)
        if main_content:
            break
    
    if not main_content:
        main_content = soup.body or soup
    
    # Extract text
    text = main_content.get_text(separator='\n', strip=True)
    
    # Clean up whitespace
    text = re.sub(r'\n{3,}', '\n\n', text)
    text = re.sub(r' {2,}', ' ', text)
    
    # Extract links for further crawling
    links = []
    for a in soup.find_all('a', href=True):
        href = a['href']
        if href.startswith('/') or urlparse(url).netloc in href:
            links.append(href)
    
    # Classify page type
    page_type = classify_page_type(url, title, text[:2000])
    
    return {
        'title': title[:500],
        'text': text[:100000],  # Limit text size
        'page_type': page_type,
        'links': list(set(links)),
    }


def classify_page_type(url: str, title: str, content: str) -> str:
    """
    Classify the type of page based on URL and content.
    """
    combined = f"{url} {title} {content}".lower()
    
    classifications = [
        ('admission_requirements', ['admission', 'apply', 'requirement', 'application']),
        ('what_we_look_for', ['what we look', 'selection', 'review process', 'holistic']),
        ('student_profile', ['class profile', 'freshman profile', 'student profile', 'statistics']),
        ('clubs_activities', ['club', 'organization', 'student org', 'activities', 'involvement']),
        ('student_life', ['student life', 'campus life', 'residence', 'housing']),
        ('research', ['research', 'undergraduate research', 'laboratory']),
        ('financial_aid', ['financial aid', 'scholarship', 'cost', 'tuition']),
        ('deadlines', ['deadline', 'important date', 'application date']),
    ]
    
    for page_type, keywords in classifications:
        if any(kw in combined for kw in keywords):
            return page_type
    
    return 'general'


def can_crawl_domain(domain: str) -> bool:
    """
    Check if we can crawl this domain (rate limiting).
    """
    try:
        table = dynamodb.Table(DOMAIN_TABLE)
        response = table.get_item(Key={'domain': domain})
        
        if 'Item' not in response:
            return True
        
        next_allowed = response['Item'].get('next_allowed_at')
        if not next_allowed:
            return True
        
        return datetime.utcnow().isoformat() >= next_allowed
        
    except Exception as e:
        print(f"Rate limit check error: {e}")
        return True


def update_domain_rate_limit(domain: str):
    """
    Update domain rate limit after a request.
    """
    try:
        table = dynamodb.Table(DOMAIN_TABLE)
        next_allowed = (datetime.utcnow() + timedelta(seconds=DOMAIN_RATE_LIMIT)).isoformat()
        
        table.put_item(Item={
            'domain': domain,
            'next_allowed_at': next_allowed,
            'last_crawled_at': datetime.utcnow().isoformat(),
        })
    except Exception as e:
        print(f"Rate limit update error: {e}")


def is_allowed_by_robots(url: str) -> bool:
    """
    Check if URL is allowed by robots.txt (simplified).
    """
    # In production, you'd parse robots.txt properly
    # For now, assume allowed for .edu domains
    return '.edu' in url.lower()


def get_cached_headers(url: str) -> Optional[Dict]:
    """
    Get cached ETag/Last-Modified for URL.
    """
    try:
        table = dynamodb.Table(URL_TABLE)
        url_hash = hashlib.md5(url.encode()).hexdigest()
        response = table.get_item(Key={'url_hash': url_hash})
        
        if 'Item' in response:
            return {
                'etag': response['Item'].get('etag'),
                'last_modified': response['Item'].get('last_modified'),
            }
    except Exception:
        pass
    return None


def get_previous_content_hash(url: str) -> Optional[str]:
    """
    Get previous content hash for change detection.
    """
    try:
        table = dynamodb.Table(URL_TABLE)
        url_hash = hashlib.md5(url.encode()).hexdigest()
        response = table.get_item(Key={'url_hash': url_hash})
        
        if 'Item' in response:
            return response['Item'].get('content_hash')
    except Exception:
        pass
    return None


def update_url_status(url: str, status: str):
    """
    Update URL status in DynamoDB.
    """
    try:
        table = dynamodb.Table(URL_TABLE)
        url_hash = hashlib.md5(url.encode()).hexdigest()
        
        table.update_item(
            Key={'url_hash': url_hash},
            UpdateExpression='SET #status = :status, last_crawled_at = :time',
            ExpressionAttributeNames={'#status': 'status'},
            ExpressionAttributeValues={
                ':status': status,
                ':time': datetime.utcnow().isoformat(),
            }
        )
    except Exception as e:
        print(f"Error updating URL status: {e}")


def update_url_metadata(url: str, metadata: Dict):
    """
    Update URL metadata in DynamoDB.
    """
    try:
        table = dynamodb.Table(URL_TABLE)
        url_hash = hashlib.md5(url.encode()).hexdigest()
        
        update_expr = 'SET ' + ', '.join(f'#{k} = :{k}' for k in metadata.keys())
        expr_names = {f'#{k}': k for k in metadata.keys()}
        expr_values = {f':{k}': v for k, v in metadata.items()}
        
        table.update_item(
            Key={'url_hash': url_hash},
            UpdateExpression=update_expr,
            ExpressionAttributeNames=expr_names,
            ExpressionAttributeValues=expr_values,
        )
    except Exception as e:
        print(f"Error updating URL metadata: {e}")


def requeue_url(message: Dict, delay_seconds: int):
    """
    Re-queue URL with delay for rate limiting.
    """
    if not EMBED_QUEUE_URL:
        return
    
    try:
        # Use the crawl queue URL from env
        queue_url = os.environ.get('CRAWL_QUEUE_URL')
        if queue_url:
            sqs.send_message(
                QueueUrl=queue_url,
                MessageBody=json.dumps(message),
                DelaySeconds=min(delay_seconds, 900),
            )
    except Exception as e:
        print(f"Error requeuing URL: {e}")


def queue_for_embedding(scrape_result: Dict):
    """
    Queue scraped content for embedding.
    """
    if not EMBED_QUEUE_URL:
        return
    
    try:
        message = {
            'doc_id': scrape_result['doc_id'],
            's3_key': scrape_result['s3_key'],
            'college_name': scrape_result['college_name'],
            'url': scrape_result['url'],
            'page_type': scrape_result.get('page_type', 'general'),
            'word_count': scrape_result.get('word_count', 0),
        }
        
        sqs.send_message(
            QueueUrl=EMBED_QUEUE_URL,
            MessageBody=json.dumps(message),
        )
    except Exception as e:
        print(f"Error queueing for embedding: {e}")
