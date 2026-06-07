"""
Newsletter Agent — LangGraph StateGraph definition.

Graph topology:
  START
    → input_validation          (guardrail)
    → planner                   (FAST_MODEL: generate search queries)
    → researcher                (tools: DDG + GoogleNews + HN + SCMP)
    → scraper                   (fetch full article text)
    → summarizer                (FAST_MODEL: structured summaries)
    → writer                    (QUALITY_MODEL: HTML newsletter draft)
    → [human_checkpoint]        (interrupt() — only in "human" mode)
    → critic                    (QUALITY_MODEL: score + feedback)
    → [revisor]                 (QUALITY_MODEL: revise if score < MIN or human wants changes)
    → output_validation         (guardrail)
    → publisher                 (save HTML + MD to disk)
  END

Conditional edges:
  - after_writer      → human_checkpoint (mode=human) OR critic (mode=auto)
  - after_critic      → revisor (score < MIN_CRITIC_SCORE AND revisions < MAX_REVISIONS)
                      OR publisher (approved)
  - after_human       → revisor (feedback != "approved") OR critic (approved, re-evaluate)
"""

from __future__ import annotations

import uuid

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from newsletter_agent.config import MAX_REVISIONS, MIN_CRITIC_SCORE, RECIPIENTS as DEFAULT_RECIPIENTS
from newsletter_agent.exceptions import InputValidationError
from newsletter_agent.guardrails.input_guard import validate_goal
from newsletter_agent.guardrails.output_guard import validate_newsletter
from newsletter_agent.logger import get_logger
from newsletter_agent.nodes.critic import critic_node
from newsletter_agent.nodes.human_checkpoint import human_checkpoint_node
from newsletter_agent.nodes.planner import planner_node
from newsletter_agent.nodes.publisher import publisher_node
from newsletter_agent.nodes.researcher import researcher_node
from newsletter_agent.nodes.revisor import revisor_node
from newsletter_agent.nodes.scraper_node import scraper_node
from newsletter_agent.nodes.summarizer import summarizer_node
from newsletter_agent.nodes.writer import writer_node
from newsletter_agent.state import NewsletterState

log = get_logger(__name__)


# ── Guardrail wrapper nodes ─────────────────────────────────────────────────

def _input_validation_node(state: NewsletterState) -> dict:
    try:
        clean_goal = validate_goal(state["goal"])
        return {"goal": clean_goal}
    except InputValidationError as exc:
        return {"error": str(exc)}


def _output_validation_node(state: NewsletterState) -> dict:
    html = state.get("newsletter_draft") or ""
    try:
        validated = validate_newsletter(html)
        return {"final_newsletter": validated}
    except Exception as exc:
        log.warning("[output_guard] Validation failed: %s. Proceeding anyway.", exc)
        # Non-fatal — log the issue but still publish what we have
        return {"final_newsletter": html}


# ── Conditional edge functions ──────────────────────────────────────────────

def _route_after_input(state: NewsletterState) -> str:
    """Abort immediately if input validation failed."""
    if state.get("error"):
        return END
    return "planner"


def _route_after_writer(state: NewsletterState) -> str:
    """Go to human checkpoint (human mode) or directly to critic (auto mode)."""
    if state.get("mode") == "human":
        return "human_checkpoint"
    return "critic"


def _route_after_human(state: NewsletterState) -> str:
    """Route based on human feedback."""
    feedback = (state.get("human_feedback") or "").strip().lower()
    if feedback == "approved":
        return "critic"   # approved — still run critic for the score
    return "revisor"      # feedback given — revise first, then critic


def _route_after_critic(state: NewsletterState) -> str:
    """Decide whether to revise or publish."""
    score    = state.get("critique_score", 0)
    revisions = state.get("revision_count", 0)

    if score >= MIN_CRITIC_SCORE:
        log.info("[graph] Score %d >= threshold %d → publishing", score, MIN_CRITIC_SCORE)
        return "output_validation"

    if revisions >= MAX_REVISIONS:
        log.info(
            "[graph] Max revisions (%d) reached with score %d → publishing anyway",
            MAX_REVISIONS, score,
        )
        return "output_validation"

    log.info(
        "[graph] Score %d < threshold %d (revision %d/%d) → revising",
        score, MIN_CRITIC_SCORE, revisions + 1, MAX_REVISIONS,
    )
    return "revisor"


