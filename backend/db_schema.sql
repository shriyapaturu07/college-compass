-- College Compass Database Schema
-- SQLite compatible

-- High Schools table
CREATE TABLE IF NOT EXISTS high_schools (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    city TEXT,
    state TEXT,
    rank_city INTEGER,
    rank_state INTEGER,
    enrollment INTEGER,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Colleges table
CREATE TABLE IF NOT EXISTS colleges (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    location TEXT,
    acceptance_rate REAL,
    avg_gpa REAL,
    gpa_type TEXT,  -- 'weighted', 'unweighted', 'recalculated', or NULL if unknown
    avg_sat INTEGER,
    avg_act INTEGER,
    tuition TEXT,
    tuition_in_state INTEGER,
    tuition_out_of_state INTEGER,
    enrollment INTEGER,
    top_majors JSON,  -- Stored as JSON array
    application_deadline TEXT,
    early_deadline TEXT,
    college_type TEXT,  -- public, private
    us_news_rank INTEGER,
    website TEXT,
    admission_url TEXT,  -- Direct link to freshman admissions
    data_source TEXT,  -- 'rag', 'manual', 'api'
    last_rag_update TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Students table
CREATE TABLE IF NOT EXISTS students (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT UNIQUE,
    high_school_id INTEGER,
    high_school_name TEXT,
    gpa_unweighted REAL,
    gpa_weighted REAL,
    sat_score INTEGER,
    sat_math INTEGER,
    sat_reading INTEGER,
    act_score INTEGER,
    extracurriculars TEXT,
    honors_awards TEXT,
    interests TEXT,
    intended_major TEXT,
    preferred_states TEXT,
    preferred_regions TEXT,
    college_type_preference TEXT,
    graduation_year INTEGER,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (high_school_id) REFERENCES high_schools(id)
);

-- Student College Tracker (junction table with tracking info)
CREATE TABLE IF NOT EXISTS student_college_tracker (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id INTEGER NOT NULL,
    college_id INTEGER NOT NULL,
    application_status TEXT DEFAULT 'Interested',  -- Interested, Researching, Applied, Admitted, Rejected, Enrolled
    match_score REAL,  -- 0-100 percentage match
    notes TEXT,
    priority INTEGER,  -- 1=top choice, 2=match, 3=safety
    deadline_reminder BOOLEAN DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (student_id) REFERENCES students(id),
    FOREIGN KEY (college_id) REFERENCES colleges(id),
    UNIQUE(student_id, college_id)
);

-- RAG Cache table (store previous RAG responses for efficiency)
CREATE TABLE IF NOT EXISTS rag_cache (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    query TEXT NOT NULL,
    response JSON,
    source_urls TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    expires_at TIMESTAMP
);

-- Indexes for better query performance
CREATE INDEX IF NOT EXISTS idx_colleges_name ON colleges(name);
CREATE INDEX IF NOT EXISTS idx_colleges_state ON colleges(location);
CREATE INDEX IF NOT EXISTS idx_students_email ON students(email);
CREATE INDEX IF NOT EXISTS idx_tracker_student ON student_college_tracker(student_id);
CREATE INDEX IF NOT EXISTS idx_tracker_college ON student_college_tracker(college_id);
CREATE INDEX IF NOT EXISTS idx_tracker_status ON student_college_tracker(application_status);

-- Triggers to auto-update timestamps
CREATE TRIGGER IF NOT EXISTS update_colleges_timestamp 
AFTER UPDATE ON colleges
BEGIN
    UPDATE colleges SET updated_at = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;

CREATE TRIGGER IF NOT EXISTS update_students_timestamp
AFTER UPDATE ON students  
BEGIN
    UPDATE students SET updated_at = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;

CREATE TRIGGER IF NOT EXISTS update_tracker_timestamp
AFTER UPDATE ON student_college_tracker
BEGIN
    UPDATE student_college_tracker SET updated_at = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;

-- =============================================================================
-- Extracurricular Activities (detailed tracking)
-- =============================================================================
CREATE TABLE IF NOT EXISTS extracurriculars (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id INTEGER NOT NULL,
    activity_name TEXT NOT NULL,
    category TEXT,  -- Academic, Arts, Athletics, Community Service, Work, Leadership, Other
    position_role TEXT,  -- e.g., "President", "Captain", "Member"
    organization TEXT,  -- e.g., school name, club name
    description TEXT,
    hours_per_week REAL,
    weeks_per_year INTEGER,
    years_participated INTEGER,  -- 1-4
    grade_levels TEXT,  -- e.g., "9,10,11,12"
    achievements TEXT,
    is_leadership BOOLEAN DEFAULT 0,
    is_founder BOOLEAN DEFAULT 0,
    impact_level TEXT,  -- School, Local, Regional, State, National, International
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (student_id) REFERENCES students(id)
);

-- =============================================================================
-- Honors and Awards
-- =============================================================================
CREATE TABLE IF NOT EXISTS honors_awards (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id INTEGER NOT NULL,
    award_name TEXT NOT NULL,
    category TEXT,  -- Academic, Athletic, Arts, Leadership, Community Service, STEM, Other
    level TEXT,  -- School, Local, Regional, State, National, International
    grade_received INTEGER,  -- 9, 10, 11, 12
    year_received INTEGER,
    organization TEXT,  -- Who gave the award
    description TEXT,
    is_recurring BOOLEAN DEFAULT 0,  -- e.g., Honor Roll every semester
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (student_id) REFERENCES students(id)
);

-- Indexes for EC and Awards
CREATE INDEX IF NOT EXISTS idx_ec_student ON extracurriculars(student_id);
CREATE INDEX IF NOT EXISTS idx_awards_student ON honors_awards(student_id);

-- =============================================================================
-- College Insights (scraped from college websites)
-- =============================================================================
CREATE TABLE IF NOT EXISTS college_insights (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    college_id INTEGER,  -- Links to colleges table
    college_name TEXT NOT NULL UNIQUE,
    
    -- Admission insights
    admission_philosophy TEXT,
    what_they_look_for JSON,  -- List of qualities/traits they value
    application_tips JSON,    -- Tips extracted from their site
    essay_topics JSON,        -- Common essay prompts/themes
    
    -- Extracurricular insights (what THIS college values)
    valued_activities JSON,   -- Activities they seem to prioritize
    clubs_count INTEGER,      -- Number of clubs/orgs found
    leadership_opportunities JSON,
    community_service JSON,
    
    -- Academic opportunities
    research_programs JSON,
    internship_programs JSON,
    special_programs JSON,    -- Honors, study abroad, etc.
    
    -- Awards and recognition
    notable_awards JSON,      -- Awards they mention valuing
    scholarships JSON,        -- Scholarship opportunities
    
    -- Scraping metadata
    sources JSON,             -- URLs scraped
    confidence_score REAL,    -- 0-100 confidence in data quality
    last_scraped TIMESTAMP,
    
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (college_id) REFERENCES colleges(id)
);

-- =============================================================================
-- Scraped Pages Cache (raw scraped content)
-- =============================================================================
CREATE TABLE IF NOT EXISTS scraped_pages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    url TEXT NOT NULL UNIQUE,
    url_hash TEXT NOT NULL,   -- MD5 hash for quick lookup
    college_name TEXT,
    page_type TEXT,           -- 'admission', 'clubs', 'research', etc.
    title TEXT,
    content TEXT,             -- Full page text content
    links JSON,               -- Links found on page
    scraped_at TIMESTAMP,
    expires_at TIMESTAMP,     -- For cache invalidation
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- =============================================================================
-- EC-College Match Insights (which ECs match which colleges)
-- =============================================================================
CREATE TABLE IF NOT EXISTS ec_college_match (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    extracurricular_category TEXT NOT NULL,  -- 'STEM', 'Arts', 'Leadership', etc.
    college_id INTEGER NOT NULL,
    relevance_score REAL,    -- How much this college values this EC type
    evidence TEXT,           -- Why we think this (scraped text)
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (college_id) REFERENCES colleges(id),
    UNIQUE(extracurricular_category, college_id)
);

-- Indexes for new tables
CREATE INDEX IF NOT EXISTS idx_insights_college ON college_insights(college_id);
CREATE INDEX IF NOT EXISTS idx_insights_confidence ON college_insights(confidence_score);
CREATE INDEX IF NOT EXISTS idx_scraped_url_hash ON scraped_pages(url_hash);
CREATE INDEX IF NOT EXISTS idx_scraped_college ON scraped_pages(college_name);
CREATE INDEX IF NOT EXISTS idx_ec_match_college ON ec_college_match(college_id);
CREATE INDEX IF NOT EXISTS idx_ec_match_category ON ec_college_match(extracurricular_category);

-- Trigger for college_insights timestamp
CREATE TRIGGER IF NOT EXISTS update_insights_timestamp
AFTER UPDATE ON college_insights
BEGIN
    UPDATE college_insights SET updated_at = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;
