# AI Newsletter Agent

> An autonomous AI agent that researches, summarises, critiques, and publishes a weekly newsletter — powered by **LangGraph** + **OpenRouter**.

![Architecture](images/architecture.png)

---

## What it does

One function call (or one button click) kicks off a fully autonomous pipeline:

1. **Plans** — generates 5 targeted search queries from your goal
2. **Researches** — queries 4 live news sources (DuckDuckGo, Google News RSS, HackerNews, SCMP), date-filtered to the last 7 days
3. **Scrapes** — fetches full article text and og:image from each URL
4. **Summarises** — structures each article in parallel (7 concurrent LLM calls)
5. **Writes** — generates a complete, styled HTML newsletter
6. **Critiques** — scores the draft 1-10 with structured feedback
7. **Revises** — rewrites if score < 7 (up to 2 rounds)
8. **Publishes** — saves `.html`, `.md`, and `.eml` files; prints a simulated email send

---

## Screenshot

![Gradio UI](images/newsletter_agent_screenshot.png)

---

## Features

| Feature | Detail |
|---|---|
| **Fully autonomous** | `run_newsletter_agent(goal)` — one call, full pipeline |
| **Human-in-the-Loop** | Toggle to pause after draft for your review before publishing |
| **Self-reflection** | Critic node scores 1–10; Revisor rewrites until quality threshold met |
| **4 search tools** | DuckDuckGo · Google News RSS · HackerNews Algolia · SCMP |
| **Date-filtered research** | All tools restricted to the last 7 days |
| **Parallel summariser** | 7 concurrent LLM calls — ~3× faster than sequential |
| **Email simulation** | Saves RFC 2822 `.eml` file + console send summary |
| **Weekly scheduler** | `python scheduler.py` — runs every Monday at 08:00 automatically |
| **Gradio frontend** | Live preview, HITL review panel, download buttons |
| **Input guardrail** | Blocks off-topic goals before the graph starts |
| **Output guardrail** | Validates story count and placeholder detection |
| **Cost-aware logging** | Per-call token counts + USD cost estimate |

---

## Architecture

The agent is a **LangGraph StateGraph** with 11 nodes, a `MemorySaver` checkpointer for HITL, and `stream_mode="updates"` for live UI progress.

```
START → input_validation → planner → researcher → scraper → summarizer
      → writer → [human_checkpoint?] → critic → [revisor loop?]
      → output_validation → publisher → END
```

See [docs/architecture.svg](docs/architecture.svg) for the full diagram.

---

## Tech Stack

