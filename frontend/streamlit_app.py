"""
College Compass - Streamlit Frontend

A smart tracker for college admissions with RAG-powered insights.
"""
import os
import sys
from pathlib import Path

# Add parent to path
sys.path.insert(0, str(Path(__file__).parent.parent))

import streamlit as st
import pandas as pd
from typing import Optional

from backend.database import (
    init_database, CollegeDB, StudentDB, TrackerDB, 
    HighSchoolDB, Student, College,
    ExtracurricularDB, Extracurricular, HonorAwardDB, HonorAward
)
from backend.rag_college_info import CollegeRAG, MatchCalculator

# Import new data pipeline components
try:
    from backend.data_sources.data_pipeline import EnhancedMatchCalculator
    from backend.data_sources.college_scraper import CollegeInsightsScraper, store_insights_in_db
    from backend.data_sources.college_scorecard import CollegeScorecardAPI
    PIPELINE_AVAILABLE = True
except ImportError:
    PIPELINE_AVAILABLE = False

# Import AWS client (optional)
try:
    from backend.data_sources.aws_client import get_aws_client, AWSConfig
    AWS_AVAILABLE = True
except ImportError:
    AWS_AVAILABLE = False


# Page config
st.set_page_config(
    page_title="College Compass",
    page_icon="🎓",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Custom CSS for better styling
st.markdown("""
<style>
    .main-header {
        font-size: 2.5rem;
        font-weight: 700;
        background: linear-gradient(120deg, #1e3a5f 0%, #2d5a87 100%);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        margin-bottom: 0.5rem;
    }
    .stat-card {
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        padding: 1rem;
        border-radius: 10px;
        color: white;
        text-align: center;
    }
    .match-high { color: #00c853; font-weight: bold; }
    .match-medium { color: #ffab00; font-weight: bold; }
    .match-low { color: #ff5252; font-weight: bold; }
    .college-card {
        border: 1px solid #e0e0e0;
        border-radius: 10px;
        padding: 1rem;
        margin: 0.5rem 0;
        background: white;
    }
</style>
""", unsafe_allow_html=True)


def init_session_state():
    """Initialize session state variables."""
    if 'student' not in st.session_state:
        st.session_state.student = None
    if 'rag' not in st.session_state:
        try:
            # Try Ollama first (free, local), fall back to OpenAI
            st.session_state.rag = CollegeRAG(llm_provider="ollama", ollama_model="llama3.2")
            st.session_state.llm_provider = "ollama"
        except:
            try:
                st.session_state.rag = CollegeRAG(llm_provider="openai")
                st.session_state.llm_provider = "openai"
            except:
                st.session_state.rag = None
                st.session_state.llm_provider = None
    if 'db_initialized' not in st.session_state:
        init_database()
        st.session_state.db_initialized = True


def render_sidebar():
    """Render sidebar with student profile."""
    with st.sidebar:
        st.markdown("### 👤 Student Profile")
        
        if st.session_state.student:
            student = st.session_state.student
            st.success(f"Logged in as: {student['name']}")
            # Display GPA (prefer weighted, fall back to unweighted)
            gpa_display = student.get('gpa_weighted') or student.get('gpa_unweighted') or student.get('gpa')
            st.write(f"📊 GPA: {gpa_display if gpa_display else 'N/A'}")
            st.write(f"📝 SAT: {student.get('sat_score') or 'N/A'}")
            st.write(f"🎯 Major: {student.get('intended_major') or 'Undecided'}")
            
            if st.button("Logout", use_container_width=True):
                st.session_state.student = None
                st.rerun()
        else:
            render_login_form()
        
        st.markdown("---")
        st.markdown("### 📊 Quick Stats")
        
        colleges = CollegeDB.get_all()
        st.metric("Colleges in Database", len(colleges))
        
        if st.session_state.student:
            tracked = TrackerDB.get_student_colleges(st.session_state.student['id'])
            st.metric("Colleges Tracked", len(tracked))


def render_login_form():
    """Render login/quick signup form in sidebar."""
    tab1, tab2 = st.tabs(["Login", "Quick Sign Up"])
    
    with tab1:
        email = st.text_input("Email", key="login_email")
        if st.button("Login", use_container_width=True):
            if email:
                student = StudentDB.get_by_email(email)
                if student:
                    st.session_state.student = student
                    st.success("Welcome back!")
                    st.rerun()
                else:
                    st.error("Student not found. Please sign up.")
    
    with tab2:
        st.caption("Create a quick profile, then go to Profile page for full details")
        name = st.text_input("Full Name", key="signup_name")
        email = st.text_input("Email", key="signup_email")
        
        if st.button("Create Profile", use_container_width=True):
            if name and email:
                student = Student(
                    name=name,
                    email=email,
                )
                student_id = StudentDB.create(student)
                st.session_state.student = StudentDB.get_by_id(student_id)
                st.success("Profile created! Go to Profile page to add details.")
                st.rerun()


# State/Region options
US_STATES = [
    "Alabama", "Alaska", "Arizona", "Arkansas", "California", "Colorado",
    "Connecticut", "Delaware", "Florida", "Georgia", "Hawaii", "Idaho",
    "Illinois", "Indiana", "Iowa", "Kansas", "Kentucky", "Louisiana",
    "Maine", "Maryland", "Massachusetts", "Michigan", "Minnesota",
    "Mississippi", "Missouri", "Montana", "Nebraska", "Nevada",
    "New Hampshire", "New Jersey", "New Mexico", "New York",
    "North Carolina", "North Dakota", "Ohio", "Oklahoma", "Oregon",
    "Pennsylvania", "Rhode Island", "South Carolina", "South Dakota",
    "Tennessee", "Texas", "Utah", "Vermont", "Virginia", "Washington",
    "West Virginia", "Wisconsin", "Wyoming", "District of Columbia"
]

US_REGIONS = [
    "Northeast", "Southeast", "Midwest", "Southwest", "West Coast", "Pacific Northwest"
]

COMMON_MAJORS = [
    "Computer Science", "Engineering", "Biology", "Business", "Economics",
    "Psychology", "Political Science", "Communications", "English",
    "Mathematics", "Physics", "Chemistry", "Nursing", "Pre-Med",
    "Data Science", "Finance", "Marketing", "Architecture", "Art",
    "Music", "Theater", "Film", "Journalism", "History", "Philosophy",
    "Sociology", "Anthropology", "Environmental Science", "Neuroscience",
    "Biomedical Engineering", "Mechanical Engineering", "Electrical Engineering",
    "Chemical Engineering", "Civil Engineering", "Aerospace Engineering",
    "Undecided"
]

COMMON_EXTRACURRICULARS = [
    "Student Government", "Debate", "Model UN", "Robotics", "Science Olympiad",
    "Math Club", "Chess Club", "Drama/Theater", "Band/Orchestra", "Choir",
    "Art Club", "Photography", "Yearbook", "School Newspaper", "Literary Magazine",
    "Community Service", "Volunteering", "Hospital Volunteering", "Tutoring",
    "Sports - Varsity", "Sports - Club", "Dance", "Martial Arts",
    "Research", "Internship", "Part-time Job", "Family Responsibilities",
    "Religious Organization", "Cultural Club", "Environmental Club",
    "Coding/Programming", "Entrepreneurship", "DECA", "FBLA", "Key Club",
    "National Honor Society", "Other"
]


def render_profile_page():
    """Render full student profile page."""
    st.markdown('<h1 class="main-header">👤 My Profile</h1>', unsafe_allow_html=True)
    
    if not st.session_state.student:
        st.warning("Please login or sign up first (use the sidebar).")
        return
    
    student = st.session_state.student
    
    # Profile header
    st.markdown(f"### Welcome, {student.get('name', 'Student')}!")
    st.caption(f"Email: {student.get('email', 'N/A')}")
    
    st.markdown("---")
    
    # Edit profile form
    with st.form("profile_form"):
        st.markdown("### 📝 Personal Information")
        col1, col2 = st.columns(2)
        
        with col1:
            name = st.text_input("Full Name", value=student.get('name', ''))
            graduation_year = st.selectbox(
                "Graduation Year",
                options=[2024, 2025, 2026, 2027, 2028, 2029],
                index=[2024, 2025, 2026, 2027, 2028, 2029].index(student.get('graduation_year', 2025)) if student.get('graduation_year') in [2024, 2025, 2026, 2027, 2028, 2029] else 1
            )
        
        with col2:
            high_school = st.text_input(
                "High School Name",
                value=student.get('high_school_name', ''),
                placeholder="e.g., Palo Alto High School"
            )
        
        st.markdown("### 📊 Academic Profile")
        col1, col2, col3 = st.columns(3)
        
        with col1:
            gpa_unweighted = st.number_input(
                "Unweighted GPA (4.0 scale)",
                min_value=0.0, max_value=4.0,
                value=float(student.get('gpa_unweighted', 0) or 0),
                step=0.01
            )
            gpa_weighted = st.number_input(
                "Weighted GPA",
                min_value=0.0, max_value=5.0,
                value=float(student.get('gpa_weighted', 0) or 0),
                step=0.01
            )
        
        with col2:
            sat_total = st.number_input(
                "SAT Total (400-1600)",
                min_value=400, max_value=1600,
                value=int(student.get('sat_score', 1000) or 1000),
                step=10
            )
            sat_math = st.number_input(
                "SAT Math (200-800)",
                min_value=200, max_value=800,
                value=int(student.get('sat_math', 500) or 500),
                step=10
            )
            sat_reading = st.number_input(
                "SAT Reading/Writing (200-800)",
                min_value=200, max_value=800,
                value=int(student.get('sat_reading', 500) or 500),
                step=10
            )
        
        with col3:
            act_score = st.number_input(
                "ACT Composite (1-36)",
                min_value=1, max_value=36,
                value=int(student.get('act_score', 20) or 20),
                step=1
            )
        
        st.markdown("### 🎯 Interests & Activities")
        
        intended_major = st.selectbox(
            "Intended Major",
            options=[""] + COMMON_MAJORS,
            index=COMMON_MAJORS.index(student.get('intended_major')) + 1 if student.get('intended_major') in COMMON_MAJORS else 0
        )
        
        # Extracurriculars
        current_ecs = student.get('extracurriculars', '').split('|') if student.get('extracurriculars') else []
        extracurriculars = st.multiselect(
            "Extracurricular Activities",
            options=COMMON_EXTRACURRICULARS,
            default=[ec for ec in current_ecs if ec in COMMON_EXTRACURRICULARS]
        )
        
        other_ecs = st.text_input(
            "Other Activities (comma-separated)",
            value=", ".join([ec for ec in current_ecs if ec not in COMMON_EXTRACURRICULARS])
        )
        
        # Honors/Awards
        honors = st.text_area(
            "Honors & Awards (one per line)",
            value=student.get('honors_awards', '').replace('|', '\n') if student.get('honors_awards') else '',
            placeholder="e.g., National Merit Semifinalist\nAP Scholar with Distinction"
        )
        
        st.markdown("### 🗺️ College Preferences")
        col1, col2 = st.columns(2)
        
        with col1:
            current_states = student.get('preferred_states', '').split('|') if student.get('preferred_states') else []
            preferred_states = st.multiselect(
                "Preferred States",
                options=US_STATES,
                default=[s for s in current_states if s in US_STATES]
            )
        
        with col2:
            current_regions = student.get('preferred_regions', '').split('|') if student.get('preferred_regions') else []
            preferred_regions = st.multiselect(
                "Preferred Regions",
                options=US_REGIONS,
                default=[r for r in current_regions if r in US_REGIONS]
            )
        
        college_type = st.radio(
            "College Type Preference",
            options=["No Preference", "Public", "Private", "Both"],
            index=["No Preference", "Public", "Private", "Both"].index(student.get('college_type_preference', 'No Preference')) if student.get('college_type_preference') in ["No Preference", "Public", "Private", "Both"] else 0,
            horizontal=True
        )
        
        interests = st.text_input(
            "Other Interests/Keywords",
            value=student.get('interests', ''),
            placeholder="e.g., AI, sustainability, entrepreneurship"
        )
        
        # Submit button
        submitted = st.form_submit_button("💾 Save Profile", use_container_width=True)
        
        if submitted:
            # Combine extracurriculars
            all_ecs = extracurriculars + [ec.strip() for ec in other_ecs.split(',') if ec.strip()]
            
            # Update student data
            update_data = {
                'name': name,
                'high_school_name': high_school,
                'gpa_unweighted': gpa_unweighted if gpa_unweighted > 0 else None,
                'gpa_weighted': gpa_weighted if gpa_weighted > 0 else None,
                'sat_score': sat_total if sat_total > 400 else None,
                'sat_math': sat_math if sat_math > 200 else None,
                'sat_reading': sat_reading if sat_reading > 200 else None,
                'act_score': act_score if act_score > 1 else None,
                'intended_major': intended_major,
                'extracurriculars': '|'.join(all_ecs),
                'honors_awards': '|'.join([h.strip() for h in honors.split('\n') if h.strip()]),
                'preferred_states': '|'.join(preferred_states),
                'preferred_regions': '|'.join(preferred_regions),
                'college_type_preference': college_type,
                'interests': interests,
                'graduation_year': graduation_year,
            }
            
            StudentDB.update(student['id'], update_data)
            st.session_state.student = StudentDB.get_by_id(student['id'])
            st.success("✅ Profile saved!")
            st.rerun()
    
    # Profile Summary Card
    st.markdown("---")
    st.markdown("### 📋 Your Profile Summary")
    
    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("GPA (Weighted)", f"{student.get('gpa_weighted', 'N/A')}" if student.get('gpa_weighted') else "N/A")
    with col2:
        st.metric("SAT Score", student.get('sat_score', 'N/A') if student.get('sat_score') else "N/A")
    with col3:
        st.metric("ACT Score", student.get('act_score', 'N/A') if student.get('act_score') else "N/A")


def render_search_page():
    """Render college search page."""
    st.markdown('<h1 class="main-header">🔍 Search Colleges</h1>', unsafe_allow_html=True)
    
    col1, col2 = st.columns([3, 1])
    
    with col1:
        search_query = st.text_input(
            "Search by name or location",
            placeholder="e.g., Stanford, MIT, California, best engineering schools...",
        )
    
    with col2:
        search_type = st.selectbox(
            "Search type",
            ["Database", "🧠 Semantic Search", "Live RAG Search"],
            help="Semantic search understands meaning (requires Pinecone)"
        )
    
    if search_query:
        if search_type == "Database":
            results = CollegeDB.search(search_query)
            
            if results:
                st.success(f"Found {len(results)} colleges")
                render_college_list(results)
            else:
                st.warning("No colleges found in database.")
                if st.button("🔍 Search with RAG"):
                    with st.spinner("Fetching live data..."):
                        if st.session_state.rag:
                            data = st.session_state.rag.extract_college_info(search_query, use_search=True)
                            if "error" not in data:
                                college = College(
                                    name=data.get("name", search_query),
                                    location=data.get("location", ""),
                                    acceptance_rate=data.get("acceptance_rate"),
                                    avg_gpa=data.get("avg_gpa"),
                                    avg_sat=data.get("avg_sat"),
                                    avg_act=data.get("avg_act"),
                                    tuition=data.get("tuition", ""),
                                    tuition_in_state=data.get("tuition_in_state"),
                                    tuition_out_of_state=data.get("tuition_out_of_state"),
                                    enrollment=data.get("enrollment"),
                                    top_majors=data.get("top_majors", []),
                                    application_deadline=data.get("application_deadline", ""),
                                    early_deadline=data.get("early_deadline", ""),
                                    college_type=data.get("college_type", ""),
                                    us_news_rank=data.get("us_news_rank"),
                                    website=data.get("website", ""),
                                    admission_url=data.get("admission_url", ""),
                                    data_source="rag_live",
                                )
                                CollegeDB.upsert(college)
                                st.success("✅ College added with all data!")
                                st.rerun()
        
        elif search_type == "🧠 Semantic Search":
            # Semantic search using Pinecone
            render_semantic_search(search_query)
        
        else:
            # Live RAG search with SerpAPI
            if st.session_state.rag:
                with st.spinner("Searching with AI + Live Google Data..."):
                    data = st.session_state.rag.extract_college_info(search_query, use_search=True)
                    
                    if "error" not in data:
                        st.json(data)
                        
                        if st.button("💾 Save to Database"):
                            college = College(
                                name=data.get("name", search_query),
                                location=data.get("location", ""),
                                acceptance_rate=data.get("acceptance_rate"),
                                avg_gpa=data.get("avg_gpa"),
                                avg_sat=data.get("avg_sat"),
                                avg_act=data.get("avg_act"),
                                tuition=data.get("tuition", ""),
                                tuition_in_state=data.get("tuition_in_state"),
                                tuition_out_of_state=data.get("tuition_out_of_state"),
                                enrollment=data.get("enrollment"),
                                top_majors=data.get("top_majors", []),
                                application_deadline=data.get("application_deadline", ""),
                                early_deadline=data.get("early_deadline", ""),
                                college_type=data.get("college_type", ""),
                                us_news_rank=data.get("us_news_rank"),
                                website=data.get("website", ""),
                                admission_url=data.get("admission_url", ""),
                                data_source="rag_live",
                            )
                            CollegeDB.upsert(college)
                            st.success("✅ All data saved!")
                    else:
                        st.error(f"Error: {data['error']}")
            else:
                st.error("RAG not initialized. Check your API key.")


def render_semantic_search(query: str):
    """Render semantic search results using Pinecone."""
    try:
        from backend.vector_store import CollegeVectorStore
        
        # Check if vector store is initialized
        if 'vector_store' not in st.session_state:
            api_key = os.getenv("PINECONE_API_KEY")
            if not api_key:
                st.warning("⚠️ Semantic search requires Pinecone API key.")
                st.info("Add PINECONE_API_KEY to your .env file. Get a free key at [pinecone.io](https://www.pinecone.io/)")
                return
            
            with st.spinner("Initializing vector store..."):
                st.session_state.vector_store = CollegeVectorStore()
        
        vs = st.session_state.vector_store
        
        # Optional filters
        with st.expander("🎛️ Advanced Filters"):
            col1, col2, col3 = st.columns(3)
            
            with col1:
                max_acceptance = st.slider(
                    "Max Acceptance Rate",
                    0, 100, 100,
                    help="Filter by acceptance rate"
                )
            
            with col2:
                min_sat = st.slider(
                    "Min Average SAT",
                    800, 1600, 800,
                    step=50
                )
            
            with col3:
                college_type_filter = st.selectbox(
                    "College Type",
                    ["Any", "public", "private"]
                )
        
        # Build filter
        filter_dict = None
        if max_acceptance < 100 or min_sat > 800 or college_type_filter != "Any":
            filter_dict = {}
            if max_acceptance < 100:
                filter_dict['acceptance_rate'] = {'$lte': max_acceptance / 100}
            if min_sat > 800:
                filter_dict['avg_sat'] = {'$gte': min_sat}
            if college_type_filter != "Any":
                filter_dict['college_type'] = college_type_filter
        
        # Perform search
        with st.spinner("🧠 Searching with AI..."):
            results = vs.search(query, top_k=10, filter_dict=filter_dict)
        
        if results:
            st.success(f"Found {len(results)} semantically matching colleges")
            st.caption("Results ranked by semantic similarity to your query")
            
            for i, result in enumerate(results):
                score = result.get('score', 0)
                score_color = "#4CAF50" if score > 0.7 else "#FF9800" if score > 0.5 else "#f44336"
                
                with st.expander(f"**{i+1}. {result.get('name', 'Unknown')}** — Match: {score:.1%}"):
                    col1, col2 = st.columns([2, 1])
                    
                    with col1:
                        st.write(f"📍 **Location:** {result.get('location', 'N/A')}")
                        st.write(f"🏫 **Type:** {result.get('college_type', 'N/A').title()}")
                        
                        if result.get('acceptance_rate'):
                            st.write(f"📊 **Acceptance Rate:** {result['acceptance_rate']*100:.1f}%")
                        
                        if result.get('avg_sat'):
                            st.write(f"📝 **Avg SAT:** {int(result['avg_sat'])}")
                        
                        if result.get('avg_gpa'):
                            st.write(f"📚 **Avg GPA:** {result['avg_gpa']:.2f}")
                    
                    with col2:
                        st.markdown(f"""
                        <div style="text-align: center; padding: 10px; 
                                    background: linear-gradient(135deg, #1a1a2e, #16213e);
                                    border-radius: 10px; border: 2px solid {score_color};">
                            <h3 style="color: {score_color}; margin: 0;">{score:.1%}</h3>
                            <small>Similarity</small>
                        </div>
                        """, unsafe_allow_html=True)
                        
                        if result.get('us_news_rank') and result['us_news_rank'] < 999:
                            st.metric("US News Rank", f"#{int(result['us_news_rank'])}")
                    
                    # Show why it matched
                    if result.get('text'):
                        st.caption(f"**Matched on:** {result['text'][:200]}...")
                    
                    # Track button
                    if st.session_state.student:
                        # Get full college data from DB if available
                        db_college = CollegeDB.search(result.get('name', ''))
                        if db_college:
                            college_id = db_college[0]['id']
                            if st.button(f"📌 Track {result.get('name', 'College')}", key=f"track_sem_{i}"):
                                TrackerDB.add_college(st.session_state.student['id'], college_id)
                                st.success("Added to tracker!")
        else:
            st.info("No matching colleges found. Try a different query or adjust filters.")
            
    except ImportError as e:
        st.error(f"Missing dependencies: {e}")
        st.info("Run: `pip install pinecone-client sentence-transformers`")
    except Exception as e:
        if "PINECONE_API_KEY" in str(e):
            st.warning("⚠️ Pinecone API key not configured.")
            st.info("Add PINECONE_API_KEY to your .env file")
        else:
            st.error(f"Semantic search error: {e}")
    
    # Show all colleges
    st.markdown("---")
    st.markdown("### 📚 All Colleges")
    
    all_colleges = CollegeDB.get_all()
    if all_colleges:
        render_college_list(all_colleges)
    else:
        st.info("No colleges in database yet. Use 'Live RAG Search' to add some!")


def render_college_list(colleges: list):
    """Render a list of college cards with comprehensive stats."""
    for college in colleges:
        with st.container():
            # Header row
            col1, col2 = st.columns([4, 1])
            
            with col1:
                rank_str = f"#{college['us_news_rank']} " if college.get('us_news_rank') else ""
                st.markdown(f"### {rank_str}{college['name']}")
                st.caption(f"📍 {college.get('location', 'Location unknown')} | 🏛️ {college.get('college_type', 'N/A').title()}")
            
            with col2:
                if st.session_state.student:
                    if st.button("➕ Track", key=f"track_{college['id']}", use_container_width=True):
                        TrackerDB.add_college(
                            st.session_state.student['id'],
                            college['id'],
                        )
                        st.success("Added!")
                        st.rerun()
                else:
                    st.button("➕ Track", key=f"track_{college['id']}", disabled=True, use_container_width=True)
            
            # Stats row
            stat_cols = st.columns(6)
            
            with stat_cols[0]:
                if college.get('acceptance_rate'):
                    rate = college['acceptance_rate'] * 100
                    st.metric("🎯 Acceptance", f"{rate:.1f}%")
            
            with stat_cols[1]:
                if college.get('avg_gpa'):
                    st.metric("📊 Avg GPA", f"{college['avg_gpa']:.2f}")
            
            with stat_cols[2]:
                if college.get('avg_sat'):
                    st.metric("📝 Avg SAT", college['avg_sat'])
            
            with stat_cols[3]:
                if college.get('avg_act'):
                    st.metric("📝 Avg ACT", college['avg_act'])
            
            with stat_cols[4]:
                if college.get('enrollment'):
                    st.metric("👥 Students", f"{college['enrollment']:,}")
            
            with stat_cols[5]:
                if college.get('tuition_out_of_state'):
                    st.metric("💰 Tuition", f"${college['tuition_out_of_state']:,}")
                elif college.get('tuition'):
                    st.metric("💰 Tuition", college['tuition'])
            
            # Additional info row
            if college.get('top_majors'):
                majors = college['top_majors'][:4] if isinstance(college['top_majors'], list) else []
                if majors:
                    st.caption(f"📚 **Top Majors:** {' • '.join(majors)}")
            
            if college.get('application_deadline'):
                st.caption(f"📅 **Deadline:** {college['application_deadline']}" + 
                          (f" | Early: {college['early_deadline']}" if college.get('early_deadline') and college['early_deadline'] != 'nan' else ""))
            
            # Admission website link
            if college.get('admission_url'):
                st.markdown(f"🔗 [**Apply / Freshman Admissions →**]({college['admission_url']})")
            elif college.get('website'):
                st.markdown(f"🔗 [**Visit Website →**]({college['website']})")
            
            st.markdown("---")


def render_tracker_page():
    """Render enhanced college tracker page."""
    st.markdown('<h1 class="main-header">📋 My College Tracker</h1>', unsafe_allow_html=True)
    
    if not st.session_state.student:
        st.warning("Please login to view your tracked colleges.")
        return
    
    tracked = TrackerDB.get_student_colleges(st.session_state.student['id'])
    
    if not tracked:
        st.info("You haven't tracked any colleges yet. Go to Search to add some!")
        return
    
    # ===== Summary Dashboard =====
    st.markdown("### 📊 Application Dashboard")
    
    statuses = [t['application_status'] for t in tracked]
    
    col1, col2, col3, col4, col5, col6 = st.columns(6)
    
    with col1:
        st.metric("📚 Total", len(tracked))
    with col2:
        st.metric("👀 Interested", statuses.count("Interested"))
    with col3:
        st.metric("🔍 Researching", statuses.count("Researching"))
    with col4:
        st.metric("📝 Applied", statuses.count("Applied"))
    with col5:
        st.metric("🎉 Admitted", statuses.count("Admitted"))
    with col6:
        avg_match = sum(t.get('match_score', 50) or 50 for t in tracked) / len(tracked)
        st.metric("⚡ Avg Match", f"{avg_match:.0f}%")
    
    # ===== Bulk Actions =====
    st.markdown("---")
    col1, col2, col3 = st.columns([2, 1, 1])
    
    with col1:
        # View mode toggle
        view_mode = st.radio(
            "View Mode",
            ["📋 List View", "📊 Board View", "📈 Analysis"],
            horizontal=True,
            label_visibility="collapsed"
        )
    
    with col2:
        # Recalculate all matches
        if st.button("🔄 Recalculate All Matches", use_container_width=True):
            for college in tracked:
                college_data = CollegeDB.get_by_id(college['college_id'])
                if college_data:
                    match_result = MatchCalculator.calculate_match_breakdown(
                        st.session_state.student,
                        college_data,
                    )
                    TrackerDB.update_match_score(
                        st.session_state.student['id'],
                        college['college_id'],
                        match_result['total_score'],
                    )
            st.success("✅ All matches recalculated!")
            st.rerun()
    
    with col3:
        # Sort options
        sort_by = st.selectbox(
            "Sort by",
            ["Match Score", "Deadline", "Acceptance Rate", "Name", "Priority"],
            label_visibility="collapsed"
        )
    
    # Sort tracked colleges
    if sort_by == "Match Score":
        tracked = sorted(tracked, key=lambda x: x.get('match_score') or 0, reverse=True)
    elif sort_by == "Acceptance Rate":
        tracked = sorted(tracked, key=lambda x: x.get('acceptance_rate') or 1)
    elif sort_by == "Name":
        tracked = sorted(tracked, key=lambda x: x.get('college_name', ''))
    elif sort_by == "Priority":
        tracked = sorted(tracked, key=lambda x: x.get('priority') or 999)
    
    st.markdown("---")
    
    # ===== Board View =====
    if view_mode == "📊 Board View":
        render_board_view(tracked)
    
    # ===== Analysis View =====
    elif view_mode == "📈 Analysis":
        render_analysis_view(tracked)
    
    # ===== List View (Default) =====
    else:
        render_list_view(tracked)


def render_board_view(tracked):
    """Render Kanban-style board view."""
    status_columns = ["Interested", "Researching", "Applied", "Admitted"]
    cols = st.columns(len(status_columns))
    
    for idx, status in enumerate(status_columns):
        with cols[idx]:
            status_emoji = {"Interested": "👀", "Researching": "🔍", "Applied": "📝", "Admitted": "🎉"}.get(status, "📋")
            st.markdown(f"#### {status_emoji} {status}")
            
            status_colleges = [c for c in tracked if c['application_status'] == status]
            
            for college in status_colleges:
                match = college.get('match_score') or 50
                match_color = "#4CAF50" if match >= 70 else "#FF9800" if match >= 40 else "#f44336"
                
                st.markdown(f"""
                <div style="background: linear-gradient(135deg, #1a1a2e 0%, #16213e 100%); 
                            padding: 12px; border-radius: 8px; margin-bottom: 10px;
                            border-left: 4px solid {match_color};">
                    <strong>{college['college_name'][:20]}{'...' if len(college['college_name']) > 20 else ''}</strong><br>
                    <small style="color: #888;">📍 {college.get('location', 'N/A')[:15]}</small><br>
                    <small style="color: {match_color};">Match: {match:.0f}%</small>
                </div>
                """, unsafe_allow_html=True)


def render_analysis_view(tracked):
    """Render analysis and insights view."""
    st.markdown("### 📊 College List Analysis")
    
    col1, col2 = st.columns(2)
    
    with col1:
        # Category breakdown
        st.markdown("#### School Categories")
        categories = {"🟢 Safety": 0, "🟡 Match": 0, "🟠 Reach": 0, "🔴 Far Reach": 0}
        
        for college in tracked:
            match = college.get('match_score') or 50
            if match >= 75:
                categories["🟢 Safety"] += 1
            elif match >= 55:
                categories["🟡 Match"] += 1
            elif match >= 35:
                categories["🟠 Reach"] += 1
            else:
                categories["🔴 Far Reach"] += 1
        
        for cat, count in categories.items():
            pct = (count / len(tracked)) * 100 if tracked else 0
            st.markdown(f"{cat}: **{count}** ({pct:.0f}%)")
        
        # Recommendation
        st.markdown("---")
        st.markdown("#### 💡 Recommendation")
        
        safety_pct = categories["🟢 Safety"] / len(tracked) * 100 if tracked else 0
        if safety_pct < 20:
            st.warning("⚠️ Consider adding more safety schools (recommend 20-30% of list)")
        elif safety_pct > 50:
            st.info("💡 You have a safe list! Consider adding some reach schools for aspirations.")
        else:
            st.success("✅ Good balance of safety, match, and reach schools!")
    
    with col2:
        # Stats summary
        st.markdown("#### 📈 Stats Overview")
        
        acceptance_rates = [c['acceptance_rate'] for c in tracked if c.get('acceptance_rate')]
        if acceptance_rates:
            st.write(f"**Avg Acceptance Rate:** {sum(acceptance_rates)/len(acceptance_rates)*100:.1f}%")
            st.write(f"**Range:** {min(acceptance_rates)*100:.1f}% - {max(acceptance_rates)*100:.1f}%")
        
        avg_sats = [c['avg_sat'] for c in tracked if c.get('avg_sat')]
        if avg_sats:
            st.write(f"**Avg SAT (colleges):** {sum(avg_sats)//len(avg_sats)}")
        
        # Geographic spread
        st.markdown("---")
        st.markdown("#### 🗺️ Geographic Spread")
        states = {}
        for c in tracked:
            loc = c.get('location', '')
            if ',' in loc:
                state = loc.split(',')[-1].strip()
                states[state] = states.get(state, 0) + 1
        
        for state, count in sorted(states.items(), key=lambda x: -x[1])[:5]:
            st.write(f"• {state}: {count} school(s)")


def render_list_view(tracked):
    """Render detailed list view."""
    for college in tracked:
        # Get match breakdown
        college_data = CollegeDB.get_by_id(college['college_id'])
        match_result = None
        if college_data:
            match_result = MatchCalculator.calculate_match_breakdown(
                st.session_state.student,
                college_data,
            )
        
        match = college.get('match_score') or (match_result['total_score'] if match_result else 50)
        category = match_result['category'] if match_result else "Unknown"
        category_emoji = match_result['category_emoji'] if match_result else "⚪"
        
        # Card styling based on status
        status_colors = {
            "Admitted": "#4CAF50",
            "Applied": "#2196F3", 
            "Researching": "#FF9800",
            "Interested": "#9C27B0",
            "Rejected": "#f44336",
            "Enrolled": "#00BCD4"
        }
        border_color = status_colors.get(college['application_status'], "#666")
        
        with st.expander(f"{category_emoji} {college['college_name']} — {category}", expanded=False):
            # Header row
            col1, col2, col3 = st.columns([2, 1, 1])
            
            with col1:
                st.markdown(f"### {college['college_name']}")
                st.caption(f"📍 {college.get('location', 'N/A')} • {college.get('college_type', '').title()}")
                
                # Quick links
                link_col1, link_col2 = st.columns(2)
                with link_col1:
                    if college.get('admission_url'):
                        st.markdown(f"[🔗 Apply Now]({college['admission_url']})")
                with link_col2:
                    if college.get('website'):
                        st.markdown(f"[🌐 Website]({college['website']})")
            
            with col2:
                st.metric("Match Score", f"{match:.0f}%")
                st.caption(f"{category_emoji} {category}")
            
            with col3:
                # Status selector
                new_status = st.selectbox(
                    "Application Status",
                    ["Interested", "Researching", "Applied", "Admitted", "Rejected", "Enrolled"],
                    index=["Interested", "Researching", "Applied", "Admitted", "Rejected", "Enrolled"].index(
                        college['application_status']
                    ),
                    key=f"status_{college['college_id']}",
                )
                
                if new_status != college['application_status']:
                    TrackerDB.update_status(
                        st.session_state.student['id'],
                        college['college_id'],
                        new_status,
                    )
                    st.rerun()
            
            st.markdown("---")
            
            # Stats and Deadlines
            col1, col2, col3 = st.columns(3)
            
            with col1:
                st.markdown("**📊 Admission Stats**")
                if college.get('acceptance_rate'):
                    st.write(f"Acceptance: {college['acceptance_rate']*100:.1f}%")
                if college.get('avg_gpa'):
                    st.write(f"Avg GPA: {college['avg_gpa']:.2f}")
                if college.get('avg_sat'):
                    st.write(f"Avg SAT: {college['avg_sat']}")
                if college.get('avg_act'):
                    st.write(f"Avg ACT: {college['avg_act']}")
            
            with col2:
                st.markdown("**📅 Deadlines**")
                if college.get('early_deadline'):
                    st.write(f"🔴 Early: {college['early_deadline']}")
                if college.get('application_deadline'):
                    st.write(f"🔵 Regular: {college['application_deadline']}")
                
                st.markdown("**💰 Tuition**")
                if college.get('tuition_in_state'):
                    st.write(f"In-state: ${college['tuition_in_state']:,}")
                if college.get('tuition_out_of_state'):
                    st.write(f"Out-of-state: ${college['tuition_out_of_state']:,}")
            
            with col3:
                st.markdown("**📚 Top Majors**")
                if college.get('top_majors'):
                    majors = college['top_majors'][:5] if isinstance(college['top_majors'], list) else []
                    for major in majors:
                        st.write(f"• {major}")
            
            # Match Breakdown (if available)
            if match_result and match_result.get('breakdown'):
                st.markdown("---")
                st.markdown("**🎯 Match Breakdown**")
                
                # Show GPA type info if available
                gpa_breakdown = match_result['breakdown'].get('gpa', {})
                if gpa_breakdown.get('note'):
                    st.info(f"📊 **GPA Note:** {gpa_breakdown['note']} (Using your {gpa_breakdown.get('gpa_type_used', 'weighted')} GPA)")
                
                breakdown_cols = st.columns(len(match_result['breakdown']))
                for idx, (factor, data) in enumerate(match_result['breakdown'].items()):
                    with breakdown_cols[idx]:
                        factor_name = factor.replace('_', ' ').title()
                        st.metric(
                            factor_name,
                            f"{data['score']}/{data['max']}",
                            delta=data.get('status', ''),
                            delta_color="normal"
                        )
            
            # Notes section
            st.markdown("---")
            col1, col2 = st.columns([3, 1])
            
            with col1:
                notes = st.text_area(
                    "📝 Notes",
                    value=college.get('notes', ''),
                    key=f"notes_{college['college_id']}",
                    placeholder="Add your notes about this college...",
                    height=80
                )
                
                if notes != (college.get('notes') or ''):
                    TrackerDB.update_notes(
                        st.session_state.student['id'],
                        college['college_id'],
                        notes
                    )
            
            with col2:
                # Priority
                priority = st.number_input(
                    "Priority Rank",
                    min_value=1,
                    max_value=20,
                    value=college.get('priority') or 10,
                    key=f"priority_{college['college_id']}"
                )
                
                if priority != (college.get('priority') or 10):
                    TrackerDB.update_priority(
                        st.session_state.student['id'],
                        college['college_id'],
                        priority
                    )
                
                # Actions
                if st.button("🔄 Recalc Match", key=f"calc_{college['college_id']}", use_container_width=True):
                    if match_result:
                        TrackerDB.update_match_score(
                            st.session_state.student['id'],
                            college['college_id'],
                            match_result['total_score'],
                        )
                        st.success(f"Match: {match_result['total_score']:.0f}%")
                        st.rerun()
                
                if st.button("🗑️ Remove", key=f"remove_{college['college_id']}", use_container_width=True):
                    TrackerDB.remove_college(
                        st.session_state.student['id'],
                        college['college_id'],
                    )
                    st.rerun()


def render_compare_page():
    """Render college comparison page."""
    st.markdown('<h1 class="main-header">⚖️ Compare Colleges</h1>', unsafe_allow_html=True)
    
    colleges = CollegeDB.get_all()
    
    if len(colleges) < 2:
        st.warning("Need at least 2 colleges in database to compare.")
        return
    
    college_names = [c['name'] for c in colleges]
    
    col1, col2 = st.columns(2)
    
    with col1:
        college1_name = st.selectbox("College 1", college_names, key="compare1")
    
    with col2:
        remaining = [n for n in college_names if n != college1_name]
        college2_name = st.selectbox("College 2", remaining, key="compare2")
    
    if college1_name and college2_name:
        c1 = next(c for c in colleges if c['name'] == college1_name)
        c2 = next(c for c in colleges if c['name'] == college2_name)
        
        # Comparison table
        st.markdown("### 📊 Side-by-Side Comparison")
        
        comparison_data = {
            "Metric": [
                "Location",
                "Acceptance Rate",
                "Average GPA",
                "Average SAT",
                "Tuition",
                "US News Rank",
                "Type",
            ],
            college1_name: [
                c1.get('location', 'N/A'),
                f"{c1['acceptance_rate']*100:.1f}%" if c1.get('acceptance_rate') else 'N/A',
                c1.get('avg_gpa', 'N/A'),
                c1.get('avg_sat', 'N/A'),
                c1.get('tuition', 'N/A'),
                f"#{c1['us_news_rank']}" if c1.get('us_news_rank') else 'N/A',
                c1.get('college_type', 'N/A'),
            ],
            college2_name: [
                c2.get('location', 'N/A'),
                f"{c2['acceptance_rate']*100:.1f}%" if c2.get('acceptance_rate') else 'N/A',
                c2.get('avg_gpa', 'N/A'),
                c2.get('avg_sat', 'N/A'),
                c2.get('tuition', 'N/A'),
                f"#{c2['us_news_rank']}" if c2.get('us_news_rank') else 'N/A',
                c2.get('college_type', 'N/A'),
            ],
        }
        
        df = pd.DataFrame(comparison_data)
        st.table(df.set_index("Metric"))
        
        # Match scores if logged in
        if st.session_state.student:
            st.markdown("### 🎯 Your Match Scores")
            
            col1, col2 = st.columns(2)
            
            with col1:
                score1 = MatchCalculator.calculate_match(st.session_state.student, c1)
                st.metric(college1_name, f"{score1:.0f}%")
            
            with col2:
                score2 = MatchCalculator.calculate_match(st.session_state.student, c2)
                st.metric(college2_name, f"{score2:.0f}%")


def render_admin_page():
    """Render admin page for data management."""
    st.markdown('<h1 class="main-header">⚙️ Admin Panel</h1>', unsafe_allow_html=True)
    
    tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([
        "Add College", "📊 College Scorecard", "🕷️ Web Scraper", "RAG Update", "🧠 Vector Store", "☁️ AWS"
    ])
    
    with tab1:
        st.markdown("### Add College Manually")
        
        with st.form("add_college"):
            name = st.text_input("College Name*")
            location = st.text_input("Location (City, State)")
            
            col1, col2 = st.columns(2)
            with col1:
                acceptance = st.number_input("Acceptance Rate (%)", 0.0, 100.0, 50.0) / 100
                avg_gpa = st.number_input("Average GPA", 0.0, 4.0, 3.8, 0.01)
                avg_sat = st.number_input("Average SAT", 400, 1600, 1400)
            
            with col2:
                tuition = st.text_input("Tuition", "$50,000")
                college_type = st.selectbox("Type", ["private", "public"])
                us_rank = st.number_input("US News Rank", 1, 500, 50)
            
            majors = st.text_input("Top Majors (comma-separated)")
            
            if st.form_submit_button("Add College"):
                if name:
                    college = College(
                        name=name,
                        location=location,
                        acceptance_rate=acceptance,
                        avg_gpa=avg_gpa,
                        avg_sat=avg_sat,
                        tuition=tuition,
                        college_type=college_type,
                        us_news_rank=us_rank,
                        top_majors=[m.strip() for m in majors.split(",") if m.strip()],
                        data_source="manual",
                    )
                    CollegeDB.upsert(college)
                    st.success(f"Added {name}!")
    
    with tab2:
        st.markdown("### 📊 College Scorecard API")
        st.caption("Import official college data from the US Department of Education")
        
        # Check for API key
        scorecard_key = os.getenv("COLLEGE_SCORECARD_API_KEY")
        
        if not scorecard_key:
            st.warning("⚠️ COLLEGE_SCORECARD_API_KEY not found in .env file")
            st.markdown("""
            **To enable College Scorecard:**
            1. Get a free API key at [api.data.gov/signup](https://api.data.gov/signup/)
            2. Add to your `.env` file:
            ```
            COLLEGE_SCORECARD_API_KEY=your-key-here
            ```
            3. Restart the app
            """)
        else:
            st.success("✅ College Scorecard API key configured")
            
            if PIPELINE_AVAILABLE:
                col1, col2 = st.columns(2)
                
                with col1:
                    st.markdown("#### Quick Import")
                    
                    min_enrollment = st.number_input(
                        "Minimum Enrollment",
                        500, 10000, 2000,
                        help="Filter out small schools"
                    )
                    
                    if st.button("📥 Import All 4-Year Colleges", use_container_width=True):
                        with st.spinner("Fetching colleges from College Scorecard..."):
                            try:
                                api = CollegeScorecardAPI(scorecard_key)
                                
                                all_colleges = []
                                page = 0
                                progress = st.progress(0, text="Fetching...")
                                
                                while page < 30:
                                    colleges = api.search_colleges(
                                        min_enrollment=min_enrollment,
                                        page=page,
                                        per_page=100
                                    )
                                    if not colleges:
                                        break
                                    all_colleges.extend(colleges)
                                    page += 1
                                    progress.progress(page / 30, text=f"Fetched {len(all_colleges)} colleges...")
                                
                                # Import to database
                                imported = 0
                                for c in all_colleges:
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
                                            top_majors=c.get('top_majors', []),
                                            data_source='college_scorecard',
                                        )
                                        CollegeDB.upsert(college)
                                        imported += 1
                                    except:
                                        pass
                                
                                st.success(f"✅ Imported {imported} colleges!")
                                st.balloons()
                            except Exception as e:
                                st.error(f"Error: {e}")
                
                with col2:
                    st.markdown("#### Lookup Single College")
                    
                    lookup_name = st.text_input("College name", placeholder="e.g., MIT, Stanford")
                    
                    if st.button("🔍 Look Up", use_container_width=True) and lookup_name:
                        with st.spinner("Fetching..."):
                            try:
                                api = CollegeScorecardAPI(scorecard_key)
                                result = api.get_college(lookup_name)
                                
                                if result:
                                    st.json(result)
                                    
                                    if st.button("💾 Save to Database"):
                                        college = College(
                                            name=result['name'],
                                            location=result['location'],
                                            acceptance_rate=result['acceptance_rate'],
                                            avg_sat=result['avg_sat'],
                                            avg_act=result['avg_act'],
                                            enrollment=result['enrollment'],
                                            tuition_in_state=result['tuition_in_state'],
                                            tuition_out_of_state=result['tuition_out_of_state'],
                                            college_type=result['college_type'],
                                            website=result['website'],
                                            data_source='college_scorecard',
                                        )
                                        CollegeDB.upsert(college)
                                        st.success("Saved!")
                                else:
                                    st.warning("College not found")
                            except Exception as e:
                                st.error(f"Error: {e}")
            else:
                st.error("Data pipeline not available")
    
    with tab3:
        st.markdown("### 🕷️ Web Scraper")
        st.caption("Scrape college websites for insights on what they value")
        
        if PIPELINE_AVAILABLE:
            col1, col2 = st.columns(2)
            
            with col1:
                st.markdown("#### Scrape Single College")
                
                # College selector
                colleges = CollegeDB.get_all()
                if colleges:
                    college_options = {c['name']: c for c in colleges if c.get('website')}
                    selected = st.selectbox(
                        "Select college",
                        list(college_options.keys())
                    )
                    
                    max_pages = st.slider("Max pages to scrape", 3, 20, 10)
                    
                    if st.button("🕷️ Scrape Insights", use_container_width=True):
                        college = college_options.get(selected)
                        if college:
                            with st.spinner(f"Scraping {selected}..."):
                                try:
                                    scraper = CollegeInsightsScraper(rate_limit=1.5)
                                    insights = scraper.get_college_insights(
                                        selected,
                                        college['website'],
                                        max_pages=max_pages
                                    )
                                    store_insights_in_db(insights)
                                    
                                    st.success(f"✅ Scraped {len(insights.sources)} pages!")
                                    st.write(f"**Confidence:** {insights.confidence_score:.0f}%")
                                    st.write(f"**What they look for:** {len(insights.what_they_look_for)} items")
                                    st.write(f"**Valued activities:** {len(insights.valued_activities)} items")
                                except Exception as e:
                                    st.error(f"Error: {e}")
                else:
                    st.info("No colleges in database. Import some first!")
            
            with col2:
                st.markdown("#### Batch Scrape")
                
                # Get colleges without insights
                colleges_without = []
                for c in CollegeDB.get_all()[:50]:  # Limit to top 50
                    if c.get('website'):
                        insights = get_college_insights_from_db(c['name'])
                        if not insights:
                            colleges_without.append(c['name'])
                
                st.write(f"**Colleges without insights:** {len(colleges_without)}")
                
                batch_size = st.number_input("Batch size", 1, 20, 5)
                
                if st.button("🚀 Scrape Batch", use_container_width=True):
                    if colleges_without:
                        progress = st.progress(0)
                        status = st.empty()
                        
                        scraped = 0
                        for i, name in enumerate(colleges_without[:batch_size]):
                            college = next((c for c in colleges if c['name'] == name), None)
                            if college and college.get('website'):
                                status.text(f"Scraping {name}...")
                                try:
                                    scraper = CollegeInsightsScraper(rate_limit=2.0)
                                    insights = scraper.get_college_insights(
                                        name,
                                        college['website'],
                                        max_pages=8
                                    )
                                    store_insights_in_db(insights)
                                    scraped += 1
                                except Exception as e:
                                    st.warning(f"Error with {name}: {e}")
                            
                            progress.progress((i + 1) / batch_size)
                        
                        st.success(f"✅ Scraped {scraped} colleges!")
                    else:
                        st.info("All colleges have insights!")
        else:
            st.error("Web scraper not available. Check installation.")
    
    with tab4:
        st.markdown("### Update via RAG")
        
        college_name = st.text_input("College to update")
        
        if st.button("🔍 Fetch & Update"):
            if st.session_state.rag and college_name:
                with st.spinner("Fetching data..."):
                    data = st.session_state.rag.extract_college_info(college_name)
                    
                    if "error" not in data:
                        st.json(data)
                        
                        college = College(
                            name=data.get("name", college_name),
                            location=data.get("location", ""),
                            acceptance_rate=data.get("acceptance_rate"),
                            avg_gpa=data.get("avg_gpa"),
                            avg_sat=data.get("avg_sat"),
                            tuition=data.get("tuition", ""),
                            top_majors=data.get("top_majors", []),
                            us_news_rank=data.get("us_news_rank"),
                            data_source="rag",
                        )
                        CollegeDB.upsert(college)
                        st.success("Updated!")
                    else:
                        st.error(data['error'])
    
    with tab5:
        st.markdown("### 🧠 Pinecone Vector Store")
        st.caption("Manage semantic search indexing for colleges")
        
        # Check for API key
        pinecone_key = os.getenv("PINECONE_API_KEY")
        
        if not pinecone_key:
            st.warning("⚠️ PINECONE_API_KEY not found in .env file")
            st.markdown("""
            **To enable semantic search:**
            1. Get a free API key at [pinecone.io](https://www.pinecone.io/)
            2. Add to your `.env` file:
            ```
            PINECONE_API_KEY=your-key-here
            ```
            3. Restart the app
            """)
        else:
            st.success("✓ Pinecone API key configured")
            
            try:
                from backend.vector_store import CollegeVectorStore
                
                col1, col2 = st.columns(2)
                
                with col1:
                    st.markdown("#### Index Colleges")
                    
                    colleges = CollegeDB.get_all()
                    st.write(f"**Colleges in database:** {len(colleges)}")
                    
                    if st.button("🔄 Index All Colleges to Pinecone", use_container_width=True):
                        with st.spinner("Initializing vector store and indexing..."):
                            vs = CollegeVectorStore()
                            count = vs.index_colleges(colleges)
                            st.success(f"✅ Indexed {count} colleges!")
                            st.session_state.vector_store = vs
                    
                    if st.button("🗑️ Clear Vector Index", use_container_width=True):
                        with st.spinner("Clearing index..."):
                            vs = CollegeVectorStore()
                            vs.delete_all()
                            st.success("Index cleared!")
                
                with col2:
                    st.markdown("#### Index Stats")
                    
                    if st.button("📊 Get Stats", use_container_width=True):
                        with st.spinner("Fetching stats..."):
                            vs = CollegeVectorStore()
                            stats = vs.get_stats()
                            
                            st.metric("Total Vectors", stats.get('total_vectors', 0))
                            st.metric("Dimensions", stats.get('dimension', 0))
                            st.write(f"Index Fullness: {stats.get('index_fullness', 0):.2%}")
                
                st.markdown("---")
                st.markdown("#### Test Semantic Search")
                
                test_query = st.text_input(
                    "Test query",
                    placeholder="e.g., best engineering schools, small liberal arts colleges"
                )
                
                if test_query and st.button("🔍 Test Search"):
                    with st.spinner("Searching..."):
                        vs = CollegeVectorStore()
                        results = vs.search(test_query, top_k=5)
                        
                        if results:
                            for r in results:
                                st.write(f"• **{r.get('name')}** — Score: {r.get('score', 0):.3f}")
                        else:
                            st.info("No results. Make sure colleges are indexed.")
                            
            except ImportError as e:
                st.error(f"Missing dependencies: {e}")
                st.info("Run: `pip install pinecone-client sentence-transformers`")
            except Exception as e:
                st.error(f"Error: {e}")
    
    with tab6:
        st.markdown("### ☁️ AWS Cloud Integration")
        st.caption("Configure AWS services for scalable scraping, embeddings, and vector search")
        
        # Try to import AWS client
        try:
            from backend.data_sources.aws_client import get_aws_client, AWSConfig
            
            client = get_aws_client()
            status = client.get_status()
            
            # Status overview
            col1, col2 = st.columns(2)
            
            with col1:
                st.markdown("#### Configuration Status")
                
                if status['use_aws']:
                    st.success("✅ AWS Mode: Enabled")
                else:
                    st.warning("⚠️ AWS Mode: Disabled (using local processing)")
                
                st.markdown("**Services:**")
                services = [
                    ("S3 Storage", status.get('s3_configured')),
                    ("SQS Queues", status.get('sqs_configured')),
                    ("OpenSearch", status.get('opensearch_configured')),
                    ("API Gateway", status.get('api_configured')),
                ]
                
                for service, configured in services:
                    if configured:
                        st.write(f"  ✓ {service}")
                    else:
                        st.write(f"  ✗ {service}")
            
            with col2:
                st.markdown("#### Quick Actions")
                
                if st.button("🔄 Refresh Status", use_container_width=True):
                    st.rerun()
                
                if status['use_aws']:
                    if st.button("📊 Test Connection", use_container_width=True):
                        with st.spinner("Testing AWS connection..."):
                            # Test embedding
                            try:
                                embedding = client.generate_embedding("Test embedding for College Compass")
                                if embedding and len(embedding) > 0:
                                    st.success(f"✓ Bedrock Embeddings: Working ({len(embedding)} dimensions)")
                                else:
                                    st.error("✗ Bedrock Embeddings: Failed")
                            except Exception as e:
                                st.error(f"✗ Bedrock: {e}")
            
            st.markdown("---")
            
            # Environment configuration
            st.markdown("#### Environment Variables")
            st.caption("Add these to your `.env` file to enable AWS features")
            
            with st.expander("📝 Required Environment Variables"):
                st.code("""
# Enable AWS mode
USE_AWS=true

# AWS Region
AWS_REGION=us-east-1

# S3 Bucket for content storage
AWS_CONTENT_BUCKET=college-compass-content-dev

# SQS Queues
AWS_CRAWL_QUEUE_URL=https://sqs.us-east-1.amazonaws.com/123456789/college-compass-crawl
AWS_EMBED_QUEUE_URL=https://sqs.us-east-1.amazonaws.com/123456789/college-compass-embed

# OpenSearch Serverless
AWS_OPENSEARCH_ENDPOINT=your-collection.us-east-1.aoss.amazonaws.com

# API Gateway (optional)
AWS_API_ENDPOINT=https://abc123.execute-api.us-east-1.amazonaws.com/dev
                """, language="bash")
            
            st.markdown("---")
            
            # AWS Scraping (if enabled)
            st.markdown("#### AWS-Powered Scraping")
            
            if status['use_aws']:
                colleges = CollegeDB.get_all()
                college_options = {c['name']: c for c in colleges if c.get('website')}
                
                if college_options:
                    selected_college = st.selectbox(
                        "Select college to scrape via AWS",
                        list(college_options.keys()),
                        key="aws_scrape_college"
                    )
                    
                    if st.button("🚀 Queue for AWS Scraping", use_container_width=True):
                        college = college_options[selected_college]
                        with st.spinner(f"Queueing {selected_college} for AWS processing..."):
                            result = client.scrape_college(
                                selected_college,
                                college['website'],
                                max_pages=15
                            )
                            
                            if result.get('status') == 'queued':
                                st.success(f"✅ {selected_college} queued for processing!")
                                st.info("Results will be available after AWS Lambda processes the queue.")
                            elif result.get('status') == 'completed':
                                st.success(f"✅ Scraped {selected_college} locally!")
                                st.write(f"Pages scraped: {result.get('pages_scraped', 0)}")
                            else:
                                st.error(f"Error: {result.get('error', 'Unknown error')}")
                else:
                    st.info("No colleges with websites found. Add colleges first.")
            else:
                st.info("Enable AWS mode to use cloud-powered scraping.")
                st.caption("Set `USE_AWS=true` in your .env file")
            
            st.markdown("---")
            
            # Deployment instructions
            st.markdown("#### Deployment")
            
            with st.expander("🚀 Deploy AWS Infrastructure"):
                st.markdown("""
                **Option 1: CloudFormation**
                ```bash
                cd aws
                aws cloudformation deploy \\
                    --template-file cloudformation.yaml \\
                    --stack-name college-compass \\
                    --capabilities CAPABILITY_NAMED_IAM \\
                    --parameter-overrides SerpApiKey=your-key
                ```
                
                **Option 2: AWS CDK**
                ```bash
                cd aws
                npm install -g aws-cdk
                cdk deploy --all
                ```
                
                **After deployment:**
                1. Copy the output values to your `.env` file
                2. Set `USE_AWS=true`
                3. Run the OpenSearch setup script:
                   ```bash
                   python aws/scripts/setup_opensearch.py --all
                   ```
                """)
            
        except ImportError:
            st.error("AWS client not available")
            st.info("The AWS integration module needs to be set up. Check `backend/data_sources/aws_client.py`")
        except Exception as e:
            st.error(f"Error loading AWS configuration: {e}")


