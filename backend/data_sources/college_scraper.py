"""
College Web Scraper - Real Content Extraction

Scrapes actual college websites for:
- Admission requirements and what they look for
- Extracurricular activities and clubs
- What awards/achievements they value
- Student life and opportunities
- Research programs
- Application tips and insights

Respectful scraping with rate limiting and caching.
"""
import os
import re
import json
import time
import hashlib
from pathlib import Path
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, asdict
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv

load_dotenv()


@dataclass
class ScrapedPage:
    """Represents a scraped webpage."""
    url: str
    title: str
    content: str
    links: List[str]
    scraped_at: str
    page_type: str  # 'admission', 'student_life', 'clubs', 'research', etc.


@dataclass
class CollegeInsights:
    """Extracted insights about what a college values."""
    college_name: str
    
    # Admission insights
    admission_philosophy: str
    what_they_look_for: List[str]
    application_tips: List[str]
    essay_topics: List[str]
    
    # Extracurricular insights
    valued_activities: List[str]
    clubs_organizations: List[Dict]
    leadership_opportunities: List[str]
    community_service: List[str]
    
    # Academic opportunities
    research_programs: List[str]
    internship_programs: List[str]
    special_programs: List[str]
    
    # Awards they mention/value
    notable_awards_mentioned: List[str]
    scholarship_opportunities: List[Dict]
    
    # Meta
    sources: List[str]
    last_updated: str
    confidence_score: float


class WebScraper:
    """
    Respectful web scraper with rate limiting and caching.
    """
    
    DEFAULT_HEADERS = {
        'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
        'Accept-Language': 'en-US,en;q=0.5',
        'Accept-Encoding': 'gzip, deflate',
        'Connection': 'keep-alive',
    }
    
    def __init__(
        self,
        cache_dir: str = "data/scraped_cache",
        rate_limit: float = 2.0,  # seconds between requests
        cache_ttl_hours: int = 168,  # 1 week cache
    ):
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.rate_limit = rate_limit
        self.cache_ttl = timedelta(hours=cache_ttl_hours)
        self.last_request_time = 0
        self.session = requests.Session()
        self.session.headers.update(self.DEFAULT_HEADERS)
    
    def _get_cache_path(self, url: str) -> Path:
        """Get cache file path for URL."""
        url_hash = hashlib.md5(url.encode()).hexdigest()
        return self.cache_dir / f"{url_hash}.json"
    
    def _is_cache_valid(self, cache_path: Path) -> bool:
        """Check if cache file is still valid."""
        if not cache_path.exists():
            return False
        
        modified_time = datetime.fromtimestamp(cache_path.stat().st_mtime)
        return datetime.now() - modified_time < self.cache_ttl
    
    def _rate_limit_wait(self):
        """Wait to respect rate limiting."""
        elapsed = time.time() - self.last_request_time
        if elapsed < self.rate_limit:
            time.sleep(self.rate_limit - elapsed)
        self.last_request_time = time.time()
    
    def scrape_page(self, url: str, use_cache: bool = True) -> Optional[ScrapedPage]:
        """
        Scrape a single webpage with caching and rate limiting.
        """
        cache_path = self._get_cache_path(url)
        
        # Check cache first
        if use_cache and self._is_cache_valid(cache_path):
            try:
                with open(cache_path, 'r') as f:
                    data = json.load(f)
                    return ScrapedPage(**data)
            except Exception:
                pass  # Cache corrupted, re-scrape
        
        # Rate limit
        self._rate_limit_wait()
        
        try:
            response = self.session.get(url, timeout=15)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # Remove unwanted elements
            for element in soup(['script', 'style', 'nav', 'footer', 'header', 
                                'aside', 'form', 'iframe', 'noscript']):
                element.decompose()
            
            # Extract title
            title = ""
            if soup.title:
                title = soup.title.string or ""
            elif soup.find('h1'):
                title = soup.find('h1').get_text(strip=True)
            
            # Extract main content
            # Try to find main content area
            main_content = None
            for selector in ['main', 'article', '[role="main"]', '.content', '#content', '.main-content']:
                main_content = soup.select_one(selector)
                if main_content:
                    break
            
            if not main_content:
                main_content = soup.body or soup
            
            # Get text content
            content = main_content.get_text(separator='\n', strip=True)
            
            # Clean up excessive whitespace
            content = re.sub(r'\n{3,}', '\n\n', content)
            content = re.sub(r' {2,}', ' ', content)
            
            # Extract links (for crawling related pages)
            links = []
            for a in soup.find_all('a', href=True):
                href = a['href']
                full_url = urljoin(url, href)
                if urlparse(full_url).netloc == urlparse(url).netloc:
                    links.append(full_url)
            
            # Determine page type
            page_type = self._classify_page_type(url, title, content)
            
            page = ScrapedPage(
                url=url,
                title=title[:200],
                content=content[:50000],  # Limit content size
                links=list(set(links))[:100],  # Dedupe and limit links
                scraped_at=datetime.now().isoformat(),
                page_type=page_type,
            )
            
            # Cache the result
            with open(cache_path, 'w') as f:
                json.dump(asdict(page), f)
            
            return page
            
        except Exception as e:
            print(f"Error scraping {url}: {e}")
            return None
    
    def _classify_page_type(self, url: str, title: str, content: str) -> str:
        """Classify the type of page based on URL and content."""
        url_lower = url.lower()
        title_lower = title.lower()
        content_lower = content[:2000].lower()
        
        classifications = [
            ('admission', ['admission', 'apply', 'applicant', 'freshman', 'first-year']),
            ('student_life', ['student life', 'campus life', 'residence', 'housing', 'dining']),
            ('clubs', ['club', 'organization', 'student org', 'activities', 'involvement']),
            ('research', ['research', 'undergraduate research', 'laboratory', 'faculty research']),
            ('academics', ['academic', 'major', 'program', 'degree', 'curriculum']),
            ('financial_aid', ['financial aid', 'scholarship', 'tuition', 'cost']),
            ('athletics', ['athletic', 'sport', 'varsity', 'intramural', 'recreation']),
            ('arts', ['art', 'music', 'theater', 'performance', 'creative']),
        ]
        
        combined = f"{url_lower} {title_lower} {content_lower}"
        
        for page_type, keywords in classifications:
            if any(kw in combined for kw in keywords):
                return page_type
        
        return 'general'


