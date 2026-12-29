"""Reads competitor prices every morning."""
import os

import anthropic
from langgraph.graph import StateGraph

from spend_guard import SpendGuard

client = anthropic.Anthropic(api_key=os.environ["RESEARCH_ANTHROPIC_KEY"])
search_key = os.environ["SEARCH_API_KEY"]
guard = SpendGuard("research", run_usd=3, day_usd=10)


def ask(state):
    return guard.call(client.messages.create, model="claude-opus-5-6", max_tokens=4000, messages=state["messages"])


graph = StateGraph(dict)
graph.add_node("ask", ask)
STEPS = {"recursion_limit": 25}
