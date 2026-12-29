"""Answers customer emails for Demo Lamp Co, an example store."""
import os

import anthropic

from spend_guard import SpendGuard

client = anthropic.Anthropic(api_key=os.environ["SUPPORT_BOT_ANTHROPIC_KEY"])


def ask_for_refund(charge, dollars):
    """The bot asks. A person clicks refund in Stripe."""
    print(f"Refund wanted: ${dollars:.2f} on {charge}. Open Stripe to say yes.")


def answer(messages):
    guard = SpendGuard("support-bot", run_usd=2, day_usd=20)
    while True:
        reply = guard.call(client.messages.create, model="claude-opus-5-6", max_tokens=4000, messages=messages)
        if reply.stop_reason == "end_turn":
            return reply
        messages.append({"role": "assistant", "content": reply.content})
        messages.append({"role": "user", "content": "Go on."})
