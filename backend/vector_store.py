"""
Vector Store Module - Pinecone Integration for College Compass

Provides semantic search capabilities over college data using:
- Pinecone for vector storage
- Sentence Transformers for embeddings

Usage:
    from backend.vector_store import CollegeVectorStore
    
    vs = CollegeVectorStore()
    vs.index_colleges()  # Index all colleges from database
    results = vs.search("colleges with strong computer science programs")
"""

import os
import json
from typing import List, Dict, Optional, Any
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables
load_dotenv()


class EmbeddingService:
    """Generate embeddings using Sentence Transformers (local, free)."""
    
    def __init__(self, model_name: str = "all-MiniLM-L6-v2"):
        """
        Initialize embedding service.
        
        Args:
            model_name: Sentence transformer model to use
                - "all-MiniLM-L6-v2" (fast, 384 dims)
                - "all-mpnet-base-v2" (better quality, 768 dims)
        """
        self.model_name = model_name
        self._model = None
    
    @property
    def model(self):
        """Lazy load the model."""
        if self._model is None:
            try:
                from sentence_transformers import SentenceTransformer
                print(f"Loading embedding model: {self.model_name}...")
                self._model = SentenceTransformer(self.model_name)
                print("✓ Embedding model loaded")
            except ImportError:
                raise ImportError(
                    "sentence-transformers not installed. "
                    "Run: pip install sentence-transformers"
                )
        return self._model
    
    def embed_text(self, text: str) -> List[float]:
        """Generate embedding for a single text."""
        embedding = self.model.encode(text, convert_to_numpy=True)
        return embedding.tolist()
    
    def embed_texts(self, texts: List[str]) -> List[List[float]]:
        """Generate embeddings for multiple texts."""
        embeddings = self.model.encode(texts, convert_to_numpy=True)
        return embeddings.tolist()
    
    @property
    def dimension(self) -> int:
        """Get embedding dimension."""
        dims = {
            "all-MiniLM-L6-v2": 384,
            "all-mpnet-base-v2": 768,
        }
        return dims.get(self.model_name, 384)


