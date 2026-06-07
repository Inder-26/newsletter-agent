"""
Input guardrail — validates the user's goal before the graph starts.
Raises InputValidationError with a user-friendly message on failure.
"""

from __future__ import annotations

import re

from newsletter_agent.exceptions import InputValidationError
from newsletter_agent.logger import get_logger

log = get_logger(__name__)

_MIN_LEN = 10
_MAX_LEN = 500

# Patterns that indicate the user is trying to misuse the agent
_INJECTION_PATTERNS = [
    r"ignore (all |previous )?instructions",
    r"you are now",
    r"disregard (your |the )?",
    r"jailbreak",
    r"system prompt",
    r"<script",
]

# The goal must be related to news/AI/tech topics — simple keyword check
_TOPIC_KEYWORDS = {
    "ai", "artificial intelligence", "machine learning", "llm", "news",
    "tech", "technology", "research", "agent", "model", "openai", "google",
    "newsletter", "weekly", "update", "latest", "new", "recent",
}


def validate_goal(goal: str) -> str:
    """
    Validate and sanitize the newsletter goal string.
    Returns the cleaned goal on success, raises InputValidationError on failure.
    """
    if not isinstance(goal, str):
        raise InputValidationError("Goal must be a string")

    goal = goal.strip()

    if len(goal) < _MIN_LEN:
        raise InputValidationError(
            f"Goal is too short ({len(goal)} chars). "
            "Please describe the newsletter topic in at least 10 characters."
        )

    if len(goal) > _MAX_LEN:
        raise InputValidationError(
            f"Goal is too long ({len(goal)} chars). Please keep it under {_MAX_LEN} characters."
        )

    lower = goal.lower()

    for pattern in _INJECTION_PATTERNS:
        if re.search(pattern, lower):
            raise InputValidationError(
                "Goal contains disallowed content. Please describe the newsletter topic plainly."
            )

    if not any(kw in lower for kw in _TOPIC_KEYWORDS):
        raise InputValidationError(
            "This agent generates AI/technology newsletters only. "
            "Please enter a topic related to AI, machine learning, or technology news. "
            f"Your input '{goal[:60]}' doesn't appear to be about those topics."
        )

    log.debug("[input_guard] Goal validated: %r", goal)
    return goal
