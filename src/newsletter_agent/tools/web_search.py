"""
DuckDuckGo web-search tool.
Returns up to `max_results` results as {title, url, snippet, source} dicts.
Never raises — returns an empty list on any error so the researcher node
can fall back to the next tool.
"""

from __future__ import annotations

try:
    from ddgs import DDGS
except ImportError:
    from duckduckgo_search import DDGS  # type: ignore[no-redef]

from newsletter_agent.config import RESULTS_PER_TOOL
from newsletter_agent.logger import get_logger

log = get_logger(__name__)


def search_duckduckgo(
    query: str,
    max_results: int = RESULTS_PER_TOOL,
) -> list[dict]:
    """
    Search DuckDuckGo and return up to `max_results` results.

    Returns:
        list of {title, url, snippet, source: "DuckDuckGo"}
    """
    try:
        with DDGS() as ddgs:
            # timelimit='w' restricts results to the past 7 days
            raw = list(ddgs.text(query, max_results=max_results, timelimit="w"))

        results = [
            {
                "title":   r.get("title", "").strip(),
                "url":     r.get("href", "").strip(),
                "snippet": r.get("body", "").strip(),
                "source":  "DuckDuckGo",
            }
            for r in raw
            if r.get("href")
        ]
        log.debug("DuckDuckGo: query=%r → %d results", query, len(results))
        return results

    except Exception as exc:
        log.warning("DuckDuckGo search failed for query=%r: %s", query, exc)
        return []
