#!/usr/bin/env python3
"""
Script to update college data using RAG pipeline.

Usage:
    python update_college_data.py                    # Update all colleges
    python update_college_data.py --college "MIT"    # Update specific college
    python update_college_data.py --add "Harvard"    # Add new college
    python update_college_data.py --batch top50      # Update top 50 colleges
"""
import argparse
import sys
from pathlib import Path

# Add parent to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from backend.database import init_database, CollegeDB, College
from backend.rag_college_info import CollegeRAG


# Top 50 US Colleges (for batch updates)
TOP_50_COLLEGES = [
    "Massachusetts Institute of Technology",
    "Stanford University",
    "Harvard University",
    "California Institute of Technology",
    "University of Chicago",
    "Princeton University",
    "Yale University",
    "Columbia University",
    "University of Pennsylvania",
    "Duke University",
    "Northwestern University",
    "Johns Hopkins University",
    "Cornell University",
    "Brown University",
    "Rice University",
    "Dartmouth College",
    "Vanderbilt University",
    "University of Notre Dame",
    "Washington University in St. Louis",
    "Georgetown University",
    "University of California, Los Angeles",
    "University of California, Berkeley",
    "University of Michigan",
    "University of Southern California",
    "Carnegie Mellon University",
    "University of Virginia",
    "Georgia Institute of Technology",
    "University of North Carolina at Chapel Hill",
    "New York University",
    "University of California, San Diego",
    "University of Florida",
    "University of Texas at Austin",
    "Boston College",
    "Boston University",
    "University of Wisconsin-Madison",
    "University of Illinois Urbana-Champaign",
    "Purdue University",
    "Ohio State University",
    "Penn State University",
    "University of Washington",
    "University of California, Santa Barbara",
    "University of California, Irvine",
    "University of California, Davis",
    "University of Maryland",
    "Texas A&M University",
    "University of Minnesota",
    "University of Pittsburgh",
    "Northeastern University",
    "Tulane University",
    "Wake Forest University",
]


def update_single_college(rag: CollegeRAG, college_name: str, use_search: bool = True):
    """Update or add a single college."""
    print(f"\n🔍 Fetching data for: {college_name}")
    
    # Extract data via RAG
    data = rag.extract_college_info(college_name, use_search=use_search)
    
    if "error" in data:
        print(f"❌ Error: {data['error']}")
        return False
    
    # Create College object
    college = College(
        name=data.get("name", college_name),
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
        data_source="rag",
    )
    
    # Upsert to database
    college_id = CollegeDB.upsert(college)
    
    print(f"✅ Saved: {college.name} (ID: {college_id})")
    if college.acceptance_rate:
        print(f"   Acceptance Rate: {college.acceptance_rate*100:.1f}%")
    if college.avg_sat:
        print(f"   Average SAT: {college.avg_sat}")
    if college.us_news_rank:
        print(f"   US News Rank: #{college.us_news_rank}")
    
    return True


def update_batch(rag: CollegeRAG, colleges: list, use_search: bool = True):
    """Update multiple colleges."""
    print(f"\n📊 Updating {len(colleges)} colleges...")
    
    success = 0
    failed = 0
    
    for i, name in enumerate(colleges, 1):
        print(f"\n[{i}/{len(colleges)}] {name}")
        
        if update_single_college(rag, name, use_search):
            success += 1
        else:
            failed += 1
    
    print(f"\n{'='*50}")
    print(f"✅ Successfully updated: {success}")
    print(f"❌ Failed: {failed}")
    print(f"{'='*50}")


def main():
    parser = argparse.ArgumentParser(
        description="Update college data using RAG pipeline",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    
    parser.add_argument(
        "--college",
        type=str,
        help="Update a specific college by name",
    )
    
    parser.add_argument(
        "--add",
        type=str,
        help="Add a new college",
    )
    
    parser.add_argument(
        "--batch",
        choices=["top50", "top20", "top10"],
        help="Update a batch of top colleges",
    )
    
    parser.add_argument(
        "--all",
        action="store_true",
        help="Update all colleges in database",
    )
    
    parser.add_argument(
        "--no-search",
        action="store_true",
        help="Don't use live search (use LLM knowledge only)",
    )
    
    parser.add_argument(
        "--init-db",
        action="store_true",
        help="Initialize database schema",
    )
    
    args = parser.parse_args()
    
    # Initialize database if requested
    if args.init_db:
        init_database()
        if not any([args.college, args.add, args.batch, args.all]):
            return 0
    
    # Initialize RAG
    try:
        rag = CollegeRAG()
    except ValueError as e:
        print(f"❌ {e}")
        return 1
    
    use_search = not args.no_search
    
    if args.college:
        update_single_college(rag, args.college, use_search)
    
    elif args.add:
        init_database()  # Ensure DB exists
        update_single_college(rag, args.add, use_search)
    
    elif args.batch:
        init_database()
        batch_size = {"top50": 50, "top20": 20, "top10": 10}[args.batch]
        update_batch(rag, TOP_50_COLLEGES[:batch_size], use_search)
    
    elif args.all:
        # Get all existing colleges from DB
        colleges = CollegeDB.get_all()
        if colleges:
            names = [c["name"] for c in colleges]
            update_batch(rag, names, use_search)
        else:
            print("No colleges in database. Use --batch or --add first.")
    
    else:
        parser.print_help()
    
    return 0


if __name__ == "__main__":
    sys.exit(main())





