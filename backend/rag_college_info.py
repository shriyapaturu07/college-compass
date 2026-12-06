"""
RAG Pipeline for College Information Retrieval

Supports multiple LLM backends:
- Ollama (free, local) - DEFAULT
- OpenAI (paid, cloud)

Flow:
1. Input: College name
2. Retrieve: Google search results via SerpAPI (optional)
3. Augment: Feed context to LLM
4. Extract: JSON with acceptance rate, GPA, tuition, majors
5. Store: Save to colleges table
"""
import os
import json
import re
from typing import Dict, Any, Optional, List
from datetime import datetime

import requests
from dotenv import load_dotenv

from .deadline_data import get_deadlines, is_uc_school

load_dotenv()


class CollegeRAG:
    """RAG pipeline for extracting college information."""
    
    EXTRACTION_SCHEMA = {
        "name": "string - Full official college name",
        "location": "string - City, State",
        "acceptance_rate": "float - Acceptance rate as decimal (e.g., 0.05 for 5%)",
        "avg_gpa": "float - Average GPA of admitted students",
        "avg_sat": "integer - Average SAT score (out of 1600)",
        "avg_act": "integer - Average ACT score (out of 36)",
        "tuition": "string - Formatted tuition (e.g., '$56,169')",
        "tuition_in_state": "integer - In-state tuition in dollars",
        "tuition_out_of_state": "integer - Out-of-state tuition in dollars",
        "enrollment": "integer - Total undergraduate enrollment",
        "top_majors": "array - Top 5 popular majors",
        "application_deadline": "string - Regular decision deadline",
        "early_deadline": "string - Early decision/action deadline",
        "college_type": "string - 'public' or 'private'",
        "us_news_rank": "integer - US News national ranking",
        "website": "string - Official website URL"
    }
    
    def __init__(
        self,
        llm_provider: str = "ollama",  # "ollama" or "openai"
        ollama_model: str = "llama3.2",
        ollama_url: str = "http://localhost:11434",
        openai_api_key: Optional[str] = None,
        serpapi_key: Optional[str] = None,
    ):
        """
        Initialize the RAG pipeline.
        
        Args:
            llm_provider: "ollama" (free, local) or "openai" (paid, cloud)
            ollama_model: Ollama model to use (default: llama3.2)
            ollama_url: Ollama API URL
            openai_api_key: OpenAI API key (only needed if using openai)
            serpapi_key: SerpAPI key for live search (optional)
        """
        self.llm_provider = llm_provider
        self.ollama_model = ollama_model
        self.ollama_url = ollama_url
        self.serpapi_key = serpapi_key or os.getenv("SERPAPI_KEY")
        
        if llm_provider == "openai":
            self.openai_api_key = openai_api_key or os.getenv("OPENAI_API_KEY")
            if not self.openai_api_key:
                raise ValueError("OpenAI API key required when using openai provider")
            from openai import OpenAI
            self.openai_client = OpenAI(api_key=self.openai_api_key)
        else:
            # Test Ollama connection
            try:
                response = requests.get(f"{ollama_url}/api/tags", timeout=5)
                if response.status_code != 200:
                    raise ConnectionError("Ollama not responding")
                print(f"✓ Connected to Ollama ({ollama_model})")
            except Exception as e:
                raise ConnectionError(f"Cannot connect to Ollama at {ollama_url}. Is it running? Error: {e}")
    
    def _call_ollama(self, prompt: str, system_prompt: str = "") -> str:
        """Call Ollama API for completion."""
        try:
            response = requests.post(
                f"{self.ollama_url}/api/generate",
                json={
                    "model": self.ollama_model,
                    "prompt": f"{system_prompt}\n\n{prompt}" if system_prompt else prompt,
                    "stream": False,
                    "options": {
                        "temperature": 0.1,
                    }
                },
                timeout=120,
            )
            response.raise_for_status()
            return response.json().get("response", "")
        except Exception as e:
            raise Exception(f"Ollama API error: {e}")
    
    def _call_openai(self, prompt: str, system_prompt: str = "") -> str:
        """Call OpenAI API for completion."""
        response = self.openai_client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt},
            ],
            temperature=0.1,
        )
        return response.choices[0].message.content
    
    def _call_llm(self, prompt: str, system_prompt: str = "") -> str:
        """Call the configured LLM provider."""
        if self.llm_provider == "openai":
            return self._call_openai(prompt, system_prompt)
        else:
            return self._call_ollama(prompt, system_prompt)
    
    def search_google(self, query: str, num_results: int = 5) -> List[Dict]:
        """Search Google via SerpAPI."""
        if not self.serpapi_key:
            return self._fallback_search(query)
        
        try:
            params = {
                "q": query,
                "api_key": self.serpapi_key,
                "num": num_results,
                "engine": "google",
            }
            
            response = requests.get(
                "https://serpapi.com/search",
                params=params,
                timeout=30,
            )
            response.raise_for_status()
            data = response.json()
            
            results = []
            for result in data.get("organic_results", [])[:num_results]:
                results.append({
                    "title": result.get("title", ""),
                    "snippet": result.get("snippet", ""),
                    "link": result.get("link", ""),
                })
            
            if "knowledge_graph" in data:
                kg = data["knowledge_graph"]
                results.append({
                    "title": f"Knowledge Graph: {kg.get('title', '')}",
                    "snippet": kg.get("description", ""),
                    "link": kg.get("website", ""),
                })
            
            return results
            
        except Exception as e:
            print(f"⚠ SerpAPI error: {e}. Using fallback.")
            return self._fallback_search(query)
    
    def _fallback_search(self, query: str) -> List[Dict]:
        """Fallback when SerpAPI is not available."""
        return [{
            "title": "No live search available",
            "snippet": f"Using model knowledge for: {query}",
            "link": "",
        }]
    
    def build_context(self, search_results: List[Dict]) -> str:
        """Build context string from search results."""
        context_parts = []
        for i, result in enumerate(search_results, 1):
            context_parts.append(f"""
Source {i}: {result['title']}
{result['snippet']}
URL: {result['link']}
""")
        return "\n".join(context_parts)
    
    def _extract_json(self, text: str) -> Dict[str, Any]:
        """Extract JSON from LLM response."""
        
        def clean_json(json_str: str) -> str:
            """Clean common JSON issues from LLM output."""
            # Remove commas from numbers (e.g., 14,934 -> 14934)
            # Match number with commas that's followed by valid JSON syntax
            cleaned = re.sub(r':\s*(\d{1,3}(?:,\d{3})+)([,\s\}])', 
                           lambda m: ': ' + m.group(1).replace(',', '') + m.group(2), 
                           json_str)
            return cleaned
        
        # First, try direct parse
        try:
            return json.loads(text)
        except:
            pass
        
        # Try with cleaned JSON
        try:
            return json.loads(clean_json(text))
        except:
            pass
        
        # Try to find JSON block
        json_match = re.search(r'\{[\s\S]*\}', text)
        if json_match:
            json_str = json_match.group()
            try:
                return json.loads(json_str)
            except:
                pass
            try:
                return json.loads(clean_json(json_str))
            except:
                pass
        
        # Try to find ```json blocks
        json_block = re.search(r'```json?\s*([\s\S]*?)\s*```', text)
        if json_block:
            json_str = json_block.group(1)
            try:
                return json.loads(json_str)
            except:
                pass
            try:
                return json.loads(clean_json(json_str))
            except:
                pass
        
        raise ValueError(f"Could not extract JSON from response: {text[:500]}")
    
    def extract_college_info(
        self,
        college_name: str,
        use_search: bool = True,
    ) -> Dict[str, Any]:
        """
        Extract structured college information using RAG.
        
        Args:
            college_name: Name of the college
            use_search: Whether to use live search (requires SerpAPI)
            
        Returns:
            Dictionary with extracted college data
        """
        # Step 1: Search for information with specific queries
        context = ""
        if use_search:
            queries = [
                f"{college_name} acceptance rate 2024 2025",
                f"{college_name} average GPA admitted students requirements",
                f"{college_name} average SAT ACT scores admitted students",
                f"{college_name} undergraduate enrollment student body size",
                f"{college_name} most popular majors top programs",
                f"{college_name} tuition cost in-state out-of-state 2024 2025",
                f"{college_name} freshman application deadline regular decision early action 2025",
            ]
            
            all_results = []
            for query in queries:
                results = self.search_google(query, num_results=2)
                all_results.extend(results)
            
            context = self.build_context(all_results)
            print(f"📊 Gathered {len(all_results)} search results for context")
        
        # Step 2: Build prompt for extraction
        schema_str = json.dumps(self.EXTRACTION_SCHEMA, indent=2)
        
        system_prompt = """You are a college admissions data expert. Extract ACCURATE information from the search results.

CRITICAL EXTRACTION RULES:
1. acceptance_rate: Find "acceptance rate" percentage, convert to decimal (76% = 0.76, 87.5% = 0.875)
2. avg_gpa: Find "average GPA" or "GPA of admitted students" - typically 3.0-4.3 range. For ranges, use midpoint
3. avg_sat: Find "average SAT" or "SAT scores" - must be 400-1600. For ranges, use midpoint
4. avg_act: Find "average ACT" or "ACT scores" - must be 1-36. For ranges, use midpoint
5. enrollment: Find "enrollment", "undergraduate students", "student body size"
6. top_majors: Extract actual MAJORS like "Computer Science", "Biology", "Psychology" - NOT school/college names
7. tuition_in_state/tuition_out_of_state: Find dollar amounts for tuition
8. application_deadline: When must students SUBMIT their application? Common deadlines:
   - UC schools (UCLA, Berkeley, etc.): "November 30"
   - Most private universities: "January 1" or "January 2" 
   - Some state schools: "Rolling" or specific dates
   Format as "Month Day" or use the common deadline if not explicitly stated.
9. early_deadline: Early Action/Decision deadline (usually "November 1" or "November 15"). Use null if school doesn't offer early admission (like UC schools).

OUTPUT RULES:
- Return ONLY valid JSON, no markdown or explanation
- Use null ONLY if data truly not found
- For ranges, calculate and use the midpoint"""

        user_prompt = f"""Extract college information for: {college_name}

Search Context (use ONLY this data):
{context if context else "No search context available. Use your knowledge."}

Required JSON Schema:
{schema_str}

IMPORTANT:
- top_majors must be actual majors/fields of study (e.g., "Computer Science", "Biology", "Psychology") NOT school/college names
- avg_sat should be a number between 400-1600
- avg_act should be a number between 1-36
- enrollment should be total undergraduate students

Return ONLY valid JSON:"""

        # Step 3: Call LLM
        try:
            response = self._call_llm(user_prompt, system_prompt)
            result = self._extract_json(response)
            result["data_source"] = f"rag_{self.llm_provider}"
            result["last_rag_update"] = datetime.now().isoformat()
            
            # Step 4: Override deadlines and admission URL with verified data if available
            verified_data = get_deadlines(college_name)
            if verified_data:
                result["application_deadline"] = verified_data.get("regular")
                result["early_deadline"] = verified_data.get("early")
                if verified_data.get("admission_url"):
                    result["admission_url"] = verified_data.get("admission_url")
                print(f"✓ Using verified data for {college_name}")
            elif is_uc_school(college_name):
                # UC schools all have the same deadline
                result["application_deadline"] = "November 30"
                result["early_deadline"] = None
                print(f"✓ Applied UC deadline for {college_name}")
            
            return result
            
        except json.JSONDecodeError as e:
            print(f"⚠ JSON parse error for {college_name}: {e}")
            # Still try to apply deadlines to error result
            error_result = {
                "name": college_name,
                "error": f"JSON parse error: {e}",
                "data_source": "rag_error",
            }
            verified_data = get_deadlines(college_name)
            if verified_data:
                error_result["application_deadline"] = verified_data.get("regular")
                error_result["early_deadline"] = verified_data.get("early")
                if verified_data.get("admission_url"):
                    error_result["admission_url"] = verified_data.get("admission_url")
            elif is_uc_school(college_name):
                error_result["application_deadline"] = "November 30"
                error_result["early_deadline"] = None
            return error_result
        except Exception as e:
            print(f"⚠ Exception for {college_name}: {e}")
            # Still try to apply deadlines to error result
            error_result = {
                "name": college_name,
                "error": str(e),
                "data_source": "rag_error",
            }
            verified_data = get_deadlines(college_name)
            if verified_data:
                error_result["application_deadline"] = verified_data.get("regular")
                error_result["early_deadline"] = verified_data.get("early")
                if verified_data.get("admission_url"):
                    error_result["admission_url"] = verified_data.get("admission_url")
            elif is_uc_school(college_name):
                error_result["application_deadline"] = "November 30"
                error_result["early_deadline"] = None
            return error_result
    
    def extract_batch(
        self,
        college_names: List[str],
        use_search: bool = True,
    ) -> List[Dict[str, Any]]:
        """Extract information for multiple colleges."""
        results = []
        
        for i, name in enumerate(college_names, 1):
            print(f"[{i}/{len(college_names)}] Processing: {name}...")
            
            data = self.extract_college_info(name, use_search)
            
            if "error" in data:
                print(f"  ⚠ Error: {data['error']}")
            else:
                print(f"  ✓ Extracted: {data.get('name', name)}")
                if data.get('acceptance_rate'):
                    print(f"    Acceptance Rate: {data['acceptance_rate']*100:.1f}%")
            
            results.append(data)
        
        return results


