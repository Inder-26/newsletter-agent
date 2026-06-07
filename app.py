"""
Gradio UI for the Newsletter Agent.
Run: python app.py  →  http://localhost:7860
"""

from __future__ import annotations

import threading
import uuid
from typing import Generator

import gradio as gr

from newsletter_agent.agent import get_compiled_graph
from newsletter_agent.config import RECIPIENTS as DEFAULT_RECIPIENTS
from newsletter_agent.logger import get_logger

log = get_logger(__name__)

_LOG_BUFFER: list[str] = []
_LOG_LOCK = threading.Lock()


def _append_log(msg: str) -> None:
    with _LOG_LOCK:
        _LOG_BUFFER.append(msg)


def _flush_logs() -> str:
    with _LOG_LOCK:
        return "\n".join(_LOG_BUFFER)


def _newsletter_iframe(html: str) -> str:
    """Wrap newsletter HTML in an iframe so its CSS is fully isolated from Gradio."""
    if not html:
        return ""
    safe = html.replace("&", "&amp;").replace('"', "&quot;")
    return (
        f'<iframe srcdoc="{safe}" '
        f'style="width:100%;height:820px;border:none;border-radius:10px;background:#fff;" '
        f'sandbox="allow-same-origin"></iframe>'
    )


def _parse_recipients(raw: str) -> list[str]:
    """Parse comma-separated email string into a clean list."""
    return [r.strip() for r in raw.split(",") if r.strip()]


def run_agent(
    goal: str,
    mode: str,
    recipients_str: str,
    thread_id_state: str,
) -> Generator[tuple, None, None]:
    with _LOG_LOCK:
        _LOG_BUFFER.clear()

    if not goal.strip():
        yield "Please enter a newsletter goal.", "", gr.update(visible=False), None, None, ""
        return

    recipients = _parse_recipients(recipients_str) or DEFAULT_RECIPIENTS

    thread_id = str(uuid.uuid4())
    graph = get_compiled_graph()
    config = {"configurable": {"thread_id": thread_id}}

    initial_state = {
        "goal":             goal.strip(),
        "mode":             mode.lower(),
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
        "recipients":       recipients,
        "output_paths":     [],
        "error":            "",
    }

    _append_log(f"Starting... [thread: {thread_id[:8]}]")
    _append_log(f"Recipients: {', '.join(recipients)}")
    yield _flush_logs(), "", gr.update(visible=False), None, None, thread_id

    try:
        for event in graph.stream(initial_state, config, stream_mode="updates"):
            for node_name, node_output in event.items():
                if node_name == "__interrupt__":
                    _append_log("⏸  Waiting for your review...")
                    yield (
                        _flush_logs(),
                        gr.update(),           # keep current full preview
                        gr.update(visible=True),
                        None, None, thread_id,
                    )
                    return

                if isinstance(node_output, dict) and node_output.get("error"):
                    _append_log(f"⛔  {node_output['error']}")
                    yield _flush_logs(), "", gr.update(visible=False), None, None, thread_id
                    return

                _append_log(f"✓  {node_name}")

                if node_name == "writer":
                    draft = node_output.get("newsletter_draft", "")
                    yield (
                        _flush_logs(),
                        _newsletter_iframe(draft),
                        gr.update(visible=False),
                        None, None, thread_id,
                    )

                elif node_name == "publisher":
                    paths = node_output.get("output_paths") or []
                    html_p = next((p for p in paths if p.endswith(".html")), None)
                    md_p   = next((p for p in paths if p.endswith(".md")), None)
                    final  = node_output.get("final_newsletter", "")
                    _append_log(f"\n📄  Saved → {', '.join(paths)}")
                    _append_log(f"📧  Simulated send → {', '.join(recipients)}")
                    yield (
                        _flush_logs(),
                        _newsletter_iframe(final),
                        gr.update(visible=False),
                        html_p, md_p, thread_id,
                    )

                else:
                    yield _flush_logs(), gr.update(), gr.update(visible=False), None, None, thread_id

    except Exception as exc:
        _append_log(f"❌  Error: {exc}")
        log.exception("Agent run failed")
        yield _flush_logs(), "", gr.update(visible=False), None, None, thread_id


def resume_agent(
    feedback: str,
    thread_id: str,
) -> Generator[tuple, None, None]:
    from langgraph.types import Command

    if not feedback.strip():
        yield "Please enter feedback or type 'approved'.", gr.update(), gr.update(visible=True), None, None, thread_id
        return

    if not thread_id:
        yield "No active run to resume. Generate a newsletter first.", gr.update(), gr.update(visible=False), None, None, thread_id
        return

    graph = get_compiled_graph()
    config = {"configurable": {"thread_id": thread_id}}

    _append_log(f"▶  Resuming with: {feedback[:60]}...")
    yield _flush_logs(), gr.update(), gr.update(visible=False), None, None, thread_id

    try:
        for event in graph.stream(Command(resume=feedback), config, stream_mode="updates"):
            for node_name, node_output in event.items():
                _append_log(f"✓  {node_name}")

                if node_name == "publisher":
                    paths = node_output.get("output_paths") or []
                    html_p = next((p for p in paths if p.endswith(".html")), None)
                    md_p   = next((p for p in paths if p.endswith(".md")), None)
                    final  = node_output.get("final_newsletter", "")
                    _append_log(f"\n📄  Saved → {', '.join(paths)}")
                    yield (
                        _flush_logs(),
                        _newsletter_iframe(final),
                        gr.update(visible=False),
                        html_p, md_p, thread_id,
                    )
                else:
                    yield _flush_logs(), gr.update(), gr.update(visible=False), None, None, thread_id

    except Exception as exc:
        _append_log(f"❌  Error: {exc}")
        log.exception("Agent resume failed")
        yield _flush_logs(), "", gr.update(visible=False), None, None, thread_id


