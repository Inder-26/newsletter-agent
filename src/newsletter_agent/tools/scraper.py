"""
Article full-text scraper.
Given a URL, fetch the page and extract the main article text.

Uses readability-style heuristics via BeautifulSoup:
  1. Try <article> tag
  2. Try largest <div> with high text density
  3. Fall back to all <p> tags joined

Returns truncated plain text (MAX_ARTICLE_CHARS), never raises.
"""

from __future__ import annotations

import re

import httpx
from bs4 import BeautifulSoup

from newsletter_agent.config import MAX_ARTICLE_CHARS
from newsletter_agent.logger import get_logger

log = get_logger(__name__)

_TIMEOUT = 12  # seconds
_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}

# Sites that reliably block scraping — skip full-text fetch for these
_BLOCKED_DOMAINS = {
    "wsj.com", "ft.com", "bloomberg.com", "nytimes.com",
    "economist.com", "thetimes.co.uk",
}


def scrape_article(url: str) -> tuple[str, str]:
    """
    Fetch and extract plain text + og:image from a news article URL.

    Returns:
        (text, image_url) — either may be "" on failure / not found.
    """
    if _is_blocked(url):
        log.debug("Skipping full-text scrape for blocked domain: %s", url)
        return "", ""

    try:
        resp = httpx.get(url, headers=_HEADERS, timeout=_TIMEOUT, follow_redirects=True)
        if resp.status_code != 200:
            log.debug("scrape_article: HTTP %d for %s", resp.status_code, url)
            return "", ""

        soup = BeautifulSoup(resp.text, "lxml")
        image_url = _extract_og_image(soup)
        _remove_noise(soup)
        text = _extract_text(soup)
        truncated = text[:MAX_ARTICLE_CHARS]
        log.debug("scrape_article: %d chars, image=%s from %s",
                  len(truncated), bool(image_url), url)
        return truncated, image_url

    except httpx.TimeoutException:
        log.warning("Timeout scraping %s", url)
        return "", ""
    except Exception as exc:
        log.warning("Failed to scrape %s: %s", url, exc)
        return "", ""


# ── Internal helpers ────────────────────────────────────────────────────────

def _extract_og_image(soup: BeautifulSoup) -> str:
    """Extract og:image or twitter:image meta tag."""
    for prop in ("og:image", "twitter:image", "og:image:secure_url"):
        tag = soup.find("meta", property=prop) or soup.find("meta", attrs={"name": prop})
        if tag and tag.get("content", "").startswith("http"):
            return tag["content"].strip()
    return ""


def _is_blocked(url: str) -> bool:
    for domain in _BLOCKED_DOMAINS:
        if domain in url:
            return True
    return False


def _remove_noise(soup: BeautifulSoup) -> None:
    """Remove script, style, nav, footer, ads in-place."""
    for tag in soup(["script", "style", "nav", "footer", "aside",
                     "header", "form", "iframe", "noscript"]):
        tag.decompose()


def _extract_text(soup: BeautifulSoup) -> str:
    # Strategy 1: <article> tag
    article = soup.find("article")
    if article:
        return _clean(_paragraphs_from(article))

    # Strategy 2: largest <div> block by paragraph count
    best_div = _find_best_div(soup)
    if best_div:
        return _clean(_paragraphs_from(best_div))

    # Strategy 3: all <p> tags on the page
    all_p = " ".join(p.get_text(" ", strip=True) for p in soup.find_all("p"))
    return _clean(all_p)


def _paragraphs_from(element) -> str:
    return " ".join(p.get_text(" ", strip=True) for p in element.find_all("p"))


def _find_best_div(soup: BeautifulSoup):
    """Return the <div> with the most <p> children (article body heuristic)."""
    best, best_count = None, 0
    for div in soup.find_all("div"):
        count = len(div.find_all("p", recursive=False))
        if count > best_count:
            best, best_count = div, count
    return best if best_count >= 3 else None


def _clean(text: str) -> str:
    """Normalise whitespace."""
    return re.sub(r"\s+", " ", text).strip()
