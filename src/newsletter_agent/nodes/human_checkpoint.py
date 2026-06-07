"""
Human-in-the-Loop checkpoint node.
Uses LangGraph's interrupt() to pause execution and wait for human input.
Only executed when state["mode"] == "human".

Flow:
  1. Pause graph via interrupt(draft_preview)
  2. Gradio UI shows the draft and feedback input to the user
  3. User submits feedback → Command(resume=feedback_text) resumes the graph
  4. This node stores the feedback in state["human_feedback"]
"""

from __future__ import annotations

from langgraph.types import interrupt

from newsletter_agent.logger import get_logger
from newsletter_agent.state import NewsletterState

log = get_logger(__name__)


def human_checkpoint_node(state: NewsletterState) -> dict:
    """
    Pause for human review. Returns {"human_feedback": <user input>}.
    In auto mode this node is skipped entirely by the conditional edge.
    """
    draft = state.get("newsletter_draft", "")
    log.info("[human_checkpoint] Pausing for human review (draft length=%d)", len(draft))

    # interrupt() serialises its argument as the interrupt value that the
    # Gradio UI reads from graph.get_state().tasks[0].interrupts[0].value
    human_feedback: str = interrupt(
        {
            "type":    "human_review",
            "preview": draft[:2000],   # first 2000 chars for UI preview
            "message": (
                "Review the newsletter draft. "
                "Type 'approved' to accept, or paste your feedback to request changes."
            ),
        }
    )

    log.info("[human_checkpoint] Received feedback: %r", human_feedback[:80])
    return {"human_feedback": human_feedback}
