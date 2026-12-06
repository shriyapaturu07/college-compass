"""
College Scorecard API Integration

Free API from the US Department of Education.
Get your API key at: https://api.data.gov/signup/

Provides official data on:
- Admission rates
- SAT/ACT scores  
- Tuition costs
- Enrollment
- Graduation rates
- Post-graduation earnings

Data is updated annually and is the most reliable source for quantitative metrics.
"""
import os
import requests
from typing import Dict, List, Optional
from datetime import datetime

from dotenv import load_dotenv

load_dotenv()


class CollegeScorecardAPI:
    """
    Client for the College Scorecard API.
    
    Documentation: https://collegescorecard.ed.gov/data/documentation/
    """
    
    BASE_URL = "https://api.data.gov/ed/collegescorecard/v1/schools"
    
    # Fields we want to retrieve
    DEFAULT_FIELDS = [
        # School info
        "id",
        "school.name",
        "school.city",
        "school.state",
        "school.school_url",
        "school.ownership",  # 1=public, 2=private nonprofit, 3=private for-profit
        
        # Admissions
        "latest.admissions.admission_rate.overall",
        "latest.admissions.sat_scores.average.overall",
        "latest.admissions.sat_scores.midpoint.math",
        "latest.admissions.sat_scores.midpoint.critical_reading",
        "latest.admissions.act_scores.midpoint.cumulative",
        "latest.admissions.act_scores.midpoint.english",
        "latest.admissions.act_scores.midpoint.math",
        
        # Student body
        "latest.student.size",
        "latest.student.enrollment.all",
        
        # Cost
        "latest.cost.tuition.in_state",
        "latest.cost.tuition.out_of_state",
        "latest.cost.attendance.academic_year",
        "latest.cost.avg_net_price.overall",
        
        # Completion
        "latest.completion.completion_rate_4yr_150nt",
        "latest.completion.completion_rate_less_than_4yr_150nt",
        
        # Retention
        "latest.student.retention_rate.four_year.full_time",
        
        # Earnings
        "latest.earnings.10_yrs_after_entry.median",
        "latest.earnings.6_yrs_after_entry.median",
        
        # Programs/Majors (percentage of degrees awarded)
        "latest.academics.program_percentage.computer",
        "latest.academics.program_percentage.engineering",
        "latest.academics.program_percentage.biological",
        "latest.academics.program_percentage.business_marketing",
        "latest.academics.program_percentage.social_science",
    ]
    
    OWNERSHIP_MAP = {
        1: "public",
        2: "private",
        3: "private for-profit",
    }
    
    def __init__(self, api_key: Optional[str] = None):
        """
        Initialize the API client.
        
        Args:
            api_key: College Scorecard API key. Get one at https://api.data.gov/signup/
        """
        self.api_key = api_key or os.getenv("COLLEGE_SCORECARD_API_KEY")
        
        if not self.api_key:
            raise ValueError(
                "College Scorecard API key required. "
                "Get a free key at https://api.data.gov/signup/ "
                "and set COLLEGE_SCORECARD_API_KEY in .env"
            )
    
    def get_college(self, name: str) -> Optional[Dict]:
        """
        Get data for a specific college by name.
        
        Args:
            name: College name (partial match supported)
            
        Returns:
            Dict with college data or None if not found
        """
        params = {
            "api_key": self.api_key,
            "school.name": name,
            "fields": ",".join(self.DEFAULT_FIELDS),
            "per_page": 5,  # Get a few results for fuzzy matching
        }
        
        try:
            response = requests.get(self.BASE_URL, params=params, timeout=30)
            response.raise_for_status()
            data = response.json()
            
            results = data.get("results", [])
            
            if not results:
                return None
            
            # Find best match
            name_lower = name.lower()
            for result in results:
                result_name = result.get("school.name", "").lower()
                if name_lower in result_name or result_name in name_lower:
                    return self._transform_result(result)
            
            # Return first result if no exact match
            return self._transform_result(results[0])
            
        except requests.RequestException as e:
            print(f"API request error: {e}")
            return None
    
    def search_colleges(
        self,
        state: Optional[str] = None,
        min_enrollment: Optional[int] = None,
        max_admission_rate: Optional[float] = None,
        college_type: Optional[str] = None,  # 'public' or 'private'
        page: int = 0,
        per_page: int = 100,
    ) -> List[Dict]:
        """
        Search for colleges with filters.
        
        Args:
            state: Two-letter state code (e.g., 'CA', 'NY')
            min_enrollment: Minimum student enrollment
            max_admission_rate: Maximum admission rate (0-1)
            college_type: 'public' or 'private'
            page: Page number (0-indexed)
            per_page: Results per page (max 100)
            
        Returns:
            List of college dicts
        """
        params = {
            "api_key": self.api_key,
            "page": page,
            "per_page": min(100, per_page),
            "school.degrees_awarded.predominant": "3",  # Bachelor's degree-granting
            "fields": ",".join(self.DEFAULT_FIELDS),
        }
        
        if state:
            params["school.state"] = state.upper()
        
        if min_enrollment:
            params["latest.student.size__range"] = f"{min_enrollment}.."
        
        if max_admission_rate:
            params["latest.admissions.admission_rate.overall__range"] = f"..{max_admission_rate}"
        
        if college_type:
            if college_type.lower() == 'public':
                params["school.ownership"] = "1"
            elif college_type.lower() == 'private':
                params["school.ownership__range"] = "2..3"
        
        try:
            response = requests.get(self.BASE_URL, params=params, timeout=30)
            response.raise_for_status()
            data = response.json()
            
            return [self._transform_result(r) for r in data.get("results", [])]
            
        except requests.RequestException as e:
            print(f"API request error: {e}")
            return []
    
    def get_all_4year_colleges(
        self,
        min_enrollment: int = 500,
    ) -> List[Dict]:
        """
        Get all 4-year degree-granting institutions.
        
        Args:
            min_enrollment: Minimum enrollment to filter small schools
            
        Returns:
            List of all matching colleges
        """
        all_colleges = []
        page = 0
        
        while True:
            results = self.search_colleges(
                min_enrollment=min_enrollment,
                page=page,
                per_page=100,
            )
            
            if not results:
                break
            
            all_colleges.extend(results)
            page += 1
            
            print(f"  Fetched {len(all_colleges)} colleges...")
            
            # Safety limit
            if page > 100:
                break
        
        return all_colleges
    
    def get_colleges_by_state(self, state: str) -> List[Dict]:
        """Get all colleges in a state."""
        return self.search_colleges(state=state, per_page=100)
    
    def _transform_result(self, raw: Dict) -> Dict:
        """Transform API response to our schema."""
        
        # Calculate average SAT if we have components
        sat_math = raw.get("latest.admissions.sat_scores.midpoint.math")
        sat_reading = raw.get("latest.admissions.sat_scores.midpoint.critical_reading")
        avg_sat = raw.get("latest.admissions.sat_scores.average.overall")
        
        if not avg_sat and sat_math and sat_reading:
            avg_sat = sat_math + sat_reading
        
        # Determine top programs
        program_fields = {
            'Computer Science': raw.get("latest.academics.program_percentage.computer"),
            'Engineering': raw.get("latest.academics.program_percentage.engineering"),
            'Biology': raw.get("latest.academics.program_percentage.biological"),
            'Business': raw.get("latest.academics.program_percentage.business_marketing"),
            'Social Sciences': raw.get("latest.academics.program_percentage.social_science"),
        }
        
        # Sort by percentage to get top programs
        top_programs = sorted(
            [(k, v) for k, v in program_fields.items() if v],
            key=lambda x: x[1],
            reverse=True
        )
        top_majors = [p[0] for p in top_programs[:5]]
        
        return {
            # IDs
            "scorecard_id": raw.get("id"),
            
            # Basic info
            "name": raw.get("school.name"),
            "location": f"{raw.get('school.city', '')}, {raw.get('school.state', '')}",
            "state": raw.get("school.state"),
            "website": self._normalize_url(raw.get("school.school_url")),
            "college_type": self.OWNERSHIP_MAP.get(raw.get("school.ownership"), "unknown"),
            
            # Admissions
            "acceptance_rate": raw.get("latest.admissions.admission_rate.overall"),
            "avg_sat": avg_sat,
            "sat_math": sat_math,
            "sat_reading": sat_reading,
            "avg_act": raw.get("latest.admissions.act_scores.midpoint.cumulative"),
            
            # Student body
            "enrollment": raw.get("latest.student.size") or raw.get("latest.student.enrollment.all"),
            
            # Cost
            "tuition_in_state": raw.get("latest.cost.tuition.in_state"),
            "tuition_out_of_state": raw.get("latest.cost.tuition.out_of_state"),
            "total_cost": raw.get("latest.cost.attendance.academic_year"),
            "avg_net_price": raw.get("latest.cost.avg_net_price.overall"),
            
            # Outcomes
            "graduation_rate": raw.get("latest.completion.completion_rate_4yr_150nt"),
            "retention_rate": raw.get("latest.student.retention_rate.four_year.full_time"),
            "median_earnings_10yr": raw.get("latest.earnings.10_yrs_after_entry.median"),
            "median_earnings_6yr": raw.get("latest.earnings.6_yrs_after_entry.median"),
            
            # Programs
            "top_majors": top_majors,
            
            # Metadata
            "data_source": "college_scorecard",
            "data_year": datetime.now().strftime("%Y"),
        }
    
    def _normalize_url(self, url: str) -> str:
        """Ensure URL has http(s) prefix."""
        if not url:
            return ""
        if not url.startswith(('http://', 'https://')):
            return f"https://{url}"
        return url


