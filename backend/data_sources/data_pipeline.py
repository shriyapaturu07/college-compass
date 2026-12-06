"""
Unified Data Pipeline for College Compass

Combines multiple data sources:
1. Web Scraping (extracurriculars, awards, what colleges value)
2. College Scorecard API (official stats)
3. RAG Pipeline (supplemental data)

Priority: Scraped > API > RAG for qualitative data
Priority: API > Scraped > RAG for quantitative data
"""
import os
import json
from pathlib import Path
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, asdict

from dotenv import load_dotenv

load_dotenv()


@dataclass
class UnifiedCollegeData:
    """Complete college data from all sources."""
    # Basic info
    name: str
    location: str
    website: str
    college_type: str  # public/private
    
    # Admission stats (from API/RAG)
    acceptance_rate: Optional[float]
    avg_gpa: Optional[float]
    avg_sat: Optional[int]
    avg_act: Optional[int]
    enrollment: Optional[int]
    
    # Cost (from API)
    tuition_in_state: Optional[int]
    tuition_out_of_state: Optional[int]
    
    # Deadlines (verified/scraped)
    application_deadline: Optional[str]
    early_deadline: Optional[str]
    
    # Rankings
    us_news_rank: Optional[int]
    
    # Scraped insights (what they VALUE)
    admission_philosophy: str
    what_they_look_for: List[str]
    valued_activities: List[str]
    leadership_opportunities: List[str]
    research_programs: List[str]
    special_programs: List[str]
    notable_awards: List[str]
    application_tips: List[str]
    
    # Clubs/orgs count
    clubs_count: int
    
    # Data quality
    data_sources: List[str]
    confidence_score: float
    last_updated: str