# ── Graph assembly ──────────────────────────────────────────────────────────

def build_graph() -> StateGraph:
    """Construct and compile the newsletter agent StateGraph."""
    builder = StateGraph(NewsletterState)

    # ── Nodes ──────────────────────────────────────────────────────────────
    builder.add_node("input_validation",  _input_validation_node)
    builder.add_node("planner",           planner_node)
    builder.add_node("researcher",        researcher_node)
    builder.add_node("scraper",           scraper_node)
    builder.add_node("summarizer",        summarizer_node)
    builder.add_node("writer",            writer_node)
    builder.add_node("human_checkpoint",  human_checkpoint_node)
    builder.add_node("critic",            critic_node)
    builder.add_node("revisor",           revisor_node)
    builder.add_node("output_validation", _output_validation_node)
    builder.add_node("publisher",         publisher_node)

    # ── Edges ──────────────────────────────────────────────────────────────
    builder.add_edge(START, "input_validation")
    builder.add_conditional_edges("input_validation", _route_after_input,
                                  {"planner": "planner", END: END})

    builder.add_edge("planner",    "researcher")
    builder.add_edge("researcher", "scraper")
    builder.add_edge("scraper",    "summarizer")
    builder.add_edge("summarizer", "writer")

    builder.add_conditional_edges(
        "writer", _route_after_writer,
        {"human_checkpoint": "human_checkpoint", "critic": "critic"},
    )

    builder.add_conditional_edges(
        "human_checkpoint", _route_after_human,
        {"revisor": "revisor", "critic": "critic"},
    )

    builder.add_conditional_edges(
        "critic", _route_after_critic,
        {"revisor": "revisor", "output_validation": "output_validation"},
    )

    builder.add_edge("revisor", "critic")

    builder.add_edge("output_validation", "publisher")
    builder.add_edge("publisher", END)

    return builder


# ── Compiled graph (singleton — must be the same instance for HITL resume) ──

_checkpointer = MemorySaver()
_compiled_graph = None


def get_compiled_graph():
    """
    Return the singleton compiled graph.
    Caching is required: Command(resume=) must target the exact same compiled
    graph instance that issued the interrupt(), otherwise the checkpoint lookup fails.
    """
    global _compiled_graph
    if _compiled_graph is None:
        _compiled_graph = build_graph().compile(checkpointer=_checkpointer)
    return _compiled_graph


def run_newsletter_agent(goal: str, mode: str = "auto", recipients: list[str] | None = None) -> dict:
    """
    Run the full newsletter pipeline in a single blocking call.

    This is the autonomous entrypoint — one function call does the full job:
    plan → research → scrape → summarise → write → critique → revise → publish.

    Args:
        goal: Plain-English newsletter goal, e.g. "Latest AI agent news this week".
        mode: "auto" (fully autonomous) or "human" (pauses for review via app.py).
              For scheduled / headless runs always use "auto".

    Returns:
        Final state dict with keys:
            final_newsletter (str)  — HTML content
            subject_line    (str)  — generated email subject
            output_paths    (list) — paths to saved .html / .md / .eml files
            error           (str)  — non-empty if the run failed
    """
    graph = get_compiled_graph()
    thread_id = str(uuid.uuid4())
    config = {"configurable": {"thread_id": thread_id}}

    initial_state = {
        "goal":             goal.strip(),
        "mode":             mode,
        "search_queries":   [],
        "raw_articles":     [],
        "summaries":        [],
        "newsletter_draft": "",
        "human_feedback":   "",
        "critique":         "",
        "critique_score":   0,
        "revision_count":   0,
        "final_newsletter": "",
        "subject_line":     "",
        "recipients":       recipients or DEFAULT_RECIPIENTS,
        "output_paths":     [],
        "error":            "",
    }

    log.info(
        "[run_newsletter_agent] Starting — goal=%r  mode=%s  thread=%s",
        goal[:60], mode, thread_id[:8],
    )

    result = graph.invoke(initial_state, config)

    if result.get("error"):
        log.error("[run_newsletter_agent] Run failed: %s", result["error"])
    else:
        log.info(
            "[run_newsletter_agent] Done — score=%s  files=%s",
            result.get("critique_score"), result.get("output_paths", []),
        )

    return result
