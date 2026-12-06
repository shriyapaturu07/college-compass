"""
AWS Client for College Compass

Provides a unified interface to AWS services with local fallbacks.
Use this client in your Streamlit app to seamlessly switch between
local processing and AWS cloud processing.

Features:
- URL Discovery: SerpAPI → SQS or local
- Scraping: Lambda/SQS or local BeautifulSoup
- Embeddings: Bedrock or local Sentence Transformers
- Vector Search: OpenSearch or local Pinecone/FAISS
"""
import os
import json
import hashlib
from datetime import datetime
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


@dataclass
class AWSConfig:
    """AWS configuration."""
    region: str = 'us-east-1'
    content_bucket: str = ''
    crawl_queue_url: str = ''
    embed_queue_url: str = ''
    opensearch_endpoint: str = ''
    api_endpoint: str = ''
    use_aws: bool = False


class CollegeCompassAWSClient:
    """
    Unified client for College Compass AWS services.
    Falls back to local processing when AWS is not configured.
    """
    
    def __init__(self, config: Optional[AWSConfig] = None):
        """
        Initialize the AWS client.
        
        Args:
            config: AWS configuration. If None, loads from environment.
        """
        self.config = config or self._load_config_from_env()
        
        # Initialize AWS clients lazily
        self._s3 = None
        self._sqs = None
        self._bedrock = None
        self._dynamodb = None
        
        # Local fallback components
        self._local_scraper = None
        self._local_embedder = None
        
        print(f"🔧 AWS Client initialized (use_aws={self.config.use_aws})")
    
    def _load_config_from_env(self) -> AWSConfig:
        """Load configuration from environment variables."""
        return AWSConfig(
            region=os.getenv('AWS_REGION', 'us-east-1'),
            content_bucket=os.getenv('AWS_CONTENT_BUCKET', ''),
            crawl_queue_url=os.getenv('AWS_CRAWL_QUEUE_URL', ''),
            embed_queue_url=os.getenv('AWS_EMBED_QUEUE_URL', ''),
            opensearch_endpoint=os.getenv('AWS_OPENSEARCH_ENDPOINT', ''),
            api_endpoint=os.getenv('AWS_API_ENDPOINT', ''),
            use_aws=os.getenv('USE_AWS', 'false').lower() == 'true',
        )
    
    # =========================================================================
    # S3 Client
    # =========================================================================
    
    @property
    def s3(self):
        if self._s3 is None and self.config.use_aws:
            import boto3
            self._s3 = boto3.client('s3', region_name=self.config.region)
        return self._s3
    
    def store_content(
        self,
        content: str,
        url: str,
        college_name: str,
        content_type: str = 'text',
    ) -> str:
        """
        Store scraped content.
        
        Returns:
            S3 key or local file path
        """
        doc_id = hashlib.md5(url.encode()).hexdigest()
        run_date = datetime.utcnow().strftime('%Y-%m-%d')
        
        if self.config.use_aws and self.s3:
            key = f"clean/text/{run_date}/{doc_id}.json"
            
            doc = {
                'doc_id': doc_id,
                'url': url,
                'college_name': college_name,
                'text': content,
                'crawl_time': datetime.utcnow().isoformat(),
            }
            
            self.s3.put_object(
                Bucket=self.config.content_bucket,
                Key=key,
                Body=json.dumps(doc).encode('utf-8'),
                ContentType='application/json',
            )
            
            return f"s3://{self.config.content_bucket}/{key}"
        else:
            # Local fallback: save to data directory
            from pathlib import Path
            
            local_dir = Path(__file__).parent.parent.parent / 'data' / 'scraped'
            local_dir.mkdir(parents=True, exist_ok=True)
            
            filepath = local_dir / f"{doc_id}.json"
            
            doc = {
                'doc_id': doc_id,
                'url': url,
                'college_name': college_name,
                'text': content,
                'crawl_time': datetime.utcnow().isoformat(),
            }
            
            with open(filepath, 'w') as f:
                json.dump(doc, f)
            
            return str(filepath)
    
    # =========================================================================
    # SQS Client
    # =========================================================================
    
    @property
    def sqs(self):
        if self._sqs is None and self.config.use_aws:
            import boto3
            self._sqs = boto3.client('sqs', region_name=self.config.region)
        return self._sqs
    
    def queue_url_for_scraping(self, url: str, college_name: str, priority: int = 2):
        """
        Queue a URL for scraping.
        """
        if self.config.use_aws and self.sqs and self.config.crawl_queue_url:
            message = {
                'url': url,
                'college_name': college_name,
                'priority': priority,
                'queued_at': datetime.utcnow().isoformat(),
            }
            
            self.sqs.send_message(
                QueueUrl=self.config.crawl_queue_url,
                MessageBody=json.dumps(message),
                DelaySeconds=(priority - 1) * 30,
            )
            
            return True
        else:
            # Local fallback: scrape immediately
            return self._scrape_local(url, college_name)
    
    def queue_for_embedding(self, doc_id: str, s3_key: str, college_name: str):
        """
        Queue document for embedding.
        """
        if self.config.use_aws and self.sqs and self.config.embed_queue_url:
            message = {
                'doc_id': doc_id,
                's3_key': s3_key,
                'college_name': college_name,
            }
            
            self.sqs.send_message(
                QueueUrl=self.config.embed_queue_url,
                MessageBody=json.dumps(message),
            )
            
            return True
        else:
            # Local fallback: embed immediately
            return self._embed_local(doc_id)
    
    # =========================================================================
    # Bedrock Client (Embeddings)
    # =========================================================================
    
    @property
    def bedrock(self):
        if self._bedrock is None and self.config.use_aws:
            import boto3
            self._bedrock = boto3.client('bedrock-runtime', region_name=self.config.region)
        return self._bedrock
    
    def generate_embedding(self, text: str) -> List[float]:
        """
        Generate embedding for text.
        Uses Bedrock Titan if AWS enabled, else local Sentence Transformers.
        """
        if self.config.use_aws and self.bedrock:
            try:
                response = self.bedrock.invoke_model(
                    modelId='amazon.titan-embed-text-v2:0',
                    body=json.dumps({'inputText': text[:8000]})
                )
                
                result = json.loads(response['body'].read())
                return result.get('embedding', [])
            except Exception as e:
                print(f"Bedrock embedding error: {e}")
                # Fall back to local
        
        # Local fallback: Sentence Transformers
        return self._embed_local_text(text)
    
    def generate_embeddings_batch(self, texts: List[str]) -> List[List[float]]:
        """
        Generate embeddings for multiple texts.
        """
        embeddings = []
        
        for text in texts:
            embedding = self.generate_embedding(text)
            embeddings.append(embedding)
        
        return embeddings
    
    def _embed_local_text(self, text: str) -> List[float]:
        """Local embedding using Sentence Transformers."""
        try:
            from sentence_transformers import SentenceTransformer
            
            if self._local_embedder is None:
                self._local_embedder = SentenceTransformer('all-MiniLM-L6-v2')
            
            embedding = self._local_embedder.encode(text, convert_to_numpy=True)
            return embedding.tolist()
        except ImportError:
            print("Warning: sentence-transformers not installed")
            return [0.0] * 384
    
    # =========================================================================
    # Scraping
    # =========================================================================
    
    def scrape_college(
        self,
        college_name: str,
        website: str,
        max_pages: int = 10,
    ) -> Dict:
        """
        Scrape college website for insights.
        
        Returns insights dict with what they look for, activities, etc.
        """
        if self.config.use_aws and self.sqs and self.config.crawl_queue_url:
            # Queue for AWS processing
            # This is async - results will be available later
            self._discover_and_queue_urls(college_name, website, max_pages)
            
            return {
                'status': 'queued',
                'message': f'Queued {college_name} for AWS processing',
                'college_name': college_name,
            }
        else:
            # Local processing
            return self._scrape_local(website, college_name, max_pages)
    
    def _discover_and_queue_urls(self, college_name: str, website: str, max_pages: int):
        """Discover URLs and queue them for scraping."""
        # Queue the main admission pages
        admission_paths = [
            '/admission', '/admissions', '/apply',
            '/undergraduate-admission', '/student-life', '/clubs',
        ]
        
        from urllib.parse import urljoin
        
        for path in admission_paths[:max_pages]:
            url = urljoin(website, path)
            self.queue_url_for_scraping(url, college_name, priority=1)
    
    def _scrape_local(self, website: str, college_name: str, max_pages: int = 10) -> Dict:
        """Local scraping using existing CollegeInsightsScraper."""
        try:
            from backend.data_sources.college_scraper import CollegeInsightsScraper, store_insights_in_db
            
            if self._local_scraper is None:
                self._local_scraper = CollegeInsightsScraper(rate_limit=1.5)
            
            insights = self._local_scraper.get_college_insights(
                college_name, website, max_pages=max_pages
            )
            
            # Store in database
            store_insights_in_db(insights)
            
            return {
                'status': 'completed',
                'college_name': college_name,
                'what_they_look_for': insights.what_they_look_for,
                'valued_activities': insights.valued_activities,
                'confidence_score': insights.confidence_score,
                'pages_scraped': len(insights.sources),
            }
        except Exception as e:
            print(f"Local scraping error: {e}")
            return {
                'status': 'error',
                'error': str(e),
            }
    
    # =========================================================================
    # Vector Search
    # =========================================================================
    
    def search(
        self,
        query: str,
        college_name: Optional[str] = None,
        page_type: Optional[str] = None,
        top_k: int = 10,
    ) -> List[Dict]:
        """
        Semantic search for college insights.
        
        Uses OpenSearch if AWS enabled, else local vector store.
        """
        if self.config.use_aws and self.config.api_endpoint:
            # Call AWS API Gateway
            return self._search_aws_api(query, college_name, page_type, top_k)
        elif self.config.use_aws and self.config.opensearch_endpoint:
            # Direct OpenSearch query
            return self._search_opensearch(query, college_name, page_type, top_k)
        else:
            # Local vector search
            return self._search_local(query, college_name, top_k)
    
    def _search_aws_api(
        self,
        query: str,
        college_name: Optional[str],
        page_type: Optional[str],
        top_k: int,
    ) -> List[Dict]:
        """Search via AWS API Gateway."""
        import requests
        
        try:
            response = requests.post(
                f"{self.config.api_endpoint}/query",
                json={
                    'query': query,
                    'college_name': college_name,
                    'page_type': page_type,
                    'top_k': top_k,
                },
                timeout=30,
            )
            response.raise_for_status()
            
            data = response.json()
            return data.get('results', [])
        except Exception as e:
            print(f"AWS API search error: {e}")
            return []
    
    def _search_opensearch(
        self,
        query: str,
        college_name: Optional[str],
        page_type: Optional[str],
        top_k: int,
    ) -> List[Dict]:
        """Direct OpenSearch query."""
        try:
            from opensearchpy import OpenSearch, RequestsHttpConnection
            from requests_aws4auth import AWS4Auth
            import boto3
            
            session = boto3.Session()
            credentials = session.get_credentials()
            
            awsauth = AWS4Auth(
                credentials.access_key,
                credentials.secret_key,
                self.config.region,
                'aoss',
                session_token=credentials.token
            )
            
            client = OpenSearch(
                hosts=[{'host': self.config.opensearch_endpoint, 'port': 443}],
                http_auth=awsauth,
                use_ssl=True,
                verify_certs=True,
                connection_class=RequestsHttpConnection,
            )
            
            # Generate query embedding
            query_embedding = self.generate_embedding(query)
            
            # Build query
            query_body = {
                'size': top_k,
                'query': {
                    'knn': {
                        'embedding': {
                            'vector': query_embedding,
                            'k': top_k,
                        }
                    }
                },
                '_source': {'excludes': ['embedding']},
            }
            
            response = client.search(index='college-insights', body=query_body)
            
            results = []
            for hit in response.get('hits', {}).get('hits', []):
                source = hit.get('_source', {})
                results.append({
                    'id': hit.get('_id'),
                    'score': hit.get('_score'),
                    'college_name': source.get('college_name'),
                    'title': source.get('title'),
                    'text': source.get('text'),
                    'url': source.get('url'),
                    'page_type': source.get('page_type'),
                })
            
            return results
        except Exception as e:
            print(f"OpenSearch search error: {e}")
            return []
    
    def _search_local(
        self,
        query: str,
        college_name: Optional[str],
        top_k: int,
    ) -> List[Dict]:
        """Local vector search using Pinecone or database."""
        try:
            # Try Pinecone first
            from backend.vector_store import CollegeVectorStore
            
            vs = CollegeVectorStore()
            
            filter_dict = None
            if college_name:
                filter_dict = {'college_name': college_name}
            
            return vs.search(query, top_k=top_k, filter_dict=filter_dict)
        except Exception as e:
            print(f"Local vector search error: {e}")
            
            # Fallback: database text search
            from backend.database import CollegeDB
            
            results = CollegeDB.search(query)
            return results[:top_k]
    
    # =========================================================================
    # LLM (Bedrock Claude)
    # =========================================================================
    
    def call_llm(
        self,
        prompt: str,
        system_prompt: str = "",
        max_tokens: int = 2048,
        temperature: float = 0.1,
    ) -> str:
        """
        Call LLM for text generation.
        Uses Bedrock Claude if AWS enabled, else local Ollama/OpenAI.
        """
        if self.config.use_aws and self.bedrock:
            try:
                messages = [{'role': 'user', 'content': prompt}]
                
                body = {
                    'anthropic_version': 'bedrock-2023-05-31',
                    'max_tokens': max_tokens,
                    'messages': messages,
                    'temperature': temperature,
                }
                
                if system_prompt:
                    body['system'] = system_prompt
                
                response = self.bedrock.invoke_model(
                    modelId='anthropic.claude-3-sonnet-20240229-v1:0',
                    body=json.dumps(body)
                )
                
                result = json.loads(response['body'].read())
                return result['content'][0]['text']
            except Exception as e:
                print(f"Bedrock LLM error: {e}")
        
        # Local fallback
        return self._call_local_llm(prompt, system_prompt)
    
    def _call_local_llm(self, prompt: str, system_prompt: str = "") -> str:
        """Call local LLM (Ollama or OpenAI)."""
        try:
            from backend.rag_college_info import CollegeRAG
            
            rag = CollegeRAG()
            return rag._call_llm(prompt, system_prompt)
        except Exception as e:
            print(f"Local LLM error: {e}")
            return ""
    
    # =========================================================================
    # Utility Methods
    # =========================================================================
    
    def get_status(self) -> Dict:
        """Get status of AWS services."""
        status = {
            'use_aws': self.config.use_aws,
            'region': self.config.region,
            's3_configured': bool(self.config.content_bucket),
            'sqs_configured': bool(self.config.crawl_queue_url),
            'opensearch_configured': bool(self.config.opensearch_endpoint),
            'api_configured': bool(self.config.api_endpoint),
        }
        
        if self.config.use_aws:
            # Test S3
            if self.s3 and self.config.content_bucket:
                try:
                    self.s3.head_bucket(Bucket=self.config.content_bucket)
                    status['s3_status'] = 'connected'
                except:
                    status['s3_status'] = 'error'
            
            # Test Bedrock
            if self.bedrock:
                try:
                    # Quick test
                    self.bedrock.invoke_model(
                        modelId='amazon.titan-embed-text-v2:0',
                        body=json.dumps({'inputText': 'test'})
                    )
                    status['bedrock_status'] = 'connected'
                except:
                    status['bedrock_status'] = 'error'
        
        return status


# Singleton instance
_client: Optional[CollegeCompassAWSClient] = None


def get_aws_client() -> CollegeCompassAWSClient:
    """Get or create the AWS client singleton."""
    global _client
    if _client is None:
        _client = CollegeCompassAWSClient()
    return _client


# Convenience functions
def scrape_college(college_name: str, website: str, max_pages: int = 10) -> Dict:
    """Scrape a college using AWS or local processing."""
    return get_aws_client().scrape_college(college_name, website, max_pages)


def search_insights(query: str, college_name: str = None, top_k: int = 10) -> List[Dict]:
    """Search college insights using AWS or local processing."""
    return get_aws_client().search(query, college_name=college_name, top_k=top_k)


def generate_embedding(text: str) -> List[float]:
    """Generate embedding using AWS Bedrock or local model."""
    return get_aws_client().generate_embedding(text)