class CollegeDataPipeline:
    """
    Orchestrates data collection from all sources.
    """
    
    def __init__(
        self,
        enable_scraping: bool = True,
        enable_scorecard: bool = True,
        enable_rag: bool = True,
        scorecard_api_key: Optional[str] = None,
    ):
        self.enable_scraping = enable_scraping
        self.enable_scorecard = enable_scorecard
        self.enable_rag = enable_rag
        self.scorecard_api_key = scorecard_api_key or os.getenv("COLLEGE_SCORECARD_API_KEY")
        
        # Lazy-load components
        self._scraper = None
        self._scorecard = None
        self._rag = None
    
    @property
    def scraper(self):
        if self._scraper is None and self.enable_scraping:
            from backend.data_sources.college_scraper import CollegeInsightsScraper
            self._scraper = CollegeInsightsScraper()
        return self._scraper
    
    @property
    def scorecard(self):
        if self._scorecard is None and self.enable_scorecard and self.scorecard_api_key:
            from backend.data_sources.college_scorecard import CollegeScorecardAPI
            self._scorecard = CollegeScorecardAPI(self.scorecard_api_key)
        return self._scorecard
    
    @property
    def rag(self):
        if self._rag is None and self.enable_rag:
            from backend.rag_college_info import CollegeRAG
            try:
                self._rag = CollegeRAG()
            except Exception as e:
                print(f"⚠️ RAG not available: {e}")
                self._rag = None
        return self._rag
    
    def fetch_college_data(
        self,
        college_name: str,
        website: str,
        force_refresh: bool = False,
    ) -> UnifiedCollegeData:
        """
        Fetch comprehensive college data from all sources.
        
        Args:
            college_name: Name of the college
            website: College website URL
            force_refresh: Bypass cache and re-fetch
            
        Returns:
            UnifiedCollegeData with merged information
        """
        print(f"\n📚 Fetching data for {college_name}...")
        
        data_sources = []
        scraped_data = {}
        api_data = {}
        rag_data = {}
        
        # 1. Web Scraping (qualitative insights)
        if self.scraper:
            print("  🕷️ Scraping website...")
            try:
                insights = self.scraper.get_college_insights(
                    college_name, website, max_pages=10
                )
                scraped_data = asdict(insights)
                data_sources.append('web_scraping')
                print(f"    ✓ Scraped {len(insights.sources)} pages")
            except Exception as e:
                print(f"    ⚠️ Scraping error: {e}")
        
        # 2. College Scorecard API (quantitative stats)
        if self.scorecard:
            print("  📊 Fetching from College Scorecard...")
            try:
                api_data = self.scorecard.get_college(college_name) or {}
                if api_data:
                    data_sources.append('college_scorecard')
                    print(f"    ✓ Got official stats")
            except Exception as e:
                print(f"    ⚠️ Scorecard error: {e}")
        
        # 3. RAG Pipeline (fill gaps)
        if self.rag and not api_data.get('acceptance_rate'):
            print("  🤖 Using RAG for missing data...")
            try:
                rag_data = self.rag.extract_college_info(college_name, use_search=True)
                data_sources.append('rag')
                print(f"    ✓ RAG extraction complete")
            except Exception as e:
                print(f"    ⚠️ RAG error: {e}")
        
        # Merge data with priority
        unified = self._merge_data(
            college_name, website, scraped_data, api_data, rag_data, data_sources
        )
        
        print(f"  ✅ Data merge complete (confidence: {unified.confidence_score:.0f}%)")
        
        return unified
    
    def _merge_data(
        self,
        college_name: str,
        website: str,
        scraped: Dict,
        api: Dict,
        rag: Dict,
        sources: List[str],
    ) -> UnifiedCollegeData:
        """
        Merge data from multiple sources with priority rules.
        
        Priority for QUANTITATIVE data: API > RAG > Scraped
        Priority for QUALITATIVE data: Scraped > RAG > API
        """
        
        # Calculate confidence score
        confidence = 0
        if 'web_scraping' in sources:
            confidence += 40
        if 'college_scorecard' in sources:
            confidence += 40
        if 'rag' in sources:
            confidence += 20
        
        # Add confidence from scraped insights
        if scraped.get('confidence_score'):
            confidence = min(100, confidence + scraped['confidence_score'] * 0.2)
        
        return UnifiedCollegeData(
            # Basic info
            name=college_name,
            location=api.get('location') or rag.get('location') or '',
            website=website,
            college_type=api.get('college_type') or rag.get('college_type') or '',
            
            # Admission stats (API > RAG)
            acceptance_rate=api.get('acceptance_rate') or rag.get('acceptance_rate'),
            avg_gpa=api.get('avg_gpa') or rag.get('avg_gpa'),
            avg_sat=api.get('avg_sat') or rag.get('avg_sat'),
            avg_act=api.get('avg_act') or rag.get('avg_act'),
            enrollment=api.get('enrollment') or rag.get('enrollment'),
            
            # Cost (API is authoritative)
            tuition_in_state=api.get('tuition_in_state') or rag.get('tuition_in_state'),
            tuition_out_of_state=api.get('tuition_out_of_state') or rag.get('tuition_out_of_state'),
            
            # Deadlines (RAG > Scraped)
            application_deadline=rag.get('application_deadline'),
            early_deadline=rag.get('early_deadline'),
            
            # Rankings
            us_news_rank=rag.get('us_news_rank'),
            
            # Scraped insights (ONLY from scraping)
            admission_philosophy=scraped.get('admission_philosophy', ''),
            what_they_look_for=scraped.get('what_they_look_for', []),
            valued_activities=scraped.get('valued_activities', []),
            leadership_opportunities=scraped.get('leadership_opportunities', []),
            research_programs=scraped.get('research_programs', []),
            special_programs=scraped.get('special_programs', []),
            notable_awards=scraped.get('notable_awards_mentioned', []),
            application_tips=scraped.get('application_tips', []),
            
            clubs_count=len(scraped.get('clubs_organizations', [])),
            
            # Metadata
            data_sources=sources,
            confidence_score=min(100, confidence),
            last_updated=datetime.now().isoformat(),
        )
    
    def update_college_in_db(self, data: UnifiedCollegeData) -> int:
        """Store unified data in database."""
        from backend.database import CollegeDB, College
        
        # Update main colleges table
        college = College(
            name=data.name,
            location=data.location,
            website=data.website,
            college_type=data.college_type,
            acceptance_rate=data.acceptance_rate,
            avg_gpa=data.avg_gpa,
            avg_sat=data.avg_sat,
            avg_act=data.avg_act,
            enrollment=data.enrollment,
            tuition_in_state=data.tuition_in_state,
            tuition_out_of_state=data.tuition_out_of_state,
            application_deadline=data.application_deadline,
            early_deadline=data.early_deadline,
            us_news_rank=data.us_news_rank,
            data_source=','.join(data.data_sources),
        )
        
        college_id = CollegeDB.upsert(college)
        
        # Update insights table
        self._update_insights_table(college_id, data)
        
        return college_id
    
    def _update_insights_table(self, college_id: int, data: UnifiedCollegeData):
        """Update the college_insights table."""
        import sqlite3
        from pathlib import Path
        
        db_path = Path(__file__).parent.parent.parent / "data" / "college_compass.db"
        conn = sqlite3.connect(str(db_path))
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT OR REPLACE INTO college_insights (
                college_id, college_name, admission_philosophy,
                what_they_look_for, application_tips, valued_activities,
                clubs_count, leadership_opportunities, research_programs,
                special_programs, notable_awards, sources, confidence_score,
                last_scraped
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            college_id,
            data.name,
            data.admission_philosophy,
            json.dumps(data.what_they_look_for),
            json.dumps(data.application_tips),
            json.dumps(data.valued_activities),
            data.clubs_count,
            json.dumps(data.leadership_opportunities),
            json.dumps(data.research_programs),
            json.dumps(data.special_programs),
            json.dumps(data.notable_awards),
            json.dumps(data.data_sources),
            data.confidence_score,
            data.last_updated,
        ))
        
        conn.commit()
        conn.close()
    
    def batch_update(
        self,
        colleges: List[Dict],  # [{'name': 'MIT', 'website': 'https://mit.edu'}, ...]
    ) -> List[UnifiedCollegeData]:
        """
        Update multiple colleges.
        """
        results = []
        
        for i, college in enumerate(colleges, 1):
            print(f"\n[{i}/{len(colleges)}] Processing {college['name']}...")
            
            try:
                data = self.fetch_college_data(
                    college['name'],
                    college['website'],
                )
                
                # Store in database
                self.update_college_in_db(data)
                results.append(data)
                
            except Exception as e:
                print(f"❌ Error processing {college['name']}: {e}")
        
        return results


