"""Government scholarship public data collectors."""

from app.scrapers.aicte import AICTEScraper
from app.scrapers.base import BaseScholarshipScraper, ScraperError, detect_rule_conflicts
from app.scrapers.mahadbt import MahaDBTScraper
from app.scrapers.nsp import NSPScraper

__all__ = [
    "AICTEScraper",
    "BaseScholarshipScraper",
    "MahaDBTScraper",
    "NSPScraper",
    "ScraperError",
    "detect_rule_conflicts",
]
