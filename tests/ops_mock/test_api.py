"""ops-mock API against the Firestore emulator (skips when the emulator is unavailable).

The OpenAPI comparison needs no emulator and always runs.
"""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest
import yaml

from kural.ops_mock.main import app
from kural.ops_mock.seed import seed_firestore

ROOT = Path(__file__).resolve().parents[2]
SR_BODY = {
    "service_id": "SVC-88107",
    "team": "fibre",
    "priority": "P1",
    "summary_en": "Splitter fault at CAB-C14, 9 services in LOS",
    "summary_user_lang": "CAB-C14 splitter fault",
    "parts": [{"part_no": "SPLITTER-1X8", "qty": 1}],
    "citations": ["SOP-FTTH-07#002"],
    "created_by": "user-abc123def456",
}
FIX_BODY = {
    "action": "change_wifi_channel",
    "params": {"band": "5", "channel": 36},
    "reason_en": "2.4 GHz channel 6 congested (14 neighbours)",
    "created_by": "user-abc123def456",
}


def key(n: str) -> dict[str, str]:
    return {"Idempotency-Key": f"ca_{n}"}


async def diag(client: httpx.AsyncClient, service_id: str, scope: str) -> dict:
    r = await client.get(f"/services/{service_id}/diagnostics", params={"scope": scope})
    return r.json()


def test_api_paths_and_methods_match_the_contract():
    contract = yaml.safe_load((ROOT / "contracts/ops-mock.openapi.yaml").read_text("utf-8"))
    want = {(p, m) for p, ops in contract["paths"].items() for m in ops}
    have = {(p, m) for p, ops in app.openapi()["paths"].items() for m in ops}
    assert have == want
    assert not any(p.startswith("/ui") for p, _ in have)  # demo pages stay out of the schema


async def test_healthz(ops_client: httpx.AsyncClient):
    assert (await ops_client.get("/healthz")).json() == {"status": "ok"}


async def test_get_service_and_404(ops_client):
    r = await ops_client.get("/services/SVC-88107")
    assert r.status_code == 200
    body = r.json()
    assert (body["cabinet_id"], body["open_requests"], body["zone"]) == ("CAB-C14", 0, "CHS")
    dth = (await ops_client.get("/services/SVC-88124")).json()
    assert dth["service_type"] == "dth" and dth["cabinet_id"] is None
    assert (await ops_client.get("/services/SVC-99999")).status_code == 404


async def test_diagnostics_scopes_and_flags(ops_client):
    s01 = await diag(ops_client, "SVC-88107", "line")
    assert s01["line"] == {"ont_status": "los", "optical_rx_dbm": -31.2, "flag": "los"}
    assert s01["summary_en"] == "No optical signal at the ONT (-31.2 dBm)"
    assert s01["wifi"] is None
    s03 = (await ops_client.get("/services/SVC-88124/diagnostics")).json()
    assert s03["dth"]["flag"] == "weak_signal" and s03["dth"]["stb_error"] == "E-48"
    bad = await ops_client.get("/services/SVC-88107/diagnostics", params={"scope": "radio"})
    assert bad.status_code == 422
    assert (await ops_client.get("/services/SVC-99999/diagnostics")).status_code == 404


async def test_s02_flow_congested_fix_then_ok(ops_client):
    diag = (
        await ops_client.get("/services/SVC-88112/diagnostics", params={"scope": "wifi"})
    ).json()
    assert diag["wifi"]["flag"] == "congested"
    r = await ops_client.post("/services/SVC-88112/actions", json=FIX_BODY, headers=key("s02"))
    assert r.status_code == 201
    action = r.json()
    assert action["action_id"] == "RA-0001" and action["status"] == "done"
    assert action["detail"] == "Wi-Fi moved to 5 GHz channel 36"
    after = (
        await ops_client.get("/services/SVC-88112/diagnostics", params={"scope": "wifi"})
    ).json()
    assert (after["wifi"]["band"], after["wifi"]["channel"], after["wifi"]["flag"]) == (
        "5",
        36,
        "ok",
    )


async def test_remote_action_is_idempotent(ops_client):
    first = await ops_client.post("/services/SVC-88112/actions", json=FIX_BODY, headers=key("k1"))
    again = await ops_client.post("/services/SVC-88112/actions", json=FIX_BODY, headers=key("k1"))
    assert (first.status_code, again.status_code) == (201, 200)
    assert again.json() == first.json()
    other = await ops_client.post("/services/SVC-88112/actions", json=FIX_BODY, headers=key("k2"))
    assert other.json()["action_id"] == "RA-0002"