class EnhancedMatchCalculator:
    """
    Enhanced match calculator that uses scraped insights
    to provide better EC/award matching.
    """
    
    # Activity category mapping
    ACTIVITY_KEYWORDS = {
        'stem': ['robotics', 'science', 'math', 'coding', 'engineering', 'research', 'olympiad', 'computer'],
        'arts': ['music', 'theater', 'art', 'dance', 'orchestra', 'band', 'choir', 'creative', 'film'],
        'athletics': ['varsity', 'sport', 'captain', 'athletic', 'team', 'competition'],
        'leadership': ['president', 'founder', 'captain', 'editor', 'leader', 'officer', 'council'],
        'service': ['volunteer', 'community', 'nonprofit', 'charity', 'outreach', 'service'],
        'academic': ['honor', 'debate', 'model un', 'quiz bowl', 'academic team'],
        'journalism': ['newspaper', 'yearbook', 'magazine', 'broadcast', 'media'],
        'business': ['deca', 'fbla', 'entrepreneur', 'business', 'finance', 'marketing'],
        'international': ['international', 'global', 'cultural', 'language', 'exchange'],
    }
    
    def __init__(self):
        self.insights_cache = {}
    
    def get_college_insights(self, college_name: str) -> Optional[Dict]:
        """Get college insights from database."""
        if college_name in self.insights_cache:
            return self.insights_cache[college_name]
        
        import sqlite3
        from pathlib import Path
        
        db_path = Path(__file__).parent.parent.parent / "data" / "college_compass.db"
        
        try:
            conn = sqlite3.connect(str(db_path))
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            
            cursor.execute("""
                SELECT * FROM college_insights WHERE college_name LIKE ?
            """, (f"%{college_name}%",))
            
            row = cursor.fetchone()
            conn.close()
            
            if row:
                data = dict(row)
                # Parse JSON fields
                for field in ['what_they_look_for', 'valued_activities', 
                              'leadership_opportunities', 'research_programs',
                              'special_programs', 'notable_awards', 'application_tips']:
                    if data.get(field):
                        try:
                            data[field] = json.loads(data[field])
                        except:
                            data[field] = []
                
                self.insights_cache[college_name] = data
                return data
        except:
            pass
        
        return None
    
    def calculate_ec_match(
        self,
        student_ecs: List[Dict],  # Student's extracurriculars
        college_name: str,
    ) -> Dict:
        """
        Calculate how well a student's ECs match what a college values.
        
        Returns:
            Dict with match score and detailed breakdown
        """
        insights = self.get_college_insights(college_name)
        
        if not insights:
            return {
                'score': 50,  # Neutral score if no data
                'breakdown': {},
                'recommendations': ['No college insights available'],
            }
        
        score = 0
        breakdown = {}
        recommendations = []
        
        # Categorize student's activities
        student_categories = self._categorize_activities(student_ecs)
        
        # Get what college values
        valued_activities = insights.get('valued_activities', [])
        what_they_look_for = insights.get('what_they_look_for', [])
        
        # Check overlap
        college_values_lower = ' '.join(valued_activities + what_they_look_for).lower()
        
        # Score based on category matches
        for category, activities in student_categories.items():
            # Check if college values this category
            category_keywords = self.ACTIVITY_KEYWORDS.get(category, [])
            relevance = sum(1 for kw in category_keywords if kw in college_values_lower)
            
            if relevance > 0:
                points = min(15, len(activities) * 5 * (relevance / len(category_keywords)))
                score += points
                breakdown[category] = {
                    'activities': activities,
                    'points': points,
                    'relevance': 'High' if relevance > 2 else 'Medium',
                }
            else:
                breakdown[category] = {
                    'activities': activities,
                    'points': len(activities) * 2,  # Base points
                    'relevance': 'Standard',
                }
                score += len(activities) * 2
        
        # Bonus for leadership
        if insights.get('leadership_opportunities'):
            leadership_ecs = [e for e in student_ecs if e.get('is_leadership')]
            if leadership_ecs:
                score += min(15, len(leadership_ecs) * 5)
                breakdown['leadership_bonus'] = {
                    'count': len(leadership_ecs),
                    'points': min(15, len(leadership_ecs) * 5),
                }
        
        # Bonus for research if college emphasizes it
        if insights.get('research_programs'):
            research_ecs = [e for e in student_ecs 
                          if 'research' in e.get('activity_name', '').lower() or
                          e.get('category') == 'Academic']
            if research_ecs:
                score += 10
                breakdown['research_bonus'] = {
                    'count': len(research_ecs),
                    'points': 10,
                }
            else:
                recommendations.append(
                    f"{college_name} emphasizes research - consider getting research experience"
                )
        
        # Generate recommendations
        for category, keywords in self.ACTIVITY_KEYWORDS.items():
            if any(kw in college_values_lower for kw in keywords):
                if category not in student_categories:
                    recommendations.append(
                        f"{college_name} values {category} - consider activities in this area"
                    )
        
        # Normalize score to 0-100
        final_score = min(100, score)
        
        return {
            'score': final_score,
            'breakdown': breakdown,
            'recommendations': recommendations[:5],
            'college_values': valued_activities[:10],
        }
    
    def calculate_awards_match(
        self,
        student_awards: List[Dict],
        college_name: str,
    ) -> Dict:
        """
        Calculate how well a student's awards match what a college mentions.
        """
        insights = self.get_college_insights(college_name)
        
        if not insights:
            return {
                'score': 50,
                'breakdown': {},
                'recommendations': [],
            }
        
        score = 0
        breakdown = {}
        
        notable_awards = insights.get('notable_awards', [])
        notable_lower = ' '.join(notable_awards).lower()
        
        for award in student_awards:
            award_name = award.get('award_name', '').lower()
            level = award.get('level', 'School')
            
            # Check if this award type is mentioned by the college
            is_mentioned = any(
                keyword in notable_lower 
                for keyword in award_name.split()
                if len(keyword) > 3
            )
            
            # Score based on level and relevance
            level_points = {
                'International': 20,
                'National': 15,
                'State': 10,
                'Regional': 6,
                'Local': 4,
                'School': 2,
            }
            
            points = level_points.get(level, 2)
            if is_mentioned:
                points *= 1.5  # Bonus if college mentions this type
            
            score += points
            
            breakdown[award.get('award_name', 'Unknown')] = {
                'level': level,
                'points': points,
                'mentioned_by_college': is_mentioned,
            }
        
        return {
            'score': min(100, score),
            'breakdown': breakdown,
            'college_mentions': notable_awards[:5],
        }
    
    def _categorize_activities(self, activities: List[Dict]) -> Dict[str, List[str]]:
        """Categorize activities into types."""
        categorized = {}
        
        for activity in activities:
            name = activity.get('activity_name', '').lower()
            category = activity.get('category', '').lower()
            
            # Try to match to our categories
            matched = False
            for cat, keywords in self.ACTIVITY_KEYWORDS.items():
                if any(kw in name or kw in category for kw in keywords):
                    if cat not in categorized:
                        categorized[cat] = []
                    categorized[cat].append(activity.get('activity_name', ''))
                    matched = True
                    break
            
            if not matched:
                if 'other' not in categorized:
                    categorized['other'] = []
                categorized['other'].append(activity.get('activity_name', ''))
        
        return categorized


