"""
Summarizer node — calls the LLM once per article to produce structured summaries.
Model: FAST_MODEL (8B)
Articles are summarized in parallel using a thread pool for ~5x speedup.
"""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor, as_completed

from openai import OpenAI

from newsletter_agent import prompts
from newsletter_agent.config import (
    LLM_MAX_RETRIES,
    LLM_TEMPERATURE,
    MAX_ARTICLE_CHARS,
    NODE_MODELS,
    OPENROUTER_API_KEY,
    OPENROUTER_BASE_URL,
)
from newsletter_agent.exceptions import InsufficientArticlesError, JSONParseError
from newsletter_agent.logger import get_logger, log_llm_call
from newsletter_agent.state import ArticleRaw, ArticleSummary, NewsletterState

log = get_logger(__name__)

_MODEL = NODE_MODELS["summarizer"]

# Thread pool: 5 concurrent LLM calls — enough to saturate Groq without hitting rate limits
_MAX_WORKERS = 5


def summarizer_node(state: NewsletterState) -> dict:
    """Summarize each raw article into a structured ArticleSummary (parallel)."""
    raw_articles: list[ArticleRaw] = state.get("raw_articles") or []
    summaries: list[ArticleSummary] = []

    log.info("[summarizer] Summarizing %d articles with %d workers", len(raw_articles), _MAX_WORKERS)

    with ThreadPoolExecutor(max_workers=_MAX_WORKERS) as pool:
        future_to_article = {
            pool.submit(_summarize_one, article): article
            for article in raw_articles
        }
        for future in as_completed(future_to_article):
            article = future_to_article[future]
            try:
                result = future.result()
                if result:
                    summaries.append(result)
                    log.info("[summarizer] ✓ %s", article["title"][:70])
            except Exception as exc:
                log.warning("[summarizer] Failed for %s: %s", article["url"], exc)

    if len(summaries) < 5:
        raise InsufficientArticlesError(
            f"Only {len(summaries)} summaries produced; need at least 5"
        )

    log.info("[summarizer] Produced %d summaries", len(summaries))
    return {"summaries": summaries}


def _summarize_one(article: ArticleRaw) -> ArticleSummary | None:
    text = (article["full_text"] or article["snippet"])[:MAX_ARTICLE_CHARS]
    if not text.strip():
        log.warning("[summarizer] Skipping empty article: %s", article["url"])
        return None

    # Each thread creates its own client (OpenAI client is not thread-safe for shared state)
    client = OpenAI(api_key=OPENROUTER_API_KEY, base_url=OPENROUTER_BASE_URL)

    messages = [
        {"role": "system", "content": prompts.summarizer.SYSTEM},
        {
            "role": "user",
            "content": prompts.summarizer.USER.format(
                title=article["title"],
                source=article["source"],
                url=article["url"],
                text=text,
            ),
        },
    ]

    for attempt in range(LLM_MAX_RETRIES):
        try:
            resp = client.chat.completions.create(
                model=_MODEL,
                messages=messages,
                temperature=LLM_TEMPERATURE,
            )
            raw = (resp.choices[0].message.content or "").strip()
            if not raw:
                continue

            usage = resp.usage
            if usage:
                log_llm_call(log, "summarizer", _MODEL,
                             usage.prompt_tokens, usage.completion_tokens)

            return _parse_summary(raw, article)

        except JSONParseError as exc:
            log.warning("[summarizer] JSON parse failed attempt %d: %s", attempt + 1, exc)
            if attempt == LLM_MAX_RETRIES - 1:
                return None
        except Exception as exc:
            log.warning("[summarizer] LLM call failed attempt %d: %s", attempt + 1, exc)
            if attempt == LLM_MAX_RETRIES - 1:
                return None

    return None


def _parse_summary(raw: str, article: ArticleRaw) -> ArticleSummary:
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        lines = cleaned.split("\n")
        cleaned = "\n".join(lines[1:-1]) if len(lines) > 2 else cleaned

    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise JSONParseError(f"Summarizer JSON decode error: {exc}") from exc

    return ArticleSummary(
        title=data.get("title") or article["title"],
        url=data.get("url") or article["url"],
        source=data.get("source") or article["source"],
        image_url=article.get("image_url", ""),
        at_a_glance=data.get("at_a_glance", ""),
        details=data.get("details") or [],
        why_it_matters=data.get("why_it_matters", ""),
    )
