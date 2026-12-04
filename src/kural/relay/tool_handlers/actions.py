"""propose_service_request, propose_remote_fix, confirm_action → ConfirmationGuard (T12).

The handlers only translate a tool call into a guard call; every rule lives in the guard.
Voice confirmations use the turn's latest user transcript (or typed text) from the context.
"""

from __future__ import annotations

import asyncio
from typing import Any

from kural.relay.guard import ConfirmationGuard
from kural.relay.tools import TurnContext
from kural.shared.models import ConfirmActionArgs, ProposeRemoteFixArgs, ProposeServiceRequestArgs


class _ProposeHandler:
    action_type: str

    def __init__(self, guard: ConfirmationGuard) -> None:
        self.guard = guard

    async def run(self, args: Any, ctx: TurnContext) -> dict[str, Any]:
        result = await self.guard.propose(
            session_id=ctx.session_id,
            turn=ctx.turn,
            uid_hash=ctx.uid_hash,
            action_type=self.action_type,
            payload=args.model_dump(exclude_none=True),
            emit=ctx.emit,
        )
        if "readback_text" in result:  # checked against what Kural says this turn (T13 metric)
            ctx.readbacks.append(result["readback_text"])
        return result


class ProposeServiceRequestHandler(_ProposeHandler):
    name = "propose_service_request"
    args_model = ProposeServiceRequestArgs
    action_type = "create_service_request"


class ProposeRemoteFixHandler(_ProposeHandler):
    name = "propose_remote_fix"
    args_model = ProposeRemoteFixArgs
    action_type = "remote_fix"


class ConfirmActionHandler:
    name = "confirm_action"
    args_model = ConfirmActionArgs

    def __init__(self, guard: ConfirmationGuard) -> None:
        self.guard = guard

    async def run(self, args: ConfirmActionArgs, ctx: TurnContext) -> dict[str, Any]:
        # shielded: if the tool budget runs out, the write and its action_update still finish,
        # so the stored status and the screen stay right (the model just hears "timeout")
        return await asyncio.shield(
            self.guard.confirm(
                session_id=ctx.session_id,
                turn=ctx.turn,
                confirmation_id=args.confirmation_id.strip(),
                decision=args.decision,
                latest_user_transcript=ctx.latest_user_transcript,
                via="voice",
                emit=ctx.emit,
                notify=ctx.note,
            )
        )
