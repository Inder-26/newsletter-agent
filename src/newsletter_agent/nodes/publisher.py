"""
Publisher node — saves the approved newsletter to the output directory.
Writes both HTML and plain-text Markdown variants.
No LLM call — pure file I/O.
"""

from __future__ import annotations

import os
import re
from datetime import datetime
from email.message import EmailMessage

from newsletter_agent.config import OUTPUT_DIR, RECIPIENTS as DEFAULT_RECIPIENTS
from newsletter_agent.logger import get_logger
from newsletter_agent.state import NewsletterState

log = get_logger(__name__)


def publisher_node(state: NewsletterState) -> dict:
    """Write the final newsletter to disk. Returns output_paths list."""
    # Accept whichever is most recent: final_newsletter or last draft
    html = state.get("final_newsletter") or state.get("newsletter_draft") or ""
    subject = state.get("subject_line") or "AI Newsletter"

    if not html:
        log.error("[publisher] No newsletter content to save")
        return {"output_paths": [], "error": "Publisher received empty newsletter"}

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    slug = _slugify(subject)[:60]
    base = os.path.join(OUTPUT_DIR, f"{timestamp}_{slug}")

    paths: list[str] = []

    # ── HTML file ──────────────────────────────────────────────────────────
    html_path = f"{base}.html"
    with open(html_path, "w", encoding="utf-8") as fh:
        fh.write(html)
    paths.append(html_path)
    log.info("[publisher] Saved HTML → %s", html_path)

    # ── Markdown file (stripped HTML) ─────────────────────────────────────
    md_path = f"{base}.md"
    with open(md_path, "w", encoding="utf-8") as fh:
        fh.write(f"# {subject}\n\n")
        fh.write(_html_to_md(html))
    paths.append(md_path)
    log.info("[publisher] Saved Markdown → %s", md_path)

    # ── Simulated email send ───────────────────────────────────────────────
    recipients = state.get("recipients") or DEFAULT_RECIPIENTS
    eml_path = _simulate_send(subject, html, base, recipients)
    paths.append(eml_path)

    log.info("[publisher] Newsletter published to %d files", len(paths))
    return {"output_paths": paths, "final_newsletter": html}


# ── Helpers ─────────────────────────────────────────────────────────────────

def _simulate_send(subject: str, html: str, base_path: str, recipients: list[str]) -> str:
    """
    Simulate sending the newsletter by:
      1. Saving a proper .eml file (RFC 2822 MIME format, openable in any mail client).
      2. Printing a formatted send-summary to the console.
    Returns the path to the saved .eml file.
    """
    # Build a real MIME email so the .eml can be opened in Outlook / Thunderbird
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = "newsletter@ai-agent.io"
    msg["To"] = ", ".join(recipients)
    msg["Date"] = datetime.utcnow().strftime("%a, %d %b %Y %H:%M:%S +0000")
    msg.set_content(
        "Your email client does not support HTML. "
        "Please open the .html file included with this newsletter."
    )
    msg.add_alternative(html, subtype="html")

    eml_path = f"{base_path}.eml"
    with open(eml_path, "w", encoding="utf-8") as fh:
        fh.write(str(msg))
    log.info("[publisher] Saved EML  → %s", eml_path)

    # Console simulation — visible when running headlessly via run_newsletter_agent()
    word_count = len(re.sub(r"<[^>]+>", " ", html).split())
    border = "═" * 62
    print(f"\n╔{border}╗")
    print(f"║{'📧  SIMULATED EMAIL SEND':^62}║")
    print(f"╠{border}╣")
    to_str = ", ".join(recipients)
    print(f"║  To      : {to_str[:50]:<50}  ║")
    print(f"║  From    : newsletter@ai-agent.io{' ' * 27}║")
    print(f"║  Subject : {subject[:50]:<50}  ║")
    print(f"║  Size    : {len(html):,} chars HTML  /  {word_count:,} words{' ' * 14}║")
    print(f"║  Saved   : {eml_path[-54:]:<54}  ║")
    print(f"╚{border}╝\n")

    return eml_path



def _slugify(text: str) -> str:
    """Convert a subject line to a safe filename slug."""
    text = text.lower().strip()
    text = re.sub(r"[^\w\s-]", "", text)
    text = re.sub(r"[\s_-]+", "_", text)
    return text


def _html_to_md(html: str) -> str:
    """Very lightweight HTML → plain text for the .md file."""
    # Remove <style> and <script> blocks
    text = re.sub(r"<(style|script)[^>]*>.*?</\1>", "", html, flags=re.DOTALL | re.IGNORECASE)
    # Replace block tags with newlines
    for tag in ("</h1>", "</h2>", "</h3>", "</p>", "</li>", "<br>", "<br/>", "<br />"):
        text = text.replace(tag, "\n")
    # Remove all remaining tags
    text = re.sub(r"<[^>]+>", "", text)
    # Normalise whitespace
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()