class CollegeVectorStore:
    """
    Vector store for semantic search over college data.
    Uses Pinecone for storage and Sentence Transformers for embeddings.
    """
    
    def __init__(
        self,
        index_name: str = "college-compass",
        embedding_model: str = "all-MiniLM-L6-v2",
        pinecone_api_key: Optional[str] = None,
    ):
        """
        Initialize the vector store.
        
        Args:
            index_name: Pinecone index name
            embedding_model: Sentence transformer model
            pinecone_api_key: Pinecone API key (or set PINECONE_API_KEY env var)
        """
        self.index_name = index_name
        self.embedding_service = EmbeddingService(embedding_model)
        
        # Get API key
        self.api_key = pinecone_api_key or os.getenv("PINECONE_API_KEY")
        if not self.api_key:
            raise ValueError(
                "Pinecone API key required. Set PINECONE_API_KEY in .env file "
                "or pass pinecone_api_key parameter."
            )
        
        self._pc = None
        self._index = None
    
    @property
    def pc(self):
        """Lazy load Pinecone client."""
        if self._pc is None:
            try:
                from pinecone import Pinecone
                self._pc = Pinecone(api_key=self.api_key)
                print("✓ Pinecone client initialized")
            except ImportError:
                raise ImportError(
                    "pinecone-client not installed. "
                    "Run: pip install pinecone-client"
                )
        return self._pc
    
    @property
    def index(self):
        """Get or create Pinecone index."""
        if self._index is None:
            # Check if index exists
            existing_indexes = [idx.name for idx in self.pc.list_indexes()]
            
            if self.index_name not in existing_indexes:
                # Create index
                print(f"Creating Pinecone index: {self.index_name}...")
                from pinecone import ServerlessSpec
                
                self.pc.create_index(
                    name=self.index_name,
                    dimension=self.embedding_service.dimension,
                    metric="cosine",
                    spec=ServerlessSpec(
                        cloud="aws",
                        region="us-east-1"  # Free tier region
                    )
                )
                print(f"✓ Index '{self.index_name}' created")
            
            self._index = self.pc.Index(self.index_name)
            print(f"✓ Connected to index: {self.index_name}")
        
        return self._index
    
    def _college_to_text(self, college: Dict) -> str:
        """Convert college data to searchable text."""
        parts = [
            f"College: {college.get('name', 'Unknown')}",
            f"Location: {college.get('location', 'Unknown')}",
        ]
        
        if college.get('college_type'):
            parts.append(f"Type: {college['college_type']}")
        
        if college.get('acceptance_rate'):
            rate = college['acceptance_rate']
            if rate < 0.1:
                selectivity = "highly selective"
            elif rate < 0.3:
                selectivity = "selective"
            elif rate < 0.5:
                selectivity = "moderately selective"
            else:
                selectivity = "less selective"
            parts.append(f"Acceptance rate: {rate*100:.1f}% ({selectivity})")
        
        if college.get('avg_gpa'):
            parts.append(f"Average GPA: {college['avg_gpa']:.2f}")
        
        if college.get('avg_sat'):
            parts.append(f"Average SAT: {college['avg_sat']}")
        
        if college.get('avg_act'):
            parts.append(f"Average ACT: {college['avg_act']}")
        
        if college.get('tuition'):
            parts.append(f"Tuition: {college['tuition']}")
        
        if college.get('enrollment'):
            size = college['enrollment']
            if size < 5000:
                size_desc = "small"
            elif size < 15000:
                size_desc = "medium-sized"
            else:
                size_desc = "large"
            parts.append(f"Enrollment: {size:,} ({size_desc} university)")
        
        if college.get('us_news_rank'):
            parts.append(f"US News Rank: #{college['us_news_rank']}")
        
        if college.get('top_majors'):
            majors = college['top_majors']
            if isinstance(majors, list):
                parts.append(f"Popular majors: {', '.join(majors[:5])}")
            elif isinstance(majors, str):
                parts.append(f"Popular majors: {majors}")
        
        return ". ".join(parts)
    
    def index_college(self, college: Dict) -> bool:
        """
        Index a single college.
        
        Args:
            college: College data dict
            
        Returns:
            True if successful
        """
        college_id = str(college.get('id', college.get('name', 'unknown')))
        text = self._college_to_text(college)
        
        # Generate embedding
        embedding = self.embedding_service.embed_text(text)
        
        # Prepare metadata (Pinecone has metadata size limits)
        metadata = {
            'name': college.get('name', '')[:100],
            'location': college.get('location', '')[:100],
            'college_type': college.get('college_type', ''),
            'acceptance_rate': college.get('acceptance_rate') or 0,
            'avg_gpa': college.get('avg_gpa') or 0,
            'avg_sat': college.get('avg_sat') or 0,
            'us_news_rank': college.get('us_news_rank') or 999,
            'text': text[:1000],  # Store truncated text for display
        }
        
        # Upsert to Pinecone
        self.index.upsert(
            vectors=[(college_id, embedding, metadata)]
        )
        
        return True
    
    def index_colleges(self, colleges: Optional[List[Dict]] = None, batch_size: int = 50) -> int:
        """
        Index multiple colleges from database.
        
        Args:
            colleges: List of college dicts (if None, loads from database)
            batch_size: Number of colleges to process at once
            
        Returns:
            Number of colleges indexed
        """
        if colleges is None:
            from backend.database import CollegeDB
            colleges = CollegeDB.get_all()
        
        if not colleges:
            print("No colleges to index")
            return 0
        
        print(f"Indexing {len(colleges)} colleges...")
        
        indexed = 0
        for i in range(0, len(colleges), batch_size):
            batch = colleges[i:i + batch_size]
            
            # Prepare batch data
            vectors = []
            for college in batch:
                college_id = str(college.get('id', college.get('name', f'college_{i}')))
                text = self._college_to_text(college)
                embedding = self.embedding_service.embed_text(text)
                
                metadata = {
                    'name': college.get('name', '')[:100],
                    'location': college.get('location', '')[:100],
                    'college_type': college.get('college_type', ''),
                    'acceptance_rate': college.get('acceptance_rate') or 0,
                    'avg_gpa': college.get('avg_gpa') or 0,
                    'avg_sat': college.get('avg_sat') or 0,
                    'us_news_rank': college.get('us_news_rank') or 999,
                    'text': text[:1000],
                }
                
                vectors.append((college_id, embedding, metadata))
            
            # Batch upsert
            self.index.upsert(vectors=vectors)
            indexed += len(batch)
            print(f"  Indexed {indexed}/{len(colleges)} colleges")
        
        print(f"✓ Indexed {indexed} colleges to Pinecone")
        return indexed
    
    def search(
        self,
        query: str,
        top_k: int = 5,
        filter_dict: Optional[Dict] = None,
    ) -> List[Dict]:
        """
        Semantic search for colleges.
        
        Args:
            query: Natural language search query
            top_k: Number of results to return
            filter_dict: Pinecone metadata filter (optional)
            
        Returns:
            List of matching colleges with scores
        """
        # Generate query embedding
        query_embedding = self.embedding_service.embed_text(query)
        
        # Search Pinecone
        results = self.index.query(
            vector=query_embedding,
            top_k=top_k,
            include_metadata=True,
            filter=filter_dict,
        )
        
        # Format results
        colleges = []
        for match in results.matches:
            college = {
                'id': match.id,
                'score': match.score,
                **match.metadata
            }
            colleges.append(college)
        
        return colleges
    
    def search_similar_to_college(
        self,
        college_name: str,
        top_k: int = 5,
    ) -> List[Dict]:
        """
        Find colleges similar to a given college.
        
        Args:
            college_name: Name of the reference college
            top_k: Number of similar colleges to return
            
        Returns:
            List of similar colleges
        """
        # First, search for the reference college
        results = self.search(college_name, top_k=1)
        
        if not results:
            return []
        
        # Get the vector for that college and search for similar
        # (Pinecone doesn't support direct ID-based similarity, so we use the text)
        ref_text = results[0].get('text', college_name)
        
        similar = self.search(ref_text, top_k=top_k + 1)
        
        # Remove the original college from results
        similar = [c for c in similar if c.get('name', '').lower() != college_name.lower()]
        
        return similar[:top_k]
    
    def search_by_criteria(
        self,
        min_acceptance_rate: Optional[float] = None,
        max_acceptance_rate: Optional[float] = None,
        min_sat: Optional[int] = None,
        max_sat: Optional[int] = None,
        college_type: Optional[str] = None,
        query: str = "good college",
        top_k: int = 10,
    ) -> List[Dict]:
        """
        Search with specific criteria filters.
        
        Args:
            min_acceptance_rate: Minimum acceptance rate (0-1)
            max_acceptance_rate: Maximum acceptance rate (0-1)
            min_sat: Minimum average SAT
            max_sat: Maximum average SAT
            college_type: 'public' or 'private'
            query: Semantic search query
            top_k: Number of results
            
        Returns:
            Filtered list of colleges
        """
        # Build Pinecone filter
        filter_conditions = {}
        
        if min_acceptance_rate is not None:
            filter_conditions['acceptance_rate'] = {'$gte': min_acceptance_rate}
        
        if max_acceptance_rate is not None:
            if 'acceptance_rate' in filter_conditions:
                filter_conditions['acceptance_rate']['$lte'] = max_acceptance_rate
            else:
                filter_conditions['acceptance_rate'] = {'$lte': max_acceptance_rate}
        
        if min_sat is not None:
            filter_conditions['avg_sat'] = {'$gte': min_sat}
        
        if college_type:
            filter_conditions['college_type'] = college_type
        
        filter_dict = filter_conditions if filter_conditions else None
        
        return self.search(query, top_k=top_k, filter_dict=filter_dict)
    
    def delete_all(self) -> bool:
        """Delete all vectors from the index."""
        try:
            self.index.delete(delete_all=True)
            print(f"✓ Deleted all vectors from index: {self.index_name}")
            return True
        except Exception as e:
            print(f"Error deleting vectors: {e}")
            return False
    
    def get_stats(self) -> Dict:
        """Get index statistics."""
        stats = self.index.describe_index_stats()
        return {
            'total_vectors': stats.total_vector_count,
            'dimension': stats.dimension,
            'index_fullness': stats.index_fullness,
        }


