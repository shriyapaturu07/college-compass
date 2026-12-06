"""
GPA Type Reference Data for Colleges

This module contains verified information about how colleges report/evaluate GPA:
- weighted: College reports weighted GPA (includes AP/Honors boost)
- unweighted: College reports unweighted GPA (4.0 scale max)
- recalculated: College recalculates GPA using their own formula
- holistic: College de-emphasizes GPA, focuses on course rigor

Sources: College admissions websites, Common Data Sets
"""

# GPA reporting type by college
COLLEGE_GPA_TYPES = {
    # UC System - all recalculate using UC GPA formula (capped weighted)
    "University of California, Berkeley": {"gpa_type": "recalculated", "note": "UC capped weighted GPA (max 4.4)"},
    "University of California, Los Angeles": {"gpa_type": "recalculated", "note": "UC capped weighted GPA (max 4.4)"},
    "UC Berkeley": {"gpa_type": "recalculated", "note": "UC capped weighted GPA (max 4.4)"},
    "UCLA": {"gpa_type": "recalculated", "note": "UC capped weighted GPA (max 4.4)"},
    "University of California, San Diego": {"gpa_type": "recalculated", "note": "UC capped weighted GPA (max 4.4)"},
    "UC San Diego": {"gpa_type": "recalculated", "note": "UC capped weighted GPA (max 4.4)"},
    "UCSD": {"gpa_type": "recalculated", "note": "UC capped weighted GPA (max 4.4)"},
    "University of California, Irvine": {"gpa_type": "recalculated", "note": "UC capped weighted GPA (max 4.4)"},
    "UC Irvine": {"gpa_type": "recalculated", "note": "UC capped weighted GPA (max 4.4)"},
    "University of California, Davis": {"gpa_type": "recalculated", "note": "UC capped weighted GPA (max 4.4)"},
    "UC Davis": {"gpa_type": "recalculated", "note": "UC capped weighted GPA (max 4.4)"},
    "University of California, Santa Barbara": {"gpa_type": "recalculated", "note": "UC capped weighted GPA (max 4.4)"},
    "UC Santa Barbara": {"gpa_type": "recalculated", "note": "UC capped weighted GPA (max 4.4)"},
    "UCSB": {"gpa_type": "recalculated", "note": "UC capped weighted GPA (max 4.4)"},
    "University of California, Santa Cruz": {"gpa_type": "recalculated", "note": "UC capped weighted GPA (max 4.4)"},
    "UC Santa Cruz": {"gpa_type": "recalculated", "note": "UC capped weighted GPA (max 4.4)"},
    "University of California, Riverside": {"gpa_type": "recalculated", "note": "UC capped weighted GPA (max 4.4)"},
    "UC Riverside": {"gpa_type": "recalculated", "note": "UC capped weighted GPA (max 4.4)"},
    "University of California, Merced": {"gpa_type": "recalculated", "note": "UC capped weighted GPA (max 4.4)"},
    "UC Merced": {"gpa_type": "recalculated", "note": "UC capped weighted GPA (max 4.4)"},
    
    # Ivy League - generally holistic, report unweighted but consider rigor
    "Harvard University": {"gpa_type": "holistic", "note": "Holistic review, course rigor matters more than GPA"},
    "Yale University": {"gpa_type": "holistic", "note": "Holistic review, course rigor matters more than GPA"},
    "Princeton University": {"gpa_type": "holistic", "note": "Holistic review, course rigor matters more than GPA"},
    "Columbia University": {"gpa_type": "holistic", "note": "Holistic review, course rigor matters more than GPA"},
    "University of Pennsylvania": {"gpa_type": "holistic", "note": "Holistic review, course rigor matters more than GPA"},
    "Brown University": {"gpa_type": "holistic", "note": "Holistic review, course rigor matters more than GPA"},
    "Dartmouth College": {"gpa_type": "holistic", "note": "Holistic review, course rigor matters more than GPA"},
    "Cornell University": {"gpa_type": "holistic", "note": "Holistic review, course rigor matters more than GPA"},
    
    # Elite privates - holistic
    "Stanford University": {"gpa_type": "holistic", "note": "Holistic review, course rigor matters more than GPA"},
    "Massachusetts Institute of Technology": {"gpa_type": "holistic", "note": "Holistic review, STEM course rigor critical"},
    "MIT": {"gpa_type": "holistic", "note": "Holistic review, STEM course rigor critical"},
    "California Institute of Technology": {"gpa_type": "holistic", "note": "Holistic review, STEM course rigor critical"},
    "Caltech": {"gpa_type": "holistic", "note": "Holistic review, STEM course rigor critical"},
    "Duke University": {"gpa_type": "holistic", "note": "Holistic review"},
    "Northwestern University": {"gpa_type": "holistic", "note": "Holistic review"},
    "University of Chicago": {"gpa_type": "holistic", "note": "Holistic review"},
    "Johns Hopkins University": {"gpa_type": "weighted", "note": "Reports weighted GPA"},
    "Vanderbilt University": {"gpa_type": "weighted", "note": "Reports weighted GPA"},
    "Rice University": {"gpa_type": "holistic", "note": "Holistic review"},
    "Washington University in St. Louis": {"gpa_type": "weighted", "note": "Reports weighted GPA"},
    "Notre Dame": {"gpa_type": "weighted", "note": "Reports weighted GPA"},
    "University of Notre Dame": {"gpa_type": "weighted", "note": "Reports weighted GPA"},
    "Georgetown University": {"gpa_type": "unweighted", "note": "Reports unweighted GPA"},
    "Emory University": {"gpa_type": "weighted", "note": "Reports weighted GPA"},
    "Carnegie Mellon University": {"gpa_type": "holistic", "note": "Holistic, focuses on STEM rigor"},
    "USC": {"gpa_type": "weighted", "note": "Reports weighted GPA"},
    "University of Southern California": {"gpa_type": "weighted", "note": "Reports weighted GPA"},
    "NYU": {"gpa_type": "weighted", "note": "Reports weighted GPA"},
    "New York University": {"gpa_type": "weighted", "note": "Reports weighted GPA"},
    "Boston College": {"gpa_type": "unweighted", "note": "Reports unweighted GPA"},
    "Boston University": {"gpa_type": "weighted", "note": "Reports weighted GPA"},
    "Tufts University": {"gpa_type": "holistic", "note": "Holistic review"},
    
    # Top public universities - typically weighted
    "University of Michigan": {"gpa_type": "recalculated", "note": "Recalculates GPA"},
    "University of Virginia": {"gpa_type": "weighted", "note": "Reports weighted GPA"},
    "University of North Carolina at Chapel Hill": {"gpa_type": "weighted", "note": "Reports weighted GPA"},
    "UNC Chapel Hill": {"gpa_type": "weighted", "note": "Reports weighted GPA"},
    "Georgia Institute of Technology": {"gpa_type": "recalculated", "note": "Recalculates GPA"},
    "Georgia Tech": {"gpa_type": "recalculated", "note": "Recalculates GPA"},
    "University of Florida": {"gpa_type": "recalculated", "note": "Recalculates using academic core GPA"},
    "University of Texas at Austin": {"gpa_type": "weighted", "note": "Reports weighted GPA, auto-admit for top 6%"},
    "UT Austin": {"gpa_type": "weighted", "note": "Reports weighted GPA, auto-admit for top 6%"},
    "University of Wisconsin-Madison": {"gpa_type": "unweighted", "note": "Reports unweighted GPA"},
    "University of Illinois Urbana-Champaign": {"gpa_type": "weighted", "note": "Reports weighted GPA"},
    "UIUC": {"gpa_type": "weighted", "note": "Reports weighted GPA"},
    "Penn State": {"gpa_type": "unweighted", "note": "Reports unweighted GPA"},
    "Pennsylvania State University": {"gpa_type": "unweighted", "note": "Reports unweighted GPA"},
    "Ohio State University": {"gpa_type": "unweighted", "note": "Reports unweighted GPA"},
    "Purdue University": {"gpa_type": "unweighted", "note": "Reports unweighted GPA"},
    "University of Washington": {"gpa_type": "unweighted", "note": "Reports unweighted GPA"},
    "University of Maryland": {"gpa_type": "weighted", "note": "Reports weighted GPA"},
    "Texas A&M University": {"gpa_type": "weighted", "note": "Reports weighted GPA"},
    "University of Minnesota": {"gpa_type": "unweighted", "note": "Reports unweighted GPA"},
    "Virginia Tech": {"gpa_type": "weighted", "note": "Reports weighted GPA"},
    "University of Colorado Boulder": {"gpa_type": "unweighted", "note": "Reports unweighted GPA"},
    "Arizona State University": {"gpa_type": "unweighted", "note": "Reports unweighted GPA"},
    "ASU": {"gpa_type": "unweighted", "note": "Reports unweighted GPA"},
    "Indiana University Bloomington": {"gpa_type": "unweighted", "note": "Reports unweighted GPA"},
    "University of Pittsburgh": {"gpa_type": "unweighted", "note": "Reports unweighted GPA"},
    "Rutgers University": {"gpa_type": "weighted", "note": "Reports weighted GPA"},
    "Michigan State University": {"gpa_type": "unweighted", "note": "Reports unweighted GPA"},
    
    # CSU System - weighted
    "San Diego State University": {"gpa_type": "weighted", "note": "CSU eligibility index uses weighted GPA"},
    "SDSU": {"gpa_type": "weighted", "note": "CSU eligibility index uses weighted GPA"},
    "Cal Poly San Luis Obispo": {"gpa_type": "weighted", "note": "CSU eligibility index uses weighted GPA"},
    "Cal Poly SLO": {"gpa_type": "weighted", "note": "CSU eligibility index uses weighted GPA"},
    "San Jose State University": {"gpa_type": "weighted", "note": "CSU eligibility index uses weighted GPA"},
    "SJSU": {"gpa_type": "weighted", "note": "CSU eligibility index uses weighted GPA"},
    "California State University, Long Beach": {"gpa_type": "weighted", "note": "CSU eligibility index uses weighted GPA"},
    "CSULB": {"gpa_type": "weighted", "note": "CSU eligibility index uses weighted GPA"},
    "Cal State Long Beach": {"gpa_type": "weighted", "note": "CSU eligibility index uses weighted GPA"},
}