class CollegeWebCrawler:
    """
    Crawls college websites to extract comprehensive information
    about what they value in applicants.
    """
    
    # Common URL patterns for different page types
    URL_PATTERNS = {
        'admission': [
            '/admission', '/admissions', '/apply', '/freshman', '/first-year',
            '/undergraduate-admission', '/future-students', '/prospective',
        ],
        'student_life': [
            '/student-life', '/campus-life', '/student-affairs', '/life',
            '/experience', '/student-experience',
        ],
        'clubs': [
            '/clubs', '/organizations', '/student-organizations', '/involvement',
            '/activities', '/student-activities', '/get-involved',
        ],
        'research': [
            '/research', '/undergraduate-research', '/opportunities',
            '/student-research', '/research-opportunities',
        ],
        'what_we_look_for': [
            '/what-we-look-for', '/selection', '/review-process',
            '/holistic', '/application-review', '/how-we-review',
        ],
    }
    
    def __init__(self, scraper: Optional[WebScraper] = None):
        self.scraper = scraper or WebScraper()
    
    def discover_urls(self, base_url: str) -> Dict[str, List[str]]:
        """
        Discover relevant URLs from a college's website.
        """
        discovered = {key: [] for key in self.URL_PATTERNS.keys()}
        
        # Normalize base URL
        parsed = urlparse(base_url)
        domain = f"{parsed.scheme}://{parsed.netloc}"
        
        # First, scrape the homepage to find links
        homepage = self.scraper.scrape_page(base_url)
        if not homepage:
            return discovered
        
        # Check all links against patterns
        for link in homepage.links:
            link_lower = link.lower()
            for page_type, patterns in self.URL_PATTERNS.items():
                if any(pattern in link_lower for pattern in patterns):
                    discovered[page_type].append(link)
        
        # Also try common URL patterns directly
        for page_type, patterns in self.URL_PATTERNS.items():
            for pattern in patterns[:3]:  # Try first 3 patterns
                test_url = f"{domain}{pattern}"
                if test_url not in discovered[page_type]:
                    # Quick HEAD request to check if exists
                    try:
                        resp = self.scraper.session.head(test_url, timeout=5, allow_redirects=True)
                        if resp.status_code == 200:
                            discovered[page_type].append(test_url)
                    except:
                        pass
        
        return discovered
    
    def crawl_college(
        self,
        college_name: str,
        website: str,
        max_pages: int = 15,
    ) -> List[ScrapedPage]:
        """
        Crawl a college website to gather relevant pages.
        """
        print(f"\n🕷️ Crawling {college_name}...")
        
        pages = []
        visited = set()
        
        # Discover URLs
        discovered = self.discover_urls(website)
        
        # Prioritize pages
        priority_order = ['admission', 'what_we_look_for', 'clubs', 'student_life', 'research']
        
        urls_to_scrape = []
        for page_type in priority_order:
            for url in discovered.get(page_type, [])[:3]:  # Max 3 per type
                if url not in visited:
                    urls_to_scrape.append((url, page_type))
                    visited.add(url)
        
        # Scrape pages
        for url, expected_type in urls_to_scrape[:max_pages]:
            print(f"  📄 Scraping: {url[:60]}...")
            page = self.scraper.scrape_page(url)
            if page:
                pages.append(page)
        
        print(f"  ✓ Scraped {len(pages)} pages for {college_name}")
        return pages


