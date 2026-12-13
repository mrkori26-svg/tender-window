"""Read-only bid triage on a bounded slice of Find a Tender."""

import asyncio
import json
import re
from datetime import UTC, datetime, timedelta
from typing import NamedTuple

import httpx

SITE = "https://www.find-tender.service.gov.uk"
FEED = SITE + "/api/1.0/ocdsReleasePackages?stages=tender&limit=100"
HELP = (
    "Try 'software 5 days' or 'limpieza con 3 días'. "
    "Use an English title keyword and 1–90 calendar days to prepare (default 5)."
)
TRANSLATIONS = {
    "limpieza": "cleaning",
    "formación": "training",
    "seguros": "insurance",
    "mantenimiento": "maintenance",
    "construcción": "construction",
    "datos": "data",
}
FILLER = {
    "i",
    "need",
    "want",
    "show",
    "me",
    "find",
    "uk",
    "public",
    "contracts",
    "for",
    "with",
    "at",
    "least",
    "days",
    "day",
    "to",
    "prepare",
    "tenders",
    "tender",
    "opportunities",
    "in",
    "the",
    "search",
    "busco",
    "busca",
    "licitaciones",
    "de",
    "con",
    "días",
    "dias",
    "día",
    "dia",
    "para",
    "preparación",
    "un",
    "una",
    "en",
    "el",
    "reino",
    "unido",
}


async def read_package(url):
    async with (
        asyncio.timeout(18),
        httpx.AsyncClient(timeout=12) as client,
        client.stream("GET", url) as response,
    ):
        response.raise_for_status()
        data = bytearray()
        async for chunk in response.aiter_bytes(65536):
            data.extend(chunk)
            if len(data) > 6_000_000:
                raise ValueError("oversize feed")
    return json.loads(data)


async def fetch():
    payload = await read_package(FEED)
    if not isinstance(payload, dict) or not isinstance(payload.get("releases"), list):
        raise TypeError("missing releases")
    return payload["releases"][:100]


async def confirm(ocid, ref):
    if not re.fullmatch(r"ocds-[a-zA-Z0-9-]{1,80}", ocid):
        return False
    try:
        data = await read_package(f"{SITE}/api/1.0/ocdsRecordPackages/{ocid}")
    except (httpx.HTTPError, TimeoutError, ValueError):
        return False
    records = data.get("records") if isinstance(data, dict) else None
    if not isinstance(records, list) or len(records) != 1:
        return False
    record = records[0]
    if not isinstance(record, dict) or record.get("ocid") != ocid:
        return False
    history = record.get("releases")
    if not isinstance(history, list) or not history:
        return False
    if any(not isinstance(r, dict) or not instant(r.get("date")) for r in history):
        return False
    newest = max(history, key=lambda r: instant(r["date"]))
    return newest.get("id") == ref and newest.get("tag") in (
        ["tender"],
        ["tenderUpdate"],
    )


def instant(raw):
    if isinstance(raw, str):
        try:
            stamp = datetime.fromisoformat(raw)
            if stamp.tzinfo:
                return stamp.astimezone(UTC)
        except (ValueError, OverflowError):
            pass
    return None


def latest(rows):
    by_id = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        key = row.get("ocid")
        published = instant(row.get("date"))
        if not isinstance(key, str) or not key or not published:
            continue
        if key not in by_id or published > by_id[key][0]:
            by_id[key] = (published, row)
    return (row for _, row in by_id.values())


def label(value):
    if not isinstance(value, str):
        return ""
    return re.sub(r"[^\w ,&()/+'-]", " ", " ".join(value.split()))[:160]


def estimate(value):
    if isinstance(value, dict) and value.get("currency") == "GBP":
        amount = value.get("amount")
        if type(amount) in (int, float) and 0 < amount < 1e15:
            return f"GBP {amount:,.2f}".removesuffix(".00")
    return "undisclosed"


class Notice(NamedTuple):
    end: datetime
    ref: str
    title: str
    buyer: str
    value: str
    ocid: str
    procedure: str