async def test_reboot_does_not_clear_los(ops_client):
    body = {"action": "reboot_ont", "reason_en": "LOS", "created_by": "user-x"}
    r = await ops_client.post("/services/SVC-88107/actions", json=body, headers=key("rb"))
    assert r.status_code == 201 and "LOS remains" in r.json()["detail"]
    line = (
        await ops_client.get("/services/SVC-88107/diagnostics", params={"scope": "line"})
    ).json()
    assert line["line"]["flag"] == "los"


async def test_s05_resync_post_check_still_fails(ops_client):
    body = {"action": "resync_dth_entitlement", "reason_en": "E-16", "created_by": "user-x"}
    r = await ops_client.post("/services/SVC-88126/actions", json=body, headers=key("s05"))
    assert r.status_code == 201
    dth = await diag(ops_client, "SVC-88126", "dth")
    assert dth["dth"]["entitlement_ok"] is True and dth["dth"]["flag"] == "stb_fault"


@pytest.mark.parametrize(
    ("service", "body", "status"),
    [
        ("SVC-88124", {"action": "reboot_ont"}, 422),  # FTTH action on a DTH service
        (
            "SVC-88112",
            {"action": "change_wifi_channel", "params": {"band": "5", "channel": 6}},
            422,
        ),
        ("SVC-88112", {"action": "set_wifi_band"}, 422),
        ("SVC-88112", {"action": "teleport_ont"}, 422),  # not in the enum
        ("SVC-99999", {"action": "reboot_ont"}, 404),
    ],
)
async def test_remote_action_validation(ops_client, service, body, status):
    payload = {"reason_en": "test", "created_by": "user-x"} | body
    r = await ops_client.post(f"/services/{service}/actions", json=payload, headers=key("v"))
    assert r.status_code == status


async def test_idempotency_key_is_required(ops_client):
    assert (await ops_client.post("/service-requests", json=SR_BODY)).status_code == 422
    r = await ops_client.post("/services/SVC-88112/actions", json=FIX_BODY)
    assert r.status_code == 422


async def test_create_service_request_and_replay(ops_client):
    r = await ops_client.post("/service-requests", json=SR_BODY, headers=key("sr1"))
    assert r.status_code == 201
    sr = r.json()
    assert sr["sr_id"] == "SR-20001" and sr["status"] == "open"
    assert sr["cabinet_id"] == "CAB-C14"  # filled from the service
    assert sr["url"] == "https://ops-mock.example/ui/service-requests/SR-20001"
    replay = await ops_client.post("/service-requests", json=SR_BODY, headers=key("sr1"))
    assert (replay.status_code, replay.json()) == (200, sr)
    second = await ops_client.post("/service-requests", json=SR_BODY, headers=key("sr2"))
    assert second.json()["sr_id"] == "SR-20002"
    assert (await ops_client.get("/services/SVC-88107")).json()["open_requests"] == 2
    got = await ops_client.get("/service-requests/SR-20001")
    assert got.status_code == 200 and got.json() == sr
    assert (await ops_client.get("/service-requests/SR-99999")).status_code == 404


async def test_list_service_requests_filters(ops_client):
    await ops_client.post("/service-requests", json=SR_BODY, headers=key("a"))
    cabinet_sr = {k: v for k, v in SR_BODY.items() if k != "service_id"} | {"cabinet_id": "CAB-C16"}
    await ops_client.post("/service-requests", json=cabinet_sr, headers=key("b"))

    async def ids(**params) -> list[str]:
        rows = (await ops_client.get("/service-requests", params=params)).json()
        return [r["sr_id"] for r in rows]

    assert await ids() == ["SR-20001", "SR-20002"]
    assert await ids(service_id="SVC-88107") == ["SR-20001"]
    assert await ids(cabinet_id="CAB-C14") == ["SR-20001"]
    assert await ids(cabinet_id="CAB-C16", status="open") == ["SR-20002"]
    assert await ids(status="closed") == []
    bad = await ops_client.get("/service-requests", params={"status": "maybe"})
    assert bad.status_code == 422


@pytest.mark.parametrize(
    "change",
    [
        {"service_id": "SVC-99999"},
        {"service_id": None, "cabinet_id": "CAB-C99"},
        {"cabinet_id": "CAB-C16"},  # SVC-88107 is on CAB-C14
        {"service_id": None},  # neither service nor cabinet
        {"team": "marketing"},
        {"priority": "P0"},
        {"summary_en": "x" * 301},
        {"unexpected": 1},
    ],
)
async def test_service_request_validation(ops_client, change):
    r = await ops_client.post("/service-requests", json=SR_BODY | change, headers=key("bad"))
    assert r.status_code == 422


