"""Tiny read-only HTML pages for the demo video (not part of the API contract).

/ui/service-requests, /ui/service-requests/{sr_id} and /ui/services/{service_id}, the last
showing the line state before and after each remote fix. All values are HTML-escaped.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from html import escape

from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse

from kural.ops_mock.diagnostics import diagnose
from kural.ops_mock.routes import Rules, Store

router = APIRouter(prefix="/ui", include_in_schema=False, default_response_class=HTMLResponse)

STYLE = "".join(
    (
        "body{font:15px/1.5 system-ui,sans-serif;margin:2rem auto;max-width:960px;",
        "padding:0 1rem;color:#1d2433}h1{font-size:1.4rem}",
        "table{border-collapse:collapse;width:100%}",
        "th,td{text-align:left;padding:.4rem .6rem;border-bottom:1px solid #dde2ea;",
        "vertical-align:top}th{background:#f3f5f9}",
        "code,pre{font:13px ui-monospace,monospace}",
        "pre{background:#f6f8fb;padding:.6rem;border-radius:6px;overflow:auto}",
        ".tag{padding:.1rem .45rem;border-radius:4px;background:#e7f0ff}",
        ".muted{color:#5c6577}a{color:#1554c0}",
        ".grid{display:grid;grid-template-columns:1fr 1fr;gap:1rem}",
    )
)


def page(title: str, body: str) -> str:
    """Wrap content in a minimal HTML page."""
    return (
        f"<!doctype html><html lang=en><head><meta charset=utf-8>"
        f"<meta name=viewport content='width=device-width,initial-scale=1'>"
        f"<title>{escape(title)}</title><style>{STYLE}</style></head><body>"
        f"<p class=muted>Thendral Connect · field ops (mock)</p>{body}</body></html>"
    )


def _pre(data: object) -> str:
    return f"<pre>{escape(json.dumps(data, ensure_ascii=False, indent=2, default=str))}</pre>"


@router.get("/service-requests")
async def sr_list(store: Store) -> str:
    """All service requests, newest first."""
    rows = sorted(
        await store.list_service_requests(None, None, None), key=lambda r: r["sr_id"], reverse=True
    )
    cells = "".join(
        f"<tr><td><a href='/ui/service-requests/{escape(r['sr_id'])}'>{escape(r['sr_id'])}</a></td>"
        f"<td>{escape(str(r.get('created_at', ''))[:19])}</td>"
        f"<td>{escape(r.get('service_id') or '—')}</td>"
        f"<td>{escape(r.get('cabinet_id') or '—')}</td>"
        f"<td>{escape(r['team'])}</td><td><span class=tag>{escape(r['priority'])}</span></td>"
        f"<td>{escape(r['status'])}</td><td>{escape(r['summary_en'])}</td></tr>"
        for r in rows
    )
    head = "<tr><th>SR</th><th>Created (UTC)</th><th>Service</th><th>Cabinet</th><th>Team</th><th>Priority</th><th>Status</th><th>Summary</th></tr>"  # noqa: E501
    body = f"<table>{head}{cells}</table>" if rows else "<p>No service requests yet.</p>"
    return page("Service requests", f"<h1>Service requests</h1>{body}")


@router.get("/service-requests/{sr_id}")
async def sr_detail(sr_id: str, store: Store) -> str:
    """One service request."""
    sr = await store.get_service_request(sr_id)
    if sr is None:
        raise HTTPException(404, "not found")
    fields = "".join(
        f"<tr><th>{escape(k)}</th><td>{escape(str(v))}</td></tr>"
        for k, v in sr.items()
        if k not in ("url",)
    )
    back = "<p><a href='/ui/service-requests'>← all service requests</a></p>"
    return page(sr_id, f"<h1>{escape(sr_id)}</h1>{back}<table>{fields}</table>")


@router.get("/services/{service_id}")
async def service_detail(service_id: str, store: Store, rules: Rules) -> str:
    """Service, current diagnostics and every remote fix with the line state before/after."""
    svc = await store.get_service(service_id)
    if svc is None:
        raise HTTPException(404, "not found")
    state = await store.get_line_state(service_id) or {}
    diag = diagnose(service_id, svc["service_type"], state, "all", rules, datetime.now(UTC))
    actions = await store.list_remote_actions(service_id)
    blocks = "".join(
        f"<h3>{escape(a['action_id'])} · {escape(a['action'])} · "
        f"{escape(a.get('detail') or '')}</h3>"
        f"<div class=grid><div><b>Before</b>{_pre(_strip(a.get('line_before')))}</div>"
        f"<div><b>After</b>{_pre(_strip(a.get('line_after')))}</div></div>"
        for a in actions
    )
    body = (
        f"<h1>{escape(service_id)} · {escape(svc['service_type'].upper())} · {escape(svc['area'])}"
        f" {escape(svc.get('cabinet_id') or '')}</h1>"
        f"<h2>Diagnostics now</h2><p><b>{escape(diag.summary_en)}</b></p>"
        f"{_pre(diag.model_dump(mode='json', exclude_none=True))}"
        f"<h2>Remote fixes</h2>{blocks or '<p>None yet.</p>'}"
    )
    return page(service_id, body)


def _strip(state: dict | None) -> dict:
    """Line state without bookkeeping fields."""
    return {
        k: v for k, v in (state or {}).items() if k not in ("after", "updated_at", "service_id")
    }
