"""
Logging setup for the Newsletter Agent.

Usage:
    from newsletter_agent.logger import get_logger
    log = get_logger(__name__)
    log.info("Starting planner node")

Outputs:
  - Colored console: level + message
  - Daily rotating file: full structured lines, kept LOG_KEEP_DAYS days
  - Cost helper: estimate_cost(model, input_tokens, output_tokens) → str
"""

from __future__ import annotations

import logging
import os
from logging.handlers import TimedRotatingFileHandler
import colorlog

from newsletter_agent.config import LOG_DIR, LOG_KEEP_DAYS, LOG_LEVEL, PRICING

# ── Shared formatter strings ────────────────────────────────────────────────

_CONSOLE_FMT = "%(log_color)s%(levelname)-8s%(reset)s %(blue)s%(name)s%(reset)s  %(message)s"

_FILE_FMT = "%(asctime)s  %(levelname)-8s  %(name)s  %(message)s"
_DATE_FMT = "%Y-%m-%d %H:%M:%S"

_LOG_COLORS = {
    "DEBUG":    "cyan",
    "INFO":     "green",
    "WARNING":  "yellow",
    "ERROR":    "red",
    "CRITICAL": "bold_red",
}

# ── Module-level state ──────────────────────────────────────────────────────

_configured: bool = False


def _configure_root() -> None:
    """Configure root logger once per process."""
    global _configured
    if _configured:
        return
    _configured = True

    root = logging.getLogger()
    root.setLevel(LOG_LEVEL)

    # ── Console handler (colored) ──────────────────────────────────────────
    console = colorlog.StreamHandler()
    console.setLevel(LOG_LEVEL)
    console.setFormatter(
        colorlog.ColoredFormatter(
            _CONSOLE_FMT,
            datefmt=_DATE_FMT,
            log_colors=_LOG_COLORS,
            reset=True,
            style="%",
        )
    )
    root.addHandler(console)

    # ── File handler (daily rotating) ─────────────────────────────────────
    os.makedirs(LOG_DIR, exist_ok=True)
    log_path = os.path.join(LOG_DIR, "newsletter_agent.log")

    file_handler = TimedRotatingFileHandler(
        filename=log_path,
        when="midnight",
        interval=1,
        backupCount=LOG_KEEP_DAYS,
        encoding="utf-8",
        utc=True,
    )
    file_handler.setLevel(logging.DEBUG)   # always capture everything to file
    file_handler.setFormatter(
        logging.Formatter(fmt=_FILE_FMT, datefmt=_DATE_FMT)
    )
    file_handler.suffix = "%Y-%m-%d"       # rotated file: newsletter_agent.log.2025-06-01
    root.addHandler(file_handler)

    # Silence noisy third-party loggers
    for noisy in ("httpx", "httpcore", "urllib3", "duckduckgo_search"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def get_logger(name: str) -> logging.Logger:
    """Return a named logger, configuring the root logger on first call."""
    _configure_root()
    return logging.getLogger(name)


# ── Cost estimation helper ──────────────────────────────────────────────────

def estimate_cost(model: str, input_tokens: int, output_tokens: int) -> str:
    """
    Return a human-readable cost string for a single LLM call.
    Uses per-million-token prices from config.PRICING.
    Falls back gracefully if the model is not in the pricing table.
    """
    prices = PRICING.get(model)
    if not prices:
        return f"[cost unknown — model '{model}' not in PRICING]"

    cost = (input_tokens / 1_000_000 * prices["input"]) + (
        output_tokens / 1_000_000 * prices["output"]
    )
    return (
        f"~${cost:.6f}  "
        f"({input_tokens:,} in @ ${prices['input']}/M  |  "
        f"{output_tokens:,} out @ ${prices['output']}/M)"
    )


def log_llm_call(
    logger: logging.Logger,
    node: str,
    model: str,
    input_tokens: int,
    output_tokens: int,
) -> None:
    """Log a single LLM call with token counts and estimated cost at DEBUG level."""
    cost_str = estimate_cost(model, input_tokens, output_tokens)
    logger.debug(
        "[%s] LLM call — model=%s  tokens=%d in / %d out  cost=%s",
        node,
        model,
        input_tokens,
        output_tokens,
        cost_str,
    )
