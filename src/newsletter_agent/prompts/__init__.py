"""Prompts package — import all submodules so nodes can use prompts.planner.SYSTEM etc."""
from newsletter_agent.prompts import critic, planner, revisor, summarizer, writer

__all__ = ["planner", "summarizer", "writer", "critic", "revisor"]
