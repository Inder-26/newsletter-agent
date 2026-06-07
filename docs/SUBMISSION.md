# AI Newsletter Agent — Submission Notes

## What Was Built

A fully autonomous AI agent that takes a plain-English goal and produces a complete, publication-ready newsletter with zero manual steps.

**Single entry point:**
```python
from newsletter_agent.agent import run_newsletter_agent
result = run_newsletter_agent("Latest AI agent news this week")
```

---

## How the Pipeline Works

```
User Goal
    ↓
Input Validation  — blocks off-topic inputs (non-AI goals)
    ↓
Planner           — LLM generates 5 diverse search queries
    ↓
Researcher        — runs 4 search tools in sequence, deduplicates by URL
    ↓
Scraper           — fetches full article text + og:image from each URL
    ↓
Summarizer        — 7 parallel LLM calls, each returns structured JSON
    ↓
Writer            — single LLM call: all summaries → complete HTML newsletter
    ↓
[Human Checkpoint]— optional: interrupt() pauses graph, waits for feedback
    ↓
Critic            — LLM scores the newsletter 1–10, gives written feedback
    ↓
[Revisor loop]    — if score < 7 and revisions < 2: LLM rewrites the draft
    ↓
Output Validation — checks story count, looks for placeholder text
    ↓
Publisher         — saves .html, .md, .eml; prints simulated email send
```

---

## Key Design Decisions

### Why LangGraph?

A plain sequential function chain cannot handle Human-in-the-Loop. LangGraph's `interrupt()` + `MemorySaver` checkpointer pauses execution mid-graph, serialises the full state, and resumes exactly where it stopped when the user provides feedback — all without any external queue or database.

### Why a critic + revisor loop instead of one pass?

Self-reflection is a core requirement. The critic evaluates the output against quality criteria (coverage, specificity, formatting, actionability) and gives a structured score. The revisor uses that feedback to rewrite. This is the same pattern used in RLHF — a reward signal driving iterative improvement.

### Why parallel summariser?

Each article summary is an independent LLM call. Running 7 sequentially would take ~28 seconds. `ThreadPoolExecutor` with 5 workers reduces this to ~8 seconds. Each thread creates its own `openai.OpenAI` client (the `httpx.Client` inside it is not thread-safe for shared instances).

### Why `timelimit='w'` + date filters?

The assignment asks for "this week's" news. Without date filtering, DuckDuckGo returns evergreen articles (popular but old). The three-layer approach ensures freshness:
1. DuckDuckGo: `timelimit='w'` (native 7-day filter)
2. Google News RSS: `published_parsed` timestamp check against a 7-day cutoff
3. HackerNews: `numericFilters=created_at_i>TIMESTAMP` in the Algolia API call

### Why `srcdoc` iframe for newsletter preview?

Gradio renders `gr.HTML()` inline in the page DOM. Its dark theme CSS (`color: var(--body-text-color)`) overwrites the newsletter's inline styles, making all text invisible. An `<iframe srcdoc="...">` creates a completely isolated rendering context — the newsletter's own CSS applies without interference.

---

## Tools Used

| Tool | Purpose | Date filter |
|---|---|---|
| DuckDuckGo (`ddgs`) | General web search | `timelimit='w'` |
| Google News RSS (`feedparser`) | News-specific results | `published_parsed` ≤ 7 days |
| HackerNews Algolia API (`httpx`) | Tech community signal | `created_at_i > week_ago` |
| SCMP AI section (`httpx` + `bs4`) | Asia/enterprise AI news | Page-level recency |
| Article scraper (`httpx` + `bs4`) | Full text + og:image | — |

---

## HITL Flow

```
mode = "human"
    → Writer completes draft
    → human_checkpoint_node calls interrupt(payload)
    → LangGraph raises GraphInterrupt, saves state to MemorySaver
    → Gradio UI shows the draft + feedback input panel
    → User types "approved" or their feedback
    → resume_agent() calls graph.stream(Command(resume=feedback))
    → LangGraph re-enters human_checkpoint_node, interrupt() now returns feedback
    → Graph routes: "approved" → Critic | feedback → Revisor
    → Pipeline continues to publisher
```

The compiled graph **must be a singleton** — `Command(resume=)` looks up the checkpoint by `thread_id` in the `MemorySaver` attached to the compiled graph object. Two different compiled graph instances would not share checkpoints.

---

## Running the Project

```bash
# Prerequisites: Python 3.10+, uv package manager
git clone <repo_url>
cd newsletter-agent
uv venv && uv pip install -e .

# Add OpenRouter API key to .env
echo "OPENROUTER_API_KEY=sk-or-..." > .env

# Launch Gradio UI
python app.py          # → http://localhost:7860

# Or run headlessly
python scheduler.py --now
```

---

## File Outputs

Each run creates three files in `output/`:

- **`.html`** — complete newsletter, ready to open in a browser
- **`.md`** — stripped plain-text version
- **`.eml`** — RFC 2822 MIME email file (open in Outlook / Thunderbird to preview as a real email)

The `.eml` file is the "simulated send" — it has proper `To:`, `From:`, `Subject:` headers and the full HTML body. Actual SMTP delivery would be a 10-line change using Python's built-in `smtplib`.
