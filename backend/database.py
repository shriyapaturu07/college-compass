"""
Database connection and ORM models for College Compass.
"""
import json
import sqlite3
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Any, Optional
from dataclasses import dataclass, asdict


# Database path
DB_PATH = Path(__file__).parent.parent / "data" / "college_compass.db"


def get_connection() -> sqlite3.Connection:
    """Get database connection with row factory."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def init_database():
    """Initialize database with schema."""
    schema_path = Path(__file__).parent / "db_schema.sql"
    
    with open(schema_path, 'r') as f:
        schema = f.read()
    
    conn = get_connection()
    conn.executescript(schema)
    conn.commit()
    conn.close()
    print(f"✓ Database initialized at {DB_PATH}")


# =============================================================================
# Data Classes
# =============================================================================

@dataclass
class HighSchool:
    id: Optional[int] = None
    name: str = ""
    city: str = ""
    state: str = ""
    rank_city: Optional[int] = None
    rank_state: Optional[int] = None
    enrollment: Optional[int] = None


@dataclass
class College:
    id: Optional[int] = None
    name: str = ""
    location: str = ""
    acceptance_rate: Optional[float] = None
    avg_gpa: Optional[float] = None
    gpa_type: str = ""  # 'weighted', 'unweighted', 'recalculated'
    avg_sat: Optional[int] = None
    avg_act: Optional[int] = None
    tuition: str = ""
    tuition_in_state: Optional[int] = None
    tuition_out_of_state: Optional[int] = None
    enrollment: Optional[int] = None
    top_majors: List[str] = None
    application_deadline: str = ""
    early_deadline: str = ""
    college_type: str = ""
    us_news_rank: Optional[int] = None
    website: str = ""
    admission_url: str = ""
    data_source: str = "manual"


@dataclass  
class Student:
    id: Optional[int] = None
    name: str = ""
    email: str = ""
    high_school_id: Optional[int] = None
    high_school_name: str = ""  # For display when not linked
    gpa_unweighted: Optional[float] = None
    gpa_weighted: Optional[float] = None
    sat_score: Optional[int] = None
    sat_math: Optional[int] = None
    sat_reading: Optional[int] = None
    act_score: Optional[int] = None
    extracurriculars: str = ""  # Pipe-separated list
    honors_awards: str = ""  # Pipe-separated list
    interests: str = ""
    intended_major: str = ""
    preferred_states: str = ""  # Pipe-separated list of states
    preferred_regions: str = ""  # e.g., "Northeast|West Coast"
    college_type_preference: str = ""  # "public|private|both"
    graduation_year: Optional[int] = None
    
    # For backwards compatibility
    @property
    def gpa(self):
        return self.gpa_weighted or self.gpa_unweighted


@dataclass
class StudentCollegeTracker:
    id: Optional[int] = None
    student_id: int = 0
    college_id: int = 0
    application_status: str = "Interested"
    match_score: Optional[float] = None
    notes: str = ""
    priority: Optional[int] = None


# =============================================================================
# CRUD Operations
# =============================================================================

class CollegeDB:
    """Database operations for colleges."""
    
    @staticmethod
    def create(college: College) -> int:
        """Insert a new college."""
        conn = get_connection()
        cursor = conn.cursor()
        
        majors_json = json.dumps(college.top_majors) if college.top_majors else None
        
        cursor.execute("""
            INSERT INTO colleges (
                name, location, acceptance_rate, avg_gpa, avg_sat, avg_act,
                tuition, tuition_in_state, tuition_out_of_state, enrollment,
                top_majors, application_deadline, early_deadline, college_type,
                us_news_rank, website, admission_url, data_source
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            college.name, college.location, college.acceptance_rate,
            college.avg_gpa, college.avg_sat, college.avg_act,
            college.tuition, college.tuition_in_state, college.tuition_out_of_state,
            college.enrollment, majors_json, college.application_deadline,
            college.early_deadline, college.college_type, college.us_news_rank,
            college.website, college.admission_url, college.data_source
        ))
        
        college_id = cursor.lastrowid
        conn.commit()
        conn.close()
        return college_id
    
    @staticmethod
    def get_by_id(college_id: int) -> Optional[Dict]:
        """Get college by ID."""
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM colleges WHERE id = ?", (college_id,))
        row = cursor.fetchone()
        conn.close()
        
        if row:
            data = dict(row)
            if data.get('top_majors'):
                data['top_majors'] = json.loads(data['top_majors'])
            return data
        return None
    
    @staticmethod
    def get_by_name(name: str) -> Optional[Dict]:
        """Get college by name."""
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM colleges WHERE name LIKE ?", (f"%{name}%",))
        row = cursor.fetchone()
        conn.close()
        
        if row:
            data = dict(row)
            if data.get('top_majors'):
                data['top_majors'] = json.loads(data['top_majors'])
            return data
        return None
    
    @staticmethod
    def get_all() -> List[Dict]:
        """Get all colleges."""
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM colleges ORDER BY us_news_rank NULLS LAST, name")
        rows = cursor.fetchall()
        conn.close()
        
        colleges = []
        for row in rows:
            data = dict(row)
            if data.get('top_majors'):
                data['top_majors'] = json.loads(data['top_majors'])
            colleges.append(data)
        return colleges
    
    @staticmethod
    def update(college_id: int, data: Dict) -> bool:
        """Update college data."""
        conn = get_connection()
        cursor = conn.cursor()
        
        if 'top_majors' in data and isinstance(data['top_majors'], list):
            data['top_majors'] = json.dumps(data['top_majors'])
        
        set_clause = ", ".join([f"{k} = ?" for k in data.keys()])
        values = list(data.values()) + [college_id]
        
        cursor.execute(f"UPDATE colleges SET {set_clause} WHERE id = ?", values)
        conn.commit()
        success = cursor.rowcount > 0
        conn.close()
        return success
    
    @staticmethod
    def upsert(college: College) -> int:
        """Insert or update college by name."""
        existing = CollegeDB.get_by_name(college.name)
        
        if existing:
            data = asdict(college)
            data.pop('id', None)
            # Remove None values
            data = {k: v for k, v in data.items() if v is not None}
            CollegeDB.update(existing['id'], data)
            return existing['id']
        else:
            return CollegeDB.create(college)
    
    @staticmethod
    def search(query: str) -> List[Dict]:
        """Search colleges by name or location."""
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM colleges 
            WHERE name LIKE ? OR location LIKE ?
            ORDER BY us_news_rank NULLS LAST, name
        """, (f"%{query}%", f"%{query}%"))
        rows = cursor.fetchall()
        conn.close()
        
        colleges = []
        for row in rows:
            data = dict(row)
            if data.get('top_majors'):
                data['top_majors'] = json.loads(data['top_majors'])
            colleges.append(data)
        return colleges


class StudentDB:
    """Database operations for students."""
    
    @staticmethod
    def create(student: Student) -> int:
        """Insert a new student."""
        conn = get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT INTO students (
                name, email, high_school_id, high_school_name,
                gpa_unweighted, gpa_weighted, sat_score, sat_math, sat_reading,
                act_score, extracurriculars, honors_awards, interests,
                intended_major, preferred_states, preferred_regions,
                college_type_preference, graduation_year
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            student.name, student.email, student.high_school_id,
            student.high_school_name, student.gpa_unweighted, student.gpa_weighted,
            student.sat_score, student.sat_math, student.sat_reading,
            student.act_score, student.extracurriculars, student.honors_awards,
            student.interests, student.intended_major, student.preferred_states,
            student.preferred_regions, student.college_type_preference,
            student.graduation_year
        ))
        
        student_id = cursor.lastrowid
        conn.commit()
        conn.close()
        return student_id
    
    @staticmethod
    def get_by_email(email: str) -> Optional[Dict]:
        """Get student by email."""
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM students WHERE email = ?", (email,))
        row = cursor.fetchone()
        conn.close()
        return dict(row) if row else None
    
    @staticmethod
    def get_by_id(student_id: int) -> Optional[Dict]:
        """Get student by ID."""
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM students WHERE id = ?", (student_id,))
        row = cursor.fetchone()
        conn.close()
        return dict(row) if row else None
    
    @staticmethod
    def update(student_id: int, data: Dict) -> bool:
        """Update student data."""
        conn = get_connection()
        cursor = conn.cursor()
        
        set_clause = ", ".join([f"{k} = ?" for k in data.keys()])
        values = list(data.values()) + [student_id]
        
        cursor.execute(f"UPDATE students SET {set_clause} WHERE id = ?", values)
        conn.commit()
        success = cursor.rowcount > 0
        conn.close()
        return success


class TrackerDB:
    """Database operations for student-college tracking."""
    
    @staticmethod
    def add_college(student_id: int, college_id: int, status: str = "Interested") -> int:
        """Add college to student's tracker."""
        conn = get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT OR REPLACE INTO student_college_tracker (
                student_id, college_id, application_status
            ) VALUES (?, ?, ?)
        """, (student_id, college_id, status))
        
        tracker_id = cursor.lastrowid
        conn.commit()
        conn.close()
        return tracker_id
    
    @staticmethod
    def update_status(student_id: int, college_id: int, status: str) -> bool:
        """Update application status."""
        conn = get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            UPDATE student_college_tracker 
            SET application_status = ?
            WHERE student_id = ? AND college_id = ?
        """, (status, student_id, college_id))
        
        conn.commit()
        success = cursor.rowcount > 0
        conn.close()
        return success
    
    @staticmethod
    def update_match_score(student_id: int, college_id: int, score: float) -> bool:
        """Update match score."""
        conn = get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            UPDATE student_college_tracker 
            SET match_score = ?
            WHERE student_id = ? AND college_id = ?
        """, (score, student_id, college_id))
        
        conn.commit()
        success = cursor.rowcount > 0
        conn.close()
        return success
    
    @staticmethod
    def get_student_colleges(student_id: int) -> List[Dict]:
        """Get all colleges tracked by a student."""
        conn = get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT 
                t.*, 
                c.name as college_name,
                c.location,
                c.acceptance_rate,
                c.avg_gpa,
                c.avg_sat,
                c.avg_act,
                c.tuition,
                c.tuition_in_state,
                c.tuition_out_of_state,
                c.enrollment,
                c.top_majors,
                c.application_deadline,
                c.early_deadline,
                c.college_type,
                c.us_news_rank,
                c.website,
                c.admission_url
            FROM student_college_tracker t
            JOIN colleges c ON t.college_id = c.id
            WHERE t.student_id = ?
            ORDER BY t.priority NULLS LAST, t.match_score DESC
        """, (student_id,))
        
        rows = cursor.fetchall()
        conn.close()
        
        results = []
        for row in rows:
            data = dict(row)
            if data.get('top_majors'):
                data['top_majors'] = json.loads(data['top_majors'])
            results.append(data)
        return results
    
    @staticmethod
    def update_notes(student_id: int, college_id: int, notes: str) -> bool:
        """Update notes for a tracked college."""
        conn = get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            UPDATE student_college_tracker 
            SET notes = ?
            WHERE student_id = ? AND college_id = ?
        """, (notes, student_id, college_id))
        
        conn.commit()
        success = cursor.rowcount > 0
        conn.close()
        return success
    
    @staticmethod
    def update_priority(student_id: int, college_id: int, priority: int) -> bool:
        """Update priority for a tracked college."""
        conn = get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            UPDATE student_college_tracker 
            SET priority = ?
            WHERE student_id = ? AND college_id = ?
        """, (priority, student_id, college_id))
        
        conn.commit()
        success = cursor.rowcount > 0
        conn.close()
        return success
    
    @staticmethod
    def remove_college(student_id: int, college_id: int) -> bool:
        """Remove college from tracker."""
        conn = get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            DELETE FROM student_college_tracker 
            WHERE student_id = ? AND college_id = ?
        """, (student_id, college_id))
        
        conn.commit()
        success = cursor.rowcount > 0
        conn.close()
        return success


class HighSchoolDB:
    """Database operations for high schools."""
    
    @staticmethod
    def create(school: HighSchool) -> int:
        """Insert a new high school."""
        conn = get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT INTO high_schools (name, city, state, rank_city, rank_state, enrollment)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (school.name, school.city, school.state, school.rank_city, 
              school.rank_state, school.enrollment))
        
        school_id = cursor.lastrowid
        conn.commit()
        conn.close()
        return school_id
    
    @staticmethod
    def get_all() -> List[Dict]:
        """Get all high schools."""
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM high_schools ORDER BY rank_state, name")
        rows = cursor.fetchall()
        conn.close()
        return [dict(row) for row in rows]
    
    @staticmethod
    def search(query: str) -> List[Dict]:
        """Search high schools."""
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM high_schools 
            WHERE name LIKE ? OR city LIKE ? OR state LIKE ?
            ORDER BY rank_state, name
        """, (f"%{query}%", f"%{query}%", f"%{query}%"))
        rows = cursor.fetchall()
        conn.close()
        return [dict(row) for row in rows]