# ── UI ───────────────────────────────────────────────────────────────────────

_CSS = """
#log-box textarea { font-family: 'Courier New', monospace; font-size: 0.82rem; line-height: 1.5; }
#hitl-panel { border: 2px solid #f59e0b; border-radius: 10px; padding: 16px; background: #fffbeb; }
#preview-col { padding-left: 12px; }
.gradio-container { max-width: 1400px !important; }
"""

def build_ui() -> gr.Blocks:
    with gr.Blocks(title="AI Newsletter Agent") as demo:
        thread_id_state = gr.State("")

        # ── Header — white text on blue gradient, visible in any theme ───────
        gr.HTML("""
        <div style="
            background: linear-gradient(135deg, #1e3a8a 0%, #2563eb 100%);
            border-radius: 14px;
            padding: 20px 24px;
            margin-bottom: 16px;
            display: flex;
            align-items: center;
            gap: 16px;
        ">
          <span style="font-size:2.8rem; line-height:1;">📰</span>
          <div>
            <div style="font-size:1.6rem; font-weight:700; color:#ffffff; letter-spacing:-0.3px;">
              AI Newsletter Agent
            </div>
            <div style="color:#bfdbfe; font-size:0.92rem; margin-top:3px;">
              Autonomously researches, summarises &amp; writes your AI news newsletter — powered by LangGraph + OpenRouter
            </div>
          </div>
        </div>
        """)

        with gr.Row(equal_height=False):
            # ── Left panel: controls ───────────────────────────────────────
            with gr.Column(scale=1, min_width=340):
                goal_input = gr.Textbox(
                    label="Newsletter Goal",
                    value="Create a weekly newsletter on latest AI agent news and send it to our subscribers.",
                    lines=3,
                    info="Edit this goal or replace it with any AI/technology topic.",
                )

                mode_radio = gr.Radio(
                    choices=["auto", "human"],
                    value="auto",
                    label="Mode",
                    info="Auto: fully autonomous  |  Human: pause for your review after draft",
                )

                recipients_input = gr.Textbox(
                    label="Send To (comma-separated emails)",
                    placeholder="you@example.com, colleague@company.com",
                    value=", ".join(DEFAULT_RECIPIENTS),
                    lines=2,
                    info="The newsletter .eml file will be addressed to these recipients.",
                )

                run_btn = gr.Button(
                    "▶  Generate Newsletter",
                    variant="primary",
                    size="lg",
                )

                gr.Markdown("---")

                status_log = gr.Textbox(
                    label="Agent Log",
                    lines=16,
                    interactive=False,
                    elem_id="log-box",
                )

                # ── HITL panel (hidden until interrupt) ────────────────────
                with gr.Group(visible=False, elem_id="hitl-panel") as hitl_panel:
                    gr.Markdown("### 👤 Human Review")
                    gr.Markdown(
                        "The draft is shown on the right. "
                        "Type **approved** to publish as-is, or describe what to change."
                    )
                    feedback_input = gr.Textbox(
                        label="Your Feedback",
                        placeholder="approved",
                        lines=3,
                    )
                    resume_btn = gr.Button("▶ Submit & Continue", variant="secondary")

                with gr.Row():
                    html_download = gr.File(label="Download HTML")
                    md_download   = gr.File(label="Download Markdown")

            # ── Right panel: newsletter preview ───────────────────────────
            with gr.Column(scale=2, elem_id="preview-col"):
                gr.Markdown("### Newsletter Preview")
                preview = gr.HTML(
                    value=(
                        '<div style="height:820px;display:flex;align-items:center;'
                        'justify-content:center;background:#f9fafb;border-radius:10px;'
                        'border:2px dashed #d1d5db;color:#9ca3af;font-size:1.1rem;">'
                        '📰 Your newsletter will appear here</div>'
                    )
                )

        _outputs = [status_log, preview, hitl_panel, html_download, md_download, thread_id_state]

        run_btn.click(
            fn=run_agent,
            inputs=[goal_input, mode_radio, recipients_input, thread_id_state],
            outputs=_outputs,
        )

        resume_btn.click(
            fn=resume_agent,
            inputs=[feedback_input, thread_id_state],
            outputs=_outputs,
        )

    return demo


if __name__ == "__main__":
    ui = build_ui()
    ui.launch(
        server_name="0.0.0.0",
        server_port=7860,
        share=False,
        theme=gr.themes.Soft(primary_hue="blue"),
        css=_CSS,
    )
