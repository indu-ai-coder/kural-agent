"""Build the numbered architecture diagram (docs/assets/architecture.svg).

Standard library only. Official Google Cloud icons come from docs/assets/icons/
(Google Cloud icon pack, cloud.google.com/icons) and are embedded as data URIs so
the SVG is self-contained. Firebase Hosting, Google Sheets and Gemini are drawn as
simple generic badges because they are not in that pack.

Usage:
    uv run python scripts/build_architecture_diagram.py
Then render a PNG, e.g. with a headless browser (see docs/architecture.md).
"""

from __future__ import annotations

import base64
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ICONS = ROOT / "docs" / "assets" / "icons"
OUT = ROOT / "docs" / "assets" / "architecture.svg"

W, H = 1800, 900
TOP = 40  # headroom for the step-7 route above the cards
FONT = "Arial, Helvetica, sans-serif"
INK, MUTED, LINE = "#202124", "#5f6368", "#dadce0"
BLUE, BLUE_T, BLUE_D = "#1a73e8", "#e8f0fe", "#174ea6"
AMBER, AMBER_T = "#b06000", "#fef7e0"
GREEN, GREEN_T = "#188038", "#e6f4ea"
GREY_T = "#f1f3f4"

parts: list[str] = []


def icon(name: str, x: float, y: float, size: float = 40) -> None:
    """Embed an official icon from docs/assets/icons as a data URI."""
    data = base64.b64encode((ICONS / f"{name}.svg").read_bytes()).decode()
    parts.append(
        f'<image x="{x}" y="{y}" width="{size}" height="{size}" '
        f'href="data:image/svg+xml;base64,{data}"/>'
    )


def text(x, y, s, size=15, weight="normal", color=INK, anchor="start") -> None:
    parts.append(
        f'<text x="{x}" y="{y}" font-family="{FONT}" font-size="{size}" '
        f'font-weight="{weight}" fill="{color}" text-anchor="{anchor}">{escape(s)}</text>'
    )


def rect(x, y, w, h, fill=GREY_T, stroke=None, r=14, dash=False) -> None:
    st = f' stroke="{stroke}" stroke-width="1.5"' if stroke else ""
    if dash:
        st += ' stroke-dasharray="6 5"'
    parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}"{st}/>')


def card(x, y, w, h, title, lines, fill=GREY_T, stroke=None, ic=None, badge=None) -> None:
    """A component card: icon (or drawn badge) at top-left, title, sub-lines."""
    rect(x, y, w, h, fill, stroke)
    tx = x + 16
    if ic:
        icon(ic, x + 14, y + 14, 38)
        tx = x + 62
    elif badge:
        badge(x + 14, y + 14)
        tx = x + 62
    text(tx, y + 32, title, 17, "bold")
    for i, line in enumerate(lines):
        text(x + 16, y + 70 + i * 21, line, 14, color=MUTED)


# ---- generic drawn badges (not official logos) ----
def badge_person(x, y):
    parts.append(
        f'<circle cx="{x + 19}" cy="{y + 12}" r="8" fill="{BLUE}"/>'
        f'<path d="M{x + 4} {y + 38} q15 -24 30 0 z" fill="{BLUE}"/>'
        f'<path d="M{x + 8} {y + 13} a11 11 0 0 1 22 0" fill="none" stroke="{INK}" stroke-width="2"/>'
    )


def badge_phone(x, y):
    parts.append(
        f'<rect x="{x + 9}" y="{y}" width="22" height="38" rx="4" fill="{INK}"/>'
        f'<rect x="{x + 12}" y="{y + 4}" width="16" height="26" fill="#ffffff"/>'
        f'<circle cx="{x + 20}" cy="{y + 34}" r="2" fill="#ffffff"/>'
    )


def badge_globe(x, y):  # Firebase Hosting (generic badge)
    parts.append(
        f'<circle cx="{x + 19}" cy="{y + 19}" r="17" fill="#fff3e0" stroke="#f57c00" stroke-width="2"/>'
        f'<ellipse cx="{x + 19}" cy="{y + 19}" rx="7" ry="17" fill="none" stroke="#f57c00" stroke-width="1.5"/>'
        f'<line x1="{x + 2}" y1="{y + 19}" x2="{x + 36}" y2="{y + 19}" stroke="#f57c00" stroke-width="1.5"/>'
    )


def badge_sheet(x, y):  # Google Sheets (generic badge)
    g = "".join(
        f'<line x1="{x + 9}" y1="{y + 14 + i * 7}" x2="{x + 29}" y2="{y + 14 + i * 7}" stroke="#fff" stroke-width="1.5"/>'
        for i in range(3)
    )
    parts.append(
        f'<rect x="{x + 5}" y="{y}" width="28" height="38" rx="3" fill="#188038"/>{g}'
        f'<line x1="{x + 19}" y1="{y + 11}" x2="{x + 19}" y2="{y + 31}" stroke="#fff" stroke-width="1.5"/>'
    )


