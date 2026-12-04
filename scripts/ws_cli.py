"""Talk to a running relay over /ws: stream a WAV (or send text), print events, save the reply.

    # PowerShell, three terminals (set the emulator host in terminals 2 and 3)
    firebase emulators:start --only auth --project kural-agent-indu
    $env:FIREBASE_AUTH_EMULATOR_HOST="localhost:9099"
    uv run python -m uvicorn kural.relay.main:app --port 8080
    uv run python scripts/ws_cli.py --wav spike/audio/06_tanglish.wav

Without --token, an anonymous user is signed up on the Auth emulator to get an ID token (local
only; the relay still verifies it with firebase-admin). The reply audio is written to
spike/out/ws_cli_reply.wav (24 kHz PCM16 mono).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
import wave
from pathlib import Path

import httpx
import websockets

from kural.shared.config import get_settings

FRAME_BYTES = 640  # 20 ms at 16 kHz PCM16
MIN_TAIL_S = 1.5  # silence after the speech, always
MAX_TAIL_S = 20.0  # keep "the mic open" with silence until the reply starts, up to this


class Mic:
    """What the streaming task shares with the event loop."""

    def __init__(self) -> None:
        self.speech_end: float | None = None  # perf_counter time when the speech ended
        self.heard = asyncio.Event()  # reply audio arrived after the speech ended


def emulator_token(host: str) -> str:
    """Anonymous sign-up on the Firebase Auth emulator → ID token."""
    url = f"http://{host}/identitytoolkit.googleapis.com/v1/accounts:signUp?key=local-emulator"
    resp = httpx.post(url, json={"returnSecureToken": True}, timeout=10)
    resp.raise_for_status()
    return resp.json()["idToken"]


def read_wav(path: Path) -> bytes:
    with wave.open(str(path), "rb") as w:
        if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (16000, 1, 2):
            raise SystemExit(f"{path}: need 16 kHz mono 16-bit")
        return w.readframes(w.getnframes())


async def stream_audio(ws, pcm: bytes, mic: Mic) -> None:  # noqa: ANN001
    """Send 20 ms frames at real-time pace, then silence like an open mic.

    A real mic keeps streaming after the engineer stops talking, and the Live API's activity
    detection needs that silence to close the turn; a client that just stops sending can leave
    the turn open for minutes. So silence continues until reply audio arrives (≥ MIN_TAIL_S,
    ≤ MAX_TAIL_S).
    """
    frames = [pcm[i : i + FRAME_BYTES] for i in range(0, len(pcm), FRAME_BYTES)]
    t0 = time.perf_counter()
    i = 0

    async def send(frame: bytes) -> None:
        nonlocal i
        await ws.send(frame)
        i += 1
        await asyncio.sleep(max(0.0, t0 + i * 0.02 - time.perf_counter()))

    for frame in frames:
        await send(frame)
    mic.speech_end = time.perf_counter()
    mic.heard.clear()
    while (tail := time.perf_counter() - mic.speech_end) < MIN_TAIL_S or (
        not mic.heard.is_set() and tail < MAX_TAIL_S
    ):
        await send(bytes(FRAME_BYTES))
    print(f"[cli] sent {i} frames ({tail:.1f} s of silence)", flush=True)


async def run(args: argparse.Namespace) -> int:
    """One session; returns 0, or 2 when no reply arrives within --timeout (a stall)."""
    s = get_settings()
    token = args.token or (
        emulator_token(s.firebase_auth_emulator_host) if s.firebase_auth_emulator_host else None
    )
    if not token:
        raise SystemExit("need --token, or FIREBASE_AUTH_EMULATOR_HOST for a local test user")
    reply = bytearray()
    try:
        await asyncio.wait_for(converse(args, token, reply), args.timeout)
        code = 0
    except TimeoutError:
        print(f"[cli] STALL: no complete reply within {args.timeout:.0f} s", flush=True)
        code = 2
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(args.out), "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(24000)
        w.writeframes(bytes(reply))
    print(f"[cli] reply audio {len(reply) / 48000:.1f} s -> {args.out}")
    return code


async def converse(args: argparse.Namespace, token: str, reply: bytearray) -> None:
    """Send the clip (or text); after each answered turn send the next --followup.

    A follow-up goes only after the clip has finished streaming and a turn with new reply audio
    has completed after that, so a short acknowledgement mid-clip doesn't trigger it. TTFA per
    turn: from the end of the clip's speech, or from sending a follow-up, to its first audio.
    """
    followups = list(args.followup or [])
    sender: asyncio.Task | None = None
    mic = Mic()
    asked_at: float | None = None  # when the current question was complete
    first_audio_at: float | None = None
    mark = 0  # reply bytes when the current question was complete
    n = 1
    async with websockets.connect(args.url, max_size=None) as ws:
        await ws.send(json.dumps({"type": "start", "id_token": token, "resume_handle": None}))
        async for message in ws:
            now = time.perf_counter()
            if sender is not None and asked_at is None and mic.speech_end is not None:
                asked_at, mark = mic.speech_end, len(reply)
            if isinstance(message, bytes):
                if mic.speech_end is not None:
                    mic.heard.set()
                if asked_at is not None and first_audio_at is None and len(reply) >= mark:
                    first_audio_at = now
                    print(f"[cli] turn {n} TTFA {now - asked_at:.2f} s", flush=True)
                reply.extend(message)
                continue
            event = json.loads(message)
            show(event)
            if event["type"] == "ready":
                if args.text:
                    await ws.send(json.dumps({"type": "text", "text": args.text}))
                    asked_at, mark = time.perf_counter(), len(reply)
                else:
                    sender = asyncio.create_task(stream_audio(ws, read_wav(args.wav), mic))
            spoken = sender is None or mic.speech_end is not None  # never mid-clip
            answered = spoken and asked_at is not None and len(reply) > mark
            if event["type"] == "turn_complete" and answered:
                if not followups:
                    break
                text = followups.pop(0)
                print(f"[cli] follow-up: {text}", flush=True)
                await ws.send(json.dumps({"type": "text", "text": text}))
                asked_at, mark, first_audio_at, n = time.perf_counter(), len(reply), None, n + 1
        if sender:
            sender.cancel()
        await ws.send(json.dumps({"type": "stop"}))


def show(event: dict) -> None:
    kind = event["type"]
    if kind == "transcript":
        if event["final"]:
            print(f"{event['role'].upper():5} [{event.get('lang')}]: {event['text']}", flush=True)
    elif kind in ("tool", "interrupted", "turn_complete", "go_away", "reconnecting", "error"):
        rest = {k: v for k, v in event.items() if k != "type"}
        print(f"[{kind}] {json.dumps(rest, ensure_ascii=False)}")
    elif kind == "ready":
        print(f"[ready] session={event['session_id']} model={event.get('model_id')}")
    elif kind == "citations":
        ids = ", ".join(f"{i['chunk_id']} ({i['lang']})" for i in event["items"])
        print(f"[citations] {ids}", flush=True)
    elif kind == "action_update":
        keep = ("status", "confirmation_id", "readback_text", "external_id", "reason", "post_check")
        shown = {k: event[k] for k in keep if event.get(k)}
        print(f"[action] {json.dumps(shown, ensure_ascii=False)}", flush=True)
    elif kind == "latency":
        hops = {k: v for k, v in event["hops"].items() if v is not None}
        print(f"[latency] turn {event['turn_id']} grounded={event['grounded']} "
              f"cost=${event.get('cost_est_usd')} readback={event.get('readback_matched')} "
              f"hops={hops}", flush=True)  # fmt: skip
    elif kind == "resume_update":
        print("[resume_update] handle received")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--url", default="ws://localhost:8080/ws")
    p.add_argument("--wav", type=Path, default=Path("spike/audio/06_tanglish.wav"))
    p.add_argument("--text", help="send this typed text instead of audio")
    p.add_argument("--followup", action="append", help="typed reply after each answer (repeatable)")
    p.add_argument(
        "--timeout", type=float, default=150.0, help="seconds before a stall is reported"
    )
    p.add_argument("--token", help="Firebase ID token (default: Auth emulator test user)")
    p.add_argument("--out", type=Path, default=Path("spike/out/ws_cli_reply.wav"))
    raise SystemExit(asyncio.run(run(p.parse_args())))


if __name__ == "__main__":
    main()