# Convenience functions
def quick_search(query: str, top_k: int = 5) -> List[Dict]:
    """Quick semantic search without initializing full class."""
    vs = CollegeVectorStore()
    return vs.search(query, top_k=top_k)


def index_all_colleges() -> int:
    """Index all colleges from database."""
    vs = CollegeVectorStore()
    return vs.index_colleges()


# Test function
if __name__ == "__main__":
    print("Testing Pinecone Vector Store...")
    
    # Check for API key
    api_key = os.getenv("PINECONE_API_KEY")
    if not api_key:
        print("❌ PINECONE_API_KEY not set in .env file")
        print("Get a free API key at: https://www.pinecone.io/")
        exit(1)
    
    try:
        # Initialize
        vs = CollegeVectorStore()
        
        # Index colleges
        count = vs.index_colleges()
        print(f"\n✓ Indexed {count} colleges")
        
        # Test search
        print("\n🔍 Testing semantic search...")
        
        queries = [
            "best engineering schools",
            "small liberal arts colleges",
            "affordable public universities in California",
            "highly selective ivy league schools",
        ]
        
        for query in queries:
            print(f"\nQuery: '{query}'")
            results = vs.search(query, top_k=3)
            for r in results:
                print(f"  • {r['name']} (score: {r['score']:.3f})")
        
        # Stats
        print(f"\n📊 Index stats: {vs.get_stats()}")
        
    except Exception as e:
        print(f"❌ Error: {e}")



