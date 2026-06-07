"""
SCMP (South China Morning Post) AI news scraper.
Scrapes the SCMP technology section and filters only AI-related articles.
Covers Asia-Pacific AI news missed by DuckDuckGo/Google News (Alibaba, Baidu, etc.)
"""

import httpx
from bs4 import BeautifulSoup

# These imports will work once logger.py and exceptions.py are created
# from newsletter_agent.logger import get_logger
# from newsletter_agent.exceptions import ScrapingError

# Temporary fallback until logger is wired up
import logging
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# AI keyword filter — case-insensitive substring match
# ---------------------------------------------------------------------------
AI_KEYWORDS = {
    "artificial intelligence", " ai ", " ai,", " ai.", "ai-",
    "machine learning", "deep learning", "large language model", "llm",
    "chatgpt", "openai", "gpt-", "claude", "gemini", "mistral",
    "neural network", "generative", "agentic", "ai agent",
    "robotics", "automation",
    # Asia-Pacific specific
    "alibaba", "qwen", "baidu", "ernie", "bytedance", "tencent",
    "huawei", "nvidia", "semiconductor", "chip", "deepseek",
    "anthropic", "hugging face", "transformer",
}

# SCMP URLs to try in order — most specific first
SCMP_URLS = [
    "https://www.scmp.com/technology/article-type/artificial-intelligence",
    "https://www.scmp.com/technology",
]

# Realistic browser headers — SCMP uses Cloudflare, needs good UA
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/125.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept-Encoding": "gzip, deflate, br",
    "DNT": "1",
    "Connection": "keep-alive",
    "Upgrade-Insecure-Requests": "1",
}


def _is_ai_related(text: str) -> bool:
    """Return True if text contains any AI-related keyword."""
    lowered = " " + text.lower() + " "
    return any(kw in lowered for kw in AI_KEYWORDS)


def _extract_articles_from_soup(soup: BeautifulSoup) -> list[dict]:
    """
    Parse BeautifulSoup tree and extract article cards.
    SCMP uses multiple HTML structures depending on section/A-B tests,
    so we try several selector strategies and merge results.
    """
    found = []
    seen_urls = set()

    # Strategy 1: <article> tags
    candidates = soup.find_all("article")

    # Strategy 2: divs/sections with 'article' in class name
    if not candidates:
        candidates = soup.find_all(
            lambda tag: tag.name in ("div", "section", "li")
            and tag.get("class")
            and any("article" in c.lower() for c in tag.get("class", []))
        )

    # Strategy 3: direct <a> links pointing to /technology/ paths
    if not candidates:
        candidates = soup.find_all(
            "a",
            href=lambda h: h and ("/technology/" in h or "/tech/" in h),
        )

    for el in candidates:
        # Resolve href
        link_tag = el if el.name == "a" else el.find("a", href=True)
        if not link_tag:
            continue

        href = link_tag.get("href", "")
        if not href:
            continue
        if not href.startswith("http"):
            href = "https://www.scmp.com" + href

        # Skip non-article pages
        if href in seen_urls:
            continue
        if any(skip in href for skip in ["/video/", "/photo/", "/podcast/", "#"]):
            continue

        seen_urls.add(href)

        # Extract title
        title_tag = el.find(["h1", "h2", "h3", "h4"]) or link_tag
        title = title_tag.get_text(strip=True)
        if not title or len(title) < 15:
            continue

        # Extract snippet (lead paragraph — visible even on paywalled articles)
        snippet_tag = el.find("p")
        snippet = snippet_tag.get_text(strip=True)[:400] if snippet_tag else ""

        # AI keyword filter — check title AND snippet
        combined_text = title + " " + snippet
        if not _is_ai_related(combined_text):
            continue

        found.append({
            "title": title,
            "url": href,
            "snippet": snippet or f"[SCMP] {title}",
            "source": "SCMP",
        })

    return found


def scrape_scmp_ai_news(max_results: int = 5) -> list[dict]:
    """
    Scrape SCMP for the latest AI-related news articles.

    Tries multiple SCMP URLs in order. Handles 403 (Cloudflare) and
    paywall gracefully — returns title + snippet even for locked articles.

    Args:
        max_results: Maximum number of AI articles to return.

    Returns:
        List of dicts with keys: title, url, snippet, source.
        Returns empty list (not raises) if all URLs fail — ScrapingError
        is only raised on timeout so the caller can decide how to handle it.
    """
    results: list[dict] = []

    for url in SCMP_URLS:
        if len(results) >= max_results:
            break

        logger.info(f"[SCMP] Fetching: {url}")

        try:
            response = httpx.get(
                url,
                headers=HEADERS,
                timeout=15,
                follow_redirects=True,
            )
        except httpx.TimeoutException:
            logger.warning(f"[SCMP] Timeout fetching {url} — skipping")
            continue
        except httpx.RequestError as exc:
            logger.warning(f"[SCMP] Network error for {url}: {exc}")
            continue

        if response.status_code == 403:
            logger.warning(f"[SCMP] 403 Forbidden for {url} — Cloudflare blocked")
            continue

        if response.status_code != 200:
            logger.warning(f"[SCMP] HTTP {response.status_code} for {url}")
            continue

        logger.debug(f"[SCMP] Got {len(response.text)} chars from {url}")

        soup = BeautifulSoup(response.text, "html.parser")
        articles = _extract_articles_from_soup(soup)

        logger.info(f"[SCMP] Found {len(articles)} AI articles at {url}")

        for article in articles:
            if article["url"] not in {r["url"] for r in results}:
                results.append(article)
            if len(results) >= max_results:
                break

    logger.info(f"[SCMP] Returning {len(results)}/{max_results} AI articles")
    return results


# ---------------------------------------------------------------------------
# Quick test — run this file directly to verify scraping works
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    logging.basicConfig(level=logging.DEBUG)
    articles = scrape_scmp_ai_news(max_results=5)
    print(f"\n=== SCMP AI Articles ({len(articles)} found) ===")
    for i, a in enumerate(articles, 1):
        print(f"\n{i}. {a['title']}")
        print(f"   URL: {a['url']}")
        print(f"   Snippet: {a['snippet'][:120]}...")
