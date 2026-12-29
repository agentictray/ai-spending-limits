"""Reads competitor prices every morning."""
import os

import anthropic
from langgraph.graph import StateGraph

client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
search_key = os.environ["SEARCH_API_KEY"]


def ask(state):
    return client.messages.create(model="claude-opus-5-6", max_tokens=4000, messages=state["messages"])


graph = StateGraph(dict)
graph.add_node("ask", ask)
