"""
Writer node — generates the full HTML newsletter from story summaries.
Model: QUALITY_MODEL (70B)
"""

from __future__ import annotations

import json
import re
from datetime import date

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
_MODEL  = NODE_MODELS["writer"]

_MIN_HTML_LEN = 500   # sanity check — real newsletter will be much longer


def writer_node(state: NewsletterState) -> dict:
    """Generate the HTML newsletter draft from summaries."""
    summaries   = state.get("summaries") or []
    goal        = state.get("goal", "Latest AI news")
    today       = date.today().strftime("%B %d, %Y")

    log.info("[writer] Writing newsletter from %d summaries", len(summaries))

    messages = [
        {"role": "system", "content": prompts.writer.SYSTEM},
        {
            "role": "user",
            "content": prompts.writer.USER.format(
                today=today,
                goal=goal,
                n_stories=len(summaries),
                summaries_json=json.dumps(summaries, indent=2),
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
            html = (resp.choices[0].message.content or "").strip()
            if not html:
                raise EmptyResponseError("Writer returned empty response")

            usage = resp.usage
            if usage:
                log_llm_call(log, "writer", _MODEL,
                             usage.prompt_tokens, usage.completion_tokens)

            html = _strip_fences(html)

            if len(html) < _MIN_HTML_LEN or "<html" not in html.lower():
                if attempt < LLM_MAX_RETRIES - 1:
                    log.warning("[writer] Invalid HTML on attempt %d, retrying", attempt + 1)
                    continue
                raise InvalidHTMLError(
                    f"Writer output too short ({len(html)} chars) or missing <html> tag"
                )

            subject = _extract_subject(html)
            log.info("[writer] Draft written. Length=%d. Subject=%r", len(html), subject)
            return {"newsletter_draft": html, "subject_line": subject}

        except (EmptyResponseError, InvalidHTMLError):
            raise
        except Exception as exc:
            log.warning("[writer] LLM call failed attempt %d: %s", attempt + 1, exc)
            if attempt == LLM_MAX_RETRIES - 1:
                raise

    raise EmptyResponseError("Writer exhausted retries without producing output")


def _strip_fences(text: str) -> str:
    """Remove markdown code fences (```html ... ```) that 8B models often add."""
    text = text.strip()
    if text.startswith("```"):
        lines = text.split("\n")
        # Drop first line (```html or ```) and last line if it's a closing fence
        start = 1
        end = len(lines) - 1 if lines[-1].strip().startswith("```") else len(lines)
        text = "\n".join(lines[start:end]).strip()
    return text


def _extract_subject(html: str) -> str:
    """Extract the subject line from the first HTML comment, if present."""
    match = re.search(r"<!--\s*SUBJECT:\s*(.+?)\s*-->", html, re.IGNORECASE)
    return match.group(1).strip() if match else "Your AI Newsletter"
