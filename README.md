# 🎓 College Compass

A Smart Tracker for College Admissions with RAG-powered insights.

## Overview

College Compass helps high school students track and explore colleges by comparing admission stats, extracurriculars, and academic matches. Unlike static platforms, we combine a structured database with **live AI-powered insights** via RAG (Retrieval-Augmented Generation).

## Features

- 🔍 **Search Colleges** - Database search + live RAG data fetching
- 📋 **Track Applications** - Save favorites, update statuses, set priorities
- 🎯 **Match Scores** - See personalized % match based on your profile
- ⚖️ **Compare Schools** - Side-by-side college comparisons
- 🤖 **AI-Powered Data** - Live updates via SerpAPI + OpenAI

## Quick Start

### 1. Installation

```bash
git clone https://github.com/shriyapaturu07/college-compass.git
cd college-compass
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Configuration

Create a `.env` file:

```env
OPENAI_API_KEY=your_openai_api_key
SERPAPI_KEY=your_serpapi_key  # Optional, for live search
```

Get API keys:
- OpenAI: https://platform.openai.com/api-keys
- SerpAPI: https://serpapi.com/ (free tier available)

### 3. Initialize Database

```bash
python backend/database.py
```

### 4. Run the App

```bash
streamlit run frontend/streamlit_app.py
```

Open http://localhost:8501 in your browser.

## Project Structure

```
college-compass/
├── backend/
│   ├── database.py           # SQLite ORM & CRUD operations
│   ├── db_schema.sql         # Database schema
│   ├── rag_college_info.py   # RAG pipeline (SerpAPI + OpenAI)
│   └── update_college_data.py # Batch update script
│
├── frontend/
│   └── streamlit_app.py      # Streamlit web interface
│
├── data/
│   ├── sample_colleges.csv   # Sample college data
│   ├── sample_highschools.csv # Sample high school data
│   └── college_compass.db    # SQLite database (auto-created)
│
├── notebooks/
│   └── data_cleaning.ipynb   # Data exploration notebook
│
├── .env                      # API keys (create this)
├── requirements.txt          # Python dependencies
└── README.md
```

## Database Schema

### high_schools
| Field | Type | Description |
|-------|------|-------------|
| id | int | Primary key |
| name | text | School name |
| city | text | City |
| state | text | State |
| rank_city | int | Rank in city |
| rank_state | int | Rank in state |

### colleges
| Field | Type | Description |
|-------|------|-------------|
| id | int | Primary key |
| name | text | College name |
| location | text | City, State |
| acceptance_rate | float | 0.0-1.0 |
| avg_gpa | float | Average admitted GPA |
| avg_sat | int | Average SAT score |
| tuition | text | Formatted tuition |
| top_majors | JSON | Array of majors |

### students
| Field | Type | Description |
|-------|------|-------------|
| id | int | Primary key |
| name | text | Student name |
| email | text | Unique email |
| gpa | float | Student GPA |
| sat_score | int | SAT score |
| interests | text | Career interests |

### student_college_tracker
| Field | Type | Description |
|-------|------|-------------|
| student_id | int | FK to students |
| college_id | int | FK to colleges |
| application_status | text | Interested/Applied/etc |
| match_score | float | 0-100 % match |

## RAG Pipeline

The RAG (Retrieval-Augmented Generation) pipeline:

1. **Input**: College name query
2. **Retrieve**: Google search results via SerpAPI
3. **Augment**: Feed search context to GPT-4o-mini
4. **Extract**: Structured JSON with admission stats
5. **Store**: Save to SQLite database

```python
from backend.rag_college_info import CollegeRAG

rag = CollegeRAG()
data = rag.extract_college_info("Stanford University")
print(data)
# {'name': 'Stanford University', 'acceptance_rate': 0.04, 'avg_sat': 1530, ...}
```

## CLI Tools

### Update Colleges via RAG

```bash
# Add single college
python backend/update_college_data.py --add "Harvard University"

# Update top 20 colleges
python backend/update_college_data.py --batch top20

# Update without live search (uses LLM knowledge)
python backend/update_college_data.py --college "MIT" --no-search
```

## Match Score Algorithm

Match scores are calculated based on:

- **GPA Match** (40%): How close is student GPA to average admitted GPA
- **SAT Match** (30%): SAT score compared to college average
- **Acceptance Rate** (20%): Higher acceptance = safer match
- **Interest Alignment** (10%): Major interests vs top majors

## API Costs

Using GPT-4o-mini and SerpAPI:

| Operation | Est. Cost |
|-----------|-----------|
| 1 college RAG extraction | ~$0.01 |
| 50 college batch update | ~$0.50 |
| SerpAPI (free tier) | 100 searches/month |

## Contributing

1. Fork the repository
2. Create feature branch (`git checkout -b feature/amazing`)
3. Commit changes (`git commit -m 'Add amazing feature'`)
4. Push to branch (`git push origin feature/amazing`)
5. Open Pull Request

## License

MIT License - use freely for personal or educational projects.
