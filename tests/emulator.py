"""Start/stop the Firestore emulator for tests (needs gcloud + Java 25 on PATH).

If FIRESTORE_EMULATOR_HOST is already set, that emulator is used and left running.
"""

from __future__ import annotations

import os
import shutil
import signal
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager

import httpx

STARTUP_TIMEOUT_S = 60


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _ready(host: str) -> bool:
    try:
        return httpx.get(f"http://{host}/", timeout=1).status_code == 200
    except httpx.HTTPError:
        return False


def _stop(proc: subprocess.Popen) -> None:
    if sys.platform == "win32":  # gcloud.cmd starts java as a child: kill the whole tree
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True)
    else:
        os.killpg(proc.pid, signal.SIGTERM)
    proc.wait(timeout=10)


@contextmanager
def firestore_emulator() -> Iterator[str | None]:
    """Yield the emulator host, or None if it can't be started (tests then skip)."""
    existing = os.environ.get("FIRESTORE_EMULATOR_HOST")
    if existing:
        yield existing if _ready(existing) else None
        return
    gcloud = shutil.which("gcloud")
    if gcloud is None:
        yield None
        return
    host = f"127.0.0.1:{_free_port()}"
    proc = subprocess.Popen(
        [gcloud, "emulators", "firestore", "start", f"--host-port={host}"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=sys.platform != "win32",
    )
    try:
        deadline = time.monotonic() + STARTUP_TIMEOUT_S
        while time.monotonic() < deadline and proc.poll() is None and not _ready(host):
            time.sleep(0.3)
        yield host if _ready(host) else None
    finally:
        if proc.poll() is None:
            _stop(proc)
