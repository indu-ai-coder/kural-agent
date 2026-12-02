"""Document specs for corpus generation (T04b): what each document must (and must not) say.

Scenario documents come from data/spec/scenarios.yaml. A document listed by several scenarios
(e.g. MAN-STB-01 in S03 and S05) becomes ONE spec carrying all its facts. Distractors are
fixed briefs on nearby topics so retrieval has realistic near-misses. Metadata (service tags,
cabinets, scenario IDs) is derived here, not by the LLM.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

CABINET_RE = re.compile(r"\bCAB-C(1[1-6])\b|\bC-?(1[1-6])\b")
WIFI_PREFIXES = ("SOP-WIFI", "MAN-MESH")


@dataclass
class DocSpec:
    """Everything the generator needs for one document."""

    doc_id: str
    source_type: str
    lang: str
    facts: list[str] = field(default_factory=list)
    scenario_ids: list[str] = field(default_factory=list)
    related: list[dict[str, Any]] = field(default_factory=list)
    topic: str | None = None
    ta_note: bool = False
    date: str | None = None
    service_tags: list[str] = field(default_factory=list)
    cabinet_ids: list[str] = field(default_factory=list)

    @property
    def is_distractor(self) -> bool:
        return self.topic is not None

    def prompt_view(self) -> dict[str, Any]:
        """The part of the spec the LLM sees."""
        view: dict[str, Any] = {
            "doc_id": self.doc_id,
            "source_type": self.source_type,
            "lang": self.lang,
            "must_contain": self.facts,
        }
        if self.topic:
            view["topic"] = self.topic
        if self.related:
            view["related_scenarios"] = self.related
        if self.date:
            view["date"] = self.date
        if self.source_type == "ticket":
            view["ta_note"] = self.ta_note
        return view


# 21 distractors → 43 docs in total (4-day scope: ~40–50). Topics avoid every scenario fact.
DISTRACTORS: list[dict[str, Any]] = [
    # sop
    {"doc_id": "SOP-FTTH-01", "source_type": "sop", "lang": "en", "service_tags": ["ftth"],
     "topic": "New FTTH installation: routing the drop cable from the pole, ONT wall mounting, first power-on and handover checklist"},  # noqa: E501
    {"doc_id": "SOP-FTTH-02", "source_type": "sop", "lang": "en", "service_tags": ["ftth"],
     "topic": "Shifting an existing FTTH connection to a new flat in the same building: what to re-use, what to re-terminate, NOC update"},  # noqa: E501
    {"doc_id": "SOP-WIFI-02", "source_type": "sop", "lang": "en", "service_tags": ["ftth", "wifi"],
     "topic": "Changing the Wi-Fi network name and password for a customer and checking WPA2/WPA3 compatibility with older phones"},  # noqa: E501
    {"doc_id": "SOP-DTH-01", "source_type": "sop", "lang": "en", "service_tags": ["dth"],
     "topic": "New DTH installation: choosing a dish mounting point, wall bracket fixing, RG6 cable routing and earthing"},  # noqa: E501
    {"doc_id": "SOP-DTH-05", "source_type": "sop", "lang": "en", "service_tags": ["dth"],
     "topic": "Set-top box software update: when to trigger it, how long it takes, what not to do during the update"},  # noqa: E501
    # manual
    {"doc_id": "MAN-LNB-01", "source_type": "manual", "lang": "en", "service_tags": ["dth"],
     "topic": "Universal LNB datasheet: local oscillator frequencies, supply voltage, skew adjustment, weather cover"},  # noqa: E501
    {"doc_id": "MAN-STB-02", "source_type": "manual", "lang": "en", "service_tags": ["dth"],
     "topic": "4K set-top box quick guide: front-panel LEDs, HDMI settings, remote pairing and error codes E-30 (no HDMI handshake) and E-52 (storage full)"},  # noqa: E501
    {"doc_id": "MAN-SPLIT-01", "source_type": "manual", "lang": "en", "service_tags": ["ftth"],
     "topic": "1x8 PLC splitter datasheet: insertion loss, uniformity, operating temperature, cabinet tray mounting"},  # noqa: E501
    # ticket
    {"doc_id": "TKT-5502", "source_type": "ticket", "lang": "en", "service_tags": ["ftth", "wifi"],
     "service_id": "SVC-88102", "date": "2026-07-09",
     "topic": "Customer's old laptop could not see the Wi-Fi after a router security setting change; fixed by enabling WPA2/WPA3 mixed mode"},  # noqa: E501
    {"doc_id": "TKT-5511", "source_type": "ticket", "lang": "en", "service_tags": ["dth"],
     "service_id": "SVC-88129", "date": "2026-08-21", "ta_note": True,
     "topic": "DTH remote not working; batteries leaked; replaced the STB remote (STB-REMOTE) and paired it"},  # noqa: E501
    {"doc_id": "TKT-5517", "source_type": "ticket", "lang": "en", "service_tags": ["ftth"],
     "service_id": "SVC-88111", "date": "2026-09-14",
     "topic": "ONT completely dark after a voltage surge; power adapter failed; replaced PSU-12V, ONT came back online"},  # noqa: E501
    {"doc_id": "TKT-5525", "source_type": "ticket", "lang": "en", "service_tags": ["ftth"],
     "service_id": "SVC-88117", "date": "2026-10-03", "ta_note": True,
     "topic": "Single customer's drop cable damaged by tree trimming on the street; replaced 50 m of drop fibre (DROP-FIBRE-50M)"},  # noqa: E501
    {"doc_id": "TKT-5533", "source_type": "ticket", "lang": "en", "service_tags": ["ftth", "wifi"],
     "service_id": "SVC-88105", "date": "2026-10-27",
     "topic": "Mesh node rebooting every few hours; a firmware update fixed it; no parts used"},
    {"doc_id": "TKT-5537", "source_type": "ticket", "lang": "en", "service_tags": ["dth"],
     "service_id": "SVC-88125", "date": "2026-11-05",
     "topic": "DTH dish bracket bent after a storm; bracket re-fixed and dish re-pointed on a calm morning"},  # noqa: E501
    # chat
    {"doc_id": "CHAT-20261110-FLD", "source_type": "chat", "lang": "ta", "service_tags": ["ftth"],
     "topic": "Velachery field team sharing van stock: who has spare 10 m patch cords and fast connectors today, planning the afternoon route"},  # noqa: E501
    {"doc_id": "CHAT-20261114-NOC", "source_type": "chat", "lang": "ta", "service_tags": ["ftth"],
     "topic": "NOC announces a planned maintenance window tonight 02:00–03:00 for Adyar (CAB-C11, CAB-C12); field team asks about customer impact; no configuration details", "cabinet_ids": ["CAB-C11", "CAB-C12"]},  # noqa: E501
    {"doc_id": "CHAT-20261119-DTH", "source_type": "chat", "lang": "ta", "service_tags": ["dth"],
     "topic": "DTH team chatting about the set-top box software update rollout: a few boxes stuck on the update screen, advice to wait and not unplug"},  # noqa: E501
    {"doc_id": "CHAT-20261124-FLD", "source_type": "chat", "lang": "ta", "service_tags": ["ftth", "dth"],  # noqa: E501
     "topic": "Guindy field team coordinating the day's jobs, a van breakdown and swapping two jobs between engineers (service IDs only)"},  # noqa: E501
    # wiki
    {"doc_id": "WIKI-01", "source_type": "wiki", "lang": "en", "service_tags": ["ftth", "dth"],
     "topic": "Field shift timings, handover between day and night shifts, and how to reach the NOC through the team channel (no phone numbers)"},  # noqa: E501
    {"doc_id": "WIKI-03", "source_type": "wiki", "lang": "mixed", "service_tags": ["ftth"],
     "topic": "Chennai South cabinet map: which areas CAB-C11 to CAB-C16 serve and practical access notes (keys, parking), no incident history", "cabinet_ids": ["CAB-C11", "CAB-C12", "CAB-C13", "CAB-C14", "CAB-C15", "CAB-C16"]},  # noqa: E501
    {"doc_id": "WIKI-06", "source_type": "wiki", "lang": "mixed", "service_tags": ["ftth", "dth"],
     "topic": "Van stock rules: how to request parts from STORE-CHS, end-of-day stock update, returning faulty parts"},  # noqa: E501
]  # fmt: skip


def _cabinets(texts: list[str]) -> list[str]:
    found = set()
    for text in texts:
        for a, b in CABINET_RE.findall(text):
            found.add(f"CAB-C{a or b}")
    return sorted(found)


MONTHS = {
    m: i
    for i, m in enumerate(
        "january february march april may june july august september october november".split(), 1
    )
}


def _ticket_month(facts: list[str]) -> str | None:
    """'2026-08' if a fact names a month (tickets are dated by their own incident)."""
    for fact in facts:
        for word in re.findall(r"[A-Za-z]+", fact):
            if word.lower() in MONTHS:
                return f"2026-{MONTHS[word.lower()]:02d}"
    return None


def _chat_date(doc_id: str) -> str | None:
    m = re.match(r"CHAT-(\d{4})(\d{2})(\d{2})-", doc_id)
    return f"{m.group(1)}-{m.group(2)}-{m.group(3)}" if m else None


def scenario_specs(scenarios: list[dict], services: dict[str, dict]) -> list[DocSpec]:
    """One spec per document named in the scenarios, facts merged across scenarios."""
    specs: dict[str, DocSpec] = {}
    for scen in scenarios:
        svc = services.get(scen.get("service_id") or "", {})
        for doc in scen.get("documents") or []:
            spec = specs.get(doc["doc_id"])
            if spec is None:
                spec = specs[doc["doc_id"]] = DocSpec(
                    doc["doc_id"], doc["source_type"], doc["lang"], date=_chat_date(doc["doc_id"])
                )
            elif (spec.source_type, spec.lang) != (doc["source_type"], doc["lang"]):
                raise ValueError(f"{doc['doc_id']}: source_type/lang differ between scenarios")
            spec.facts += [f for f in doc["must_contain"] if f not in spec.facts]
            spec.scenario_ids.append(scen["id"])
            spec.ta_note = spec.ta_note or bool(doc.get("ta_note"))
            spec.related.append({
                k: scen.get(k) for k in ("id", "title", "root_cause", "area", "service_id")
            })  # fmt: skip
            tags = {svc.get("service_type")} - {None}
            if (scen.get("diagnostics") or {}).get("scope") == "wifi":
                tags.add("wifi")
            spec.service_tags = sorted(set(spec.service_tags) | tags)
    for spec in specs.values():
        if spec.doc_id.startswith(WIFI_PREFIXES):
            spec.service_tags = sorted(set(spec.service_tags) | {"wifi"})
        spec.cabinet_ids = _cabinets(spec.facts)
        if spec.source_type == "ticket":
            spec.date = _ticket_month(spec.facts)
    return sorted(specs.values(), key=lambda s: s.doc_id)


def distractor_specs() -> list[DocSpec]:
    """The fixed distractor briefs as specs."""
    out = []
    for d in DISTRACTORS:
        related = [{"service_id": d["service_id"]}] if d.get("service_id") else []
        out.append(
            DocSpec(
                d["doc_id"],
                d["source_type"],
                d["lang"],
                topic=d["topic"],
                related=related,
                ta_note=d.get("ta_note", False),
                date=d.get("date") or _chat_date(d["doc_id"]),
                service_tags=sorted(d["service_tags"]),
                cabinet_ids=d.get("cabinet_ids", []),
            )
        )
    return out


def all_specs(
    scenarios: list[dict], services: dict[str, dict], only: set[str] | None = None
) -> list[DocSpec]:
    """Scenario specs (filtered by scenario ID if `only`), plus distractors when not filtered."""
    specs = scenario_specs(scenarios, services)
    if only:
        return [s for s in specs if only & set(s.scenario_ids)]
    ids = [s.doc_id for s in specs]
    distractors = distractor_specs()
    clash = set(ids) & {d.doc_id for d in distractors}
    if clash:
        raise ValueError(f"distractor IDs clash with scenario docs: {sorted(clash)}")
    return specs + distractors


def forbidden_facts(spec: DocSpec, specs: list[DocSpec]) -> list[str]:
    """Every scenario fact assigned to some other document."""
    own = set(spec.facts)
    out: list[str] = []
    for other in specs:
        for fact in other.facts:
            if fact not in own and fact not in out:
                out.append(fact)
    return out
