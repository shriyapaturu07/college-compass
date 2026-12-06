# Data Sources Package
# Provides web scraping, API integrations, and data parsing

from .college_scraper import CollegeInsightsScraper, store_insights_in_db, CollegeInsightsResult
from .college_scorecard import CollegeScorecardAPI
from .data_pipeline import CollegeDataPipeline, EnhancedMatchCalculator

# AWS client (optional)
try:
    from .aws_client import (
        CollegeCompassAWSClient,
        get_aws_client,
        AWSConfig,
        scrape_college,
        search_insights,
        generate_embedding,
    )
    AWS_AVAILABLE = True
except ImportError:
    AWS_AVAILABLE = False

__all__ = [
    'CollegeInsightsScraper',
    'store_insights_in_db',
    'CollegeInsightsResult',
    'CollegeScorecardAPI',
    'CollegeDataPipeline',
    'EnhancedMatchCalculator',
    'CollegeCompassAWSClient',
    'get_aws_client',
    'AWSConfig',
    'AWS_AVAILABLE',
]
