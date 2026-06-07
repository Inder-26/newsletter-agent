"""
Custom exception hierarchy for the Newsletter Agent.
All agent errors inherit from NewsletterAgentError so callers
can catch the base class and handle generically if needed.
"""


class NewsletterAgentError(Exception):
    """Base exception — all agent errors inherit from this."""


# ── Input validation ────────────────────────────────────────────────────────

class InputValidationError(NewsletterAgentError):
    """Goal input failed validation before the graph starts."""


# ── Search / research ───────────────────────────────────────────────────────

class SearchToolError(NewsletterAgentError):
    """
    All search tools failed for a query.
    Raised only when every fallback (DuckDuckGo → GoogleNews → HackerNews → SCMP)
    is exhausted. A single tool failure is logged as WARNING and retried.
    """


class ScrapingError(NewsletterAgentError):
    """
    Single article scrape failed (timeout, 403, parse error).
    NON-FATAL by default — the node logs a warning, skips this article,
    and continues with the rest. Only raise if you want to surface it.
    """


# ── LLM responses ──────────────────────────────────────────────────────────

class LLMResponseError(NewsletterAgentError):
    """LLM API call failed or returned an unusable response."""


class JSONParseError(LLMResponseError):
    """
    LLM returned invalid JSON when structured JSON was expected.
    Node will retry once with a stricter prompt before raising.
    """


class EmptyResponseError(LLMResponseError):
    """LLM returned an empty or whitespace-only response."""


# ── Output quality / guardrails ─────────────────────────────────────────────

class GuardrailViolationError(NewsletterAgentError):
    """Output failed post-generation validation."""


class InsufficientArticlesError(GuardrailViolationError):
    """Fewer than MIN_ARTICLES_REQUIRED articles were found or summarized."""


class InvalidHTMLError(GuardrailViolationError):
    """Writer produced unparseable or too-short HTML."""


class MissingFieldsError(GuardrailViolationError):
    """A required field (title, why_it_matters, etc.) is absent from output."""


# ── Graph execution ─────────────────────────────────────────────────────────

class GraphExecutionError(NewsletterAgentError):
    """LangGraph state machine hit an unrecoverable error."""
