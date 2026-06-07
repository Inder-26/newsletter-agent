"""
Output guardrail — validates the final newsletter HTML before publishing.
Raises GuardrailViolationError subclasses on failure.
"""

from __future__ import annotations

import re

from bs4 import BeautifulSoup

from newsletter_agent.config import MIN_STORIES
from newsletter_agent.exceptions import InvalidHTMLError, MissingFieldsError
from newsletter_agent.logger import get_logger

log = get_logger(__name__)

_MIN_HTML_LEN   = 1_000   # chars — rough lower bound for a real newsletter
_REQUIRED_TAGS  = {"html", "head", "body"}
_PLACEHOLDER_RE = re.compile(
    r"\[INSERT|lorem ipsum|placeholder|TODO|FIXME", re.IGNORECASE
)


def validate_newsletter(html: str) -> str:
    """
    Validate the newsletter HTML before saving to disk.
    Returns the html unchanged on success.
    Raises InvalidHTMLError or MissingFieldsError on failure.
    """
    if not html or not html.strip():
        raise InvalidHTMLError("Newsletter is empty")

    if len(html) < _MIN_HTML_LEN:
        raise InvalidHTMLError(
            f"Newsletter too short ({len(html)} chars). Expected at least {_MIN_HTML_LEN}."
        )

    # ── Parse HTML ────────────────────────────────────────────────────────
    try:
        soup = BeautifulSoup(html, "lxml")
    except Exception as exc:
        raise InvalidHTMLError(f"HTML failed to parse: {exc}") from exc

    # ── Required structural tags ──────────────────────────────────────────
    tag_names = {t.name for t in soup.find_all(True)}
    missing = _REQUIRED_TAGS - tag_names
    if missing:
        raise InvalidHTMLError(f"Newsletter HTML is missing required tags: {missing}")

    # ── Placeholder text ──────────────────────────────────────────────────
    full_text = soup.get_text()
    if _PLACEHOLDER_RE.search(full_text):
        raise MissingFieldsError(
            "Newsletter contains placeholder text — writer did not fill in all sections"
        )

    # ── Minimum story count heuristic ─────────────────────────────────────
    # Count <article>, <section> or <div class~="card|story|item"> blocks
    story_count = _count_stories(soup)
    if story_count < MIN_STORIES:
        raise MissingFieldsError(
            f"Newsletter has only {story_count} story blocks; need at least {MIN_STORIES}"
        )

    # ── Subject line present ──────────────────────────────────────────────
    if "SUBJECT:" not in html[:300].upper():
        log.warning("[output_guard] No SUBJECT comment found in newsletter header")

    log.debug(
        "[output_guard] Newsletter passed validation. Length=%d, stories~=%d",
        len(html), story_count,
    )
    return html


def _count_stories(soup: BeautifulSoup) -> int:
    """Heuristic: count likely story containers in the HTML."""
    count = len(soup.find_all("article"))
    if count >= MIN_STORIES:
        return count

    # Fallback: count <div> or <section> with class names suggesting story cards
    card_keywords = re.compile(r"\b(card|story|item|entry|post|article)\b", re.IGNORECASE)
    for tag in soup.find_all(["div", "section"]):
        cls = " ".join(tag.get("class") or [])
        if card_keywords.search(cls):
            count += 1

    # Last fallback: count <h2>/<h3> headings (each = one story card)
    if count < MIN_STORIES:
        count = max(count, len(soup.find_all(["h2", "h3"])))

    return count