class InsightExtractor:
    """
    Extracts structured insights from scraped content.
    Uses pattern matching and NLP to identify what colleges value.
    """
    
    # Patterns for extracting specific information
    PATTERNS = {
        'what_we_look_for': [
            r'we\s+(?:look\s+for|seek|value|want)[:\s]+([^.]+\.)',
            r'ideal\s+(?:candidate|applicant|student)[:\s]+([^.]+\.)',
            r'(?:strong|successful)\s+applicants?\s+(?:demonstrate|show|have)[:\s]+([^.]+\.)',
            r'we\s+(?:consider|evaluate|assess)[:\s]+([^.]+\.)',
        ],
        'activities_valued': [
            r'(?:extracurricular|activities?|involvement)[:\s]+([^.]+\.)',
            r'(?:leadership|community\s+service|volunteer)[:\s]+([^.]+\.)',
            r'we\s+value\s+students?\s+who[:\s]+([^.]+\.)',
        ],
        'awards_mentioned': [
            r'((?:national\s+merit|ap\s+scholar|honor\s+roll|dean\'s\s+list)[^.]*\.)',
            r'((?:olympiad|competition|award|recognition)[^.]*\.)',
        ],
        'essay_topics': [
            r'essay\s+(?:prompt|topic|question)[:\s]+([^.]+\.)',
            r'(?:write|tell\s+us)\s+about[:\s]+([^.]+\.)',
        ],
        'research_opportunities': [
            r'(?:research\s+opportunit|undergraduate\s+research)[:\s]+([^.]+\.)',
            r'(?:work\s+with\s+faculty|lab|laboratory)[:\s]+([^.]+\.)',
        ],
    }
    
    # Keywords that indicate valued qualities
    VALUED_QUALITIES = [
        'leadership', 'initiative', 'creativity', 'intellectual curiosity',
        'community service', 'passion', 'dedication', 'commitment',
        'collaboration', 'innovation', 'diversity', 'resilience',
        'academic excellence', 'critical thinking', 'problem solving',
        'communication', 'teamwork', 'integrity', 'authenticity',
    ]
    
    # Common extracurricular categories
    EC_CATEGORIES = {
        'stem': ['robotics', 'science olympiad', 'math', 'coding', 'engineering', 'research'],
        'arts': ['music', 'theater', 'art', 'dance', 'orchestra', 'band', 'choir'],
        'athletics': ['varsity', 'jv', 'captain', 'sport', 'athletic', 'team'],
        'leadership': ['president', 'founder', 'captain', 'editor', 'leader', 'officer'],
        'service': ['volunteer', 'community service', 'nonprofit', 'charity', 'outreach'],
        'academic': ['honor society', 'academic team', 'debate', 'model un', 'quiz bowl'],
        'journalism': ['newspaper', 'yearbook', 'magazine', 'broadcast', 'media'],
        'business': ['deca', 'fbla', 'entrepreneur', 'business', 'finance'],
    }
    
    def extract_insights(
        self,
        college_name: str,
        pages: List[ScrapedPage],
    ) -> CollegeInsights:
        """
        Extract structured insights from scraped pages.
        """
        # Combine all content
        all_content = "\n\n".join([p.content for p in pages])
        all_content_lower = all_content.lower()
        
        # Extract using patterns
        what_they_look_for = self._extract_pattern_matches(
            all_content, self.PATTERNS['what_we_look_for']
        )
        
        # Find valued qualities mentioned
        valued_qualities = [
            q for q in self.VALUED_QUALITIES
            if q in all_content_lower
        ]
        what_they_look_for.extend(valued_qualities)
        
        # Extract activity information
        valued_activities = self._extract_valued_activities(all_content)
        
        # Extract clubs and organizations
        clubs = self._extract_clubs(pages)
        
        # Extract leadership opportunities
        leadership = self._extract_leadership_opportunities(all_content)
        
        # Extract research programs
        research = self._extract_pattern_matches(
            all_content, self.PATTERNS['research_opportunities']
        )
        
        # Extract awards mentioned
        awards = self._extract_pattern_matches(
            all_content, self.PATTERNS['awards_mentioned']
        )
        
        # Extract essay topics
        essays = self._extract_pattern_matches(
            all_content, self.PATTERNS['essay_topics']
        )
        
        # Extract scholarships
        scholarships = self._extract_scholarships(all_content)
        
        # Extract application tips
        tips = self._extract_application_tips(all_content)
        
        # Calculate confidence score
        confidence = self._calculate_confidence(pages, what_they_look_for, valued_activities)
        
        return CollegeInsights(
            college_name=college_name,
            admission_philosophy=self._extract_admission_philosophy(all_content),
            what_they_look_for=list(set(what_they_look_for))[:20],
            application_tips=tips[:10],
            essay_topics=essays[:5],
            valued_activities=valued_activities[:15],
            clubs_organizations=clubs[:50],
            leadership_opportunities=leadership[:10],
            community_service=self._extract_community_service(all_content)[:10],
            research_programs=research[:10],
            internship_programs=self._extract_internships(all_content)[:10],
            special_programs=self._extract_special_programs(all_content)[:10],
            notable_awards_mentioned=awards[:10],
            scholarship_opportunities=scholarships[:10],
            sources=[p.url for p in pages],
            last_updated=datetime.now().isoformat(),
            confidence_score=confidence,
        )
    
    def _extract_pattern_matches(self, content: str, patterns: List[str]) -> List[str]:
        """Extract matches from content using regex patterns."""
        matches = []
        for pattern in patterns:
            found = re.findall(pattern, content, re.IGNORECASE)
            matches.extend(found)
        return [m.strip() for m in matches if len(m.strip()) > 10]
    
    def _extract_valued_activities(self, content: str) -> List[str]:
        """Extract activities that the college seems to value."""
        activities = []
        content_lower = content.lower()
        
        for category, keywords in self.EC_CATEGORIES.items():
            for keyword in keywords:
                if keyword in content_lower:
                    # Find the context around the keyword
                    idx = content_lower.find(keyword)
                    start = max(0, idx - 50)
                    end = min(len(content), idx + 100)
                    context = content[start:end]
                    activities.append(f"{category}: {keyword}")
        
        return list(set(activities))
    
    def _extract_clubs(self, pages: List[ScrapedPage]) -> List[Dict]:
        """Extract clubs and organizations from club-specific pages."""
        clubs = []
        
        # Focus on club pages
        club_pages = [p for p in pages if p.page_type in ['clubs', 'student_life']]
        
        for page in club_pages:
            # Look for list items or headers that might be club names
            lines = page.content.split('\n')
            
            for line in lines:
                line = line.strip()
                # Club names are often short, capitalized
                if 10 < len(line) < 100 and not line.endswith('.'):
                    # Check if it looks like a club name
                    if any(word in line.lower() for word in ['club', 'society', 'association', 'team', 'organization']):
                        clubs.append({
                            'name': line,
                            'source': page.url,
                        })
        
        return clubs
    
    def _extract_leadership_opportunities(self, content: str) -> List[str]:
        """Extract leadership opportunities mentioned."""
        opportunities = []
        
        leadership_patterns = [
            r'(?:student\s+government|student\s+council)',
            r'(?:resident\s+advisor|ra\s+position)',
            r'(?:orientation\s+leader|peer\s+mentor)',
            r'(?:club\s+president|organization\s+leader)',
            r'(?:team\s+captain)',
        ]
        
        for pattern in leadership_patterns:
            if re.search(pattern, content, re.IGNORECASE):
                match = re.search(pattern, content, re.IGNORECASE)
                if match:
                    opportunities.append(match.group())
        
        return list(set(opportunities))
    
    def _extract_community_service(self, content: str) -> List[str]:
        """Extract community service opportunities."""
        service = []
        
        patterns = [
            r'(?:volunteer|community\s+service|service\s+learning)[^.]*\.',
            r'(?:nonprofit|outreach|civic\s+engagement)[^.]*\.',
        ]
        
        for pattern in patterns:
            matches = re.findall(pattern, content, re.IGNORECASE)
            service.extend(matches)
        
        return [s.strip() for s in service if len(s) > 20]
    
    def _extract_scholarships(self, content: str) -> List[Dict]:
        """Extract scholarship information."""
        scholarships = []
        
        # Look for scholarship mentions
        pattern = r'([A-Z][A-Za-z\s]+(?:Scholarship|Award|Fellowship|Grant))[:\s]*([^.]*\.)?'
        matches = re.findall(pattern, content)
        
        for name, description in matches:
            if len(name) > 5:
                scholarships.append({
                    'name': name.strip(),
                    'description': (description or '').strip(),
                })
        
        return scholarships
    
    def _extract_internships(self, content: str) -> List[str]:
        """Extract internship opportunities."""
        internships = []
        
        patterns = [
            r'(?:internship|intern\s+program)[^.]*\.',
            r'(?:co-op|cooperative\s+education)[^.]*\.',
            r'(?:career\s+services|job\s+placement)[^.]*\.',
        ]
        
        for pattern in patterns:
            matches = re.findall(pattern, content, re.IGNORECASE)
            internships.extend(matches)
        
        return [i.strip() for i in internships]
    
    def _extract_special_programs(self, content: str) -> List[str]:
        """Extract special programs like honors, study abroad, etc."""
        programs = []
        
        patterns = [
            r'(?:honors\s+program|honors\s+college)[^.]*\.',
            r'(?:study\s+abroad|international\s+exchange)[^.]*\.',
            r'(?:first-year\s+experience|freshman\s+program)[^.]*\.',
            r'(?:living-learning\s+community)[^.]*\.',
        ]
        
        for pattern in patterns:
            matches = re.findall(pattern, content, re.IGNORECASE)
            programs.extend(matches)
        
        return [p.strip() for p in programs]
    
    def _extract_admission_philosophy(self, content: str) -> str:
        """Extract the college's admission philosophy."""
        patterns = [
            r'(?:our\s+admission|our\s+review)\s+(?:process|philosophy)[^.]*\.[^.]*\.',
            r'(?:holistic\s+review|holistic\s+approach)[^.]*\.',
            r'(?:we\s+believe|our\s+mission)[^.]*admission[^.]*\.',
        ]
        
        for pattern in patterns:
            match = re.search(pattern, content, re.IGNORECASE)
            if match:
                return match.group().strip()
        
        return ""
    
    def _extract_application_tips(self, content: str) -> List[str]:
        """Extract application tips and advice."""
        tips = []
        
        patterns = [
            r'(?:tip|advice|recommendation)[:\s]+([^.]+\.)',
            r'(?:we\s+recommend|we\s+suggest|we\s+encourage)[:\s]+([^.]+\.)',
            r'(?:strong\s+applications?\s+(?:include|have|show))[:\s]+([^.]+\.)',
        ]
        
        for pattern in patterns:
            matches = re.findall(pattern, content, re.IGNORECASE)
            tips.extend(matches)
        
        return [t.strip() for t in tips if len(t) > 20]
    
    def _calculate_confidence(
        self,
        pages: List[ScrapedPage],
        what_they_look_for: List[str],
        activities: List[str],
    ) -> float:
        """Calculate confidence score for extracted insights."""
        score = 0.0
        
        # More pages = higher confidence
        score += min(30, len(pages) * 5)
        
        # Found admission-specific pages
        if any(p.page_type == 'admission' for p in pages):
            score += 20
        
        # Found club pages
        if any(p.page_type == 'clubs' for p in pages):
            score += 15
        
        # Extracted meaningful insights
        score += min(20, len(what_they_look_for) * 2)
        score += min(15, len(activities))
        
        return min(100, score)