# =============================================================================
# Extracurricular Data Class and Operations
# =============================================================================

@dataclass
class Extracurricular:
    id: Optional[int] = None
    student_id: int = 0
    activity_name: str = ""
    category: str = ""  # Academic, Arts, Athletics, Community Service, Work, Leadership, Other
    position_role: str = ""  # e.g., "President", "Captain", "Member"
    organization: str = ""
    description: str = ""
    hours_per_week: Optional[float] = None
    weeks_per_year: Optional[int] = None
    years_participated: Optional[int] = None
    grade_levels: str = ""  # e.g., "9,10,11,12"
    achievements: str = ""
    is_leadership: bool = False
    is_founder: bool = False
    impact_level: str = "School"  # School, Local, Regional, State, National, International


class ExtracurricularDB:
    """Database operations for extracurriculars."""
    
    CATEGORIES = [
        "Academic", "Arts", "Athletics", "Community Service", 
        "Work Experience", "Leadership", "STEM", "Other"
    ]
    
    IMPACT_LEVELS = ["School", "Local", "Regional", "State", "National", "International"]
    
    LEADERSHIP_ROLES = [
        "Founder", "President", "Vice President", "Captain", "Team Lead",
        "Editor-in-Chief", "Section Leader", "Officer", "Board Member",
        "Coordinator", "Director", "Chair", "Manager", "Member"
    ]
    
    @staticmethod
    def create(ec: Extracurricular) -> int:
        """Create a new extracurricular activity."""
        conn = get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT INTO extracurriculars (
                student_id, activity_name, category, position_role, organization,
                description, hours_per_week, weeks_per_year, years_participated,
                grade_levels, achievements, is_leadership, is_founder, impact_level
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            ec.student_id, ec.activity_name, ec.category, ec.position_role,
            ec.organization, ec.description, ec.hours_per_week, ec.weeks_per_year,
            ec.years_participated, ec.grade_levels, ec.achievements,
            ec.is_leadership, ec.is_founder, ec.impact_level
        ))
        
        ec_id = cursor.lastrowid
        conn.commit()
        conn.close()
        return ec_id
    
    @staticmethod
    def get_by_student(student_id: int) -> List[Dict]:
        """Get all extracurriculars for a student."""
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM extracurriculars 
            WHERE student_id = ?
            ORDER BY years_participated DESC, hours_per_week DESC
        """, (student_id,))
        rows = cursor.fetchall()
        conn.close()
        return [dict(row) for row in rows]
    
    @staticmethod
    def update(ec_id: int, data: Dict) -> bool:
        """Update an extracurricular."""
        conn = get_connection()
        cursor = conn.cursor()
        
        fields = []
        values = []
        for key, value in data.items():
            if key != 'id':
                fields.append(f"{key} = ?")
                values.append(value)
        
        values.append(ec_id)
        
        cursor.execute(f"""
            UPDATE extracurriculars SET {', '.join(fields)} WHERE id = ?
        """, values)
        
        conn.commit()
        success = cursor.rowcount > 0
        conn.close()
        return success
    
    @staticmethod
    def delete(ec_id: int) -> bool:
        """Delete an extracurricular."""
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("DELETE FROM extracurriculars WHERE id = ?", (ec_id,))
        conn.commit()
        success = cursor.rowcount > 0
        conn.close()
        return success
    
    @staticmethod
    def calculate_strength_score(student_id: int) -> Dict:
        """
        Calculate extracurricular strength score.
        Returns score breakdown and total.
        """
        ecs = ExtracurricularDB.get_by_student(student_id)
        
        if not ecs:
            return {
                'total_score': 0,
                'tier': 'Needs Development',
                'tier_emoji': '🌱',
                'breakdown': {},
                'recommendations': ['Add extracurricular activities to strengthen your application']
            }
        
        score = 0
        breakdown = {}
        
        # 1. Quantity & Depth (max 25 points)
        num_activities = len(ecs)
        long_term = sum(1 for e in ecs if (e.get('years_participated') or 0) >= 3)
        very_long_term = sum(1 for e in ecs if (e.get('years_participated') or 0) >= 6)
        
        quantity_score = min(12, num_activities * 2)  # Up to 12 for quantity
        depth_score = min(8, long_term * 2)  # Up to 8 for 3+ year commitment
        exceptional_depth = min(5, very_long_term * 2)  # Bonus for 6+ years (pre-HS)
        breakdown['commitment'] = {
            'score': quantity_score + depth_score + exceptional_depth,
            'max': 25,
            'detail': f"{num_activities} activities, {long_term} long-term" + (f", {very_long_term} since before HS" if very_long_term else "")
        }
        score += quantity_score + depth_score + exceptional_depth
        
        # 2. Leadership (max 25 points)
        leadership_count = sum(1 for e in ecs if e.get('is_leadership'))
        founder_count = sum(1 for e in ecs if e.get('is_founder'))
        
        leadership_score = min(15, leadership_count * 5)
        founder_score = min(10, founder_count * 5)
        breakdown['leadership'] = {
            'score': leadership_score + founder_score,
            'max': 25,
            'detail': f"{leadership_count} leadership roles, {founder_count} founded"
        }
        score += leadership_score + founder_score
        
        # 3. Impact Level (max 25 points)
        impact_scores = {
            'International': 25, 'National': 20, 'State': 15,
            'Regional': 10, 'Local': 5, 'School': 3
        }
        max_impact = max(impact_scores.get(e.get('impact_level', 'School'), 0) for e in ecs)
        avg_impact = sum(impact_scores.get(e.get('impact_level', 'School'), 0) for e in ecs) / len(ecs)
        
        impact_score = min(25, int((max_impact + avg_impact) / 2))
        breakdown['impact'] = {
            'score': impact_score,
            'max': 25,
            'detail': f"Highest: {[e.get('impact_level') for e in ecs if impact_scores.get(e.get('impact_level', 'School'), 0) == max_impact][0] if ecs else 'None'}"
        }
        score += impact_score
        
        # 4. Time Investment (max 15 points)
        total_hours = sum((e.get('hours_per_week') or 0) * (e.get('weeks_per_year') or 0) for e in ecs)
        hours_score = min(15, int(total_hours / 100))  # 100 hours = ~1.5 points
        breakdown['time_investment'] = {
            'score': hours_score,
            'max': 15,
            'detail': f"~{int(total_hours)} hours/year"
        }
        score += hours_score
        
        # 5. Diversity (max 10 points)
        categories = set(e.get('category') for e in ecs if e.get('category'))
        diversity_score = min(10, len(categories) * 2)
        breakdown['diversity'] = {
            'score': diversity_score,
            'max': 10,
            'detail': f"{len(categories)} different areas"
        }
        score += diversity_score
        
        # Determine tier
        if score >= 80:
            tier = "Exceptional"
            tier_emoji = "🌟"
        elif score >= 60:
            tier = "Strong"
            tier_emoji = "💪"
        elif score >= 40:
            tier = "Good"
            tier_emoji = "👍"
        elif score >= 20:
            tier = "Developing"
            tier_emoji = "📈"
        else:
            tier = "Needs Development"
            tier_emoji = "🌱"
        
        # Recommendations
        recommendations = []
        if leadership_count == 0:
            recommendations.append("Seek leadership positions in your activities")
        if long_term < 2:
            recommendations.append("Focus on depth - continue activities for multiple years")
        if max_impact < 15:
            recommendations.append("Look for opportunities with regional/state/national impact")
        if len(categories) < 3:
            recommendations.append("Diversify - try activities in different areas")
        
        return {
            'total_score': score,
            'tier': tier,
            'tier_emoji': tier_emoji,
            'breakdown': breakdown,
            'recommendations': recommendations
        }


# =============================================================================
# Honors & Awards Data Class and Operations
# =============================================================================

@dataclass
class HonorAward:
    id: Optional[int] = None
    student_id: int = 0
    award_name: str = ""
    category: str = ""  # Academic, Athletic, Arts, Leadership, Community Service, STEM, Other
    level: str = "School"  # School, Local, Regional, State, National, International
    grade_received: Optional[int] = None
    year_received: Optional[int] = None
    organization: str = ""
    description: str = ""
    is_recurring: bool = False


class HonorAwardDB:
    """Database operations for honors and awards."""
    
    CATEGORIES = [
        "Academic", "Athletic", "Arts", "Leadership", 
        "Community Service", "STEM", "Other"
    ]
    
    LEVELS = ["School", "Local", "Regional", "State", "National", "International"]
    
    # Common prestigious awards
    NOTABLE_AWARDS = {
        'national_merit': ['National Merit Scholar', 'National Merit Finalist', 'National Merit Semifinalist', 'National Merit Commended'],
        'ap_scholar': ['AP Scholar with Distinction', 'AP Scholar with Honor', 'AP Scholar', 'National AP Scholar'],
        'olympiad': ['USAMO', 'USACO', 'USABO', 'USAPhO', 'USNCO', 'Science Olympiad'],
        'stem_competitions': ['Intel ISEF', 'Regeneron STS', 'Google Science Fair', 'MATHCOUNTS'],
        'writing': ['Scholastic Art & Writing', 'National YoungArts', 'Poetry Out Loud'],
        'leadership': ['Presidential Scholar', 'Congressional Award', 'Eagle Scout', 'Gold Award'],
    }
    
    @staticmethod
    def create(award: HonorAward) -> int:
        """Create a new honor/award."""
        conn = get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT INTO honors_awards (
                student_id, award_name, category, level, grade_received,
                year_received, organization, description, is_recurring
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            award.student_id, award.award_name, award.category, award.level,
            award.grade_received, award.year_received, award.organization,
            award.description, award.is_recurring
        ))
        
        award_id = cursor.lastrowid
        conn.commit()
        conn.close()
        return award_id
    
    @staticmethod
    def get_by_student(student_id: int) -> List[Dict]:
        """Get all honors/awards for a student."""
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM honors_awards 
            WHERE student_id = ?
            ORDER BY 
                CASE level 
                    WHEN 'International' THEN 1
                    WHEN 'National' THEN 2
                    WHEN 'State' THEN 3
                    WHEN 'Regional' THEN 4
                    WHEN 'Local' THEN 5
                    ELSE 6
                END,
                year_received DESC
        """, (student_id,))
        rows = cursor.fetchall()
        conn.close()
        return [dict(row) for row in rows]
    
    @staticmethod
    def update(award_id: int, data: Dict) -> bool:
        """Update an honor/award."""
        conn = get_connection()
        cursor = conn.cursor()
        
        fields = []
        values = []
        for key, value in data.items():
            if key != 'id':
                fields.append(f"{key} = ?")
                values.append(value)
        
        values.append(award_id)
        
        cursor.execute(f"""
            UPDATE honors_awards SET {', '.join(fields)} WHERE id = ?
        """, values)
        
        conn.commit()
        success = cursor.rowcount > 0
        conn.close()
        return success
    
    @staticmethod
    def delete(award_id: int) -> bool:
        """Delete an honor/award."""
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("DELETE FROM honors_awards WHERE id = ?", (award_id,))
        conn.commit()
        success = cursor.rowcount > 0
        conn.close()
        return success
    
    @staticmethod
    def calculate_strength_score(student_id: int) -> Dict:
        """Calculate honors/awards strength score."""
        awards = HonorAwardDB.get_by_student(student_id)
        
        if not awards:
            return {
                'total_score': 0,
                'tier': 'Needs Development',
                'tier_emoji': '🌱',
                'breakdown': {},
                'recommendations': ['Add honors and awards to strengthen your application']
            }
        
        score = 0
        breakdown = {}
        
        # Level-based scoring
        level_points = {
            'International': 20, 'National': 15, 'State': 10,
            'Regional': 6, 'Local': 4, 'School': 2
        }
        
        # 1. Highest level achievement (max 30 points)
        max_level_score = max(level_points.get(a.get('level', 'School'), 0) for a in awards)
        breakdown['highest_achievement'] = {
            'score': min(30, int(max_level_score * 1.5)),
            'max': 30,
            'detail': f"Highest: {[a.get('level') for a in awards if level_points.get(a.get('level', 'School'), 0) == max_level_score][0]}"
        }
        score += breakdown['highest_achievement']['score']
        
        # 2. Total awards impact (max 40 points)
        total_level_score = sum(level_points.get(a.get('level', 'School'), 0) for a in awards)
        impact_score = min(40, total_level_score)
        breakdown['total_impact'] = {
            'score': impact_score,
            'max': 40,
            'detail': f"{len(awards)} total awards"
        }
        score += impact_score
        
        # 3. Diversity of awards (max 15 points)
        categories = set(a.get('category') for a in awards if a.get('category'))
        diversity_score = min(15, len(categories) * 3)
        breakdown['diversity'] = {
            'score': diversity_score,
            'max': 15,
            'detail': f"{len(categories)} different categories"
        }
        score += diversity_score
        
        # 4. Consistency (max 15 points) - awards across multiple years
        years = set(a.get('year_received') or a.get('grade_received') for a in awards)
        consistency_score = min(15, len(years) * 4)
        breakdown['consistency'] = {
            'score': consistency_score,
            'max': 15,
            'detail': f"Awards in {len(years)} different years"
        }
        score += consistency_score
        
        # Determine tier
        if score >= 80:
            tier = "Exceptional"
            tier_emoji = "🏆"
        elif score >= 60:
            tier = "Strong"
            tier_emoji = "🥇"
        elif score >= 40:
            tier = "Good"
            tier_emoji = "🥈"
        elif score >= 20:
            tier = "Developing"
            tier_emoji = "🥉"
        else:
            tier = "Needs Development"
            tier_emoji = "🌱"
        
        # Recommendations
        recommendations = []
        if max_level_score < 10:
            recommendations.append("Aim for state or national-level competitions")
        if len(categories) < 2:
            recommendations.append("Show range by earning awards in different areas")
        
        return {
            'total_score': score,
            'tier': tier,
            'tier_emoji': tier_emoji,
            'breakdown': breakdown,
            'recommendations': recommendations
        }


if __name__ == "__main__":
    # Initialize database when run directly
    init_database()

