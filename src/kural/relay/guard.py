"""ConfirmationGuard (T12): the only path to adapter writes (CLAUDE.md §8 rule 1).

Spec: contracts/data-models.md §4. Deterministic code, no LLM. `propose` validates and stores a
pending action with a template read-back; `confirm` runs every check (session, expiry, decided,
later turn for voice, explicit yes) and only then calls `ServiceRequestAdapter.create` or
`NetworkOpsAdapter.execute` with `idempotency_key = confirmation_id`. After a remote fix it
re-runs diagnostics as `post_check`. A per-ID lock plus an atomic store transition mean two
confirms racing write once; the idempotency key covers two relay instances.
"""

from __future__ import annotations

import asyncio
import logging
import secrets
import string
from collections import defaultdict
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any, Literal, Protocol

from pydantic import ValidationError

from kural.relay.adapters.base import AdapterError
from kural.relay.guard_tokens import check
from kural.relay.pending_store import PendingStore
from kural.relay.tool_handlers.ids import cabinet_id, service_id
from kural.shared import prompts
from kural.shared.models import (
    ActionUpdateMsg,
    PendingAction,
    PostCheck,
    ProposeRemoteFixArgs,
    ProposeServiceRequestArgs,
    RemoteActionCreate,
    ServiceRequestCreate,
)

log = logging.getLogger("kural.relay.guard")
Emit = Callable[[Any], Awaitable[None]]
Notify = Callable[[str], Awaitable[None]]  # a relay note to the model (push_context)
Via = Literal["voice", "ui"]

FTTH_ACTIONS = {"reboot_ont", "change_wifi_channel", "set_wifi_band", "reprovision_ont"}
DTH_ACTIONS = {"resync_dth_entitlement"}
CHANNELS = {"2.4": {1, 6, 11}, "5": {36, 40, 44, 48, 149, 153, 157, 161}}
POST_CHECK_SCOPE = {
    "change_wifi_channel": "wifi",
    "set_wifi_band": "wifi",
    "reboot_ont": "line",
    "reprovision_ont": "line",
    "resync_dth_entitlement": "dth",
}

# Read-back templates (English, short; the model reads them out in the user's language)
FIX_READBACK = {
    "reboot_ont": "Reboot the ONT for {sid}.",
    "change_wifi_channel": "Move the Wi-Fi of {sid} to {band} GHz channel {channel}.",
    "set_wifi_band": "Set the Wi-Fi of {sid} to the {band} GHz band.",
    "resync_dth_entitlement": "Resync the DTH entitlement for {sid}.",
    "reprovision_ont": "Reprovision the ONT for {sid}; customer offline for about 2 minutes.",
}

# Tool results (contracts/data-models.md §2)
PROPOSE_REFUSED = "Tell the user briefly and ask how to proceed."
READ_BACK_AGAIN = "Read the summary back again and ask for a clear yes."
RESULTS: dict[str, dict[str, str]] = {
    "not_found": {
        "error": "not_found",
        "instruction": "That confirmation is not known; propose the action again if needed.",
    },
    "expired": {
        "status": "expired",
        "instruction": "The confirmation expired; propose the action again if still needed.",
    },
    "cancelled": {"status": "cancelled", "instruction": "Tell the user it is cancelled."},
    "checking": {
        "status": "checking",
        "reason": "outcome_unknown",
        "instruction": "The system is slow to confirm. Say you are checking with it. Don't ask"
        " for a new yes and don't say it is done; the result follows.",
    },
    "unknown": {
        "status": "unknown",
        "reason": "outcome_unknown",
        "instruction": "The system could not confirm it. Ask whether to try again: a yes"
        " retries the same request, so nothing is duplicated. Don't say it was done.",
    },
    "failed": {
        "error": "backend_unavailable",
        "instruction": "Apologise briefly; the change was not confirmed. Offer to try again.",
    },
}


class _Waiter:
    """Whether confirm() stopped waiting (then the outcome goes to the model as a note)."""

    gave_up = False