class CollegeInsightsScraper:
    """
    Main class that orchestrates the entire scraping pipeline.
    """
    
    def __init__(
        self,
        cache_dir: str = "data/scraped_cache",
        rate_limit: float = 2.0,
    ):
        self.scraper = WebScraper(cache_dir=cache_dir, rate_limit=rate_limit)
        self.crawler = CollegeWebCrawler(self.scraper)
        self.extractor = InsightExtractor()
    
    def get_college_insights(
        self,
        college_name: str,
        website: str,
        max_pages: int = 15,
    ) -> CollegeInsights:
        """
        Get comprehensive insights about what a college values.
        
        Args:
            college_name: Name of the college
            website: College's main website URL
            max_pages: Maximum pages to scrape
            
        Returns:
            CollegeInsights with extracted information
        """
        # Crawl the website
        pages = self.crawler.crawl_college(college_name, website, max_pages)
        
        if not pages:
            print(f"⚠️ No pages scraped for {college_name}")
            return CollegeInsights(
                college_name=college_name,
                admission_philosophy="",
                what_they_look_for=[],
                application_tips=[],
                essay_topics=[],
                valued_activities=[],
                clubs_organizations=[],
                leadership_opportunities=[],
                community_service=[],
                research_programs=[],
                internship_programs=[],
                special_programs=[],
                notable_awards_mentioned=[],
                scholarship_opportunities=[],
                sources=[],
                last_updated=datetime.now().isoformat(),
                confidence_score=0.0,
            )
        
        # Extract insights
        insights = self.extractor.extract_insights(college_name, pages)
        
        return insights
    
    def scrape_batch(
        self,
        colleges: List[Dict],  # [{'name': 'MIT', 'website': 'https://mit.edu'}, ...]
        max_pages_per_college: int = 10,
    ) -> List[CollegeInsights]:
        """
        Scrape multiple colleges.
        """
        results = []
        
        for i, college in enumerate(colleges, 1):
            print(f"\n[{i}/{len(colleges)}] Processing {college['name']}...")
            
            try:
                insights = self.get_college_insights(
                    college['name'],
                    college['website'],
                    max_pages_per_college,
                )
                results.append(insights)
                
                # Save intermediate results
                self._save_insights(insights)
                
            except Exception as e:
                print(f"❌ Error processing {college['name']}: {e}")
        
        return results
    
    def _save_insights(self, insights: CollegeInsights):
        """Save insights to JSON file."""
        output_dir = Path("data/college_insights")
        output_dir.mkdir(parents=True, exist_ok=True)
        
        filename = insights.college_name.replace(' ', '_').lower() + '_insights.json'
        filepath = output_dir / filename
        
        with open(filepath, 'w') as f:
            json.dump(asdict(insights), f, indent=2)
        
        print(f"  💾 Saved insights to {filepath}")


