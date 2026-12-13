import secrets
import unittest
from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

from uagents_core.contrib.protocols.chat import (
    ChatAcknowledgement,
    ChatMessage,
    TextContent,
)

import agent
from agent import receive
from tenders import answer, confirm, shortlist

NOW = datetime(2026, 12, 13, 12, tzinfo=UTC)


def notice(n=1, title="Payroll software", close="2026-12-21T14:00:00+02:00"):
    return {
        "ocid": str(n),
        "id": f"{n:06}-2026",
        "date": "2026-12-12T11:00:00Z",
        "tag": ["tender"],
        "buyer": {"name": "Town Council"},
        "tender": {
            "title": title,
            "status": "active",
            "tenderPeriod": {"endDate": close},
            "value": {"amount": 51000, "currency": "GBP"},
        },
    }


class Window(unittest.TestCase):
    def test_restricted_procedure_flags_the_qualification_stage(self):
        row = notice()
        row["tender"]["procurementMethodDetails"] = "Restricted procedure"
        result = shortlist([row], "software", 5, NOW)
        self.assertIn("Restricted procedure", result)
        self.assertIn("qualification", result)

    def test_deadline_and_planning(self):
        out = shortlist(
            [
                notice(),
                notice(2, close="2026-12-15T12:00:00Z"),
                notice(3, "Cleaning"),
                notice(4, close="2026-12-12"),
            ],
            "software",
            5,
            NOW,
        )
        for part in [
            "000001-2026",
            "Town Council",
            "GBP 51,000",
            "2026-12-21 12:00",
            "2026-12-16 12:00",
        ]:
            self.assertIn(part, out)
        self.assertNotIn("000002-", out)
        self.assertNotIn("Cleaning", out)
        self.assertNotIn("000004-", out)

    def test_updates_replace_old_notices_even_when_closed(self):
        late = notice()
        late.update(date="2026-12-13T10:00:00Z", tag=["tenderCancellation"])
        for rows in [[late, notice()], [notice(), late]]:
            self.assertNotIn("Payroll", shortlist(rows, "software", 3, NOW))

    def test_closest_decision_first_cap_at_three_and_skip_uncertain(self):
        rows = [notice(n, close=f"2026-12-{24 - n}T13:00:00Z") for n in range(1, 5)]
        rows.extend(
            [None, {}, notice(8, close="2026-12-17"), notice(9, close="broken")]
        )
        out = shortlist(rows, "software", 3, NOW)
        self.assertLess(out.index("000004-"), out.index("000003-"))
        self.assertEqual(out.count("/Notice/"), 3)
        self.assertNotIn("000001-", out)

    def test_ignore_malformed_id_and_missing_value(self):
        row = notice()
        row["tender"].pop("value")
        self.assertIn("undisclosed", shortlist([row], "software", 3, NOW))
        row["id"] = "https://bad.invalid"
        self.assertNotIn("bad.invalid", shortlist([row], "software", 3, NOW))


class Protocol(unittest.IsolatedAsyncioTestCase):
    async def test_runner_requires_identity_and_uses_only_api_registration(self):
        with self.assertRaises(ValueError):
            agent.create_agent("")
        with patch("agent.Agent") as cls:
            runner = agent.create_agent(secrets.token_hex(32))
            options = cls.call_args.kwargs
            self.assertTrue(options["mailbox"])
            self.assertFalse(options["enable_agent_inspector"])
            self.assertIsInstance(
                options["registration_policy"], agent.AlmanacApiRegistrationPolicy
            )
            runner.include.assert_called_once_with(agent.chat, publish_manifest=True)

    async def test_official_history_can_supersede_an_active_notice(self):
        ocid = "ocds-demo-01"
        first = notice()
        history = [first]
        payload = {"records": [{"ocid": ocid, "releases": history}]}
        with patch("tenders.read_package", AsyncMock(return_value=payload)) as read:
            self.assertFalse(await confirm("../other", first["id"]))
            read.assert_not_called()
            self.assertTrue(await confirm(ocid, first["id"]))
            history.insert(
                0,
                dict(
                    first,
                    id="000002-2026",
                    tag=["tenderCancellation"],
                    date="2026-12-12T12:00:00Z",
                ),
            )
            self.assertFalse(await confirm(ocid, first["id"]))
            read.side_effect = TimeoutError
            self.assertFalse(await confirm(ocid, first["id"]))

    async def test_ack_before_answer_and_spanish_request(self):
        ctx = AsyncMock()
        msg = ChatMessage(
            content=[
                TextContent(
                    type="text", text="Busco licitaciones de software con 5 días"
                )
            ]
        )
        with (
            patch("tenders.fetch", AsyncMock(return_value=[notice()])) as fetch,
            patch("tenders.confirm", AsyncMock(return_value=True), create=True),
            patch("tenders.datetime") as clock,
        ):
            clock.now.return_value = NOW
            clock.fromisoformat = datetime.fromisoformat
            await receive(ctx, "client", msg)
            fetch.assert_awaited_once()
        ack, reply = [call.args[1] for call in ctx.send.await_args_list]
        self.assertIsInstance(ack, ChatAcknowledgement)
        self.assertEqual(ack.acknowledged_msg_id, msg.msg_id)
        self.assertIsInstance(reply, ChatMessage)
        self.assertIn("5 d", reply.text())
        self.assertIn("Payroll", reply.text())
        self.assertEqual(reply.content[-1].type, "end-session")

    async def test_withholds_notice_when_record_changed(self):
        with (
            patch("tenders.fetch", AsyncMock(return_value=[notice()])),
            patch("tenders.confirm", AsyncMock(return_value=False), create=True),
            patch("tenders.datetime") as clock,
        ):
            clock.now.return_value = NOW
            clock.fromisoformat = datetime.fromisoformat
            result = await answer("software 5 days")
        self.assertNotIn("Payroll", result)
        self.assertIn("unverified", result)

    async def test_invalid_input_and_outage(self):
        with patch("tenders.fetch", AsyncMock(side_effect=TimeoutError)) as fetch:
            self.assertIn("software", await answer("help"))
            self.assertIn("software", await answer("software 999 days"))
            fetch.assert_not_called()
            self.assertIn(
                "unavailable", await answer("Find software tenders with 4 days")
            )
