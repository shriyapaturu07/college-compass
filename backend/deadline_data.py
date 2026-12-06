"""
Verified application deadlines and admission URLs for top 100 colleges.
Updated for 2024-2025 application cycle.
"""

# Format: "School Name": {"regular": "Month Day", "early": "Month Day" or None, "admission_url": "URL"}
COLLEGE_DEADLINES = {
    # Ivy League
    "Harvard University": {"regular": "January 1", "early": "November 1", "admission_url": "https://college.harvard.edu/admissions"},
    "Yale University": {"regular": "January 2", "early": "November 1", "admission_url": "https://admissions.yale.edu/"},
    "Princeton University": {"regular": "January 1", "early": "November 1", "admission_url": "https://admission.princeton.edu/"},
    "Columbia University": {"regular": "January 1", "early": "November 1", "admission_url": "https://undergrad.admissions.columbia.edu/"},
    "University of Pennsylvania": {"regular": "January 5", "early": "November 1", "admission_url": "https://admissions.upenn.edu/"},
    "Brown University": {"regular": "January 3", "early": "November 1", "admission_url": "https://admission.brown.edu/"},
    "Dartmouth College": {"regular": "January 2", "early": "November 1", "admission_url": "https://admissions.dartmouth.edu/"},
    "Cornell University": {"regular": "January 2", "early": "November 1", "admission_url": "https://admissions.cornell.edu/"},
    
    # Top Private Universities
    "Stanford University": {"regular": "January 2", "early": "November 1", "admission_url": "https://admission.stanford.edu/"},
    "Massachusetts Institute of Technology": {"regular": "January 4", "early": "November 1", "admission_url": "https://admissions.mit.edu/"},
    "MIT": {"regular": "January 4", "early": "November 1", "admission_url": "https://admissions.mit.edu/"},
    "California Institute of Technology": {"regular": "January 3", "early": "November 1", "admission_url": "https://www.admissions.caltech.edu/"},
    "Caltech": {"regular": "January 3", "early": "November 1", "admission_url": "https://www.admissions.caltech.edu/"},
    "Duke University": {"regular": "January 4", "early": "November 1", "admission_url": "https://admissions.duke.edu/"},
    "Northwestern University": {"regular": "January 3", "early": "November 1", "admission_url": "https://admissions.northwestern.edu/"},
    "Johns Hopkins University": {"regular": "January 3", "early": "November 1", "admission_url": "https://apply.jhu.edu/"},
    "Rice University": {"regular": "January 4", "early": "November 1", "admission_url": "https://admission.rice.edu/"},
    "Vanderbilt University": {"regular": "January 1", "early": "November 1", "admission_url": "https://admissions.vanderbilt.edu/"},
    "University of Notre Dame": {"regular": "January 1", "early": "November 1", "admission_url": "https://admissions.nd.edu/"},
    "Washington University in St. Louis": {"regular": "January 3", "early": "November 1", "admission_url": "https://admissions.wustl.edu/"},
    "Georgetown University": {"regular": "January 10", "early": "November 1", "admission_url": "https://uadmissions.georgetown.edu/"},
    "Emory University": {"regular": "January 1", "early": "November 1", "admission_url": "https://apply.emory.edu/"},
    "Carnegie Mellon University": {"regular": "January 3", "early": "November 1", "admission_url": "https://admission.enrollment.cmu.edu/"},
    "University of Southern California": {"regular": "January 15", "early": None, "admission_url": "https://admission.usc.edu/"},
    "USC": {"regular": "January 15", "early": None, "admission_url": "https://admission.usc.edu/"},
    "New York University": {"regular": "January 5", "early": "November 1", "admission_url": "https://www.nyu.edu/admissions/undergraduate-admissions.html"},
    "NYU": {"regular": "January 5", "early": "November 1", "admission_url": "https://www.nyu.edu/admissions/undergraduate-admissions.html"},
    "Boston College": {"regular": "January 2", "early": "November 1", "admission_url": "https://www.bc.edu/bc-web/admission.html"},
    "Boston University": {"regular": "January 4", "early": "November 1", "admission_url": "https://www.bu.edu/admissions/"},
    "Tufts University": {"regular": "January 3", "early": "November 1", "admission_url": "https://admissions.tufts.edu/"},
    "Wake Forest University": {"regular": "January 1", "early": "November 1", "admission_url": "https://admissions.wfu.edu/"},
    "University of Rochester": {"regular": "January 5", "early": "November 1", "admission_url": "https://enrollment.rochester.edu/admissions/"},
    "Brandeis University": {"regular": "January 3", "early": "November 1", "admission_url": "https://www.brandeis.edu/admissions/"},
    "Case Western Reserve University": {"regular": "January 15", "early": "November 1", "admission_url": "https://admission.case.edu/"},
    "Northeastern University": {"regular": "January 1", "early": "November 1", "admission_url": "https://admissions.northeastern.edu/"},
    "Tulane University": {"regular": "January 15", "early": "November 1", "admission_url": "https://admission.tulane.edu/"},
    "Villanova University": {"regular": "January 15", "early": "November 1", "admission_url": "https://www1.villanova.edu/university/admission.html"},
    "University of Miami": {"regular": "January 1", "early": "November 1", "admission_url": "https://admission.miami.edu/"},
    
    # UC System (all same deadline, no early)
    "University of California, Los Angeles": {"regular": "November 30", "early": None, "admission_url": "https://admission.ucla.edu/"},
    "UCLA": {"regular": "November 30", "early": None, "admission_url": "https://admission.ucla.edu/"},
    "University of California, Berkeley": {"regular": "November 30", "early": None, "admission_url": "https://admissions.berkeley.edu/"},
    "UC Berkeley": {"regular": "November 30", "early": None, "admission_url": "https://admissions.berkeley.edu/"},
    "University of California, San Diego": {"regular": "November 30", "early": None, "admission_url": "https://admissions.ucsd.edu/"},
    "UC San Diego": {"regular": "November 30", "early": None, "admission_url": "https://admissions.ucsd.edu/"},
    "UCSD": {"regular": "November 30", "early": None, "admission_url": "https://admissions.ucsd.edu/"},
    "University of California, Santa Barbara": {"regular": "November 30", "early": None, "admission_url": "https://admissions.sa.ucsb.edu/"},
    "UC Santa Barbara": {"regular": "November 30", "early": None, "admission_url": "https://admissions.sa.ucsb.edu/"},
    "UCSB": {"regular": "November 30", "early": None, "admission_url": "https://admissions.sa.ucsb.edu/"},
    "University of California, Irvine": {"regular": "November 30", "early": None, "admission_url": "https://admissions.uci.edu/"},
    "UC Irvine": {"regular": "November 30", "early": None, "admission_url": "https://admissions.uci.edu/"},
    "UCI": {"regular": "November 30", "early": None, "admission_url": "https://admissions.uci.edu/"},
    "University of California, Davis": {"regular": "November 30", "early": None, "admission_url": "https://admissions.ucdavis.edu/"},
    "UC Davis": {"regular": "November 30", "early": None, "admission_url": "https://admissions.ucdavis.edu/"},
    "University of California, Riverside": {"regular": "November 30", "early": None, "admission_url": "https://admissions.ucr.edu/"},
    "UC Riverside": {"regular": "November 30", "early": None, "admission_url": "https://admissions.ucr.edu/"},
    "UCR": {"regular": "November 30", "early": None, "admission_url": "https://admissions.ucr.edu/"},
    "University of California, Santa Cruz": {"regular": "November 30", "early": None, "admission_url": "https://admissions.ucsc.edu/"},
    "UC Santa Cruz": {"regular": "November 30", "early": None, "admission_url": "https://admissions.ucsc.edu/"},
    "University of California, Merced": {"regular": "November 30", "early": None, "admission_url": "https://admissions.ucmerced.edu/"},
    "UC Merced": {"regular": "November 30", "early": None, "admission_url": "https://admissions.ucmerced.edu/"},
    
    # Top Public Universities
    "University of Michigan": {"regular": "February 1", "early": "November 1", "admission_url": "https://admissions.umich.edu/"},
    "University of Virginia": {"regular": "January 5", "early": "November 1", "admission_url": "https://admission.virginia.edu/"},
    "University of North Carolina at Chapel Hill": {"regular": "January 15", "early": "October 15", "admission_url": "https://admissions.unc.edu/"},
    "UNC Chapel Hill": {"regular": "January 15", "early": "October 15", "admission_url": "https://admissions.unc.edu/"},
    "Georgia Institute of Technology": {"regular": "January 4", "early": "November 1", "admission_url": "https://admission.gatech.edu/"},
    "Georgia Tech": {"regular": "January 4", "early": "November 1", "admission_url": "https://admission.gatech.edu/"},
    "University of Florida": {"regular": "November 1", "early": None, "admission_url": "https://admissions.ufl.edu/"},
    "University of Texas at Austin": {"regular": "December 1", "early": None, "admission_url": "https://admissions.utexas.edu/"},
    "UT Austin": {"regular": "December 1", "early": None, "admission_url": "https://admissions.utexas.edu/"},
    "University of Wisconsin-Madison": {"regular": "February 1", "early": "November 1", "admission_url": "https://admissions.wisc.edu/"},
    "University of Illinois Urbana-Champaign": {"regular": "January 5", "early": "November 1", "admission_url": "https://admissions.illinois.edu/"},
    "UIUC": {"regular": "January 5", "early": "November 1", "admission_url": "https://admissions.illinois.edu/"},
    "Ohio State University": {"regular": "February 1", "early": "November 1", "admission_url": "https://admissions.osu.edu/"},
    "Penn State University": {"regular": "Rolling", "early": None, "admission_url": "https://admissions.psu.edu/"},
    "Purdue University": {"regular": "January 15", "early": "November 1", "admission_url": "https://www.admissions.purdue.edu/"},
    "University of Washington": {"regular": "November 15", "early": None, "admission_url": "https://admit.washington.edu/"},
    "University of Maryland": {"regular": "January 20", "early": "November 1", "admission_url": "https://admissions.umd.edu/"},
    "Texas A&M University": {"regular": "December 1", "early": None, "admission_url": "https://admissions.tamu.edu/"},
    "Virginia Tech": {"regular": "January 15", "early": "November 1", "admission_url": "https://admissions.vt.edu/"},
    "Indiana University Bloomington": {"regular": "February 1", "early": "November 1", "admission_url": "https://admissions.indiana.edu/"},
    "University of Minnesota Twin Cities": {"regular": "Rolling", "early": None, "admission_url": "https://admissions.tc.umn.edu/"},
    "University of Pittsburgh": {"regular": "Rolling", "early": None, "admission_url": "https://admissions.pitt.edu/"},
    "Michigan State University": {"regular": "Rolling", "early": None, "admission_url": "https://admissions.msu.edu/"},
    "University of Colorado Boulder": {"regular": "January 15", "early": None, "admission_url": "https://www.colorado.edu/admissions/"},
    "University of Arizona": {"regular": "May 1", "early": None, "admission_url": "https://admissions.arizona.edu/"},
    "Arizona State University": {"regular": "Rolling", "early": None, "admission_url": "https://admission.asu.edu/"},
    "Rutgers University": {"regular": "December 1", "early": None, "admission_url": "https://admissions.rutgers.edu/"},
    "University of Connecticut": {"regular": "January 15", "early": "December 1", "admission_url": "https://admissions.uconn.edu/"},
    "University of Massachusetts Amherst": {"regular": "January 15", "early": "November 1", "admission_url": "https://www.umass.edu/admissions/"},
    "Clemson University": {"regular": "May 1", "early": None, "admission_url": "https://www.clemson.edu/admissions/"},
    "University of Georgia": {"regular": "January 1", "early": "October 15", "admission_url": "https://admissions.uga.edu/"},
    "Florida State University": {"regular": "March 1", "early": None, "admission_url": "https://admissions.fsu.edu/"},
    "North Carolina State University": {"regular": "January 15", "early": "November 1", "admission_url": "https://admissions.ncsu.edu/"},
    "University of Iowa": {"regular": "May 1", "early": None, "admission_url": "https://admissions.uiowa.edu/"},
    "University of Oregon": {"regular": "January 15", "early": "November 1", "admission_url": "https://admissions.uoregon.edu/"},
}


def get_deadlines(college_name: str) -> dict:
    """
    Get verified deadlines for a college.
    
    Args:
        college_name: Name of the college
        
    Returns:
        Dict with 'regular' and 'early' keys, or None if not found
    """
    # Direct match
    if college_name in COLLEGE_DEADLINES:
        return COLLEGE_DEADLINES[college_name]
    
    # Case-insensitive search
    college_lower = college_name.lower()
    for name, deadlines in COLLEGE_DEADLINES.items():
        if name.lower() == college_lower:
            return deadlines
    
    # Partial match (for variations like "UC Riverside" vs "University of California, Riverside")
    for name, deadlines in COLLEGE_DEADLINES.items():
        if college_lower in name.lower() or name.lower() in college_lower:
            return deadlines
    
    return None


def is_uc_school(college_name: str) -> bool:
    """Check if a college is a UC school."""
    college_lower = college_name.lower()
    return any([
        "university of california" in college_lower,
        college_lower.startswith("uc "),
        college_lower in ["ucla", "ucsd", "ucsb", "uci", "ucr", "ucsc"],
    ])