def render_activities_page():
    """Render extracurriculars and awards page."""
    st.markdown('<h1 class="main-header">🏆 Activities & Awards</h1>', unsafe_allow_html=True)
    
    if not st.session_state.student:
        st.warning("Please login to manage your activities and awards.")
        return
    
    student_id = st.session_state.student['id']
    
    # Tabs for ECs and Awards
    tab1, tab2, tab3 = st.tabs(["🎯 Extracurriculars", "🏅 Honors & Awards", "📊 Strength Analysis"])
    
    # ===== EXTRACURRICULARS TAB =====
    with tab1:
        st.markdown("### Your Extracurricular Activities")
        st.caption("Add activities that show your passions, leadership, and commitment")
        
        # Get existing ECs
        ecs = ExtracurricularDB.get_by_student(student_id)
        
        # Add new EC form
        with st.expander("➕ Add New Activity", expanded=len(ecs) == 0):
            with st.form("add_ec_form"):
                col1, col2 = st.columns(2)
                
                with col1:
                    activity_name = st.text_input(
                        "Activity Name*",
                        placeholder="e.g., Robotics Club, Varsity Soccer"
                    )
                    category = st.selectbox(
                        "Category",
                        ExtracurricularDB.CATEGORIES
                    )
                    position_role = st.selectbox(
                        "Your Role/Position",
                        ["Member"] + ExtracurricularDB.LEADERSHIP_ROLES[:-1]
                    )
                    organization = st.text_input(
                        "Organization/School",
                        placeholder="e.g., Your High School, Local Chapter"
                    )
                
                with col2:
                    hours_per_week = st.number_input("Hours per Week", 0.0, 40.0, 3.0, 0.5)
                    weeks_per_year = st.number_input("Weeks per Year", 1, 52, 36)
                    years_participated = st.selectbox(
                        "Years Participated", 
                        [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, "10+"],
                        help="Include years before high school if applicable"
                    )
                    
                    grade_options = st.multiselect(
                        "Grade Levels",
                        ["9", "10", "11", "12"],
                        default=["11", "12"]
                    )
                
                description = st.text_area(
                    "Description & Responsibilities",
                    placeholder="Describe what you do and your impact...",
                    height=80
                )
                
                achievements = st.text_input(
                    "Notable Achievements in this Activity",
                    placeholder="e.g., Won regional competition, Raised $5000 for charity"
                )
                
                col1, col2, col3 = st.columns(3)
                with col1:
                    is_leadership = st.checkbox("Leadership Role")
                with col2:
                    is_founder = st.checkbox("Founded/Started This")
                with col3:
                    impact_level = st.selectbox("Impact Level", ExtracurricularDB.IMPACT_LEVELS)
                
                if st.form_submit_button("➕ Add Activity", use_container_width=True):
                    if activity_name:
                        ec = Extracurricular(
                            student_id=student_id,
                            activity_name=activity_name,
                            category=category,
                            position_role=position_role,
                            organization=organization,
                            description=description,
                            hours_per_week=hours_per_week,
                            weeks_per_year=weeks_per_year,
                            years_participated=10 if years_participated == "10+" else years_participated,
                            grade_levels=",".join(grade_options),
                            achievements=achievements,
                            is_leadership=is_leadership,
                            is_founder=is_founder,
                            impact_level=impact_level
                        )
                        ExtracurricularDB.create(ec)
                        st.success(f"✅ Added: {activity_name}")
                        st.rerun()
                    else:
                        st.error("Activity name is required")
        
        # Display existing ECs
        if ecs:
            st.markdown("---")
            st.markdown(f"### Your Activities ({len(ecs)})")
            
            for ec in ecs:
                # Color coding by impact level
                impact_colors = {
                    'International': '#FFD700', 'National': '#C0C0C0', 
                    'State': '#CD7F32', 'Regional': '#4CAF50',
                    'Local': '#2196F3', 'School': '#9C27B0'
                }
                border_color = impact_colors.get(ec.get('impact_level', 'School'), '#666')
                
                with st.expander(
                    f"{'⭐ ' if ec.get('is_leadership') else ''}"
                    f"{'🚀 ' if ec.get('is_founder') else ''}"
                    f"{ec['activity_name']} — {ec.get('position_role', 'Member')}"
                ):
                    # Toggle between view and edit mode
                    edit_mode = st.checkbox("✏️ Edit", key=f"edit_mode_{ec['id']}")
                    
                    if edit_mode:
                        # Edit form
                        with st.form(f"edit_ec_form_{ec['id']}"):
                            col1, col2 = st.columns(2)
                            
                            with col1:
                                edit_name = st.text_input(
                                    "Activity Name*",
                                    value=ec.get('activity_name', ''),
                                    key=f"edit_name_{ec['id']}"
                                )
                                edit_category = st.selectbox(
                                    "Category",
                                    ExtracurricularDB.CATEGORIES,
                                    index=ExtracurricularDB.CATEGORIES.index(ec.get('category')) if ec.get('category') in ExtracurricularDB.CATEGORIES else 0,
                                    key=f"edit_cat_{ec['id']}"
                                )
                                edit_role = st.selectbox(
                                    "Your Role/Position",
                                    ["Member"] + ExtracurricularDB.LEADERSHIP_ROLES[:-1],
                                    index=(["Member"] + ExtracurricularDB.LEADERSHIP_ROLES[:-1]).index(ec.get('position_role')) if ec.get('position_role') in ["Member"] + ExtracurricularDB.LEADERSHIP_ROLES[:-1] else 0,
                                    key=f"edit_role_{ec['id']}"
                                )
                                edit_org = st.text_input(
                                    "Organization",
                                    value=ec.get('organization', ''),
                                    key=f"edit_org_{ec['id']}"
                                )
                            
                            with col2:
                                edit_hours = st.number_input(
                                    "Hours per Week", 0.0, 40.0, 
                                    float(ec.get('hours_per_week', 0) or 0), 0.5,
                                    key=f"edit_hours_{ec['id']}"
                                )
                                edit_weeks = st.number_input(
                                    "Weeks per Year", 1, 52, 
                                    int(ec.get('weeks_per_year', 36) or 36),
                                    key=f"edit_weeks_{ec['id']}"
                                )
                                years_options = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, "10+"]
                                current_years = ec.get('years_participated', 1) or 1
                                edit_years = st.selectbox(
                                    "Years Participated",
                                    years_options,
                                    index=years_options.index(current_years) if current_years in years_options else 0,
                                    key=f"edit_years_{ec['id']}"
                                )
                                
                                current_grades = ec.get('grade_levels', '').split(',') if ec.get('grade_levels') else []
                                edit_grades = st.multiselect(
                                    "Grade Levels",
                                    ["9", "10", "11", "12"],
                                    default=[g for g in current_grades if g in ["9", "10", "11", "12"]],
                                    key=f"edit_grades_{ec['id']}"
                                )
                            
                            edit_desc = st.text_area(
                                "Description & Responsibilities",
                                value=ec.get('description', ''),
                                height=80,
                                key=f"edit_desc_{ec['id']}"
                            )
                            
                            edit_achieve = st.text_input(
                                "Notable Achievements",
                                value=ec.get('achievements', ''),
                                key=f"edit_achieve_{ec['id']}"
                            )
                            
                            col1, col2, col3 = st.columns(3)
                            with col1:
                                edit_leadership = st.checkbox(
                                    "Leadership Role",
                                    value=bool(ec.get('is_leadership')),
                                    key=f"edit_lead_{ec['id']}"
                                )
                            with col2:
                                edit_founder = st.checkbox(
                                    "Founded/Started This",
                                    value=bool(ec.get('is_founder')),
                                    key=f"edit_founder_{ec['id']}"
                                )
                            with col3:
                                edit_impact = st.selectbox(
                                    "Impact Level",
                                    ExtracurricularDB.IMPACT_LEVELS,
                                    index=ExtracurricularDB.IMPACT_LEVELS.index(ec.get('impact_level')) if ec.get('impact_level') in ExtracurricularDB.IMPACT_LEVELS else 0,
                                    key=f"edit_impact_{ec['id']}"
                                )
                            
                            col1, col2 = st.columns(2)
                            with col1:
                                if st.form_submit_button("💾 Save Changes", use_container_width=True):
                                    update_data = {
                                        'activity_name': edit_name,
                                        'category': edit_category,
                                        'position_role': edit_role,
                                        'organization': edit_org,
                                        'description': edit_desc,
                                        'hours_per_week': edit_hours,
                                        'weeks_per_year': edit_weeks,
                                        'years_participated': 10 if edit_years == "10+" else edit_years,
                                        'grade_levels': ",".join(edit_grades),
                                        'achievements': edit_achieve,
                                        'is_leadership': edit_leadership,
                                        'is_founder': edit_founder,
                                        'impact_level': edit_impact
                                    }
                                    ExtracurricularDB.update(ec['id'], update_data)
                                    st.success("✅ Activity updated!")
                                    st.rerun()
                            with col2:
                                if st.form_submit_button("🗑️ Delete Activity", use_container_width=True):
                                    ExtracurricularDB.delete(ec['id'])
                                    st.rerun()
                    else:
                        # View mode
                        col1, col2, col3 = st.columns([2, 1, 1])
                        
                        with col1:
                            st.write(f"**Category:** {ec.get('category', 'Other')}")
                            st.write(f"**Organization:** {ec.get('organization', 'N/A')}")
                            if ec.get('description'):
                                st.write(f"**Description:** {ec['description']}")
                            if ec.get('achievements'):
                                st.write(f"**Achievements:** {ec['achievements']}")
                        
                        with col2:
                            st.metric("Hours/Week", ec.get('hours_per_week', 0))
                            st.metric("Years", ec.get('years_participated', 1))
                        
                        with col3:
                            st.write(f"**Impact:** {ec.get('impact_level', 'School')}")
                            st.write(f"**Grades:** {ec.get('grade_levels', 'N/A')}")
        else:
            st.info("No activities added yet. Add your first activity above!")
    
    # ===== HONORS & AWARDS TAB =====
    with tab2:
        st.markdown("### Your Honors & Awards")
        st.caption("Add academic, athletic, artistic, and other achievements")
        
        # Get existing awards
        awards = HonorAwardDB.get_by_student(student_id)
        
        # Add new award form
        with st.expander("➕ Add New Honor/Award", expanded=len(awards) == 0):
            with st.form("add_award_form"):
                col1, col2 = st.columns(2)
                
                with col1:
                    award_name = st.text_input(
                        "Award Name*",
                        placeholder="e.g., National Merit Semifinalist"
                    )
                    category = st.selectbox(
                        "Category",
                        HonorAwardDB.CATEGORIES,
                        key="award_category"
                    )
                    level = st.selectbox(
                        "Recognition Level",
                        HonorAwardDB.LEVELS,
                        key="award_level"
                    )
                
                with col2:
                    grade_received = st.selectbox("Grade When Received", [9, 10, 11, 12])
                    year_received = st.number_input("Year", 2020, 2030, 2024)
                    organization = st.text_input(
                        "Awarding Organization",
                        placeholder="e.g., College Board, School District"
                    )
                
                description = st.text_input(
                    "Description (optional)",
                    placeholder="Brief description of the award"
                )
                
                is_recurring = st.checkbox("Recurring award (e.g., Honor Roll each semester)")
                
                if st.form_submit_button("➕ Add Award", use_container_width=True):
                    if award_name:
                        award = HonorAward(
                            student_id=student_id,
                            award_name=award_name,
                            category=category,
                            level=level,
                            grade_received=grade_received,
                            year_received=year_received,
                            organization=organization,
                            description=description,
                            is_recurring=is_recurring
                        )
                        HonorAwardDB.create(award)
                        st.success(f"✅ Added: {award_name}")
                        st.rerun()
                    else:
                        st.error("Award name is required")
        
        # Display existing awards
        if awards:
            st.markdown("---")
            st.markdown(f"### Your Awards ({len(awards)})")
            
            # Group by level
            level_order = ['International', 'National', 'State', 'Regional', 'Local', 'School']
            
            for level in level_order:
                level_awards = [a for a in awards if a.get('level') == level]
                if level_awards:
                    level_emoji = {'International': '🌍', 'National': '🏆', 'State': '🥇', 
                                   'Regional': '🥈', 'Local': '🥉', 'School': '🏫'}.get(level, '📜')
                    st.markdown(f"#### {level_emoji} {level} Level")
                    
                    for award in level_awards:
                        with st.expander(f"**{award['award_name']}** — {award.get('category', 'Other')}"):
                            # Toggle between view and edit mode
                            edit_award_mode = st.checkbox("✏️ Edit", key=f"edit_award_mode_{award['id']}")
                            
                            if edit_award_mode:
                                # Edit form
                                with st.form(f"edit_award_form_{award['id']}"):
                                    col1, col2 = st.columns(2)
                                    
                                    with col1:
                                        edit_award_name = st.text_input(
                                            "Award Name*",
                                            value=award.get('award_name', ''),
                                            key=f"edit_aname_{award['id']}"
                                        )
                                        edit_award_category = st.selectbox(
                                            "Category",
                                            HonorAwardDB.CATEGORIES,
                                            index=HonorAwardDB.CATEGORIES.index(award.get('category')) if award.get('category') in HonorAwardDB.CATEGORIES else 0,
                                            key=f"edit_acat_{award['id']}"
                                        )
                                        edit_award_level = st.selectbox(
                                            "Recognition Level",
                                            HonorAwardDB.LEVELS,
                                            index=HonorAwardDB.LEVELS.index(award.get('level')) if award.get('level') in HonorAwardDB.LEVELS else 0,
                                            key=f"edit_alevel_{award['id']}"
                                        )
                                    
                                    with col2:
                                        edit_award_grade = st.selectbox(
                                            "Grade When Received",
                                            [9, 10, 11, 12],
                                            index=[9, 10, 11, 12].index(award.get('grade_received')) if award.get('grade_received') in [9, 10, 11, 12] else 0,
                                            key=f"edit_agrade_{award['id']}"
                                        )
                                        edit_award_year = st.number_input(
                                            "Year",
                                            2020, 2030,
                                            int(award.get('year_received', 2024) or 2024),
                                            key=f"edit_ayear_{award['id']}"
                                        )
                                        edit_award_org = st.text_input(
                                            "Awarding Organization",
                                            value=award.get('organization', ''),
                                            key=f"edit_aorg_{award['id']}"
                                        )
                                    
                                    edit_award_desc = st.text_input(
                                        "Description",
                                        value=award.get('description', ''),
                                        key=f"edit_adesc_{award['id']}"
                                    )
                                    
                                    edit_recurring = st.checkbox(
                                        "Recurring award",
                                        value=bool(award.get('is_recurring')),
                                        key=f"edit_arecur_{award['id']}"
                                    )
                                    
                                    col1, col2 = st.columns(2)
                                    with col1:
                                        if st.form_submit_button("💾 Save Changes", use_container_width=True):
                                            update_data = {
                                                'award_name': edit_award_name,
                                                'category': edit_award_category,
                                                'level': edit_award_level,
                                                'grade_received': edit_award_grade,
                                                'year_received': edit_award_year,
                                                'organization': edit_award_org,
                                                'description': edit_award_desc,
                                                'is_recurring': edit_recurring
                                            }
                                            HonorAwardDB.update(award['id'], update_data)
                                            st.success("✅ Award updated!")
                                            st.rerun()
                                    with col2:
                                        if st.form_submit_button("🗑️ Delete Award", use_container_width=True):
                                            HonorAwardDB.delete(award['id'])
                                            st.rerun()
                            else:
                                # View mode
                                col1, col2 = st.columns([2, 1])
                                
                                with col1:
                                    if award.get('organization'):
                                        st.write(f"**From:** {award['organization']}")
                                    if award.get('description'):
                                        st.write(f"**Description:** {award['description']}")
                                    if award.get('is_recurring'):
                                        st.caption("🔄 Recurring award")
                                
                                with col2:
                                    st.write(f"**Grade:** {award.get('grade_received', 'N/A')}")
                                    st.write(f"**Year:** {award.get('year_received', 'N/A')}")
        else:
            st.info("No awards added yet. Add your first award above!")
    
    # ===== STRENGTH ANALYSIS TAB =====
    with tab3:
        st.markdown("### 📊 Your Activities Strength Analysis")
        
        col1, col2 = st.columns(2)
        
        with col1:
            st.markdown("#### 🎯 Extracurricular Strength")
            ec_analysis = ExtracurricularDB.calculate_strength_score(student_id)
            
            # Overall score display
            st.markdown(f"""
            <div style="text-align: center; padding: 20px; background: linear-gradient(135deg, #1a1a2e, #16213e); 
                        border-radius: 10px; margin-bottom: 20px;">
                <h1 style="font-size: 3em; margin: 0;">{ec_analysis['tier_emoji']} {ec_analysis['total_score']}/100</h1>
                <p style="font-size: 1.2em; color: #888;">{ec_analysis['tier']}</p>
            </div>
            """, unsafe_allow_html=True)
            
            # Breakdown
            if ec_analysis.get('breakdown'):
                for factor, data in ec_analysis['breakdown'].items():
                    st.progress(data['score'] / data['max'], text=f"{factor.replace('_', ' ').title()}: {data['score']}/{data['max']}")
                    st.caption(data.get('detail', ''))
            
            # Recommendations
            if ec_analysis.get('recommendations'):
                st.markdown("##### 💡 Recommendations")
                for rec in ec_analysis['recommendations']:
                    st.write(f"• {rec}")
        
        with col2:
            st.markdown("#### 🏅 Awards Strength")
            award_analysis = HonorAwardDB.calculate_strength_score(student_id)
            
            # Overall score display
            st.markdown(f"""
            <div style="text-align: center; padding: 20px; background: linear-gradient(135deg, #1a1a2e, #16213e); 
                        border-radius: 10px; margin-bottom: 20px;">
                <h1 style="font-size: 3em; margin: 0;">{award_analysis['tier_emoji']} {award_analysis['total_score']}/100</h1>
                <p style="font-size: 1.2em; color: #888;">{award_analysis['tier']}</p>
            </div>
            """, unsafe_allow_html=True)
            
            # Breakdown
            if award_analysis.get('breakdown'):
                for factor, data in award_analysis['breakdown'].items():
                    st.progress(data['score'] / data['max'], text=f"{factor.replace('_', ' ').title()}: {data['score']}/{data['max']}")
                    st.caption(data.get('detail', ''))
            
            # Recommendations
            if award_analysis.get('recommendations'):
                st.markdown("##### 💡 Recommendations")
                for rec in award_analysis['recommendations']:
                    st.write(f"• {rec}")
        
        # Combined analysis
        st.markdown("---")
        st.markdown("### 🎓 Overall Profile Strength")
        
        combined_score = (ec_analysis['total_score'] + award_analysis['total_score']) / 2
        
        if combined_score >= 70:
            tier_text = "Highly Competitive"
            tier_color = "#4CAF50"
            tier_desc = "Your activities profile is strong for highly selective schools."
        elif combined_score >= 50:
            tier_text = "Competitive"
            tier_color = "#FF9800"
            tier_desc = "Your profile is solid. Continue building leadership and impact."
        elif combined_score >= 30:
            tier_text = "Developing"
            tier_color = "#2196F3"
            tier_desc = "Focus on deepening involvement and seeking leadership roles."
        else:
            tier_text = "Needs Development"
            tier_color = "#f44336"
            tier_desc = "Start building your activities profile now."
        
        st.markdown(f"""
        <div style="text-align: center; padding: 30px; background: linear-gradient(135deg, #0f0f23, #1a1a3e); 
                    border-radius: 15px; border: 2px solid {tier_color};">
            <h2 style="color: {tier_color}; margin: 0;">{tier_text}</h2>
            <h1 style="font-size: 4em; margin: 10px 0;">{combined_score:.0f}/100</h1>
            <p style="color: #888;">{tier_desc}</p>
        </div>
        """, unsafe_allow_html=True)


