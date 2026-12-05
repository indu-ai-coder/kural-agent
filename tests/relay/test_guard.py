"""ConfirmationGuard (T12, contracts/data-models.md §4): every rule, written before the code."""

from __future__ import annotations

import asyncio
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from kural.relay.adapters.base import AdapterError
from kural.relay.guard import ConfirmationGuard, say_id
from kural.relay.pending_store import MemoryPendingStore
from kural.shared.models import (
    CommittedResult,
    Diagnostics,
    ProposeResult,
    RefusedResult,
    RemoteAction,
    ServiceInfo,
    ServiceRequest,
    ServiceRequestSummary,
    StockItem,
)

UID_HASH = "a1b2c3d4e5f6"
SR_ARGS = {
    "service_id": "SVC-88107",
    "team": "fibre",
    "priority": "P1",
    "summary_en": "Splitter fault at CAB-C14, 9 services in LOS",
    "citations": ["CHAT-20261118-NOC#001"],
}
FIX_ARGS = {
    "service_id": "SVC-88107",
    "action": "change_wifi_channel",
    "params": {"band": "5", "channel": 36},
    "reason_en": "2.4 GHz congested",
}


class Clock:
    def __init__(self) -> None:
        self.now = datetime(2026, 12, 3, 10, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now


class Log:
    """One ordered call log shared by the fakes (to check execute → diagnose order)."""

    def __init__(self) -> None:
        self.calls: list[tuple] = []


class FakeNetops:
    backend = "mock"
    SERVICES = {"SVC-88107": ("ftth", "CAB-C14"), "SVC-88124": ("dth", None)}

    def __init__(self, log: Log, fail_execute: bool = False, action_status: str = "done") -> None:
        self.log, self.fail_execute, self.action_status = log, fail_execute, action_status

    async def get_service(self, sid: str) -> ServiceInfo:
        if sid not in self.SERVICES:
            raise AdapterError("not_found", f"unknown service {sid}")
        st, cab = self.SERVICES[sid]
        return ServiceInfo(
            service_id=sid,
            service_type=st,
            plan="p",
            area="a",
            cabinet_id=cab,
            devices=[],
            open_requests=0,
        )

    async def diagnose(self, sid: str, scope: str = "all") -> Diagnostics:
        self.log.calls.append(("diagnose", sid, scope))
        return Diagnostics(
            service_id=sid,
            checked_at=datetime(2026, 12, 3, tzinfo=UTC),
            wifi={
                "band": "5",
                "channel": 36,
                "neighbours_on_channel": 2,
                "clients": 4,
                "flag": "ok",
            },
            summary_en="Wi-Fi on 5 GHz channel 36, 2 neighbours",
        )

    async def execute(self, sid: str, req, idempotency_key: str) -> RemoteAction:  # noqa: ANN001
        self.log.calls.append(("execute", sid, req, idempotency_key))
        if self.fail_execute:
            raise AdapterError("unavailable", "503", uncertain=True)
        return RemoteAction(
            **req.model_dump(),
            action_id="RA-0007",
            service_id=sid,
            status=self.action_status,
            created_at=datetime(2026, 12, 3, tzinfo=UTC),
        )


class FakeSR:
    backend = "mock"

    def __init__(self, log: Log, fail: bool = False, timeouts: int = 0, delay: float = 0.0) -> None:
        self.log, self.fail, self.timeouts, self.delay = log, fail, timeouts, delay
        self.open: list[ServiceRequestSummary] = []  # open SRs the duplicate rule can see

    async def list_open(self, service_id=None, cabinet_id=None):  # noqa: ANN001, ANN201
        return [
            o for o in self.open
            if (service_id is None or o.service_id == service_id)
            and (cabinet_id is None or o.cabinet_id == cabinet_id)
        ]  # fmt: skip

    async def create(self, req, idempotency_key: str) -> ServiceRequest:  # noqa: ANN001
        self.log.calls.append(("create", req, idempotency_key))
        await asyncio.sleep(0.01 + self.delay)  # lets a concurrent confirm interleave
        if self.timeouts:  # the backend did it, but the answer never arrived
            self.timeouts -= 1
            raise AdapterError("unavailable", "POST /service-requests: ReadTimeout", uncertain=True)
        if self.fail:
            raise AdapterError("validation", "422 team not accepted")
        return ServiceRequest(
            **req.model_dump(),
            sr_id="SR-20418",
            status="open",
            created_at=datetime(2026, 12, 3, tzinfo=UTC),
            url="https://sr/20418",
        )


class FakeStock:
    backend = "mock"
    CATALOGUE = {"SPLITTER-1X8", "PATCH-SCAPC-3M"}

    async def lookup(self, query: str, service_type: str | None = None) -> list[StockItem]:
        return [
            StockItem(part_no=p, name=p, qty=1, location="VAN-07")
            for p in self.CATALOGUE
            if query.upper() in p
        ]


class FakeCabinets:
    async def known_cabinet(self, cabinet_id: str) -> bool:
        return cabinet_id in {"CAB-C14", "CAB-C16"}


class Rig:
    def __init__(
        self, max_writes: int = 5, fail_sr: bool = False, sr_timeouts: int = 0,
        sr_delay: float = 0.0, answer_within_s: float = 2.0, **netops,
    ) -> None:  # noqa: ANN003  # fmt: skip
        self.log, self.clock, self.events, self.notes = Log(), Clock(), [], []
        self.store = MemoryPendingStore()
        self.guard = ConfirmationGuard(
            store=self.store,
            sr=FakeSR(self.log, fail=fail_sr, timeouts=sr_timeouts, delay=sr_delay),
            netops=FakeNetops(self.log, **netops),
            stock=FakeStock(),
            cabinets=FakeCabinets(),
            ttl_s=120,
            max_writes=max_writes,
            clock=self.clock,
            answer_within_s=answer_within_s,
            recheck_every_s=0.01,
            recheck_attempts=2,
        )

    async def emit(self, msg) -> None:  # noqa: ANN001
        self.events.append(msg)

    async def note(self, text: str) -> None:
        self.notes.append(text)

    async def settled(self) -> None:
        """Wait until background writes / re-checks are done."""
        for _ in range(300):
            if not self.guard._in_flight:
                return
            await asyncio.sleep(0.01)
        raise AssertionError("background write never settled")

    async def propose(
        self, action_type="create_service_request", payload=None, turn=3, session="s1"
    ):  # noqa: ANN001, ANN201, E501
        payload = (
            SR_ARGS if payload is None and action_type == "create_service_request" else payload
        )
        return await self.guard.propose(
            session_id=session,
            turn=turn,
            uid_hash=UID_HASH,
            action_type=action_type,
            payload=payload,
            emit=self.emit,
        )

    async def confirm(
        self, cid, text="sari, podunga", turn=4, via="voice", decision="confirm", session="s1"
    ):  # noqa: ANN001, ANN201, E501
        return await self.guard.confirm(
            session_id=session,
            turn=turn,
            confirmation_id=cid,
            decision=decision,
            latest_user_transcript=text,
            via=via,
            emit=self.emit,
            notify=self.note,
        )

    def writes(self) -> list[tuple]:
        return [c for c in self.log.calls if c[0] in ("create", "execute")]

    def statuses(self) -> list[str]:
        return [e.status for e in self.events]


# ------------------------------------------------------------------ happy paths
async def test_voice_yes_in_a_later_turn_commits_once_with_the_confirmation_id_as_key():
    rig = Rig()
    proposed = await rig.propose()
    ProposeResult.model_validate(proposed)
    cid = proposed["confirmation_id"]
    assert re.fullmatch(r"ca_[A-Za-z0-9]{12}", cid)
    assert "P1" in proposed["readback_text"] and "fibre" in proposed["readback_text"]
    out = await rig.confirm(cid)
    CommittedResult.model_validate(out)
    assert out["external_id"] == "SR-20418" and out["backend"] == "mock"
    assert out["say_id"] == "S R, two zero four one eight"  # spoken digit by digit
    ((_, req, key),) = rig.writes()
    assert key == cid and req.created_by == f"user-{UID_HASH}"  # never the raw uid
    stored = await rig.store.get(cid)
    assert stored.status == "committed" and stored.external_id == "SR-20418"
    assert rig.statuses() == ["pending", "committed"]


async def test_remote_fix_runs_the_post_check_right_after_execute():
    rig = Rig()
    cid = (await rig.propose("remote_fix", FIX_ARGS))["confirmation_id"]
    out = await rig.confirm(cid, text="ok, pannunga")
    assert [c[0] for c in rig.log.calls] == ["execute", "diagnose"]
    assert rig.log.calls[0][3] == cid and rig.log.calls[1] == ("diagnose", "SVC-88107", "wifi")
    assert out["post_check"] == {
        "flag": "ok",
        "summary_en": "Wi-Fi on 5 GHz channel 36, 2 neighbours",
    }
    assert rig.events[-1].status == "committed" and rig.events[-1].post_check.flag == "ok"


async def test_reprovision_readback_always_warns_about_two_minutes_offline():
    rig = Rig()
    args = {"service_id": "SVC-88107", "action": "reprovision_ont", "reason_en": "config drift"}
    out = await rig.propose("remote_fix", args)
    assert "offline for about 2 minutes" in out["readback_text"]


@pytest.mark.parametrize(
    "text",
    ["சரி", "ஓகே", "problem illa, podunga", "ok confirm", "Seri seri", "correct", "கரெக்ட்",
     "கரெக்ட், போடுங்க"],
)  # fmt: skip
async def test_explicit_yes_variants_commit(text):
    rig = Rig()
    cid = (await rig.propose())["confirmation_id"]
    assert (await rig.confirm(cid, text=text))["status"] == "committed"


@pytest.mark.parametrize("text", ["not correct", "கரெக்ட் இல்ல", "wrong"])
async def test_not_correct_or_wrong_is_refused_and_writes_nothing(text):
    rig = Rig()
    cid = (await rig.propose(turn=3))["confirmation_id"]
    out = await rig.confirm(cid, text=text, turn=4)
    assert out["status"] == "refused" and out["reason"] == "no_explicit_confirmation"
    assert rig.writes() == [] and (await rig.store.get(cid)).status == "pending"


async def test_ui_tap_commits_in_the_same_turn_without_a_transcript():
    rig = Rig()
    cid = (await rig.propose(turn=3))["confirmation_id"]
    out = await rig.confirm(cid, text=None, turn=3, via="ui")
    assert out["status"] == "committed" and len(rig.writes()) == 1
    assert (await rig.store.get(cid)).decided_via == "ui"


# ------------------------------------------------------------------ refusals (status stays pending)
@pytest.mark.parametrize(
    ("text", "turn"),
    [
        ("sari, podunga", 3),
        ("hmm", 4),
        ("what?", 4),
        ("ok wait venam", 4),
        ("illai, venam", 4),
        ("", 4),
        (None, 4),
    ],
)
async def test_refusals_keep_the_action_pending_and_call_nothing(text, turn):
    rig = Rig()
    cid = (await rig.propose(turn=3))["confirmation_id"]
    out = await rig.confirm(cid, text=text, turn=turn)
    RefusedResult.model_validate(out)
    assert out["reason"] == ("same_turn" if turn == 3 else "no_explicit_confirmation")
    stored = await rig.store.get(cid)
    assert stored.status == "pending" and stored.refusals == 1 and rig.writes() == []
    assert rig.statuses() == ["pending", "refused"]
    assert (await rig.confirm(cid, text="sari", turn=5))["status"] == "committed"  # still usable


async def test_expired_other_session_and_already_decided():
    rig = Rig()
    cid = (await rig.propose())["confirmation_id"]
    assert (await rig.confirm(cid, session="s2"))["error"] == "not_found"
    assert (await rig.confirm("ca_doesnotexist"))["error"] == "not_found"
    assert (await rig.confirm(cid))["status"] == "committed"
    again = await rig.confirm(cid, turn=6)
    assert again["status"] == "refused" and again["reason"] == "already_decided"
    assert len(rig.writes()) == 1  # no second adapter call

    rig2 = Rig()
    cid2 = (await rig2.propose())["confirmation_id"]
    rig2.clock.now += timedelta(seconds=121)
    assert (await rig2.confirm(cid2))["status"] == "expired"
    assert (await rig2.store.get(cid2)).status == "expired" and rig2.writes() == []
    assert rig2.statuses()[-1] == "expired"


async def test_cancel_stores_cancelled_and_calls_nothing():
    rig = Rig()
    cid = (await rig.propose())["confirmation_id"]
    out = await rig.confirm(cid, text="venam", decision="cancel", turn=3)
    assert out["status"] == "cancelled" and rig.writes() == []
    assert (await rig.store.get(cid)).status == "cancelled"
    assert (await rig.confirm(cid, turn=5))["reason"] == "already_decided"


async def test_adapter_failure_is_failed_and_does_not_count_as_a_write():
    rig = Rig(max_writes=1, fail_sr=True)
    cid = (await rig.propose())["confirmation_id"]
    out = await rig.confirm(cid)
    assert out["error"] == "backend_unavailable" and "instruction" in out
    assert (await rig.store.get(cid)).status == "failed" and rig.statuses()[-1] == "failed"
    assert "confirmation_id" in await rig.propose()  # the failed write left the limit untouched


async def test_one_write_timeout_is_retried_at_once_with_the_same_key():
    """Decision 47: the relay retries an uncertain write itself before involving anyone."""
    rig = Rig(sr_timeouts=1)
    cid = (await rig.propose(turn=3))["confirmation_id"]
    out = await rig.confirm(cid)
    assert out["status"] == "committed" and [c[2] for c in rig.writes()] == [cid, cid]
    assert rig.statuses() == ["pending", "committed"] and rig.notes == []  # model answered directly


async def test_two_timeouts_mean_checking_then_the_background_check_reports_the_result():
    rig = Rig(sr_timeouts=2, max_writes=1)
    cid = (await rig.propose(turn=3))["confirmation_id"]
    rig.clock.now += timedelta(seconds=110)  # close to expiry
    out = await rig.confirm(cid)
    assert out["status"] == "checking" and "Don't ask for a new yes" in out["instruction"]
    stored = await rig.store.get(cid)
    assert stored.status == "pending" and stored.refusals == 0
    assert stored.expires_at == rig.clock.now + timedelta(seconds=120)  # window restarts
    assert rig.events[-1].status == "pending" and rig.events[-1].reason == "checking"
    await rig.settled()
    assert (await rig.store.get(cid)).status == "committed"
    assert [c[2] for c in rig.writes()] == [cid, cid, cid]  # one key: the backend dedups
    (note,) = rig.notes
    assert "committed" in note and "SR-20418" in note and note.startswith("(System update")
    assert "say_id S R, two zero four one eight" in note
    assert rig.statuses()[-1] == "committed"


async def test_a_confirm_or_tap_during_the_check_starts_no_second_write():
    rig = Rig(sr_timeouts=2)
    cid = (await rig.propose(turn=3))["confirmation_id"]
    rig.guard.recheck_every_s = 0.2
    assert (await rig.confirm(cid))["status"] == "checking"
    writes_so_far = len(rig.writes())
    assert (await rig.confirm(cid, text=None, via="ui"))["status"] == "checking"
    assert (await rig.confirm(cid, turn=6))["status"] == "checking"
    assert len(rig.writes()) == writes_so_far
    rig.clock.now += timedelta(seconds=500)
    assert await rig.guard.expire_stale("s1", rig.emit) == 0  # never expired mid-write
    await rig.settled()
    assert (await rig.store.get(cid)).status == "committed"


async def test_when_every_check_is_uncertain_it_stays_pending_and_kural_asks():
    rig = Rig(fail_execute=True)
    cid = (await rig.propose("remote_fix", FIX_ARGS))["confirmation_id"]
    assert (await rig.confirm(cid))["status"] == "checking"
    await rig.settled()
    assert (await rig.store.get(cid)).status == "pending"  # never reported as done
    assert [c[0] for c in rig.log.calls] == ["execute"] * 4  # 2 now + 2 re-checks, no post-check
    (note,) = rig.notes
    assert "unknown" in note and "try again" in note
    assert rig.events[-1].reason == "outcome_unknown"


async def test_a_slow_backend_answers_checking_in_time_and_the_result_follows():
    rig = Rig(sr_delay=0.3, answer_within_s=0.05)
    cid = (await rig.propose(turn=3))["confirmation_id"]
    out = await rig.confirm(cid)
    assert out["status"] == "checking" and rig.events[-1].reason == "checking"
    await rig.settled()
    (note,) = rig.notes
    assert "committed" in note and "SR-20418" in note
    assert len(rig.writes()) == 1


async def test_a_backend_that_reports_failed_is_failed_without_a_post_check():
    rig = Rig(action_status="failed")
    cid = (await rig.propose("remote_fix", FIX_ARGS))["confirmation_id"]
    out = await rig.confirm(cid)
    assert out["error"] == "backend_unavailable" and [c[0] for c in rig.log.calls] == ["execute"]


async def test_concurrent_voice_and_ui_confirms_write_exactly_once():
    rig = Rig()
    cid = (await rig.propose(turn=3))["confirmation_id"]
    a, b = await asyncio.gather(rig.confirm(cid, turn=4), rig.confirm(cid, text=None, via="ui"))
    assert sorted([a.get("status"), b.get("status")]) == ["checking", "committed"]  # 2nd: in flight
    assert len(rig.writes()) == 1


# ------------------------------------------------------------------ propose validation
@pytest.mark.parametrize(
    ("action_type", "payload", "detail"),
    [
        ("create_service_request", {**SR_ARGS, "service_id": "SVC-99999"}, "unknown service"),
        (
            "create_service_request",
            {k: v for k, v in SR_ARGS.items() if k != "service_id"},
            "service_id or cabinet_id",
        ),
        (
            "create_service_request",
            {**SR_ARGS, "service_id": None, "cabinet_id": "CAB-C99"},
            "unknown cabinet",
        ),
        (
            "create_service_request",
            {**SR_ARGS, "parts": [{"part_no": "WARP-DRIVE", "qty": 1}]},
            "unknown part",
        ),
        ("create_service_request", {**SR_ARGS, "priority": "P9"}, "priority"),
        ("remote_fix", {**FIX_ARGS, "service_id": "SVC-99999"}, "unknown service"),
        ("remote_fix", {**FIX_ARGS, "action": "resync_dth_entitlement", "params": {}}, "ftth"),
        ("remote_fix", {**FIX_ARGS, "service_id": "SVC-88124"}, "dth"),
        ("remote_fix", {**FIX_ARGS, "params": {"band": "2.4", "channel": 13}}, "channel 13"),
        ("remote_fix", {**FIX_ARGS, "params": {"channel": 36}}, "band"),
        ("remote_fix", {**FIX_ARGS, "action": "set_wifi_band", "params": {}}, "band"),
    ],
)
async def test_propose_validation_refuses_and_stores_nothing(action_type, payload, detail):
    rig = Rig()
    out = await rig.propose(action_type, payload)
    RefusedResult.model_validate(out)
    assert out["reason"] == "validation" and detail in out["detail"]
    assert rig.store.items == {} and rig.events == []


async def test_ids_are_normalised_and_a_known_cabinet_alone_is_enough():
    rig = Rig()
    out = await rig.propose(
        payload={
            **SR_ARGS,
            "service_id": None,
            "cabinet_id": "C-14",
            "parts": [{"part_no": "SPLITTER-1X8", "qty": 1}],
        }
    )
    stored = await rig.store.get(out["confirmation_id"])
    assert stored.payload["cabinet_id"] == "CAB-C14" and "CAB-C14" in out["readback_text"]
    out2 = await rig.propose("remote_fix", {**FIX_ARGS, "service_id": "88107"})
    assert (await rig.store.get(out2["confirmation_id"])).payload["service_id"] == "SVC-88107"


async def test_a_repeated_identical_propose_returns_the_same_pending_action():
    """Live run: the model called propose_remote_fix 3x in one turn → 3 cards. Now one."""
    rig = Rig()
    first = await rig.propose("remote_fix", FIX_ARGS)
    again = await rig.propose("remote_fix", dict(FIX_ARGS), turn=3)
    assert again["confirmation_id"] == first["confirmation_id"]
    assert len(rig.store.items) == 1 and rig.statuses() == ["pending"]
    other = await rig.propose("remote_fix", {**FIX_ARGS, "params": {"band": "5", "channel": 40}})
    assert other["confirmation_id"] != first["confirmation_id"]  # a different fix is new
    rig.clock.now += timedelta(seconds=121)  # once expired, the same fix is a new proposal
    late = await rig.propose("remote_fix", FIX_ARGS)
    assert late["confirmation_id"] not in (first["confirmation_id"], other["confirmation_id"])


def open_sr(sr_id: str, team: str, service_id: str | None, cabinet_id: str | None):  # noqa: ANN201
    return ServiceRequestSummary(sr_id=sr_id, status="open", team=team, service_id=service_id,
                                 cabinet_id=cabinet_id, summary_en="x")  # fmt: skip


@pytest.mark.parametrize(
    ("existing", "payload", "dup"),
    [
        # the A2 live run: a cabinet-wide fibre SR is open; a new cabinet-wide one is a duplicate
        (open_sr("SR-20004", "fibre", None, "CAB-C14"),
         {**SR_ARGS, "service_id": None, "cabinet_id": "CAB-C14"}, "SR-20004"),
        # ...and it also covers a service on that cabinet
        (open_sr("SR-20004", "fibre", None, "CAB-C14"), SR_ARGS, "SR-20004"),
        # same service, same team
        (open_sr("SR-20007", "fibre", "SVC-88107", "CAB-C14"), SR_ARGS, "SR-20007"),
        # another service's fibre SR on the same cabinet is not a duplicate
        (open_sr("SR-20008", "fibre", "SVC-88108", "CAB-C14"), SR_ARGS, None),
        # same service, another team is not a duplicate
        (open_sr("SR-20009", "noc", "SVC-88107", "CAB-C14"), SR_ARGS, None),
    ],
)  # fmt: skip
async def test_a_duplicate_open_sr_is_refused_with_its_id(existing, payload, dup):
    rig = Rig()
    rig.guard.sr.open = [existing]
    out = await rig.propose(payload=payload)
    if dup is None:
        assert "confirmation_id" in out
        return
    assert out["status"] == "refused" and out["reason"] == "duplicate_open_sr"
    assert dup in out["detail"] and dup in out["instruction"] and rig.store.items == {}
    assert say_id(dup) in out["instruction"]


async def test_a_new_proposal_supersedes_the_previous_pending_one():
    """Decision 48: one pending action = the one on the card; confirm can't reach an old one."""
    rig = Rig()
    old = (await rig.propose("remote_fix", FIX_ARGS))["confirmation_id"]
    new = (await rig.propose("remote_fix", {**FIX_ARGS, "params": {"band": "5", "channel": 40}}))[
        "confirmation_id"
    ]
    assert (await rig.store.get(old)).status == "cancelled"
    assert (await rig.store.get(new)).status == "pending"
    cancel = next(e for e in rig.events if e.confirmation_id == old and e.status == "cancelled")
    assert cancel.reason == "superseded"
    assert (await rig.confirm(old))["reason"] == "already_decided" and rig.writes() == []
    assert (await rig.confirm(new))["status"] == "committed"


async def test_rate_limit_refuses_propose_and_stores_nothing():
    rig = Rig(max_writes=1)
    cid = (await rig.propose())["confirmation_id"]
    await rig.confirm(cid)
    out = await rig.propose()
    assert out["status"] == "refused" and out["reason"] == "rate_limited"
    assert len(rig.store.items) == 1
    other = await rig.propose(session="s2")  # the limit is per session
    assert "confirmation_id" in other


async def test_expire_stale_expires_only_actions_past_their_ttl():
    rig = Rig()
    cid = (await rig.propose())["confirmation_id"]
    rig.clock.now += timedelta(seconds=100)
    assert await rig.guard.expire_stale("s1", rig.emit) == 0
    assert (await rig.store.get(cid)).status == "pending"
    rig.clock.now += timedelta(seconds=30)  # 130 s > 120 s TTL
    assert await rig.guard.expire_stale("s1", rig.emit) == 1
    assert (await rig.store.get(cid)).status == "expired" and rig.statuses()[-1] == "expired"


# ------------------------------------------------------------------ the only write path
def test_no_adapter_write_calls_outside_the_guard_and_the_adapters():
    root = Path(__file__).resolve().parents[2] / "src" / "kural"
    allowed = {root / "relay" / "guard.py"} | set((root / "relay" / "adapters").glob("*.py"))
    # Reviewed non-adapter calls that share the method name (stores, not backends). Any new
    # `.create(` / `.execute(` anywhere else fails this test until it is reviewed and listed.
    reviewed = {
        ("pending_store.py", "self._ref(action.confirmation_id).create("),  # Firestore doc
        ("ws_handler.py", "deps.store.create("),  # SessionStore
    }
    pattern = re.compile(r"\.(create|execute)\(")
    offenders = [
        f"{p.relative_to(root)}:{n}: {line.strip()}"
        for p in root.rglob("*.py")
        if p not in allowed and "ops_mock" not in p.parts  # ops-mock is the backend itself
        for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1)
        if pattern.search(line)
        and "create_task" not in line
        and not any(p.name == f and snippet in line for f, snippet in reviewed)
    ]
    assert offenders == [], offenders


@pytest.mark.parametrize(
    ("external_id", "spoken"),
    [
        ("SR-20001", "S R, two zero zero zero one"),
        ("RA-0007", "R A, zero zero zero seven"),
        ("SVC-88107", "S V C, eight eight one zero seven"),
        ("CAB-C14", "C A B, C one four"),
        ("", ""),
    ],
)
def test_say_id_spells_ids_letter_by_letter_and_digit_by_digit(external_id, spoken):
    """IDs are read one character at a time, never as numbers ("twenty thousand one")."""
    assert say_id(external_id) == spoken
