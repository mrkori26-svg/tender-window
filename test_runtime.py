"""Exercise the pinned SDK lifecycle without registering or opening a socket."""

import asyncio
import secrets
import unittest
from unittest.mock import AsyncMock, patch

import httpx

from agent import Agent, asgi, create_agent


class LocalHealth(unittest.IsolatedAsyncioTestCase):
    async def test_normal_mode_only_exposes_liveness_on_loopback(self):
        with (
            patch("uagents.agent.get_ledger"),
            patch("uagents.agent.get_almanac_contract"),
            patch.object(Agent, "publish_manifest", AsyncMock()),
        ):
            runner = create_agent(secrets.token_hex(32))
            self.assertEqual(asgi.HOST, "127.0.0.1")
            transport = httpx.ASGITransport(app=runner._server)
            async with httpx.AsyncClient(
                transport=transport, base_url="http://127.0.0.1"
            ) as client:
                response = await client.get("/health")
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json(), {"running": True})
                for endpoint in ("/agent_info", "/messages"):
                    self.assertEqual((await client.get(endpoint)).status_code, 404)


class MailboxLifetime(unittest.TestCase):
    def test_normal_mode_keeps_polling_after_mailbox_startup(self):
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        polling = asyncio.Event()
        reached_checkpoint = False

        async def poll():
            polling.set()
            await asyncio.Event().wait()

        async def serve(_agent):
            await asyncio.Event().wait()

        def checkpoint():
            nonlocal reached_checkpoint
            reached_checkpoint = not task.done()
            task.cancel()

        try:
            with (
                patch("uagents.agent.get_ledger"),
                patch("uagents.agent.get_almanac_contract"),
                patch.object(Agent, "publish_manifest", AsyncMock()),
                patch.object(Agent, "setup"),
                patch.object(Agent, "_shutdown", AsyncMock()),
                patch.object(Agent, "start_server", serve),
            ):
                runner = create_agent(secrets.token_hex(32))
                with patch.object(runner.mailbox_client, "_check_mailbox_loop", poll):
                    task = loop.create_task(runner.run_async())
                    loop.call_later(0.1, checkpoint)
                    loop.run_until_complete(task)
                    self.assertTrue(polling.is_set())
                    self.assertTrue(
                        reached_checkpoint, "agent exited before cancellation"
                    )
        finally:
            loop.close()
            asyncio.set_event_loop(None)
