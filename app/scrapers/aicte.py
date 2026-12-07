"""Public information collector for AICTE Pragati & Saksham schemes."""

from __future__ import annotations

from typing import Any

from bs4 import Tag

from app.scrapers.base import BaseScholarshipScraper


class AICTEScraper(BaseScholarshipScraper):
    """Collects publicly accessible AICTE Pragati & Saksham scheme pages and PDF links."""

    source_code = "AICTE"
    base_url = "https://www.aicte-india.org/"

    def parse_public_scheme_info(self, html: str, url: str) -> dict[str, Any]:
        doc = self.soup(html)
        title = doc.title.string.strip() if doc.title and doc.title.string else ""
        headings = [h.get_text(strip=True) for h in doc.find_all(["h1", "h2", "h3"]) if h.get_text(strip=True)]
        pdf_links: list[str] = []
        for a in doc.find_all("a", href=True):
            if not isinstance(a, Tag):
                continue
            href = a.get("href")
            if isinstance(href, str) and href.lower().endswith(".pdf"):
                pdf_links.append(href)
        incomplete = not bool(title and (headings or pdf_links))
        return {
            "source_code": self.source_code,
            "url": url,
            "title": title,
            "headings": headings[:10],
            "pdf_links": pdf_links[:20],
            "application_portal": "NSP",
            "incomplete": incomplete,
        }
