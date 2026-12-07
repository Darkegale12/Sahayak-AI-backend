"""Base modular government scholarship collector with rate limiting, retries, and fallback logging."""

from __future__ import annotations

import hashlib
import logging
import time
from abc import ABC, abstractmethod
from typing import Any
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup, Tag

from app.db.connection import MongoDatabaseConnection
from app.db.models.base import utc_now
from app.db.models.scraping import FallbackEvent, ScrapingRun, SourceSnapshot

logger = logging.getLogger(__name__)


class ScraperError(RuntimeError):
    """Raised when a scraping run encounters a non-recoverable error."""


def detect_rule_conflicts(
    existing_rules: dict[str, Any], incoming_rules: dict[str, Any]
) -> list[dict[str, Any]]:
    """Compare existing and newly scraped eligibility rules to detect conflicts."""
    conflicts: list[dict[str, Any]] = []
    for key, new_val in incoming_rules.items():
        if key in existing_rules and existing_rules[key] != new_val:
            conflicts.append(
                {
                    "rule": key,
                    "existing_value": existing_rules[key],
                    "incoming_value": new_val,
                }
            )
    return conflicts


class BaseScholarshipScraper(ABC):
    """Base collector for publicly accessible government scholarship information."""

    source_code: str = ""
    base_url: str = ""

    def __init__(
        self,
        conn: MongoDatabaseConnection,
        timeout_seconds: float = 10.0,
        max_retries: int = 2,
        rate_limit_seconds: float = 1.0,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.conn = conn
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.rate_limit_seconds = rate_limit_seconds
        self._client = http_client or httpx.Client(
            timeout=timeout_seconds,
            follow_redirects=True,
            headers={"User-Agent": "SahayakAI-PublicSchemeCollector/1.0"},
        )
        self._last_request_ts = 0.0

    def _respect_rate_limit(self) -> None:
        elapsed = time.monotonic() - self._last_request_ts
        if elapsed < self.rate_limit_seconds and self._last_request_ts > 0:
            time.sleep(self.rate_limit_seconds - elapsed)
        self._last_request_ts = time.monotonic()

    def is_allowed_by_robots(self, url: str) -> bool:
        """Check robots.txt before fetching a public URL."""
        parsed = urlparse(url)
        robots_url = urljoin(f"{parsed.scheme}://{parsed.netloc}", "/robots.txt")
        try:
            resp = self._client.get(robots_url)
            if resp.status_code >= 400:
                return True
            rp = RobotFileParser()
            rp.parse(resp.text.splitlines())
            return rp.can_fetch("*", url)
        except Exception:
            return True

    def fetch_page(self, url: str) -> tuple[int, str]:
        """Fetch a public page with retries and rate limiting."""
        if not self.is_allowed_by_robots(url):
            raise PermissionError(f"Blocked by robots.txt: {url}")

        last_exc: Exception | None = None
        for attempt in range(self.max_retries + 1):
            self._respect_rate_limit()
            try:
                resp = self._client.get(url)
                if resp.status_code >= 400:
                    raise ScraperError(f"HTTP {resp.status_code} for {url}")
                if self._contains_auth_or_captcha_gate(resp.text):
                    raise PermissionError(f"Auth/CAPTCHA gate detected at {url}")
                return resp.status_code, resp.text
            except PermissionError:
                raise
            except Exception as exc:
                last_exc = exc
                logger.warning(
                    "Fetch attempt %d/%d failed for %s: %s",
                    attempt + 1,
                    self.max_retries + 1,
                    url,
                    exc,
                )
        raise ScraperError(f"Failed to fetch {url}: {last_exc}")

    @staticmethod
    def _contains_auth_or_captcha_gate(html: str) -> bool:
        lower = html.lower()
        if "g-recaptcha" in lower or "h-captcha" in lower or "cf-turnstile" in lower:
            return True
        doc = BaseScholarshipScraper.soup(html)
        for form in doc.find_all("form"):
            if not isinstance(form, Tag):
                continue
            has_password = form.find("input", attrs={"type": "password"}) is not None
            form_html = str(form).lower()
            if has_password and "captcha" in form_html:
                return True
        return False

    @abstractmethod
    def parse_public_scheme_info(self, html: str, url: str) -> dict[str, Any]:
        """Extract scheme details and public requirements from HTML."""

    def run_collection(self, urls: list[str]) -> dict[str, Any]:
        """Execute a scraping run, persist snapshots, detect changes, and log fallbacks."""
        source_doc = self.conn.collection("scholarship_sources").find_one(
            {"source_code": self.source_code}
        )
        if not source_doc:
            raise ScraperError(f"ScholarshipSource '{self.source_code}' not seeded")
        source_id = str(source_doc["_id"])

        run = ScrapingRun(source_id=source_id, status="running")
        self.conn.collection("scraping_runs").insert_one(run.to_mongo())

        pages_fetched = 0
        changes_detected = False
        errors: list[str] = []
        parsed_results: list[dict[str, Any]] = []

        for url in urls:
            try:
                status_code, html = self.fetch_page(url)
                pages_fetched += 1
                content_hash = hashlib.sha256(html.encode("utf-8")).hexdigest()

                prev_snapshots = list(
                    self.conn.collection("source_snapshots")
                    .find({"source_id": source_id, "url": url})
                    .sort("retrieved_at", -1)
                    .limit(1)
                )
                if prev_snapshots and prev_snapshots[0]["content_sha256"] != content_hash:
                    changes_detected = True

                parsed = self.parse_public_scheme_info(html, url)
                if not parsed.get("title") or parsed.get("incomplete"):
                    self.conn.collection("fallback_events").insert_one(
                        FallbackEvent(
                            source_id=source_id,
                            url=url,
                            reason="incomplete_scraped_information",
                            fallback_used="verified_scheme_version_cache",
                        ).to_mongo()
                    )

                self.conn.collection("source_snapshots").insert_one(
                    SourceSnapshot(
                        run_id=run.id,
                        source_id=source_id,
                        url=url,
                        content_sha256=content_hash,
                        http_status=status_code,
                        parsed_summary=parsed,
                    ).to_mongo()
                )
                parsed_results.append(parsed)
            except Exception as exc:
                err_msg = str(exc)
                errors.append(err_msg)
                self.conn.collection("fallback_events").insert_one(
                    FallbackEvent(
                        source_id=source_id,
                        url=url,
                        reason=err_msg[:200],
                        fallback_used="official_documentation_cache",
                    ).to_mongo()
                )

        final_status = "completed_with_errors" if errors else "completed"
        self.conn.collection("scraping_runs").update_one(
            {"_id": run.to_mongo()["_id"]},
            {
                "$set": {
                    "finished_at": utc_now(),
                    "status": final_status,
                    "pages_fetched": pages_fetched,
                    "changes_detected": changes_detected,
                    "errors": errors,
                }
            },
        )
        return {
            "run_id": run.id,
            "status": final_status,
            "pages_fetched": pages_fetched,
            "changes_detected": changes_detected,
            "errors": errors,
            "parsed": parsed_results,
        }

    @staticmethod
    def soup(html: str) -> BeautifulSoup:
        try:
            return BeautifulSoup(html, "lxml")
        except Exception:
            return BeautifulSoup(html, "html.parser")