# =============================================================================
# Convenience functions
# =============================================================================

def quick_lookup(college_name: str) -> Optional[Dict]:
    """Quick lookup for a single college."""
    api = CollegeScorecardAPI()
    return api.get_college(college_name)


def import_all_colleges(min_enrollment: int = 1000) -> int:
    """
    Import all colleges from Scorecard to database.
    
    Returns:
        Number of colleges imported
    """
    from backend.database import CollegeDB, College
    
    api = CollegeScorecardAPI()
    
    print("📊 Fetching all colleges from College Scorecard...")
    colleges = api.get_all_4year_colleges(min_enrollment=min_enrollment)
    
    print(f"📥 Importing {len(colleges)} colleges to database...")
    
    imported = 0
    for i, c in enumerate(colleges, 1):
        try:
            college = College(
                name=c['name'],
                location=c['location'],
                acceptance_rate=c['acceptance_rate'],
                avg_sat=c['avg_sat'],
                avg_act=c['avg_act'],
                enrollment=c['enrollment'],
                tuition_in_state=c['tuition_in_state'],
                tuition_out_of_state=c['tuition_out_of_state'],
                college_type=c['college_type'],
                website=c['website'],
                top_majors=c['top_majors'],
                data_source='college_scorecard',
            )
            CollegeDB.upsert(college)
            imported += 1
            
            if i % 100 == 0:
                print(f"  Imported {i}/{len(colleges)}...")
                
        except Exception as e:
            print(f"  ⚠️ Error importing {c.get('name')}: {e}")
    
    print(f"✅ Imported {imported} colleges")
    return imported


