# Tender Window

A bid planner for a small software supplier screening UK public contracts. Ask **"Find software tenders with 5 days to prepare"**. The agent returns up to three notices ordered by the latest time you can start, with the buyer, published GBP estimate when available, UTC closing time and direct evidence. It never submits a bid.

## Try it locally

Use Python 3.12 in a fresh virtual environment. No API key is needed for the command line or tests.

```sh
python -m venv .venv
# Windows PowerShell
.\.venv\Scripts\Activate.ps1
# macOS or Linux users can instead run  source .venv/bin/activate
python -m pip install -r requirements.txt
python tenders.py software 5 days
python tenders.py "Busco licitaciones de limpieza con 3 días"
python -m unittest -v
```

Use one to five English title keywords and 1–90 calendar days. The default is five. Short Spanish requests support software, limpieza, datos, seguros, construcción, mantenimiento and formación. Replies are in English. For an empty result, try a keyword from a title the agent suggests.

## How the shortlist works

1. Read the [latest 100 tender-stage releases](https://www.find-tender.service.gov.uk/api/1.0/ocdsReleasePackages?stages=tender&limit=100) from the UK Cabinet Office. Queries stay local to the agent. The source receives only fixed feed requests and procurement identifiers.
2. Keep the latest release per procurement in that sample. Require an active tender, a deadline with a time zone, all title keywords and enough time for the requested preparation window. Each day means 24 hours, including weekends.
3. Sort by closing time. For each of the first three, check the official record for newer releases. Drop changed or unverifiable entries. A skipped candidate can leave fewer than three results.
4. Subtract the requested time from the closing time. For example, a Friday 12:00 UTC deadline with five days of preparation means starting by Sunday 12:00 UTC.

The sample can miss older open notices. A deadline can concern participation in a stage. Check the notice, eligibility, amendments, lots and submission portal before committing effort. The official record link provides JSON if the notice webpage is unavailable.

## Fetch.ai integration

`agent.py` implements Agent Chat Protocol 0.3.0 with uAgents. It acknowledges the message, runs the same lookup and returns the plan inside the chat. The query parser is deterministic. No model service, payment integration or wallet funding is required.

For a public run, provision a unique random secret of at least 32 characters in `TENDER_WINDOW_SEED` through a local secret manager. Keep it private and stable. Never paste a seed into a chat or issue.

1. On a trusted machine run `python agent.py --connect` interactively for the initial setup. This enables the local Inspector on 127.0.0.1 port 8019. Open only the official Agentverse Inspector link printed by the SDK and follow the [Fetch.ai mailbox guide](https://innovationlab.fetch.ai/resources/docs/next/examples/chat-protocol/asi-compatible-uagents) to connect the mailbox.
2. Stop the setup process and run `python agent.py` with the same identity. This keeps the Inspector off. The runner publishes the protocol manifest and uses API-only registration.
3. Open the linked agent profile in ASI:One and send the example query. The process must remain online.

Both modes bind only to `127.0.0.1:8019`. A local GET to `/health` checks process liveness. Check mailbox delivery separately by sending a real query from ASI:One. If the Inspector cannot see the local process, check the [official guide to local network access](https://uagents.fetch.ai/docs/agentverse/mailbox) before changing any browser permissions.

## Source and credits

Built during Merry Shipmas 2026 with OpenAI Codex assistance for design, implementation, tests and documentation. The application uses the existing uAgents and uAgents Core libraries (Apache-2.0) and HTTPX (BSD-3-Clause). Dependency versions are in [requirements.txt](requirements.txt).

Contains public sector information licensed under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/). Independent project, unaffiliated with the UK government.
