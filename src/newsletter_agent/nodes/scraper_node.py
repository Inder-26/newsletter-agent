"""
Scraper node — fetches full text for each raw article URL.
Non-fatal: failed scrapes keep snippet only, never block the pipeline.
"""

from __future__ import annotations

from newsletter_agent.config import MAX_ARTICLES
from newsletter_agent.logger import get_logger
from newsletter_agent.state import ArticleRaw, NewsletterState
from newsletter_agent.tools.scraper import scrape_article

log = get_logger(__name__)


def scraper_node(state: NewsletterState) -> dict:
    """Enrich raw_articles with full_text from scraping each URL."""
    raw_articles: list[ArticleRaw] = state.get("raw_articles") or []
    # Only scrape up to MAX_ARTICLES — remainder are discarded later
    to_scrape = raw_articles[:MAX_ARTICLES]
    enriched: list[ArticleRaw] = []

    for i, article in enumerate(to_scrape):
        url = article["url"]
        log.info("[scraper] %d/%d Fetching: %s", i + 1, len(to_scrape), url)
        full_text, image_url = scrape_article(url)

        enriched.append(
            ArticleRaw(
                title=article["title"],
                url=url,
                snippet=article["snippet"],
                full_text=full_text,
                source=article["source"],
                image_url=image_url or article.get("image_url", ""),
            )
        )

    log.info(
        "[scraper] Done. %d/%d articles have full text",
        sum(1 for a in enriched if a["full_text"]),
        len(enriched),
    )
    return {"raw_articles": enriched}
