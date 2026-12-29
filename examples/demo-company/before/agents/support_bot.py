"""Answers customer emails for Demo Lamp Co, an example store."""
import anthropic
import stripe

client = anthropic.Anthropic()


def refund(charge, amount):
    return stripe.Refund.create(charge=charge, amount=amount)


def answer(messages):
    while True:
        reply = client.messages.create(model="claude-opus-5-6", max_tokens=4000, messages=messages)
        if reply.stop_reason == "end_turn":
            return reply
        messages.append({"role": "assistant", "content": reply.content})
        messages.append({"role": "user", "content": "Go on."})