def candidates(rows, topic, days, now):
    matches = []
    examples = []
    words = set(topic.casefold().split())
    for row in latest(rows):
        tender = row.get("tender")
        ref = row.get("id")
        if not isinstance(tender, dict) or tender.get("status") != "active":
            continue
        if row.get("tag") not in (["tender"], ["tenderUpdate"]):
            continue
        if not isinstance(ref, str) or not re.fullmatch(r"\d{6}-\d{4}", ref):
            continue
        period = tender.get("tenderPeriod")
        end = instant(period.get("endDate")) if isinstance(period, dict) else None
        if not end or end < now + timedelta(days=days):
            continue
        title = label(tender.get("title"))
        if not title:
            continue
        examples.append(title)
        if not words.issubset(re.findall(r"\w+", title.casefold())):
            continue
        buyer = row.get("buyer")
        name = label(buyer.get("name")) if isinstance(buyer, dict) else ""
        procedure = label(tender.get("procurementMethodDetails")).strip()
        if (
            procedure.casefold().startswith("restricted")
            or tender.get("procurementMethod") == "selective"
        ):
            procedure = (
                procedure or "Selective procedure"
            ) + " · Check qualification requirements first."
        matches.append(
            Notice(
                end,
                ref,
                title,
                name or "Buyer undisclosed",
                estimate(tender.get("value")),
                row["ocid"],
                procedure,
            )
        )

    return sorted(matches)[:3], examples[:2]


def shortlist(rows, topic, days, now, verified=None):
    matches, examples = candidates(rows, topic, days, now)
    lines = [f"UK · {len(rows)} recent notices checked · {days} days prep · UTC"]
    for end, ref, title, buyer, value, ocid, procedure in matches:
        if verified is not None and ref not in verified:
            continue
        start = end - timedelta(days=days)
        stage = f"{procedure}\n" if procedure else ""
        lines.append(
            f"**{title}**\n{buyer} · Estimate {value}\n"
            f"{stage}"
            f"Start by {start:%Y-%m-%d %H:%M} → closes {end:%Y-%m-%d %H:%M}\n"
            f"{SITE}/Notice/{ref}\n[Official record]({SITE}/api/1.0/ocdsRecordPackages/{ocid})"
        )
    if not matches:
        lines.append("No title match with enough time in this sample.")
        if examples:
            lines.append(
                "Try keywords from these recent titles\n" + "\n".join(examples)
            )
    elif verified is not None and len(verified) < len(matches):
        lines.append("Skipped unverified or superseded notices. Retry later.")
    lines.append(
        "Check eligibility and amendments on Find a Tender before bidding. Contains public sector information under OGL v3.0."
    )
    return "\n\n".join(lines)


async def answer(message):
    if len(message) > 220:
        return HELP
    tokens = re.findall(r"\w+", message.casefold())
    counts = [int(word) for word in tokens if word.isdecimal()]
    words = [
        TRANSLATIONS.get(w, w) for w in tokens if w not in FILLER and not w.isdecimal()
    ]
    days = counts[0] if counts else 5
    if (
        not 1 <= days <= 90
        or len(counts) > 1
        or not 1 <= len(words) <= 5
        or any(w in {"help", "hello", "hola", "ayuda", "hi"} for w in words)
        or re.search(r"[-.]\d|[£$]", message)
    ):
        return HELP
    try:
        rows = await fetch()
    except (httpx.HTTPError, TimeoutError, TypeError, ValueError):
        return "Find a Tender is unavailable. Please retry later. No bids were sent."
    topic = " ".join(words)
    now = datetime.now(UTC)
    matches, _ = candidates(rows, topic, days, now)
    checks = await asyncio.gather(*(confirm(row.ocid, row.ref) for row in matches))
    verified = {row.ref for row, ok in zip(matches, checks, strict=True) if ok}
    return shortlist(rows, topic, days, now, verified)


if __name__ == "__main__":
    import sys

    print(asyncio.run(answer(" ".join(sys.argv[1:]))))