| Layer | Technology |
|---|---|
| Agent framework | [LangGraph](https://github.com/langchain-ai/langgraph) (pure — no LangChain) |
| LLM | `meta-llama/llama-3.1-8b-instruct` via [OpenRouter](https://openrouter.ai) |
| Inference backend | Groq (~750 tokens/sec) |
| Search | DuckDuckGo (`ddgs`) · feedparser · httpx · BeautifulSoup |
| Frontend | [Gradio](https://gradio.app) |
| Scheduler | `schedule` library |
| Package manager | `uv` |
| Python | 3.10+ |

---

## Quick Start

### 1. Clone & install

```bash
git clone https://github.com/YOUR_USERNAME/newsletter-agent.git
cd newsletter-agent

# Create venv and install (requires uv — https://docs.astral.sh/uv/)
uv venv
uv pip install -e .
```

### 2. Configure

```bash
cp .env.example .env
# Edit .env and add your OpenRouter API key
```

**.env** reference:

```env
# Required
OPENROUTER_API_KEY=sk-or-...

# Optional — defaults shown
FAST_MODEL=meta-llama/llama-3.1-8b-instruct
WRITER_MODEL=meta-llama/llama-3.1-8b-instruct
QUALITY_MODEL=meta-llama/llama-3.1-8b-instruct
MAX_ARTICLES=7
MAX_REVISIONS=2
MIN_SCORE=7

# Email recipients (comma-separated)
RECIPIENTS=you@example.com,colleague@example.com

# Optional SMTP for real email sending (leave blank to simulate only)
# SMTP_HOST=smtp.gmail.com
# SMTP_PORT=587
# SMTP_USER=you@gmail.com
# SMTP_PASSWORD=app-password-here
```

### 3. Run

```bash
# Gradio web UI
python app.py
# → opens at http://localhost:7860

# Headless (single run)
python -c "from newsletter_agent.agent import run_newsletter_agent; r = run_newsletter_agent('Latest AI agent news this week'); print(r['subject_line'])"

# Weekly autonomous scheduler
python scheduler.py              # every Monday at 08:00
python scheduler.py --now        # run once immediately
python scheduler.py --interval 5 # every 5 minutes (testing)
```

---

## Usage Modes

### Auto mode (fully autonomous)
Enter a goal → click **Generate** → agent runs end-to-end → newsletter saved.

### Human-in-the-Loop mode
Select **human** → generate → agent pauses after the draft → review in the right panel → type `approved` or your feedback → agent revises and publishes.

---

## Agent Log

The log panel shows every node as it completes in real-time:

![Agent Logs](images/logs_example.png)

---

## Output Files

Every run saves three files in `output/`:

| File | Contents |
|---|---|
| `TIMESTAMP_slug.html` | Complete styled HTML newsletter |
| `TIMESTAMP_slug.md` | Plain-text Markdown version |
| `TIMESTAMP_slug.eml` | RFC 2822 email (openable in any mail client) |

---

## Project Structure

```
newsletter_agent/
├── app.py                        # Gradio UI + HITL event handlers
├── scheduler.py                  # Weekly autonomous scheduler
├── pyproject.toml
├── src/newsletter_agent/
│   ├── agent.py                  # LangGraph StateGraph + run_newsletter_agent()
│   ├── state.py                  # NewsletterState TypedDict
│   ├── config.py                 # All constants, model assignments, env loading
│   ├── exceptions.py             # Custom exception hierarchy
│   ├── logger.py                 # Colored console + rotating file + cost logger
│   ├── nodes/
│   │   ├── planner.py            # Goal → 5 search queries (LLM)
│   │   ├── researcher.py         # Orchestrates 4 search tools, deduplicates
│   │   ├── scraper_node.py       # Fetches full text + og:image per article
│   │   ├── summarizer.py         # Parallel structured summaries (LLM ×7)
│   │   ├── writer.py             # HTML newsletter generation (LLM)
│   │   ├── human_checkpoint.py   # interrupt() / resume for HITL
│   │   ├── critic.py             # Quality score 1–10 + feedback (LLM)
│   │   ├── revisor.py            # Rewrite based on critique (LLM)
│   │   └── publisher.py          # Save .html / .md / .eml to disk
│   ├── tools/
│   │   ├── web_search.py         # DuckDuckGo (timelimit=week)
│   │   ├── news_search.py        # Google News RSS + HackerNews Algolia
│   │   ├── scmp_scraper.py       # SCMP AI section scraper
│   │   └── scraper.py            # Article full-text + og:image extractor
│   ├── guardrails/
│   │   ├── input_guard.py        # Topic validation (AI/tech only)
│   │   └── output_guard.py       # Story count + placeholder check
│   └── prompts/
│       ├── planner.py / summarizer.py / writer.py / critic.py / revisor.py
├── docs/
│   ├── architecture.svg          # Architecture diagram (source)
│   └── SUBMISSION.md             # Assignment submission notes
└── images/
    ├── architecture.png
    ├── newsletter_agent_screenshot.png
    └── logs_example.png
```

---

## Assignment Requirements

| Requirement | Implementation |
|---|---|
| Plain English goal input | Gradio textbox, pre-filled with assignment example |
| Research AI news | 4 tools: DDG + Google News + HackerNews + SCMP |
| Summarise top 5–7 articles | `summarizer_node` — parallel LLM calls |
| Generate clean newsletter | `writer_node` — full self-contained HTML |
| Simulate sending | Saves `.eml` + prints formatted send summary to console |
| Multi-step reasoning | 9-node pipeline: plan → research → scrape → summarise → write → critique → revise → validate → publish |
| 3+ tools | 4 search tools + 1 scraper tool |
| Self-reflection / critique | `critic_node` (score 1–10) + `revisor_node` (rewrite loop) |
| `run_newsletter_agent(goal)` | Single blocking call in `agent.py` |
| HITL toggle | mode = `"auto"` or `"human"` in Gradio UI |
| Simple frontend | Gradio at `localhost:7860` |
| LangGraph | Pure LangGraph StateGraph — no LangChain abstractions |

---

## License

MIT
