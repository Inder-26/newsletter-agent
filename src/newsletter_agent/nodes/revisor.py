"""
Revisor node — applies critic + human feedback to produce an improved draft.
Model: QUALITY_MODEL (70B)
"""

from __future__ import annotations

from openai import OpenAI

from newsletter_agent import prompts
from newsletter_agent.config import (
    LLM_MAX_RETRIES,
    LLM_TEMPERATURE_WRITER,
    NODE_MODELS,
    OPENROUTER_API_KEY,
    OPENROUTER_BASE_URL,
)
from newsletter_agent.exceptions import EmptyResponseError, InvalidHTMLError
from newsletter_agent.logger import get_logger, log_llm_call
from newsletter_agent.state import NewsletterState

log = get_logger(__name__)

_client = OpenAI(api_key=OPENROUTER_API_KEY, base_url=OPENROUTER_BASE_URL)
_MODEL  = NODE_MODELS["revisor"]


def revisor_node(state: NewsletterState) -> dict:
    """Revise the newsletter draft using critic and/or human feedback."""
    draft          = state.get("newsletter_draft", "")
    critique       = state.get("critique", "")
    critique_score = state.get("critique_score", 0)
    human_feedback = state.get("human_feedback", "")
    revision_count = state.get("revision_count", 0)

    log.info(
        "[revisor] Revision #%d  score=%d  human_feedback=%r",
        revision_count + 1, critique_score,
        (human_feedback[:80] if human_feedback else "none"),
    )

    human_section = (
        prompts.revisor.HUMAN_SECTION_TEMPLATE.format(human_feedback=human_feedback)
        if human_feedback and human_feedback.lower() not in ("approved", "")
        else ""
    )

    messages = [
        {"role": "system", "content": prompts.revisor.SYSTEM},
        {
            "role": "user",
            "content": prompts.revisor.USER.format(
                score=critique_score,
                critique=critique,
                human_section=human_section,
                newsletter_draft=draft,
            ),
        },
    ]

    for attempt in range(LLM_MAX_RETRIES):
        try:
            resp = _client.chat.completions.create(
                model=_MODEL,
                messages=messages,
                temperature=LLM_TEMPERATURE_WRITER,
            )
            revised = (resp.choices[0].message.content or "").strip()
            if not revised:
                raise EmptyResponseError("Revisor returned empty response")

            usage = resp.usage
            if usage:
                log_llm_call(log, "revisor", _MODEL,
                             usage.prompt_tokens, usage.completion_tokens)

            revised = _strip_fences(revised)

            if len(revised) < 300 or "<html" not in revised.lower():
                if attempt < LLM_MAX_RETRIES - 1:
                    log.warning("[revisor] Invalid HTML on attempt %d, retrying", attempt + 1)
                    continue
                raise InvalidHTMLError(
                    f"Revisor output too short ({len(revised)}) or missing <html> tag"
                )

            log.info("[revisor] Revised draft. Length=%d", len(revised))
            return {
                "newsletter_draft": revised,
                "revision_count": revision_count + 1,
            }

        except (EmptyResponseError, InvalidHTMLError):
            raise
        except Exception as exc:
            log.warning("[revisor] LLM call failed attempt %d: %s", attempt + 1, exc)
            if attempt == LLM_MAX_RETRIES - 1:
                raise

    raise EmptyResponseError("Revisor exhausted retries")


def _strip_fences(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        lines = text.split("\n")
        start = 1
        end = len(lines) - 1 if lines[-1].strip().startswith("```") else len(lines)
        text = "\n".join(lines[start:end]).strip()
    return text
