"""
Autonomous Weekly Newsletter Scheduler
=======================================
Runs the newsletter agent automatically on a schedule — no human required.

Usage:
    python scheduler.py                 # weekly on Monday at 08:00 (default)
    python scheduler.py --now           # run once immediately, then exit
    python scheduler.py --interval 60   # run every 60 minutes (for testing)

The agent researches, writes, critiques, and "sends" (saves .html / .eml) the
newsletter fully autonomously. All output lands in the output/ directory.
"""

from __future__ import annotations

import argparse
import sys
import time
from datetime import datetime

import schedule

# ── Configuration ────────────────────────────────────────────────────────────

WEEKLY_GOAL = "Latest AI agent news, LLM releases, and AI research breakthroughs this week"
SEND_DAY    = "monday"   # day of week for the scheduled run
SEND_TIME   = "08:00"    # 24-hour local time


# ── Job ──────────────────────────────────────────────────────────────────────

def _run_job() -> None:
    """Execute one full newsletter generation cycle."""
    from newsletter_agent.agent import run_newsletter_agent

    print(f"\n{'='*60}")
    print(f"⏰  Newsletter Agent — Scheduled Run")
    print(f"    Started : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"    Goal    : {WEEKLY_GOAL[:55]}...")
    print(f"{'='*60}\n")

    try:
        result = run_newsletter_agent(WEEKLY_GOAL, mode="auto")
    except Exception as exc:
        print(f"\n❌  Unhandled error during run: {exc}")
        return

    if result.get("error"):
        print(f"\n❌  Run failed: {result['error']}")
        return

    paths = result.get("output_paths", [])
    score = result.get("critique_score", "n/a")
    subject = result.get("subject_line", "")

    print(f"\n✅  Run complete.")
    print(f"    Subject : {subject}")
    print(f"    Score   : {score}/10")
    print(f"    Files   : {', '.join(paths)}")
    print(f"    Finished: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")


# ── Entry point ───────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(description="Newsletter Agent Scheduler")
    parser.add_argument(
        "--now",
        action="store_true",
        help="Run once immediately and exit (ignores schedule)",
    )
    parser.add_argument(
        "--interval",
        type=int,
        metavar="MINUTES",
        help="Run every N minutes instead of the weekly schedule (useful for testing)",
    )
    args = parser.parse_args()

    if args.now:
        print("▶  Running newsletter agent now (one-shot)...")
        _run_job()
        sys.exit(0)

    if args.interval:
        schedule.every(args.interval).minutes.do(_run_job)
        print(f"📅  Scheduler: every {args.interval} minute(s)")
    else:
        getattr(schedule.every(), SEND_DAY).at(SEND_TIME).do(_run_job)
        print(f"📅  Scheduler: every {SEND_DAY.capitalize()} at {SEND_TIME}")

    print(f"   Next run : {schedule.next_run()}")
    print("   Press Ctrl+C to stop.\n")

    try:
        while True:
            schedule.run_pending()
            time.sleep(30)
    except KeyboardInterrupt:
        print("\n⛔  Scheduler stopped.")


if __name__ == "__main__":
    main()
