"""
Planner node — generates search queries from the user's goal.
Model: FAST_MODEL (8B)
"""

from __future__ import annotations

import json
from datetime import date

from openai import OpenAI

from newsletter_agent import prompts
from newsletter_agent.config import (
    LLM_MAX_RETRIES,
    LLM_TEMPERATURE,
    NODE_MODELS,
    OPENROUTER_API_KEY,
    OPENROUTER_BASE_URL,
)
from newsletter_agent.exceptions import EmptyResponseError, JSONParseError
from newsletter_agent.logger import get_logger, log_llm_call
from newsletter_agent.state import NewsletterState

log = get_logger(__name__)

_client = OpenAI(api_key=OPENROUTER_API_KEY, base_url=OPENROUTER_BASE_URL)
_MODEL  = NODE_MODELS["planner"]


def planner_node(state: NewsletterState) -> dict:
    """Generate 5 search queries for the newsletter goal."""
    goal       = state["goal"]
    today      = date.today().strftime("%B %d, %Y")
    month_year = date.today().strftime("%B %Y")
    log.info("[planner] Generating search queries for goal: %r", goal)

    messages = [
        {"role": "system", "content": prompts.planner.SYSTEM},
        {
            "role": "user",
            "content": prompts.planner.USER.format(
                goal=goal, today=today, month_year=month_year
            ),
        },
    ]

    raw = _call_llm(messages)

    try:
        queries: list[str] = json.loads(raw)
        if not isinstance(queries, list) or not queries:
            raise ValueError("Expected non-empty list")
        # Ensure all items are strings
        queries = [str(q).strip() for q in queries if str(q).strip()]
    except (json.JSONDecodeError, ValueError) as exc:
        log.warning("[planner] JSON parse failed, retrying with stricter prompt: %s", exc)
        raw = _call_llm(messages + [{"role": "assistant", "content": raw},
                                     {"role": "user", "content":
                                      "Return ONLY a JSON array of 5 strings. Nothing else."}])
        try:
            queries = json.loads(raw)
        except json.JSONDecodeError as exc2:
            raise JSONParseError(f"Planner failed to produce valid JSON: {exc2}") from exc2

    log.info("[planner] Generated %d queries: %s", len(queries), queries)
    return {"search_queries": queries}


def _call_llm(messages: list[dict]) -> str:
    for try_num in range(LLM_MAX_RETRIES):
        try:
            resp = _client.chat.completions.create(
                model=_MODEL,
                messages=messages,
                temperature=LLM_TEMPERATURE,
            )
            content = (resp.choices[0].message.content or "").strip()
            if not content:
                raise EmptyResponseError("Planner LLM returned empty response")

            usage = resp.usage
            if usage:
                log_llm_call(log, "planner", _MODEL,
                             usage.prompt_tokens, usage.completion_tokens)
            return content

        except EmptyResponseError:
            raise
        except Exception as exc:
            log.warning("[planner] LLM call attempt %d/%d failed: %s",
                        try_num + 1, LLM_MAX_RETRIES, exc)
            if try_num == LLM_MAX_RETRIES - 1:
                raise

    raise EmptyResponseError("Planner exhausted retries")