# =============================================================================
# CLI Interface
# =============================================================================

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="College Data Pipeline")
    parser.add_argument("--college", type=str, help="College name")
    parser.add_argument("--website", type=str, help="College website")
    parser.add_argument("--batch", action="store_true", help="Update all colleges")
    parser.add_argument("--no-scraping", action="store_true", help="Disable web scraping")
    parser.add_argument("--no-rag", action="store_true", help="Disable RAG")
    
    args = parser.parse_args()
    
    pipeline = CollegeDataPipeline(
        enable_scraping=not args.no_scraping,
        enable_rag=not args.no_rag,
    )
    
    if args.college and args.website:
        # Single college
        data = pipeline.fetch_college_data(args.college, args.website)
        pipeline.update_college_in_db(data)
        
        print(f"\n📊 Results for {args.college}:")
        print(f"  Acceptance Rate: {data.acceptance_rate}")
        print(f"  What They Look For: {data.what_they_look_for[:5]}")
        print(f"  Valued Activities: {data.valued_activities[:5]}")
        print(f"  Confidence: {data.confidence_score}%")
        
    elif args.batch:
        from backend.database import CollegeDB
        
        colleges = CollegeDB.get_all()
        colleges_with_sites = [
            {'name': c['name'], 'website': c['website']}
            for c in colleges if c.get('website')
        ]
        
        results = pipeline.batch_update(colleges_with_sites[:10])  # Limit for testing
        print(f"\n✅ Updated {len(results)} colleges")
        
    else:
        print("Usage:")
        print("  python data_pipeline.py --college 'MIT' --website 'https://mit.edu'")
        print("  python data_pipeline.py --batch")