async def test_van_stock_search(ops_client):
    rows = (await ops_client.get("/van-stock", params={"q": "patch cord"})).json()
    assert rows and all("patch cord" in r["name"].lower() for r in rows) and len(rows) <= 5
    stb = (await ops_client.get("/van-stock", params={"q": "STB-HD", "service_type": "dth"})).json()
    empty = [r for r in stb if r["qty"] == 0]
    assert empty and empty[0]["location"] == "VAN-11" and empty[0]["lead_time_days"] == 1
    assert (
        await ops_client.get("/van-stock", params={"q": "patch", "service_type": "dth"})
    ).json() == []
    assert (await ops_client.get("/van-stock")).status_code == 422


async def test_ui_pages(ops_client):
    await ops_client.post("/service-requests", json=SR_BODY, headers=key("ui"))
    await ops_client.post("/services/SVC-88112/actions", json=FIX_BODY, headers=key("ui"))
    listing = await ops_client.get("/ui/service-requests")
    assert listing.status_code == 200 and "SR-20001" in listing.text
    assert "text/html" in listing.headers["content-type"]
    assert "CAB-C14 splitter" in (await ops_client.get("/ui/service-requests/SR-20001")).text
    svc = (await ops_client.get("/ui/services/SVC-88112")).text
    assert "RA-0001" in svc and "Before" in svc and "&quot;channel&quot;: 36" in svc
    assert (await ops_client.get("/ui/services/SVC-99999")).status_code == 404


async def test_ui_escapes_user_text(ops_client):
    body = SR_BODY | {"summary_en": "<script>alert(1)</script>"}
    await ops_client.post("/service-requests", json=body, headers=key("xss"))
    page = (await ops_client.get("/ui/service-requests")).text
    assert "<script>alert" not in page and "&lt;script&gt;" in page


async def test_reseed_with_reset_restarts_ids_and_line_state(ops_client, ops_db):
    await ops_client.post("/services/SVC-88112/actions", json=FIX_BODY, headers=key("r1"))
    await ops_client.post("/service-requests", json=SR_BODY, headers=key("r1"))
    counts = await seed_firestore(ops_db, reset=True)
    assert counts["services"] == 30 and counts["cleared:mock_service_requests"] == 1
    diag = (
        await ops_client.get("/services/SVC-88112/diagnostics", params={"scope": "wifi"})
    ).json()
    assert diag["wifi"]["flag"] == "congested"
    r = await ops_client.post("/service-requests", json=SR_BODY, headers=key("r1"))
    assert (r.status_code, r.json()["sr_id"]) == (201, "SR-20001")


async def test_concurrent_requests_with_one_key_create_one_record(ops_client, ops_db):
    """A client retry can arrive while the first request is still running (6-8 s from a
    laptop): both must get the same SR / action, and only one may be stored."""
    import asyncio

    srs = await asyncio.gather(
        *(
            ops_client.post("/service-requests", json=SR_BODY, headers=key("race1"))
            for _ in range(3)
        )
    )
    assert len({r.json()["sr_id"] for r in srs}) == 1
    assert sorted(r.status_code for r in srs) == [200, 200, 201]
    stored = await ops_db.collection("mock_service_requests").get()
    assert len(stored) == 1

    fixes = await asyncio.gather(
        *(ops_client.post("/services/SVC-88112/actions", json=FIX_BODY, headers=key("race2"))
          for _ in range(3))
    )  # fmt: skip
    assert len({r.json()["action_id"] for r in fixes}) == 1
    assert len(await ops_db.collection("mock_remote_actions").get()) == 1


async def test_a_failed_request_releases_its_key_and_in_flight_keys_get_503(
    ops_client, ops_db, monkeypatch
):
    from kural.ops_mock.store import OpsStore
    from kural.shared.config import get_settings

    bad = {**SR_BODY, "service_id": "SVC-99999"}
    assert (
        await ops_client.post("/service-requests", json=bad, headers=key("rel1"))
    ).status_code == 422
    ok = await ops_client.post("/service-requests", json=SR_BODY, headers=key("rel1"))
    assert ok.status_code == 201  # the 422 released the claim, so the key is usable again

    await OpsStore(ops_db).claim_replay("service-requests", "ca_busy")  # another request's claim
    monkeypatch.setattr(get_settings(), "idempotency_wait_s", 0.3)
    busy = await ops_client.post("/service-requests", json=SR_BODY, headers=key("busy"))
    assert busy.status_code == 503 and busy.headers["retry-after"] == "2"