# =============================================================================
# Database Integration
# =============================================================================

def store_insights_in_db(insights: CollegeInsights) -> bool:
    """
    Store scraped insights in the database.
    Creates new tables if needed.
    """
    import sqlite3
    from pathlib import Path
    
    db_path = Path(__file__).parent.parent.parent / "data" / "college_compass.db"
    
    conn = sqlite3.connect(str(db_path))
    cursor = conn.cursor()
    
    # Create insights table if not exists
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS college_insights (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            college_name TEXT NOT NULL UNIQUE,
            admission_philosophy TEXT,
            what_they_look_for JSON,
            application_tips JSON,
            essay_topics JSON,
            valued_activities JSON,
            clubs_count INTEGER,
            leadership_opportunities JSON,
            community_service JSON,
            research_programs JSON,
            special_programs JSON,
            notable_awards JSON,
            scholarships JSON,
            sources JSON,
            confidence_score REAL,
            last_updated TIMESTAMP,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    
    # Upsert insights
    cursor.execute("""
        INSERT OR REPLACE INTO college_insights (
            college_name, admission_philosophy, what_they_look_for,
            application_tips, essay_topics, valued_activities, clubs_count,
            leadership_opportunities, community_service, research_programs,
            special_programs, notable_awards, scholarships, sources,
            confidence_score, last_scraped
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        insights.college_name,
        insights.admission_philosophy,
        json.dumps(insights.what_they_look_for),
        json.dumps(insights.application_tips),
        json.dumps(insights.essay_topics),
        json.dumps(insights.valued_activities),
        len(insights.clubs_organizations),
        json.dumps(insights.leadership_opportunities),
        json.dumps(insights.community_service),
        json.dumps(insights.research_programs),
        json.dumps(insights.special_programs),
        json.dumps(insights.notable_awards_mentioned),
        json.dumps(insights.scholarship_opportunities),
        json.dumps(insights.sources),
        insights.confidence_score,
        insights.last_updated,
    ))
    
    conn.commit()
    conn.close()
    
    return True


# =============================================================================
# CLI Interface
# =============================================================================

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Scrape college websites for insights")
    parser.add_argument("--college", type=str, help="College name to scrape")
    parser.add_argument("--website", type=str, help="College website URL")
    parser.add_argument("--batch", action="store_true", help="Scrape all colleges in database")
    parser.add_argument("--max-pages", type=int, default=10, help="Max pages per college")
    
    args = parser.parse_args()
    
    scraper = CollegeInsightsScraper()
    
    if args.college and args.website:
        # Single college
        print(f"🔍 Scraping {args.college}...")
        insights = scraper.get_college_insights(
            args.college,
            args.website,
            args.max_pages,
        )
        
        print(f"\n📊 Results for {args.college}:")
        print(f"  Confidence Score: {insights.confidence_score:.1f}%")
        print(f"  What they look for: {len(insights.what_they_look_for)} items")
        print(f"  Valued activities: {len(insights.valued_activities)} items")
        print(f"  Clubs found: {len(insights.clubs_organizations)}")
        print(f"  Sources: {len(insights.sources)} pages")
        
        # Store in database
        store_insights_in_db(insights)
        print("✅ Stored in database")
        
    elif args.batch:
        # Batch scrape from database
        from backend.database import CollegeDB
        
        colleges = CollegeDB.get_all()
        colleges_with_websites = [
            {'name': c['name'], 'website': c['website']}
            for c in colleges
            if c.get('website')
        ]
        
        print(f"📚 Found {len(colleges_with_websites)} colleges with websites")
        
        results = scraper.scrape_batch(colleges_with_websites, args.max_pages)
        
        # Store all in database
        for insights in results:
            store_insights_in_db(insights)
        
        print(f"\n✅ Scraped and stored {len(results)} colleges")
        
    else:
        # Example usage
        print("🎓 College Insights Scraper")
        print("\nExample usage:")
        print("  python college_scraper.py --college 'MIT' --website 'https://www.mit.edu'")
        print("  python college_scraper.py --batch --max-pages 15")
        
        # Quick demo
        print("\n🔍 Running demo with MIT...")
        insights = scraper.get_college_insights(
            "Massachusetts Institute of Technology",
            "https://www.mit.edu",
            max_pages=5,
        )
        
        print(f"\n📊 Demo Results:")
        print(f"  What they look for: {insights.what_they_look_for[:5]}")
        print(f"  Valued activities: {insights.valued_activities[:5]}")
