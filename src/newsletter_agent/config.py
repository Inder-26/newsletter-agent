"""
Central configuration — all constants, model assignments, and env loading.
Import this module everywhere instead of reading os.environ directly.
"""

from __future__ import annotations

import os
from dotenv import load_dotenv

load_dotenv()


# ── API ────────────────────────────────────────────────────────────────────
OPENROUTER_API_KEY: str = os.environ["OPENROUTER_API_KEY"]
OPENROUTER_BASE_URL: str = "https://openrouter.ai/api/v1"

# ── Models ─────────────────────────────────────────────────────────────────
# Both default to the 8B model for speed. Override via .env if you want
# higher quality at the cost of ~3-4x longer generation time:
#   WRITER_MODEL=meta-llama/llama-3.3-70b-instruct
FAST_MODEL: str = os.getenv(
    "FAST_MODEL",
    "meta-llama/llama-3.1-8b-instruct",   # planner, summarizer — ~750 tps on Groq
)
QUALITY_MODEL: str = os.getenv(
    "QUALITY_MODEL",
    "meta-llama/llama-3.1-8b-instruct",   # critic, revisor — fast enough for JSON output
)
WRITER_MODEL: str = os.getenv(
    "WRITER_MODEL",
    "meta-llama/llama-3.1-8b-instruct",   # writer — 8B ~15-20s vs 70B ~3-4min
)

# Per-node model assignment — swap any node to a different model here
NODE_MODELS: dict[str, str] = {
    "planner":    FAST_MODEL,
    "summarizer": FAST_MODEL,
    "writer":     WRITER_MODEL,
    "critic":     QUALITY_MODEL,
    "revisor":    QUALITY_MODEL,
}

# ── Research limits ────────────────────────────────────────────────────────
MAX_ARTICLES: int = int(os.getenv("MAX_ARTICLES", "7"))   # 7 → faster writer output
RESULTS_PER_TOOL: int = 3          # results fetched per search tool per query
MAX_ARTICLE_CHARS: int = 8_000     # truncate scraped full text to this length

# ── Newsletter quality ─────────────────────────────────────────────────────
MIN_STORIES: int = 5               # minimum story cards in output
MAX_REVISIONS: int = int(os.getenv("MAX_REVISIONS", "2"))
MIN_CRITIC_SCORE: int = int(os.getenv("MIN_SCORE", "7"))

# ── LLM call settings ──────────────────────────────────────────────────────
LLM_TEMPERATURE: float = 0.3       # low for factual summarization
LLM_TEMPERATURE_WRITER: float = 0.6
LLM_MAX_RETRIES: int = 2

# ── Logging ────────────────────────────────────────────────────────────────
LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO").upper()
LOG_DIR: str = "logs"
LOG_KEEP_DAYS: int = 7

# ── Output ─────────────────────────────────────────────────────────────────
OUTPUT_DIR: str = "output"

# ── Email recipients ────────────────────────────────────────────────────────
# Add comma-separated addresses in .env:  RECIPIENTS=a@x.com,b@y.com
_raw_recipients = os.getenv("RECIPIENTS", "subscribers@example.com")
RECIPIENTS: list[str] = [r.strip() for r in _raw_recipients.split(",") if r.strip()]

# ── Pricing (USD per million tokens) — for cost estimation logging ─────────
_70B = "meta-llama/llama-3.3-70b-instruct"
PRICING: dict[str, dict[str, float]] = {
    "meta-llama/llama-3.1-8b-instruct":  {"input": 0.05, "output": 0.08},
    _70B:                                 {"input": 0.59, "output": 0.79},
    # add other models here if you override via .env
}
