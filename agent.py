"""Tender Window on the Fetch.ai Agent Chat Protocol."""

import os

from uagents import Agent, Context, Protocol
from uagents.registration import AlmanacApiRegistrationPolicy
from uagents_core.contrib.protocols.chat import (
    ChatAcknowledgement,
    ChatMessage,
    EndSessionContent,
    TextContent,
    chat_protocol_spec,
)

from tenders import answer

chat = Protocol(spec=chat_protocol_spec)


@chat.on_message(ChatMessage)
async def receive(ctx: Context, sender: str, msg: ChatMessage):
    await ctx.send(sender, ChatAcknowledgement(acknowledged_msg_id=msg.msg_id))
    query = " ".join(item.text for item in msg.content if isinstance(item, TextContent))
    result = await answer(query)
    await ctx.send(
        sender, ChatMessage(content=[TextContent(text=result), EndSessionContent()])
    )


@chat.on_message(ChatAcknowledgement)
async def acknowledge(ctx: Context, sender: str, msg: ChatAcknowledgement):
    pass


def main():
    seed = os.environ.get("TENDER_WINDOW_SEED", "")
    if len(seed) < 32:
        raise SystemExit(
            "Supply a private, randomly generated TENDER_WINDOW_SEED of at least 32 characters."
        )
    agent = Agent(
        name="Tender Window",
        seed=seed,
        port=8019,
        mailbox=True,
        registration_policy=AlmanacApiRegistrationPolicy(),
        enable_agent_inspector=False,
        description="Find recent UK tender titles with enough time to bid. Try software 5 days. Return start dates, deadlines, buyers and source links.",
    )
    agent.include(chat, publish_manifest=True)
    agent.run()


if __name__ == "__main__":
    main()