class MatchCalculator:
    """Calculate student-college match scores with detailed breakdown."""
    
    # State to region mapping
    STATE_REGIONS = {
        "Northeast": ["Connecticut", "Maine", "Massachusetts", "New Hampshire", "Rhode Island", 
                      "Vermont", "New Jersey", "New York", "Pennsylvania"],
        "Southeast": ["Alabama", "Arkansas", "Florida", "Georgia", "Kentucky", "Louisiana",
                      "Mississippi", "North Carolina", "South Carolina", "Tennessee", "Virginia", 
                      "West Virginia", "Maryland", "Delaware"],
        "Midwest": ["Illinois", "Indiana", "Iowa", "Kansas", "Michigan", "Minnesota", "Missouri",
                    "Nebraska", "North Dakota", "Ohio", "South Dakota", "Wisconsin"],
        "Southwest": ["Arizona", "New Mexico", "Oklahoma", "Texas"],
        "West Coast": ["California"],
        "Pacific Northwest": ["Oregon", "Washington", "Alaska", "Hawaii"],
    }
    
    @staticmethod
    def get_state_from_location(location: str) -> str:
        """Extract state from location string."""
        if not location:
            return ""
        parts = location.split(",")
        if len(parts) >= 2:
            return parts[-1].strip()
        return location.strip()
    
    @staticmethod
    def get_region_for_state(state: str) -> str:
        """Get region for a state."""
        for region, states in MatchCalculator.STATE_REGIONS.items():
            if state in states:
                return region
        return ""
    
    @staticmethod
    def calculate_match(student: Dict, college: Dict) -> float:
        """
        Calculate match percentage between student and college.
        
        Args:
            student: Student data dict
            college: College data dict
            
        Returns:
            Match score 0-100
        """
        breakdown = MatchCalculator.calculate_match_breakdown(student, college)
        return breakdown['total_score']
    
    @staticmethod
    def calculate_match_breakdown(student: Dict, college: Dict) -> Dict:
        """
        Calculate detailed match breakdown.
        
        Returns dict with:
            - total_score: Overall match percentage
            - category: "Safety", "Match", "Reach", "Far Reach"
            - breakdown: Dict of individual factors and scores
        """
        breakdown = {}
        total_score = 0
        max_possible = 0
        
        # Import GPA type data
        from backend.gpa_data import get_gpa_type, get_comparison_note
        
        # Determine which GPA to use based on college preference
        college_name = college.get('name', '')
        gpa_info = get_gpa_type(college_name)
        college_gpa_type = gpa_info.get('gpa_type') if gpa_info else None
        
        # Select appropriate student GPA based on college's reporting type
        student_weighted = student.get('gpa_weighted')
        student_unweighted = student.get('gpa_unweighted')
        
        if college_gpa_type == "unweighted" and student_unweighted:
            student_gpa = student_unweighted
            gpa_used = "unweighted"
        elif college_gpa_type == "weighted" and student_weighted:
            student_gpa = student_weighted
            gpa_used = "weighted"
        elif college_gpa_type == "recalculated":
            # For UC schools, use weighted as approximation (UC caps at 4.4)
            student_gpa = min(student_weighted or student_unweighted or 0, 4.4) if student_weighted else student_unweighted
            gpa_used = "recalculated (approx)"
        elif college_gpa_type == "holistic":
            # Holistic schools - use weighted but note it's less important
            student_gpa = student_weighted or student_unweighted
            gpa_used = "weighted (holistic review)"
        else:
            # Default: prefer weighted
            student_gpa = student_weighted or student_unweighted or student.get('gpa')
            gpa_used = "weighted (default)"
        
        # ===== GPA Match (25 points) =====
        if student_gpa and college.get('avg_gpa'):
            max_possible += 25
            gpa_diff = student_gpa - college['avg_gpa']
            
            if gpa_diff >= 0.2:
                gpa_score = 25  # Well above average
                gpa_status = "Above Average ✓"
            elif gpa_diff >= 0:
                gpa_score = 22  # At or slightly above
                gpa_status = "At Average ✓"
            elif gpa_diff >= -0.2:
                gpa_score = 18  # Slightly below
                gpa_status = "Slightly Below"
            elif gpa_diff >= -0.4:
                gpa_score = 12  # Below
                gpa_status = "Below Average"
            else:
                gpa_score = max(0, 8 + (gpa_diff * 10))
                gpa_status = "Significantly Below"
            
            total_score += gpa_score
            breakdown['gpa'] = {
                'score': gpa_score,
                'max': 25,
                'student': student_gpa,
                'college_avg': college['avg_gpa'],
                'status': gpa_status,
                'gpa_type_used': gpa_used,
                'college_gpa_type': college_gpa_type or 'unknown',
                'note': gpa_info.get('note') if gpa_info else None
            }
        
        # ===== SAT Match (25 points) =====
        if student.get('sat_score') and college.get('avg_sat'):
            max_possible += 25
            sat_diff = student['sat_score'] - college['avg_sat']
            
            if sat_diff >= 50:
                sat_score = 25
                sat_status = "Above Average ✓"
            elif sat_diff >= 0:
                sat_score = 22
                sat_status = "At Average ✓"
            elif sat_diff >= -50:
                sat_score = 18
                sat_status = "Slightly Below"
            elif sat_diff >= -100:
                sat_score = 12
                sat_status = "Below Average"
            else:
                sat_score = max(0, 8 + (sat_diff / 15))
                sat_status = "Significantly Below"
            
            total_score += sat_score
            breakdown['sat'] = {
                'score': sat_score,
                'max': 25,
                'student': student['sat_score'],
                'college_avg': college['avg_sat'],
                'status': sat_status
            }
        
        # ===== ACT Match (25 points if no SAT) =====
        elif student.get('act_score') and college.get('avg_act'):
            max_possible += 25
            act_diff = student['act_score'] - college['avg_act']
            
            if act_diff >= 2:
                act_score = 25
                act_status = "Above Average ✓"
            elif act_diff >= 0:
                act_score = 22
                act_status = "At Average ✓"
            elif act_diff >= -2:
                act_score = 18
                act_status = "Slightly Below"
            elif act_diff >= -4:
                act_score = 12
                act_status = "Below Average"
            else:
                act_score = max(0, 8 + (act_diff * 2))
                act_status = "Significantly Below"
            
            total_score += act_score
            breakdown['act'] = {
                'score': act_score,
                'max': 25,
                'student': student['act_score'],
                'college_avg': college['avg_act'],
                'status': act_status
            }
        
        # ===== Acceptance Rate Factor (15 points) =====
        if college.get('acceptance_rate'):
            max_possible += 15
            rate = college['acceptance_rate']
            
            # Combined with academic stats for realistic assessment
            academic_strong = (
                (student_gpa and college.get('avg_gpa') and student_gpa >= college['avg_gpa']) or
                (student.get('sat_score') and college.get('avg_sat') and student['sat_score'] >= college['avg_sat'])
            )
            
            if rate >= 0.5:
                rate_score = 15
                rate_status = "High Acceptance"
            elif rate >= 0.3:
                rate_score = 13 if academic_strong else 10
                rate_status = "Moderate"
            elif rate >= 0.15:
                rate_score = 10 if academic_strong else 6
                rate_status = "Selective"
            elif rate >= 0.08:
                rate_score = 7 if academic_strong else 3
                rate_status = "Highly Selective"
            else:
                rate_score = 4 if academic_strong else 1
                rate_status = "Most Selective"
            
            total_score += rate_score
            breakdown['acceptance_rate'] = {
                'score': rate_score,
                'max': 15,
                'rate': f"{rate*100:.1f}%",
                'status': rate_status
            }
        
        # ===== Major Match (15 points) =====
        if student.get('intended_major') and college.get('top_majors'):
            max_possible += 15
            intended = student['intended_major'].lower()
            majors = [m.lower() for m in college['top_majors']] if isinstance(college['top_majors'], list) else []
            
            # Check for exact or partial match
            exact_match = any(intended in m or m in intended for m in majors)
            related_match = any(
                any(word in m for word in intended.split())
                for m in majors
            )
            
            if exact_match:
                major_score = 15
                major_status = "Strong Match ✓"
            elif related_match:
                major_score = 10
                major_status = "Related Programs"
            else:
                major_score = 5  # College likely offers the major
                major_status = "Major Likely Available"
            
            total_score += major_score
            breakdown['major'] = {
                'score': major_score,
                'max': 15,
                'intended': student['intended_major'],
                'top_majors': college['top_majors'][:3] if college['top_majors'] else [],
                'status': major_status
            }
        
        # ===== Location Preference (10 points) =====
        college_state = MatchCalculator.get_state_from_location(college.get('location', ''))
        college_region = MatchCalculator.get_region_for_state(college_state)
        
        preferred_states = student.get('preferred_states', '').split('|') if student.get('preferred_states') else []
        preferred_regions = student.get('preferred_regions', '').split('|') if student.get('preferred_regions') else []
        
        if preferred_states or preferred_regions:
            max_possible += 10
            
            if college_state in preferred_states:
                loc_score = 10
                loc_status = "Preferred State ✓"
            elif college_region in preferred_regions:
                loc_score = 8
                loc_status = "Preferred Region ✓"
            else:
                loc_score = 3
                loc_status = "Outside Preferences"
            
            total_score += loc_score
            breakdown['location'] = {
                'score': loc_score,
                'max': 10,
                'college_state': college_state,
                'college_region': college_region,
                'status': loc_status
            }
        
        # ===== College Type Preference (5 points) =====
        if student.get('college_type_preference') and student['college_type_preference'] != "No Preference":
            max_possible += 5
            pref = student['college_type_preference'].lower()
            college_type = (college.get('college_type') or '').lower()
            
            if pref == "both" or pref in college_type or college_type in pref:
                type_score = 5
                type_status = "Matches Preference ✓"
            else:
                type_score = 2
                type_status = "Different Type"
            
            total_score += type_score
            breakdown['college_type'] = {
                'score': type_score,
                'max': 5,
                'preference': student['college_type_preference'],
                'actual': college.get('college_type', 'Unknown'),
                'status': type_status
            }
        
        # ===== Calculate Final Score =====
        if max_possible > 0:
            final_score = (total_score / max_possible) * 100
        else:
            final_score = 50  # Default if no data to compare
        
        # Determine category
        if final_score >= 75:
            category = "Safety"
            category_emoji = "🟢"
        elif final_score >= 55:
            category = "Match"
            category_emoji = "🟡"
        elif final_score >= 35:
            category = "Reach"
            category_emoji = "🟠"
        else:
            category = "Far Reach"
            category_emoji = "🔴"
        
        return {
            'total_score': round(final_score, 1),
            'category': category,
            'category_emoji': category_emoji,
            'breakdown': breakdown,
            'max_possible': max_possible,
            'raw_score': total_score
        }


# Quick test
if __name__ == "__main__":
    print("🔍 Testing RAG with Ollama...")
    
    try:
        rag = CollegeRAG(llm_provider="ollama", ollama_model="llama3.2")
        
        print("\nExtracting data for UC San Diego...")
        result = rag.extract_college_info("UC San Diego", use_search=False)
        
        print("\n📊 Extracted Data:")
        print(json.dumps(result, indent=2))
    except Exception as e:
        print(f"❌ Error: {e}")