# =============================================================================
# CLI Interface
# =============================================================================

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="College Scorecard API")
    parser.add_argument("--college", type=str, help="Look up a specific college")
    parser.add_argument("--state", type=str, help="Get colleges in a state")
    parser.add_argument("--import-all", action="store_true", help="Import all colleges to DB")
    parser.add_argument("--min-enrollment", type=int, default=1000, help="Minimum enrollment filter")
    
    args = parser.parse_args()
    
    if args.college:
        result = quick_lookup(args.college)
        if result:
            print(f"\n📊 {result['name']}")
            print(f"  Location: {result['location']}")
            print(f"  Type: {result['college_type']}")
            print(f"  Acceptance Rate: {result['acceptance_rate']*100:.1f}%" if result['acceptance_rate'] else "  Acceptance Rate: N/A")
            print(f"  Average SAT: {result['avg_sat']}" if result['avg_sat'] else "  Average SAT: N/A")
            print(f"  Enrollment: {result['enrollment']:,}" if result['enrollment'] else "  Enrollment: N/A")
            print(f"  Tuition (In-State): ${result['tuition_in_state']:,}" if result['tuition_in_state'] else "  Tuition: N/A")
            print(f"  Graduation Rate: {result['graduation_rate']*100:.1f}%" if result['graduation_rate'] else "  Graduation Rate: N/A")
            print(f"  Median Earnings (10yr): ${result['median_earnings_10yr']:,}" if result['median_earnings_10yr'] else "")
        else:
            print(f"❌ College not found: {args.college}")
            
    elif args.state:
        api = CollegeScorecardAPI()
        colleges = api.get_colleges_by_state(args.state)
        print(f"\n📚 Found {len(colleges)} colleges in {args.state}:")
        for c in colleges[:20]:
            rate = f"{c['acceptance_rate']*100:.0f}%" if c['acceptance_rate'] else "N/A"
            print(f"  • {c['name']} ({rate})")
        if len(colleges) > 20:
            print(f"  ... and {len(colleges) - 20} more")
            
    elif args.import_all:
        import_all_colleges(args.min_enrollment)
        
    else:
        print("College Scorecard API Client")
        print("\nUsage:")
        print("  python college_scorecard.py --college 'MIT'")
        print("  python college_scorecard.py --state CA")
        print("  python college_scorecard.py --import-all")
        print("\nGet your free API key at: https://api.data.gov/signup/")