class CabinetDirectory(Protocol):
    async def known_cabinet(self, cabinet_id: str) -> bool: ...


class Refusal(Exception):
    """A propose the guard refuses (validation by default)."""

    def __init__(self, detail: str, reason: str = "validation", instruction: str | None = None):
        super().__init__(detail)
        self.reason, self.instruction = reason, instruction


def _refused(reason: str, instruction: str, detail: str | None = None) -> dict[str, Any]:
    out = {"status": "refused", "reason": reason, "instruction": instruction}
    return out | ({"detail": detail[:200]} if detail else {})


def _new_id() -> str:
    alphabet = string.ascii_letters + string.digits
    return "ca_" + "".join(secrets.choice(alphabet) for _ in range(12))


def _pydantic_detail(exc: ValidationError) -> str:
    return "; ".join(
        f"{'.'.join(str(p) for p in e['loc']) or 'payload'}: {e['msg']}" for e in exc.errors()
    )


class ConfirmationGuard:
    """propose / confirm / expire_stale for create_service_request and remote_fix."""

    def __init__(
        self,
        *,
        store: PendingStore,
        sr: Any,
        netops: Any,
        stock: Any,
        cabinets: CabinetDirectory,
        ttl_s: int,
        max_writes: int,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        answer_within_s: float = 12.0,
        recheck_every_s: float = 10.0,
        recheck_attempts: int = 3,
    ) -> None:
        self.store, self.sr, self.netops, self.stock = store, sr, netops, stock
        self.cabinets, self.ttl_s, self.max_writes, self.clock = cabinets, ttl_s, max_writes, clock
        self.answer_within_s = answer_within_s  # the model hears "checking" after this
        self.recheck_every_s, self.recheck_attempts = recheck_every_s, recheck_attempts
        self._locks: defaultdict[str, asyncio.Lock] = defaultdict(asyncio.Lock)
        self._in_flight: set[str] = set()  # a write (or its re-checks) is running
        self._tasks: set[asyncio.Task] = set()

    # ------------------------------------------------------------------ propose
    async def propose(
        self,
        *,
        session_id: str,
        turn: int,
        uid_hash: str,
        action_type: str,
        payload: dict[str, Any],
        emit: Emit | None,
    ) -> dict[str, Any]:
        """Validate, rate-limit, store a pending action; returns ProposeResult or refused."""
        try:
            clean, readback = await self._validate(action_type, payload, uid_hash)
        except Refusal as exc:
            return _refused(exc.reason, exc.instruction or PROPOSE_REFUSED, str(exc))
        if await self.store.count_committed(session_id) >= self.max_writes:
            return _refused("rate_limited", PROPOSE_REFUSED, "write limit for this session reached")
        if same := await self._same_pending(session_id, action_type, clean):
            return _propose_result(same)  # the model repeated itself: one card, one ID
        now = self.clock()
        action = PendingAction(
            confirmation_id=_new_id(),
            session_id=session_id,
            uid_hash=uid_hash,
            action_type=action_type,
            payload=clean,
            readback_text=readback,
            propose_turn=turn,
            expires_at=now + timedelta(seconds=self.ttl_s),
            created_at=now,
        )
        await self.store.create(action)
        await self._supersede(session_id, action.confirmation_id, emit)
        await self._emit(emit, action, "pending", readback_text=readback, payload=clean)
        return _propose_result(action)

    async def _supersede(self, session_id: str, keep: str, emit: Emit | None) -> None:
        """One pending action per session: the newest, the one on the card (decision 48)."""
        now = self.clock()
        for old in await self.store.list_pending(session_id):
            if old.confirmation_id == keep or old.confirmation_id in self._in_flight:
                continue
            stamp = {"status": "cancelled", "decided_at": now}
            if await self.store.transition(old.confirmation_id, "pending", stamp):
                await self._emit(emit, old, "cancelled", reason="superseded")

    async def _same_pending(
        self, session_id: str, action_type: str, payload: dict[str, Any]
    ) -> PendingAction | None:
        """An unexpired pending action of this session with the same type and payload."""
        now = self.clock()
        for action in await self.store.list_pending(session_id):
            same = action.action_type == action_type and action.payload == payload
            if same and now < action.expires_at:
                return action
        return None

    async def _validate(
        self, action_type: str, payload: dict[str, Any], uid_hash: str
    ) -> tuple[dict[str, Any], str]:
        if action_type == "create_service_request":
            return await self._validate_sr(payload, uid_hash)
        if action_type == "remote_fix":
            return await self._validate_fix(payload, uid_hash)
        raise Refusal(f"unsupported action {action_type}")

    async def _validate_sr(self, payload: dict[str, Any], uid_hash: str) -> tuple[dict, str]:
        try:
            args = ProposeServiceRequestArgs.model_validate(payload)
            req = ServiceRequestCreate(
                **args.model_dump(), created_by=f"user-{uid_hash}"
            ).model_copy(
                update={
                    "service_id": service_id(args.service_id),
                    "cabinet_id": cabinet_id(args.cabinet_id),
                }
            )
        except ValidationError as exc:
            raise Refusal(_pydantic_detail(exc)) from exc
        svc = await self._service(req.service_id) if req.service_id else None
        if req.cabinet_id and not await self.cabinets.known_cabinet(req.cabinet_id):
            raise Refusal(f"unknown cabinet {req.cabinet_id}")
        if dup := await self._duplicate_sr(req, svc.cabinet_id if svc else None):
            target = f"service {req.service_id}" if req.service_id else f"cabinet {req.cabinet_id}"
            raise Refusal(
                f"{dup} is already open for {target} ({req.team} team)",
                reason="duplicate_open_sr",
                instruction=f"Tell the engineer {dup} is already open for this, so no new SR is"
                f' raised; say the ID as "{say_id(dup)}". Don\'t propose it again.',
            )
        for part in req.parts:
            if not any(i.part_no == part.part_no for i in await self.stock.lookup(part.part_no)):
                raise Refusal(f"unknown part {part.part_no}")
        clean = req.model_dump(mode="json", exclude={"created_by", "source"})
        return clean, _sr_readback(req)

    async def _duplicate_sr(self, req: ServiceRequestCreate, svc_cabinet: str | None) -> str | None:
        """An open SR already covering this one (decision 49), or None.

        Same team, and: the same service, or a cabinet-wide SR (no service) on the cabinet the
        new SR is about. Another service's SR on the same cabinet is not a duplicate.
        """
        cabinet = req.cabinet_id or svc_cabinet
        candidates = []
        if req.service_id:
            candidates += await self.sr.list_open(service_id=req.service_id)
        if cabinet:
            candidates += [
                o for o in await self.sr.list_open(cabinet_id=cabinet) if not o.service_id
            ]
        same_team = sorted({o.sr_id for o in candidates if o.team == req.team})
        return same_team[0] if same_team else None

    async def _validate_fix(self, payload: dict[str, Any], uid_hash: str) -> tuple[dict, str]:
        try:
            args = ProposeRemoteFixArgs.model_validate(payload)
        except ValidationError as exc:
            raise Refusal(_pydantic_detail(exc)) from exc
        sid = service_id(args.service_id) or args.service_id
        svc_type = (await self._service(sid)).service_type
        allowed = FTTH_ACTIONS if svc_type == "ftth" else DTH_ACTIONS
        if args.action not in allowed:
            raise Refusal(f"{args.action} does not fit a {svc_type} service")
        band, channel = args.params.band, args.params.channel
        if args.action in ("change_wifi_channel", "set_wifi_band") and band is None:
            raise Refusal(f"{args.action} needs a band")
        if args.action == "change_wifi_channel" and channel not in CHANNELS[band or ""]:
            raise Refusal(f"channel {channel} is not allowed on {band} GHz")
        clean = {"service_id": sid} | args.model_dump(mode="json", exclude={"service_id"})
        readback = FIX_READBACK[args.action].format(sid=sid, band=band, channel=channel)
        return clean, readback + " Confirm?"

    async def _service(self, sid: str) -> Any:
        try:
            return await self.netops.get_service(sid)
        except AdapterError as exc:
            if exc.code == "not_found":
                raise Refusal(f"unknown service {sid}") from exc
            raise  # backend trouble is not a validation failure

    # ------------------------------------------------------------------ confirm
    async def confirm(
        self,
        *,
        session_id: str,
        turn: int,
        confirmation_id: str,
        decision: str,
        latest_user_transcript: str | None,
        via: Via,
        emit: Emit | None,
        notify: Notify | None = None,
    ) -> dict[str, Any]:
        """Every check of §4, then the write (with the same key on every retry).

        Returns within `answer_within_s`: if the backend is slower, the model hears "checking"
        and gets the final outcome later through `notify` (a relay note), never a guess.
        """
        await self.expire_stale(session_id, emit)
        async with self._locks[confirmation_id]:
            action = await self.store.get(confirmation_id)
            if action is None or action.session_id != session_id:
                return RESULTS["not_found"]
            if action.status == "expired":
                return RESULTS["expired"]
            if action.status != "pending":
                return _refused(
                    "already_decided", "Tell the user the outcome; don't confirm again."
                )
            if confirmation_id in self._in_flight:  # already being written: never twice
                return RESULTS["checking"]
            if decision == "cancel":
                return await self._finish(action, "cancelled", via, emit, RESULTS["cancelled"])
            reason = self._refusal_reason(action, turn, latest_user_transcript, via)
            if reason:
                await self.store.add_refusal(confirmation_id)
                await self._emit(emit, action, "refused", reason=reason)
                return _refused(reason, READ_BACK_AGAIN)
            self._in_flight.add(confirmation_id)
        waiter = _Waiter()
        task = self._spawn(self._settle(action, via, emit, notify, waiter))
        done, _ = await asyncio.wait({task}, timeout=self.answer_within_s)
        if task in done:
            return task.result()
        waiter.gave_up = True  # the outcome will reach the model as a note
        await self._emit(emit, action, "pending", reason="checking")
        return RESULTS["checking"]

    @staticmethod
    def _refusal_reason(action: PendingAction, turn: int, text: str | None, via: Via) -> str | None:
        if via == "ui":
            return None  # an explicit tap; may come in the same turn as the read-back
        if turn <= action.propose_turn:
            return "same_turn"
        return None if check(text or "").passed else "no_explicit_confirmation"

    async def _settle(
        self, action: PendingAction, via: Via, emit: Emit | None, notify: Notify | None,
        waiter: _Waiter,
    ) -> dict[str, Any]:  # fmt: skip
        """Write; on an uncertain error retry once at once with the same key (decision 47)."""
        cid = action.confirmation_id
        try:
            kind, data = await self._attempt(action)
            if kind == "uncertain":
                kind, data = await self._attempt(action)  # safe: same idempotency key
            if kind == "uncertain":  # still unknown: keep checking in the background
                await self._keep_pending(action, emit, "checking")
                self._spawn(self._recheck(action, via, emit, notify))
                return RESULTS["checking"]
            outcome = await self._conclude(action, via, emit, kind, data)
            self._in_flight.discard(cid)
            if waiter.gave_up:
                await self._notify(notify, action, outcome)
            return outcome
        except BaseException:
            self._in_flight.discard(cid)
            raise

    async def _recheck(
        self, action: PendingAction, via: Via, emit: Emit | None, notify: Notify | None
    ) -> None:
        """Retry the same write (same key) a few times; report only what the backend says."""
        try:
            for _ in range(self.recheck_attempts):
                await asyncio.sleep(self.recheck_every_s)
                kind, data = await self._attempt(action)
                if kind != "uncertain":
                    outcome = await self._conclude(action, via, emit, kind, data)
                    await self._notify(notify, action, outcome)
                    return
            await self._keep_pending(action, emit, "outcome_unknown")
            await self._notify(notify, action, RESULTS["unknown"])
        except Exception:  # noqa: BLE001 - a closed session must not crash the loop
            log.warning("re-check failed", exc_info=True,
                        extra={"fields": {"confirmation_id": action.confirmation_id}})  # fmt: skip
        finally:
            self._in_flight.discard(action.confirmation_id)

    async def _attempt(self, action: PendingAction) -> tuple[str, Any]:
        """One adapter write → ("ok", result) | ("failed", None) | ("uncertain", None)."""
        fields = {"session_id": action.session_id, "confirmation_id": action.confirmation_id,
                  "action_type": action.action_type, "hop": "adapter_write"}  # fmt: skip
        try:
            result = await self._write(action)
        except (AdapterError, TimeoutError, OSError) as exc:
            if isinstance(exc, AdapterError) and not exc.uncertain:
                log.warning("guarded write failed: %s", exc, extra={"fields": fields})
                return "failed", None
            log.warning("guarded write outcome unknown: %s", exc, extra={"fields": fields})
            return "uncertain", None
        except ValidationError as exc:  # the stored payload no longer validates: definite
            log.warning("guarded write failed: %s", exc, extra={"fields": fields})
            return "failed", None
        if result is None:
            log.warning("backend reported the action failed", extra={"fields": fields})
            return "failed", None
        log.info("guarded write committed", extra={"fields": fields | {"external_id": result[0]}})
        return "ok", result

    async def _conclude(
        self, action: PendingAction, via: Via, emit: Emit | None, kind: str, data: Any
    ) -> dict[str, Any]:
        """Store and emit a definite outcome: committed (backend confirmed) or failed."""
        if kind != "ok":
            return await self._finish(action, "failed", via, emit, RESULTS["failed"])
        external_id, url, backend, post_check = data
        updates = {"external_id": external_id, "url": url, "backend": backend,
                   "post_check": post_check.model_dump() if post_check else None}  # fmt: skip
        out = {"status": "committed"} | {k: v for k, v in updates.items() if v is not None}
        out["say_id"] = say_id(external_id)  # for the model only; not stored or sent to the screen
        return await self._finish(action, "committed", via, emit, out, updates)

    async def _keep_pending(self, action: PendingAction, emit: Emit | None, reason: str) -> None:
        """Outcome unknown: stay pending, restart the retry window, tell the screen."""
        expires = max(action.expires_at, self.clock() + timedelta(seconds=self.ttl_s))
        await self.store.transition(action.confirmation_id, "pending", {"expires_at": expires})
        await self._emit(emit, action, "pending", reason=reason)

    async def _notify(self, notify: Notify | None, action: PendingAction, outcome: dict) -> None:
        if notify is None:
            return
        note = prompts.load("action_result_note", 1).format(
            action_type=action.action_type, confirmation_id=action.confirmation_id,
            outcome=outcome_text(outcome),
        )  # fmt: skip
        await notify(note)

    def _spawn(self, coro: Awaitable[Any]) -> asyncio.Task:
        task = asyncio.ensure_future(coro)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return task

    async def _write(self, action: PendingAction) -> tuple | None:
        """The adapter call (re-validated payload); None when the backend reports failure."""
        created_by = f"user-{action.uid_hash}"
        if action.action_type == "create_service_request":
            req = ServiceRequestCreate(**action.payload, created_by=created_by)
            sr = await self.sr.create(req, idempotency_key=action.confirmation_id)
            return sr.sr_id, sr.url, self.sr.backend, None
        sid = action.payload["service_id"]
        fix = RemoteActionCreate(
            **{k: v for k, v in action.payload.items() if k != "service_id"}, created_by=created_by
        )
        done = await self.netops.execute(sid, fix, idempotency_key=action.confirmation_id)
        if done.status != "done":
            return None
        return done.action_id, None, self.netops.backend, await self._post_check(sid, fix.action)

    async def _post_check(self, sid: str, action: str) -> PostCheck:
        """Fresh diagnostics right after the fix: deterministic verification in code."""
        scope = POST_CHECK_SCOPE[action]
        try:
            diag = await self.netops.diagnose(sid, scope)
        except (AdapterError, TimeoutError, OSError) as exc:
            return PostCheck(flag="unknown", summary_en=f"Post-check could not run: {exc}"[:200])
        part = getattr(diag, scope, None)
        return PostCheck(flag=part.flag if part else "unknown", summary_en=diag.summary_en)

    async def _finish(
        self,
        action: PendingAction,
        status: str,
        via: Via,
        emit: Emit | None,
        result: dict[str, Any],
        updates: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        stamp = {"status": status, "decided_at": self.clock(), "decided_via": via}
        if not await self.store.transition(
            action.confirmation_id, "pending", stamp | (updates or {})
        ):
            return _refused("already_decided", "Tell the user the outcome; don't confirm again.")
        extra = {k: v for k, v in (updates or {}).items() if v is not None}
        if "post_check" in extra:
            extra["post_check"] = PostCheck.model_validate(extra["post_check"])
        await self._emit(emit, action, status, **extra)
        return result

    # ------------------------------------------------------------------ expiry
    async def expire_stale(self, session_id: str, emit: Emit | None) -> int:
        """Expire this session's pending actions past `expires_at`; returns how many."""
        now, count = self.clock(), 0
        for action in await self.store.list_pending(session_id):
            if action.confirmation_id in self._in_flight:
                continue  # a write or re-check is running: its outcome decides, not the clock
            if now >= action.expires_at and await self.store.transition(
                action.confirmation_id, "pending", {"status": "expired", "decided_at": now}
            ):
                count += 1
                await self._emit(emit, action, "expired")
        return count

    @staticmethod
    async def _emit(emit: Emit | None, action: PendingAction, status: str, **fields: Any) -> None:
        if emit is not None:
            await emit(
                ActionUpdateMsg(
                    confirmation_id=action.confirmation_id,
                    action_type=action.action_type,
                    status=status,
                    **fields,
                )
            )


_DIGITS = dict(
    zip("0123456789", "zero one two three four five six seven eight nine".split(), strict=True)
)


def say_id(external_id: str) -> str:
    """How to speak an ID: one character at a time ("SR-20001" → "S R, two zero zero zero one").

    The voice model otherwise reads the number part as a number ("twenty thousand one").
    """
    groups = [g for g in external_id.upper().split("-") if g]
    return ", ".join(" ".join(_DIGITS.get(c, c) for c in g) for g in groups)


def outcome_text(outcome: dict) -> str:
    """Short, model-readable outcome (status, ID, how to say it, reason, post-check)."""
    parts = [outcome.get("status") or outcome.get("error") or "unknown"]
    for key in ("external_id", "say_id", "reason"):
        if outcome.get(key):
            parts.append(f"{key} {outcome[key]}")
    if (check := outcome.get("post_check")) is not None:
        parts.append(f"post_check {check['flag']}: {check['summary_en']}")
    return ", ".join(parts)


def _propose_result(action: PendingAction) -> dict[str, Any]:
    return {
        "confirmation_id": action.confirmation_id,
        "readback_text": action.readback_text,
        "instruction": "Read this back in the user's language and wait for an explicit yes.",
    }


def _sr_readback(req: ServiceRequestCreate) -> str:
    if req.service_id and req.cabinet_id:
        target = f"service {req.service_id} (cabinet {req.cabinet_id})"
    else:
        target = f"service {req.service_id}" if req.service_id else f"cabinet {req.cabinet_id}"
    parts = ""
    if req.parts:
        parts = " Parts: " + ", ".join(f"{p.part_no} x{p.qty}" for p in req.parts) + "."
    summary = req.summary_en.rstrip(".")
    return (
        f"Raise a {req.priority} service request to the {req.team} team for {target}: "
        f"{summary}.{parts} Confirm?"
    )
