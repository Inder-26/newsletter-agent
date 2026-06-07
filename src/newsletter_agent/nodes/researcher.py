"""
Researcher node — runs all 4 search tools for each query, deduplicates results.
No LLM call — pure tool orchestration.
"""

from __future__ import annotations

from newsletter_agent.config import MAX_ARTICLES
from newsletter_agent.exceptions import SearchToolError
from newsletter_agent.logger import get_logger
from newsletter_agent.state import ArticleRaw, NewsletterState
from newsletter_agent.tools.news_search import search_google_news, search_hackernews
from newsletter_agent.tools.scmp_scraper import scrape_scmp_ai_news
from newsletter_agent.tools.web_search import search_duckduckgo

log = get_logger(__name__)


def researcher_node(state: NewsletterState) -> dict:
    """Run search tools for all queries; return deduplicated raw articles."""
    queries = state.get("search_queries") or []
    if not queries:
        raise SearchToolError("No search queries provided to researcher node")

    seen_urls: set[str] = set()
    all_results: list[dict] = []

    # ── Per-query: DuckDuckGo + Google News + HackerNews ──────────────────
    for query in queries:
        log.info("[researcher] Searching: %r", query)

        for fn in (search_duckduckgo, search_google_news, search_hackernews):
            results = fn(query)
            for r in results:
                url = r.get("url", "").strip()
                if url and url not in seen_urls:
                    seen_urls.add(url)
                    all_results.append(r)

        if len(all_results) >= MAX_ARTICLES * 2:
            break   # enough raw material — stop early to save time

    # ── SCMP: run once regardless of queries ──────────────────────────────
    scmp_results = scrape_scmp_ai_news(max_results=5)
    for r in scmp_results:
        url = r.get("url", "").strip()
        if url and url not in seen_urls:
            seen_urls.add(url)
            all_results.append(r)

    if not all_results:
        raise SearchToolError("All search tools returned no results")

    # ── Cap and convert to ArticleRaw (full_text filled by scraper node) ──
    capped = all_results[:MAX_ARTICLES * 2]
    raw_articles: list[ArticleRaw] = [
        ArticleRaw(
            title=r.get("title", "").strip(),
            url=r.get("url", "").strip(),
            snippet=r.get("snippet", "").strip(),
            full_text="",   # populated by scraper_node
            source=r.get("source", "Unknown"),
            image_url="",   # populated by scraper_node
        )
        for r in capped
        if r.get("url")
    ]

    log.info("[researcher] Collected %d unique raw articles", len(raw_articles))
    return {"raw_articles": raw_articles}
