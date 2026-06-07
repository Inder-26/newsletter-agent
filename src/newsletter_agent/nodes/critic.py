"""
Critic node — scores the newsletter draft 1-10 and writes specific feedback.
Model: QUALITY_MODEL (70B)
"""

from __future__ import annotations

import json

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
_MODEL  = NODE_MODELS["critic"]


def critic_node(state: NewsletterState) -> dict:
    """Score the newsletter draft and produce written feedback."""
    draft = state.get("newsletter_draft") or state.get("final_newsletter") or ""
    if not draft:
        raise EmptyResponseError("Critic node received empty newsletter draft")

    log.info("[critic] Evaluating draft (length=%d chars)", len(draft))

    messages = [
        {"role": "system", "content": prompts.critic.SYSTEM},
        {"role": "user",   "content": prompts.critic.USER.format(newsletter_draft=draft)},
    ]

    for attempt in range(LLM_MAX_RETRIES):
        try:
            resp = _client.chat.completions.create(
                model=_MODEL,
                messages=messages,
                temperature=LLM_TEMPERATURE,
            )
            raw = (resp.choices[0].message.content or "").strip()
            if not raw:
                raise EmptyResponseError("Critic returned empty response")

            usage = resp.usage
            if usage:
                log_llm_call(log, "critic", _MODEL,
                             usage.prompt_tokens, usage.completion_tokens)

            score, feedback = _parse_critique(raw)
            log.info("[critic] Score: %d/10  Feedback: %s", score, feedback[:120])
            return {"critique_score": score, "critique": feedback}

        except JSONParseError as exc:
            log.warning("[critic] JSON parse failed attempt %d: %s", attempt + 1, exc)
            if attempt == LLM_MAX_RETRIES - 1:
                raise
        except EmptyResponseError:
            raise
        except Exception as exc:
            log.warning("[critic] LLM call failed attempt %d: %s", attempt + 1, exc)
            if attempt == LLM_MAX_RETRIES - 1:
                raise

    raise EmptyResponseError("Critic exhausted retries")


def _parse_critique(raw: str) -> tuple[int, str]:
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        lines = cleaned.split("\n")
        start = 1
        end = len(lines) - 1 if lines[-1].strip().startswith("```") else len(lines)
        cleaned = "\n".join(lines[start:end]).strip() if len(lines) > 2 else cleaned

    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise JSONParseError(f"Critic JSON decode error: {exc}") from exc

    score    = int(data.get("score", 0))
    feedback = str(data.get("feedback", "")).strip()

    if not (1 <= score <= 10):
        raise JSONParseError(f"Critic score out of range: {score}")

    return score, feedback