def sparkle(x, y, s=16, color=BLUE):  # generic AI sparkle
    parts.append(
        f'<path d="M{x} {y - s} Q{x + s * 0.18} {y - s * 0.18} {x + s} {y} '
        f"Q{x + s * 0.18} {y + s * 0.18} {x} {y + s} Q{x - s * 0.18} {y + s * 0.18} {x - s} {y} "
        f'Q{x - s * 0.18} {y - s * 0.18} {x} {y - s} z" fill="{color}"/>'
    )


# ---- arrows and step numbers ----
def arrow(points, color=MUTED, dash=False, both=False, width=2.2) -> None:
    d = "M" + " L".join(f"{px} {py}" for px, py in points)
    st = ' stroke-dasharray="7 6"' if dash else ""
    start = ' marker-start="url(#arrS)"' if both else ""
    parts.append(
        f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{width}"{st}'
        f' marker-end="url(#arr)"{start}/>'
    )


def step(n, x, y, label=None, color=BLUE, lx=None, ly=None, anchor="start") -> None:
    parts.append(
        f'<circle cx="{x}" cy="{y}" r="15" fill="{color}" stroke="#fff" stroke-width="2"/>'
    )
    text(x, y + 5.5, str(n), 15, "bold", "#ffffff", "middle")
    if label:
        text(
            lx if lx is not None else x + 22,
            ly if ly is not None else y + 5,
            label,
            13.5,
            "bold",
            color,
            anchor,
        )


