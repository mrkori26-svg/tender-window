"""Tender Window on the Fetch.ai Agent Chat Protocol."""

import os
import sys

from uagents import Agent, Context, Model, Protocol, asgi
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


class Liveness(Model):
    running: bool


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


def create_agent(seed: str, *, inspector: bool = False) -> Agent:
    if len(seed) < 32:
        raise ValueError(
            "Supply a private, randomly generated TENDER_WINDOW_SEED of at least 32 characters."
        )
    asgi.HOST = "127.0.0.1"
    agent = Agent(
        name="Tender Window",
        seed=seed,
        port=8019,
        mailbox=True,
        registration_policy=AlmanacApiRegistrationPolicy(),
        enable_agent_inspector=inspector,
        description="Find recent UK tender titles with enough time to bid. Try software 5 days. Return start dates, deadlines, buyers and source links.",
    )

    # In uAgents 0.26.1 the mailbox starts its own task and returns immediately.
    # A local REST handler keeps run_async awaiting the server without Inspector.
    @agent.on_rest_get("/health", Liveness)
    async def health(_ctx: Context) -> Liveness:
        return Liveness(running=True)

    agent.include(chat, publish_manifest=True)
    return agent


if __name__ == "__main__":
    create_agent(
        os.environ.get("TENDER_WINDOW_SEED", ""), inspector="--connect" in sys.argv
    ).run()
