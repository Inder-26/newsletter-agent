"""
Two additional news search tools:
  1. Google News RSS via feedparser      → search_google_news()
  2. HackerNews Algolia API              → search_hackernews()

Both return lists of {title, url, snippet, source} and are fault-tolerant
(empty list on any error) so the researcher can chain them without branching.
"""

from __future__ import annotations

import calendar
import time
import urllib.parse
from datetime import datetime, timedelta, timezone

import feedparser
import httpx

from newsletter_agent.config import RESULTS_PER_TOOL
from newsletter_agent.logger import get_logger

log = get_logger(__name__)

# ── Constants ───────────────────────────────────────────────────────────────

_GOOGLE_NEWS_RSS = "https://news.google.com/rss/search?q={query}&hl=en-US&gl=US&ceid=US:en"
_HN_ALGOLIA_URL  = "https://hn.algolia.com/api/v1/search"
_HTTP_TIMEOUT    = 10  # seconds
_DAYS_BACK       = 7   # only return articles published within this many days


# ── Google News RSS ─────────────────────────────────────────────────────────

def search_google_news(
    query: str,
    max_results: int = RESULTS_PER_TOOL,
) -> list[dict]:
    """
    Query Google News RSS feed and return up to `max_results` results.

    Returns:
        list of {title, url, snippet, source: "GoogleNews"}
    """
    try:
        encoded = urllib.parse.quote_plus(query)
        url = _GOOGLE_NEWS_RSS.format(query=encoded)
        feed = feedparser.parse(url)

        cutoff = datetime.now(timezone.utc) - timedelta(days=_DAYS_BACK)
        results: list[dict] = []

        for entry in feed.entries:
            if len(results) >= max_results:
                break
            title   = entry.get("title", "").strip()
            link    = entry.get("link", "").strip()
            summary = _strip_html(entry.get("summary", "").strip())

            # Filter by publish date — skip articles older than _DAYS_BACK days
            published = entry.get("published_parsed")  # time.struct_time in UTC
            if published:
                pub_dt = datetime(*published[:6], tzinfo=timezone.utc)
                if pub_dt < cutoff:
                    log.debug("GoogleNews: skipping old article (%s): %r", pub_dt.date(), title[:50])
                    continue

            if link:
                results.append(
                    {"title": title, "url": link, "snippet": summary, "source": "GoogleNews"}
                )

        log.debug("GoogleNews: query=%r → %d results (last %d days)", query, len(results), _DAYS_BACK)
        return results

    except Exception as exc:
        log.warning("GoogleNews search failed for query=%r: %s", query, exc)
        return []


# ── HackerNews Algolia ──────────────────────────────────────────────────────

def search_hackernews(
    query: str,
    max_results: int = RESULTS_PER_TOOL,
) -> list[dict]:
    """
    Query the HackerNews Algolia search API.
    Filters to story-type hits only (no comments).

    Returns:
        list of {title, url, snippet, source: "HackerNews"}
    """
    try:
        # Only fetch stories published in the last _DAYS_BACK days
        week_ago_ts = int(time.time()) - _DAYS_BACK * 24 * 3600

        params = {
            "query":          query,
            "tags":           "story",
            "hitsPerPage":    max_results,
            "numericFilters": f"created_at_i>{week_ago_ts}",
        }
        resp = httpx.get(_HN_ALGOLIA_URL, params=params, timeout=_HTTP_TIMEOUT)
        resp.raise_for_status()
        hits = resp.json().get("hits", [])

        results: list[dict] = []
        for hit in hits:
            title   = (hit.get("title") or "").strip()
            url     = (hit.get("url") or "").strip()
            snippet = (hit.get("story_text") or hit.get("comment_text") or "").strip()
            snippet = snippet[:400]   # keep snippets short
            if url:
                results.append(
                    {"title": title, "url": url, "snippet": snippet, "source": "HackerNews"}
                )

        log.debug("HackerNews: query=%r → %d results (last %d days)", query, len(results), _DAYS_BACK)
        return results

    except Exception as exc:
        log.warning("HackerNews search failed for query=%r: %s", query, exc)
        return []


# ── Internal helpers ────────────────────────────────────────────────────────

def _strip_html(text: str) -> str:
    """Remove common HTML tags from a snippet string."""
    import re
    return re.sub(r"<[^>]+>", "", text).strip()
