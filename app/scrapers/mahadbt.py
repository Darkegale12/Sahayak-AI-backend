"""Public information collector for Maharashtra MahaDBT."""

from __future__ import annotations

from typing import Any

from app.scrapers.base import BaseScholarshipScraper


class MahaDBTScraper(BaseScholarshipScraper):
    """Collects publicly accessible MahaDBT scheme overview pages."""

    source_code = "MAHADBT"
    base_url = "https://mahadbt2.maharashtra.gov.in/"

    def parse_public_scheme_info(self, html: str, url: str) -> dict[str, Any]:
        doc = self.soup(html)
        title = doc.title.string.strip() if doc.title and doc.title.string else ""
        headings = [h.get_text(strip=True) for h in doc.find_all(["h1", "h2", "h3"]) if h.get_text(strip=True)]
        text_lower = doc.get_text(" ", strip=True).lower()
        incomplete = not bool(title and ("mahadbt" in text_lower or "scholarship" in text_lower or headings))
        return {
            "source_code": self.source_code,
            "url": url,
            "title": title,
            "headings": headings[:10],
            "portal_fields_verified": False,
            "incomplete": incomplete,
        }
