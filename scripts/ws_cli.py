"""Talk to a running relay over /ws: stream a WAV (or send text), print events, save the reply.

    # PowerShell, three terminals (set the emulator host in terminals 2 and 3)
    firebase emulators:start --only auth --project kural-agent-indu
    $env:FIREBASE_AUTH_EMULATOR_HOST="localhost:9099"
    uv run uvicorn kural.relay.main:app --port 8080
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
TAIL_SILENCE_S = 1.5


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


async def stream_audio(ws, pcm: bytes) -> None:  # noqa: ANN001
    """Send 20 ms frames at real-time pace, then silence."""
    frames = [pcm[i : i + FRAME_BYTES] for i in range(0, len(pcm), FRAME_BYTES)]
    frames += [bytes(FRAME_BYTES)] * int(TAIL_SILENCE_S / 0.02)
    t0 = time.perf_counter()
    for i, frame in enumerate(frames):
        await ws.send(frame)
        await asyncio.sleep(max(0.0, t0 + (i + 1) * 0.02 - time.perf_counter()))
    print(f"[cli] sent {len(frames)} frames", flush=True)


async def run(args: argparse.Namespace) -> int:
    s = get_settings()
    token = args.token or (
        emulator_token(s.firebase_auth_emulator_host) if s.firebase_auth_emulator_host else None
    )
    if not token:
        raise SystemExit("need --token, or FIREBASE_AUTH_EMULATOR_HOST for a local test user")
    reply = bytearray()
    followups = list(args.followup or [])
    replies_before = 0
    t_start = time.perf_counter()
    async with websockets.connect(args.url, max_size=None) as ws:
        await ws.send(json.dumps({"type": "start", "id_token": token, "resume_handle": None}))
        sender = None
        async for message in ws:
            if isinstance(message, bytes):
                if not reply:
                    print(f"[cli] first audio after {time.perf_counter() - t_start:.2f} s")
                reply.extend(message)
                continue
            event = json.loads(message)
            show(event)
            if event["type"] == "ready":
                if args.text:
                    await ws.send(json.dumps({"type": "text", "text": args.text}))
                else:
                    sender = asyncio.create_task(stream_audio(ws, read_wav(args.wav)))
            if event["type"] == "turn_complete" and reply:
                if followups:  # the engineer answers Kural's question with a typed reply
                    text = followups.pop(0)
                    print(f"[cli] follow-up: {text}", flush=True)
                    await ws.send(json.dumps({"type": "text", "text": text}))
                    replies_before = len(reply)
                    continue
                if len(reply) > replies_before:
                    break
        if sender:
            sender.cancel()
        await ws.send(json.dumps({"type": "stop"}))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(args.out), "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(24000)
        w.writeframes(bytes(reply))
    print(f"[cli] reply audio {len(reply) / 48000:.1f} s -> {args.out}")
    return 0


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
    elif kind == "resume_update":
        print("[resume_update] handle received")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--url", default="ws://localhost:8080/ws")
    p.add_argument("--wav", type=Path, default=Path("spike/audio/06_tanglish.wav"))
    p.add_argument("--text", help="send this typed text instead of audio")
    p.add_argument("--followup", action="append", help="typed reply after each answer (repeatable)")
    p.add_argument("--token", help="Firebase ID token (default: Auth emulator test user)")
    p.add_argument("--out", type=Path, default=Path("spike/out/ws_cli_reply.wav"))
    raise SystemExit(asyncio.run(run(p.parse_args())))


if __name__ == "__main__":
    main()
