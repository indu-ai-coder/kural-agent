"""Live (decision 48): Kural speaks the guard's readback_text on the S01 and S02 write flows.

Needs a running relay (+ ops-mock, Firestore, Auth emulator for a local token):
    uv run python -m pytest -m live tests/relay/test_readback_live.py --relay-url ws://localhost:8080/ws
Proposals only: nothing is confirmed, so nothing is written (pending actions expire).
"""

from __future__ import annotations

import pytest

from kural.eval.ws_client import emulator_token, run_typed_dialogue
from kural.relay.readback import check_readback
from kural.shared.config import get_settings

pytestmark = pytest.mark.live

SCENARIOS = {
    "S01-raise": "SVC-88107 ONT LOS. NOC chat-la CAB-C14 splitter alarm sonnanga. "
    "Fibre team-ku P1 SR raise pannunga.",
    "S02-fix": "SVC-88112 Wi-Fi evening-la romba slow. Remote-a check panni fix pannunga.",
}


@pytest.fixture
def relay(request: pytest.FixtureRequest) -> tuple[str, str]:
    url = request.config.getoption("--relay-url")
    token = request.config.getoption("--relay-token")
    if token is None:
        host = get_settings().firebase_auth_emulator_host
        if not host:
            pytest.skip("needs --relay-token or FIREBASE_AUTH_EMULATOR_HOST")
        token = emulator_token(host)
    return url, token


@pytest.mark.parametrize("scenario", sorted(SCENARIOS))
async def test_spoken_read_back_matches_the_guard_text(relay, scenario):
    url, token = relay
    try:
        (turn,) = await run_typed_dialogue(url, token, [SCENARIOS[scenario]])
    except OSError as exc:
        pytest.skip(f"relay not reachable at {url}: {exc}")
    readbacks = turn.readbacks()
    assert readbacks, f"no proposal: tools={turn.tools} spoken={turn.spoken!r}"
    result = check_readback(turn.spoken, readbacks[-1])
    assert result.matched, (
        f"{scenario}: missing {result.missing}, conflicts {result.conflicts}\n"
        f"readback: {readbacks[-1]}\nspoken:   {turn.spoken}"
    )