def build() -> str:
    # background is drawn outside the translated group (see the svg string below)
    # ---- column A: engineer, phone app, auth ----
    card(
        30,
        40,
        300,
        150,
        "Field engineer",
        ["Tamil · Tanglish · English", "street noise, hands busy"],
        fill=BLUE_T,
        badge=badge_person,
    )
    card(
        30,
        250,
        300,
        230,
        "Phone web app",
        [
            "mic 16 kHz · speaker 24 kHz",
            "transcript, sources,",
            "action card, latency",
            "typed fallback",
        ],
        fill=BLUE_T,
        badge=badge_phone,
    )
    badge_globe(268, 262)
    text(286, 318, "Firebase", 11, color="#e65100", anchor="middle")
    text(286, 332, "Hosting", 11, color="#e65100", anchor="middle")
    card(
        30,
        545,
        300,
        115,
        "Firebase Auth",
        ["Google sign-in · ID token", "(Identity Platform)"],
        ic="identity_platform",
    )

    # ---- column B: relay container ----
    rect(420, 40, 580, 620, "#ffffff", BLUE, r=18)
    icon("cloud_run", 438, 54, 42)
    text(492, 76, "Voice relay · Cloud Run", 19, "bold", BLUE_D)
    text(492, 98, "FastAPI · google-genai SDK · one Live session per engineer", 13.5, color=MUTED)
    inner = [
        ("Live session manager", ["barge-in, resumption,", "context compression"], GREY_T),
        ("Tool dispatcher", ["8 function tools", "pydantic-validated"], GREY_T),
        ("Knowledge retriever", ["dual query (original + EN)", "KNN + RRF, service boost"], GREY_T),
        ("Confirmation guard", ["deterministic, no LLM", "post-check after fixes"], AMBER_T),
        ("Metrics + latency", ["per-hop timings, cost", "per turn"], GREY_T),
        ("Auth check", ["ID token verified", "before Live opens"], GREY_T),
    ]
    for i, (t, ls, f) in enumerate(inner):
        cx, cy = 440 + (i % 2) * 280, 130 + (i // 2) * 170
        rect(cx, cy, 260, 145, f)
        text(cx + 16, cy + 34, t, 16.5, "bold")
        for j, line in enumerate(ls):
            text(cx + 16, cy + 66 + j * 22, line, 14, color=MUTED)

    # ---- column C: Gemini Live, embeddings, Firestore ----
    card(
        1100,
        40,
        300,
        150,
        "Gemini Live",
        ["native audio, Vertex AI", "hears, reasons, calls tools,", "speaks back"],
        fill=BLUE_T,
        ic="vertexai",
    )
    sparkle(1376, 64, 12)
    card(
        1100,
        250,
        300,
        120,
        "Vertex AI embeddings",
        ["multilingual, one batch", "for both queries"],
        ic="vertexai",
    )
    card(
        1100,
        430,
        300,
        230,
        "Firestore",
        [
            "vector index on kb_chunks",
            "pending_actions (guard)",
            "sessions, turns, metrics",
            "mock data for ops-mock",
        ],
        ic="firestore",
    )

    # ---- column D: ops-mock, Sheets ----
    card(
        1470,
        40,
        290,
        250,
        "Network Ops API",
        [
            "ops-mock on Cloud Run",
            "services · diagnostics",
            "remote fixes · van stock",
            "service requests",
            "(mock: no real network)",
        ],
        fill=AMBER_T,
        ic="cloud_run",
    )
    card(
        1470,
        360,
        290,
        150,
        "Google Sheets",
        [
            "ServiceRequests tab",
            "real SR backend (SR_BACKEND=sheets)",
            "van stock stays in ops-mock",
        ],
        fill=GREEN_T,
        badge=badge_sheet,
    )

    # ---- bottom strip: offline build and data ----
    rect(30, 720, 1730, 115, GREY_T, LINE, r=14, dash=True)
    text(52, 750, "Offline: data and deploy", 15, "bold", MUTED)
    text(1142, 780, "Ingest (offline Python run)", 15, "bold")
    text(1142, 802, "chunk → Gemini Flash summary → embed", 13.5, color=MUTED)
    step("B", 64, 782, color=MUTED)
    icon("cloud_build", 92, 765, 34)
    text(134, 780, "Cloud Build", 15, "bold")
    icon("artifact_registry", 290, 765, 34)
    text(332, 780, "Artifact Registry", 15, "bold")
    text(92, 822, "builds images → deploys relay and ops-mock to Cloud Run", 13.5, color=MUTED)
    text(560, 780, "Eval harness", 15, "bold")
    text(560, 802, "Recall@5 on 20 gold queries", 13.5, color=MUTED)

    # ---- runtime arrows with step numbers ----
    arrow([(180, 190), (180, 248)], BLUE)  # 1 speak
    step(1, 180, 220, "Speak (Tanglish)", lx=202)
    arrow([(330, 330), (418, 330)], BLUE)  # 2 WSS
    step(2, 374, 310, "WSS audio", lx=374, ly=290, anchor="middle")
    text(374, 352, "+ ID token", 12.5, color=MUTED, anchor="middle")
    arrow([(418, 602), (332, 602)], MUTED, dash=True)  # 3 verify token
    step(3, 374, 602, "Verify", lx=374, ly=580, anchor="middle")
    arrow([(1002, 100), (1098, 100)], BLUE, both=True)  # 4 Live
    step(4, 1050, 100, "Live audio", lx=1050, ly=78, anchor="middle")
    text(1050, 128, "+ tool calls", 12.5, color=MUTED, anchor="middle")
    arrow([(1002, 310), (1098, 310)], MUTED)  # 5 embed
    step(5, 1050, 310, "Embed", lx=1050, ly=288, anchor="middle")
    arrow([(1002, 470), (1098, 470)], MUTED)  # 6 KNN
    step(6, 1050, 470, "KNN + RRF", lx=1050, ly=448, anchor="middle")
    arrow([(960, 40), (960, -18), (1615, -18), (1615, 38)], MUTED)  # 7 reads
    step(7, 1060, -18, "Reads: service, diagnostics, stock, open SRs", lx=1082, ly=-26)
    arrow([(1002, 600), (1098, 600)], AMBER)  # 8 propose
    step(8, 1050, 600, "Propose", color=AMBER, lx=1050, ly=578, anchor="middle")
    text(1050, 628, "read-back", 12.5, color=MUTED, anchor="middle")
    arrow([(960, 660), (960, 682), (1615, 682), (1615, 512)], AMBER)  # 9 execute → Sheets
    arrow([(1615, 682), (1780, 682), (1780, 165), (1762, 165)], AMBER)  # 9 execute → ops-mock
    step(
        9,
        1440,
        682,
        "“Sari, confirm” → guard → SR to Sheets / remote fix to Network Ops API",
        color=AMBER,
        lx=1440,
        ly=706,
        anchor="middle",
    )
    arrow([(418, 430), (332, 430)], GREEN)  # 10 reply
    step(10, 374, 430, "Reply", color=GREEN, lx=374, ly=408, anchor="middle")
    text(374, 458, "audio, sources", 12, color=MUTED, anchor="middle")
    text(374, 474, "post-check", 12, color=MUTED, anchor="middle")
    arrow([(1130, 720), (1130, 662)], MUTED, dash=True)  # A ingest → Firestore
    step("A", 1130, 702, "Ingest → kb_chunks", color=MUTED, lx=1108, ly=707, anchor="end")

    defs = (
        "<defs>"
        '<marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">'
        '<path d="M0 0 L10 5 L0 10 z" fill="context-stroke"/></marker>'
        '<marker id="arrS" viewBox="0 0 10 10" refX="1" refY="5" markerWidth="7" markerHeight="7" orient="auto">'
        '<path d="M10 0 L0 5 L10 10 z" fill="context-stroke"/></marker>'
        "</defs>"
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">'
        f"<title>Kural architecture with numbered runtime steps</title>{defs}"
        f'<rect width="{W}" height="{H}" fill="#ffffff"/>'
        f'<g transform="translate(0,{TOP})">{"".join(parts)}</g></svg>'
    )


if __name__ == "__main__":
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(build(), encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}")
