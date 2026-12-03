"""Deterministic chat/ticket dates (decision 42)."""

from __future__ import annotations

from pathlib import Path

import pytest

from kural.ingest.dates import doc_date
from kural.ingest.run import load_corpus


@pytest.mark.parametrize(
    ("doc_id", "source_type", "body", "expected"),
    [
        ("CHAT-20261118-NOC", "chat", "[2026-11-18 08:15] x", "2026-11-18"),
        ("TKT-5533", "ticket", "**Ticket ID:** TKT-5533\n**Date:** 2026-10-27\n", "2026-10-27"),
        ("TKT-5521", "ticket", "**Date:** 12 August 2026\n**Service ID:** x", "2026-08-12"),
        ("TKT-5508", "ticket", "**Date:** 14 Oct 2026", "2026-10-14"),
        ("TKT-5514", "ticket", "Ticket ID: TKT-5514\nDate: 14 Sep 2026\n", "2026-09-14"),
        ("TKT-9", "ticket", "Date: sometime last week", None),
        ("TKT-9", "ticket", "no date line", None),
        ("SOP-FTTH-07", "sop", "Date: 2026-01-01", None),  # SOPs record no event
        ("CHAT-X", "chat", "", None),
    ],
)
def test_doc_date(doc_id, source_type, body, expected):
    assert doc_date(doc_id, source_type, body) == expected


def test_every_chat_and_ticket_in_the_corpus_has_a_date(repo_root: Path):
    docs, _ = load_corpus(repo_root / "data/corpus")
    dated = [m for m, _ in docs if m["source_type"] in ("chat", "ticket")]
    missing = [
        m["doc_id"]
        for m, b in docs
        if m in dated and not doc_date(m["doc_id"], m["source_type"], b)
    ]  # noqa: E501
    assert dated and missing == []