def get_gpa_type(college_name: str) -> dict:
    """
    Get GPA type information for a college.
    
    Returns:
        dict with 'gpa_type' and 'note', or None if unknown
    """
    # Try exact match first
    if college_name in COLLEGE_GPA_TYPES:
        return COLLEGE_GPA_TYPES[college_name]
    
    # Try case-insensitive match
    college_lower = college_name.lower()
    for name, data in COLLEGE_GPA_TYPES.items():
        if name.lower() == college_lower:
            return data
    
    # Try partial match for common variations
    for name, data in COLLEGE_GPA_TYPES.items():
        if name.lower() in college_lower or college_lower in name.lower():
            return data
    
    return None


def is_uc_school(college_name: str) -> bool:
    """Check if a college is a UC school."""
    uc_indicators = [
        "university of california",
        "uc berkeley", "uc los angeles", "ucla", "uc san diego", "ucsd",
        "uc davis", "uc irvine", "uc santa barbara", "ucsb",
        "uc santa cruz", "uc riverside", "uc merced"
    ]
    name_lower = college_name.lower()
    return any(indicator in name_lower for indicator in uc_indicators)


def get_comparison_note(college_gpa_type: str, student_weighted: float, student_unweighted: float) -> str:
    """
    Get a note explaining which GPA is being used for comparison.
    """
    if college_gpa_type == "weighted":
        return f"Using your weighted GPA ({student_weighted}) - this college reports weighted GPAs"
    elif college_gpa_type == "unweighted":
        return f"Using your unweighted GPA ({student_unweighted}) - this college reports unweighted GPAs"
    elif college_gpa_type == "recalculated":
        return "This college recalculates GPA - using weighted as approximation"
    elif college_gpa_type == "holistic":
        return "This college uses holistic review - GPA is just one factor among many"
    else:
        return "GPA type unknown - using weighted GPA as default"