def render_insights_page():
    """Render college insights page - what each college values."""
    st.markdown('<h1 class="main-header">🎯 College Insights</h1>', unsafe_allow_html=True)
    st.caption("Discover what each college values in applicants - scraped directly from their websites")
    
    if not PIPELINE_AVAILABLE:
        st.error("Data pipeline not available. Check your installation.")
        return
    
    # Get colleges with insights
    colleges = CollegeDB.get_all()
    
    if not colleges:
        st.warning("No colleges in database. Go to Admin to import colleges first.")
        return
    
    # College selector
    col1, col2 = st.columns([3, 1])
    
    with col1:
        college_names = [c['name'] for c in colleges]
        selected_college = st.selectbox(
            "Select a college to see insights",
            college_names,
            index=0
        )
    
    with col2:
        if st.button("🔄 Refresh Insights", use_container_width=True):
            # Scrape fresh insights
            college = next((c for c in colleges if c['name'] == selected_college), None)
            if college and college.get('website'):
                with st.spinner(f"Scraping {selected_college}..."):
                    try:
                        scraper = CollegeInsightsScraper(rate_limit=1.5)
                        insights = scraper.get_college_insights(
                            selected_college,
                            college['website'],
                            max_pages=10
                        )
                        store_insights_in_db(insights)
                        st.success("✅ Insights refreshed!")
                        st.rerun()
                    except Exception as e:
                        st.error(f"Error: {e}")
            else:
                st.warning("No website URL for this college")
    
    # Get college data and insights
    college = next((c for c in colleges if c['name'] == selected_college), None)
    
    if not college:
        return
    
    # Try to get scraped insights
    insights = get_college_insights_from_db(selected_college)
    
    # College header
    st.markdown("---")
    col1, col2 = st.columns([3, 1])
    
    with col1:
        st.markdown(f"## {college['name']}")
        st.caption(f"📍 {college.get('location', 'N/A')} • {college.get('college_type', '').title()}")
        
        if college.get('website'):
            st.markdown(f"🔗 [{college['website']}]({college['website']})")
    
    with col2:
        if college.get('acceptance_rate'):
            st.metric("Acceptance Rate", f"{college['acceptance_rate']*100:.1f}%")
        if college.get('avg_sat'):
            st.metric("Avg SAT", college['avg_sat'])
    
    # Insights section
    st.markdown("---")
    
    if insights:
        confidence = insights.get('confidence_score', 0)
        st.success(f"✅ Insights available (Confidence: {confidence:.0f}%)")
        
        # Main insights tabs
        tab1, tab2, tab3, tab4 = st.tabs([
            "🎯 What They Look For", 
            "🏆 Valued Activities", 
            "📝 Application Tips",
            "🔬 Programs & Opportunities"
        ])
        
        with tab1:
            st.markdown("### What This College Looks For")
            
            what_they_look_for = insights.get('what_they_look_for', [])
            if what_they_look_for:
                if isinstance(what_they_look_for, str):
                    import json
                    try:
                        what_they_look_for = json.loads(what_they_look_for)
                    except:
                        what_they_look_for = []
                
                cols = st.columns(2)
                for i, item in enumerate(what_they_look_for[:12]):
                    with cols[i % 2]:
                        st.markdown(f"✓ **{item}**")
            else:
                st.info("No specific qualities identified yet. Click 'Refresh Insights' to scrape.")
            
            # Admission philosophy
            philosophy = insights.get('admission_philosophy', '')
            if philosophy:
                st.markdown("---")
                st.markdown("### Admission Philosophy")
                st.info(philosophy)
        
        with tab2:
            st.markdown("### Activities This College Values")
            
            valued_activities = insights.get('valued_activities', [])
            if valued_activities:
                if isinstance(valued_activities, str):
                    import json
                    try:
                        valued_activities = json.loads(valued_activities)
                    except:
                        valued_activities = []
                
                # Group by category
                categories = {}
                for activity in valued_activities:
                    if ':' in activity:
                        cat, act = activity.split(':', 1)
                        if cat not in categories:
                            categories[cat] = []
                        categories[cat].append(act.strip())
                    else:
                        if 'other' not in categories:
                            categories['other'] = []
                        categories['other'].append(activity)
                
                for cat, activities in categories.items():
                    emoji = {
                        'stem': '🔬', 'arts': '🎨', 'athletics': '⚽',
                        'leadership': '👑', 'service': '🤝', 'academic': '📚',
                        'other': '📌'
                    }.get(cat.lower(), '•')
                    
                    st.markdown(f"#### {emoji} {cat.title()}")
                    for act in activities:
                        st.write(f"  • {act}")
            else:
                st.info("No valued activities identified yet.")
            
            # Leadership opportunities
            leadership = insights.get('leadership_opportunities', [])
            if leadership:
                if isinstance(leadership, str):
                    import json
                    try:
                        leadership = json.loads(leadership)
                    except:
                        leadership = []
                
                st.markdown("---")
                st.markdown("### Leadership Opportunities on Campus")
                for opp in leadership[:8]:
                    st.write(f"👑 {opp}")
        
        with tab3:
            st.markdown("### Application Tips")
            
            tips = insights.get('application_tips', [])
            if tips:
                if isinstance(tips, str):
                    import json
                    try:
                        tips = json.loads(tips)
                    except:
                        tips = []
                
                for i, tip in enumerate(tips[:8], 1):
                    st.markdown(f"**{i}.** {tip}")
            else:
                st.info("No application tips found yet.")
            
            # Notable awards they mention
            awards = insights.get('notable_awards', [])
            if awards:
                if isinstance(awards, str):
                    import json
                    try:
                        awards = json.loads(awards)
                    except:
                        awards = []
                
                st.markdown("---")
                st.markdown("### Awards They Mention")
                for award in awards[:8]:
                    st.write(f"🏅 {award}")
        
        with tab4:
            col1, col2 = st.columns(2)
            
            with col1:
                st.markdown("### 🔬 Research Programs")
                research = insights.get('research_programs', [])
                if research:
                    if isinstance(research, str):
                        import json
                        try:
                            research = json.loads(research)
                        except:
                            research = []
                    
                    for prog in research[:6]:
                        st.write(f"• {prog[:100]}...")
                else:
                    st.caption("No research programs found")
            
            with col2:
                st.markdown("### ⭐ Special Programs")
                special = insights.get('special_programs', [])
                if special:
                    if isinstance(special, str):
                        import json
                        try:
                            special = json.loads(special)
                        except:
                            special = []
                    
                    for prog in special[:6]:
                        st.write(f"• {prog[:100]}...")
                else:
                    st.caption("No special programs found")
            
            # Clubs count
            clubs_count = insights.get('clubs_count', 0)
            if clubs_count:
                st.markdown("---")
                st.metric("Clubs & Organizations Found", clubs_count)
        
        # EC Match section (if logged in)
        if st.session_state.student:
            st.markdown("---")
            st.markdown("### 🎯 Your EC Match with This College")
            
            # Get student's ECs
            student_ecs = ExtracurricularDB.get_by_student(st.session_state.student['id'])
            
            if student_ecs:
                calc = EnhancedMatchCalculator()
                match_result = calc.calculate_ec_match(student_ecs, selected_college)
                
                col1, col2 = st.columns([1, 2])
                
                with col1:
                    score = match_result.get('score', 50)
                    score_color = "#4CAF50" if score >= 70 else "#FF9800" if score >= 40 else "#f44336"
                    
                    st.markdown(f"""
                    <div style="text-align: center; padding: 20px; 
                                background: linear-gradient(135deg, #1a1a2e, #16213e); 
                                border-radius: 10px; border: 2px solid {score_color};">
                        <h1 style="color: {score_color}; margin: 0; font-size: 3em;">{score:.0f}%</h1>
                        <p style="color: #888;">EC Match Score</p>
                    </div>
                    """, unsafe_allow_html=True)
                
                with col2:
                    # Breakdown
                    if match_result.get('breakdown'):
                        st.markdown("**Match Breakdown:**")
                        for category, data in match_result['breakdown'].items():
                            if category != 'other':
                                relevance = data.get('relevance', 'Standard')
                                emoji = '✅' if relevance == 'High' else '➡️' if relevance == 'Medium' else '•'
                                st.write(f"{emoji} **{category.title()}**: {len(data.get('activities', []))} activities ({relevance} relevance)")
                    
                    # Recommendations
                    if match_result.get('recommendations'):
                        st.markdown("**💡 Recommendations:**")
                        for rec in match_result['recommendations'][:3]:
                            st.caption(f"• {rec}")
            else:
                st.info("Add your extracurriculars in the Activities page to see your match!")
    
    else:
        st.warning("No insights scraped for this college yet.")
        st.info("Click '🔄 Refresh Insights' above to scrape insights from this college's website.")
        
        # Show basic college info
        st.markdown("### Basic Information")
        col1, col2, col3 = st.columns(3)
        
        with col1:
            if college.get('avg_gpa'):
                st.metric("Avg GPA", f"{college['avg_gpa']:.2f}")
            if college.get('enrollment'):
                st.metric("Enrollment", f"{college['enrollment']:,}")
        
        with col2:
            if college.get('avg_sat'):
                st.metric("Avg SAT", college['avg_sat'])
            if college.get('avg_act'):
                st.metric("Avg ACT", college['avg_act'])
        
        with col3:
            if college.get('tuition_out_of_state'):
                st.metric("Tuition", f"${college['tuition_out_of_state']:,}")


def get_college_insights_from_db(college_name: str) -> dict:
    """Get college insights from the database."""
    import sqlite3
    from pathlib import Path
    
    db_path = Path(__file__).parent.parent / "data" / "college_compass.db"
    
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
            return dict(row)
    except Exception as e:
        pass
    
    return None


def main():
    """Main application entry point."""
    init_session_state()
    render_sidebar()
    
    # Navigation
    page = st.radio(
        "Navigation",
        ["🔍 Search", "👤 Profile", "🏆 Activities", "🎯 Insights", "📋 Tracker", "⚖️ Compare", "⚙️ Admin"],
        horizontal=True,
        label_visibility="collapsed",
    )
    
    st.markdown("---")
    
    if page == "🔍 Search":
        render_search_page()
    elif page == "👤 Profile":
        render_profile_page()
    elif page == "🏆 Activities":
        render_activities_page()
    elif page == "🎯 Insights":
        render_insights_page()
    elif page == "📋 Tracker":
        render_tracker_page()
    elif page == "⚖️ Compare":
        render_compare_page()
    elif page == "⚙️ Admin":
        render_admin_page()


if __name__ == "__main__":
    main()

