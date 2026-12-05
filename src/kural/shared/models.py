"""Pydantic v2 models for every interface in contracts/ (single source of truth: CLAUDE.md §7).

Sections:
1. Shared literals
2. ops-mock REST schemas (contracts/ops-mock.openapi.yaml)
3. Firestore documents (contracts/data-models.md §1)
4. Tool arguments (contracts/tools.json, tools_stretch.json)
5. Tool results (contracts/data-models.md §2)
6. WebSocket messages (contracts/ws-protocol.schema.json)

Customers are identified only by service ID: no names, phone numbers or addresses anywhere.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

# =============================================================== 1. Shared literals
SourceType = Literal["sop", "manual", "ticket", "chat", "wiki"]
DocLang = Literal["en", "ta", "mixed"]
LangTag = Literal["en", "ta", "tanglish"]
ServiceType = Literal["ftth", "dth"]
ServiceTag = Literal["ftth", "wifi", "dth"]
DeviceKind = Literal["ont", "router", "mesh", "stb", "lnb", "dish"]
Team = Literal["fibre", "noc", "dth", "cpe"]
Priority = Literal["P1", "P2", "P3", "P4"]
SrStatus = Literal["open", "in_progress", "closed"]
DiagScope = Literal["line", "wifi", "dth", "all"]
RemoteActionName = Literal[
    "reboot_ont",
    "change_wifi_channel",
    "set_wifi_band",
    "resync_dth_entitlement",
    "reprovision_ont",
]
WifiBand = Literal["2.4", "5"]
ActionType = Literal["create_service_request", "remote_fix", "capture_note"]
TurnOutcome = Literal["answered", "fixed", "escalated"]
SessionOutcome = Literal["resolved", "escalated", "open"]
PendingStatus = Literal["pending", "committed", "cancelled", "expired", "failed"]
ActionEventStatus = Literal["pending", "committed", "cancelled", "expired", "refused", "failed"]
Backend = Literal["mock", "sheets"]
Decision = Literal["confirm", "cancel"]

CONFIRMATION_ID_PATTERN = r"^ca_[A-Za-z0-9]{12}$"


class Strict(BaseModel):
    """Base for inputs we control (REST bodies, WS client messages): unknown fields rejected."""

    model_config = ConfigDict(extra="forbid")


class Lenient(BaseModel):
    """Base for LLM-produced tool arguments and stored documents: unknown fields ignored."""

    model_config = ConfigDict(extra="ignore")


class PartQty(Strict):
    part_no: str
    qty: int = Field(ge=1)


# =============================================================== 2. ops-mock REST schemas
class Device(Strict):
    device_id: str
    kind: DeviceKind
    model: str


class Service(Strict):
    service_id: str
    service_type: ServiceType
    plan: str
    zone: str
    area: str
    cabinet_id: str | None  # null for DTH (no street cabinet), decision 29
    devices: list[Device]
    status: Literal["active", "suspended"]
    open_requests: int


class LineDiag(Strict):
    ont_status: Literal["online", "los", "offline"]
    optical_rx_dbm: float | None = None
    flag: Literal["ok", "low_power", "los", "offline"]


class WifiDiag(Strict):
    band: WifiBand
    channel: int
    neighbours_on_channel: int
    clients: int
    mesh_backhaul: Literal["ok", "weak"] | None = None
    flag: Literal["ok", "congested", "weak_backhaul"]


class DthDiag(Strict):
    signal_quality_pct: int
    entitlement_ok: bool
    stb_error: str | None = None
    flag: Literal["ok", "weak_signal", "entitlement", "stb_fault"]


class Diagnostics(Strict):
    service_id: str
    checked_at: datetime
    line: LineDiag | None = None
    wifi: WifiDiag | None = None
    dth: DthDiag | None = None
    summary_en: str


class RemoteParams(Strict):
    band: WifiBand | None = None
    channel: int | None = None


class RemoteActionCreate(Strict):
    action: RemoteActionName
    params: RemoteParams = Field(default_factory=RemoteParams)
    reason_en: str = Field(max_length=300)
    citations: list[str] = Field(default_factory=list)
    created_by: str
    source: str = "kural-voice"


class RemoteAction(RemoteActionCreate):
    action_id: str
    service_id: str
    status: Literal["done", "failed"]
    detail: str | None = None
    created_at: datetime


class StockItem(Strict):
    part_no: str
    name: str
    name_ta: str | None = None
    qty: int
    location: str
    compatible_service_types: list[ServiceType] = Field(default_factory=list)
    lead_time_days: int | None = None


class ServiceRequestCreate(Strict):
    service_id: str | None = None
    cabinet_id: str | None = None
    team: Team
    summary_en: str = Field(max_length=300)
    summary_user_lang: str | None = Field(default=None, max_length=300)
    priority: Priority
    parts: list[PartQty] = Field(default_factory=list)
    citations: list[str] = Field(default_factory=list)
    created_by: str
    source: str = "kural-voice"

    @model_validator(mode="after")
    def _needs_target(self) -> ServiceRequestCreate:
        if not (self.service_id or self.cabinet_id):
            raise ValueError("service_id or cabinet_id is required")
        return self


class ServiceRequest(ServiceRequestCreate):
    sr_id: str
    status: SrStatus
    created_at: datetime
    url: str


# Adapter-facing names used in contracts/data-models.md §3
ServiceRequestResult = ServiceRequest
RemoteActionResult = RemoteAction


# =============================================================== 3. Firestore documents
class KbDoc(Lenient):
    doc_id: str
    source_type: SourceType
    title: str
    lang: DocLang
    uri: str
    service_tags: list[ServiceTag] = Field(default_factory=list)
    cabinet_ids: list[str] = Field(default_factory=list)
    updated_at: datetime | None = None


class KbChunk(Lenient):
    chunk_id: str = Field(pattern=r"^.+#\d{3}$")
    doc_id: str
    source_type: SourceType
    title: str
    lang: DocLang
    text: str
    summary_en: str = ""
    service_tags: list[ServiceTag] = Field(default_factory=list)
    cabinet_ids: list[str] = Field(default_factory=list)
    safety_critical: bool = False
    uri: str = ""
    embedding: list[float] | None = None
    content_hash: str = ""  # ingest skips a chunk whose hash is unchanged
    updated_at: datetime | None = None


class LineState(Lenient):
    """mock_line_state document: what diagnostics read and remote fixes change."""

    service_id: str
    ont_status: Literal["online", "los", "offline"] | None = None
    optical_rx_dbm: float | None = None
    wifi: dict[str, Any] | None = None
    dth: dict[str, Any] | None = None
    after: dict[str, dict[str, Any]] | None = None  # remote-fix overrides from the seed
    updated_at: datetime | None = None


class PostCheck(Lenient):
    flag: str
    summary_en: str


class PendingAction(Lenient):
    confirmation_id: str = Field(pattern=CONFIRMATION_ID_PATTERN)
    session_id: str
    uid_hash: str = Field(min_length=12, max_length=12)
    action_type: ActionType
    payload: dict[str, Any]
    readback_text: str
    propose_turn: int = Field(ge=0)
    status: PendingStatus = "pending"
    refusals: int = 0
    expires_at: datetime
    external_id: str | None = None
    url: str | None = None
    backend: str | None = None
    post_check: PostCheck | None = None
    created_at: datetime
    decided_at: datetime | None = None
    decided_via: Literal["voice", "ui"] | None = None


class SessionDoc(Lenient):
    session_id: str
    uid_hash: str
    model_id: str
    started_at: datetime
    ended_at: datetime | None = None
    turns: int = 0
    writes_committed: int = 0
    resume_handle: str | None = None
    lang_counts: dict[str, int] = Field(default_factory=dict)
    # T13 session stats (written at close): read-back fidelity and the first-time-fix proxy
    readback_checks: int = 0
    readback_mismatches: int = 0
    resolved: bool = False  # a grounded answer was spoken, or a remote fix had post_check ok
    escalated: bool = False  # an SR was created (committed by the backend)
    outcome: SessionOutcome | None = None  # escalated > resolved > open


class ToolCallMetric(Lenient):
    name: str
    ms: float | None = None
    status: Literal["started", "ok", "error", "refused"]


class TurnUsage(Lenient):
    input_audio_tokens: int = 0
    output_audio_tokens: int = 0
    input_text_tokens: int = 0
    output_text_tokens: int = 0
    thinking_tokens: int = 0  # billed at the text-output rate


class ReadbackResult(Lenient):
    """This turn's spoken read-back vs the guard's readback_text (decision 48)."""

    matched: bool
    missing: list[str] = Field(default_factory=list)
    conflicts: list[str] = Field(default_factory=list)


class TurnMetrics(Lenient):
    """`turns` document, id `{session_id}_{turn:04d}`."""

    turn_id: int
    lang_detected: LangTag | None = None
    transcript_in: str | None = None
    transcript_out: str | None = None
    tools: list[ToolCallMetric] = Field(default_factory=list)
    citations: list[str] = Field(default_factory=list)
    ttfa_ms: float | None = None
    hops: dict[str, float | None] = Field(default_factory=dict)
    grounded: bool = False
    usage: TurnUsage = Field(default_factory=TurnUsage)
    cost_est_usd: float | None = None
    # T13 additions
    session_id: str | None = None
    ended_at: datetime | None = None
    readback: ReadbackResult | None = None  # only on turns that proposed an action
    readback_checks: int = 0  # session totals up to this turn
    readback_mismatches: int = 0
    outcome: TurnOutcome | None = None  # escalated > fixed > answered


class FieldNote(Lenient):
    service_type: ServiceTag | None = None
    cabinet_id: str | None = None
    note_user_lang: str
    note_en: str
    uid_hash: str
    status: Literal["pending_review"] = "pending_review"


# =============================================================== 4. Tool arguments
class SearchKnowledgeArgs(Lenient):
    query_original: str
    query_en: str
    service_id: str | None = None
    source_types: list[SourceType] | None = None


class GetServiceArgs(Lenient):
    service_id: str


class RunDiagnosticsArgs(Lenient):
    service_id: str
    scope: DiagScope = "all"


class CheckVanStockArgs(Lenient):
    part_query: str
    service_id: str | None = None


class GetOpenRequestsArgs(Lenient):
    service_id: str | None = None
    cabinet_id: str | None = None


class ProposeServiceRequestArgs(Lenient):
    service_id: str | None = None
    cabinet_id: str | None = None
    team: Team
    summary_en: str
    summary_user_lang: str | None = None
    priority: Priority
    parts: list[PartQty] = Field(default_factory=list)
    citations: list[str] = Field(default_factory=list)


class ProposeRemoteFixArgs(Lenient):
    service_id: str
    action: RemoteActionName
    params: RemoteParams = Field(default_factory=RemoteParams)
    reason_en: str
    citations: list[str] = Field(default_factory=list)


class ConfirmActionArgs(Lenient):
    confirmation_id: str
    decision: Decision


class CaptureFieldNoteArgs(Lenient):
    service_type: ServiceTag | None = None
    cabinet_id: str | None = None
    note_user_lang: str
    note_en: str


TOOL_ARGS: dict[str, type[BaseModel]] = {
    "search_knowledge": SearchKnowledgeArgs,
    "get_service": GetServiceArgs,
    "run_diagnostics": RunDiagnosticsArgs,
    "check_van_stock": CheckVanStockArgs,
    "get_open_requests": GetOpenRequestsArgs,
    "propose_service_request": ProposeServiceRequestArgs,
    "propose_remote_fix": ProposeRemoteFixArgs,
    "confirm_action": ConfirmActionArgs,
    "capture_field_note": CaptureFieldNoteArgs,
}


# =============================================================== 5. Tool results
class SearchResultItem(Lenient):
    chunk_id: str
    source_type: SourceType
    title: str
    lang: DocLang
    snippet: str
    safety_critical: bool = False


class SearchKnowledgeResult(Lenient):
    results: list[SearchResultItem]
    note: str | None = None


class RelatedIncident(SearchResultItem):
    """A chat or ticket recorded on the service's street cabinet, with its date."""

    date: str  # ISO YYYY-MM-DD (the chat's or ticket's date)


class GetServiceResult(Lenient):
    service_id: str
    service_type: ServiceType
    plan: str
    area: str
    cabinet_id: str | None = None
    devices: list[Device]
    open_requests: int = 0
    # relay-added, optional (decisions 41, 42): recent chats/tickets on this cabinet; omitted
    # when empty. Context for the model, not a diagnosis.
    related_incidents: list[RelatedIncident] = Field(default_factory=list)
    related_incidents_note: str | None = None


ServiceInfo = GetServiceResult


class CheckVanStockResult(Lenient):
    items: list[StockItem]


class ServiceRequestSummary(Lenient):
    sr_id: str
    status: SrStatus
    team: Team
    service_id: str | None = None  # None = a cabinet-wide SR (decision 49)
    cabinet_id: str | None = None
    summary_en: str


class GetOpenRequestsResult(Lenient):
    items: list[ServiceRequestSummary]


class ProposeResult(Lenient):
    confirmation_id: str = Field(pattern=CONFIRMATION_ID_PATTERN)
    readback_text: str
    instruction: str = "Read this back in the user's language and wait for an explicit yes."


class CommittedResult(Lenient):
    status: Literal["committed"] = "committed"
    external_id: str
    say_id: str | None = None  # the ID spelled for speech: "S R, two zero zero zero one"
    url: str | None = None
    backend: Backend
    post_check: PostCheck | None = None


class RefusedResult(Lenient):
    status: Literal["refused"] = "refused"
    reason: str
    detail: str | None = None
    instruction: str


class ToolError(Lenient):
    error: str
    instruction: str


# =============================================================== 6. WebSocket messages
class ClientInfo(Strict):
    ua: str | None = None
    lang_hint: str | None = None


# ---- client -> relay
class StartMsg(Strict):
    type: Literal["start"] = "start"
    id_token: str
    resume_handle: str | None = None
    client_info: ClientInfo | None = None


class TextMsg(Strict):
    type: Literal["text"] = "text"
    text: str


class VadEndMsg(Strict):
    type: Literal["vad_end"] = "vad_end"
    t_client_ms: float


class PlaybackStartedMsg(Strict):
    type: Literal["playback_started"] = "playback_started"
    turn_id: int
    t_client_ms: float
    ttfa_ms: float | None = None


class UiDecisionMsg(Strict):
    type: Literal["ui_decision"] = "ui_decision"
    confirmation_id: str
    decision: Decision


class StopMsg(Strict):
    type: Literal["stop"] = "stop"


# ---- relay -> client
class Backends(Strict):
    sr: Backend | None = None
    stock: Backend | None = None
    netops: Literal["mock"] | None = None


class ReadyMsg(Strict):
    type: Literal["ready"] = "ready"
    session_id: str
    model_id: str | None = None
    backends: Backends | None = None
    resume_handle: str | None = None


class TranscriptMsg(Strict):
    type: Literal["transcript"] = "transcript"
    turn_id: int
    role: Literal["user", "agent"]
    text: str
    final: bool
    lang: LangTag | None = None


class InterruptedMsg(Strict):
    type: Literal["interrupted"] = "interrupted"
    turn_id: int


class TurnCompleteMsg(Strict):
    type: Literal["turn_complete"] = "turn_complete"
    turn_id: int


class ToolMsg(Strict):
    type: Literal["tool"] = "tool"
    turn_id: int
    name: str
    status: Literal["started", "ok", "error", "refused"]
    ms: float | None = None
    detail: str | None = None


class CitationItem(Strict):
    chunk_id: str
    doc_id: str | None = None
    source_type: SourceType
    title: str
    lang: DocLang
    snippet: str
    uri: str | None = None
    score: float | None = None


class CitationsMsg(Strict):
    type: Literal["citations"] = "citations"
    turn_id: int
    items: list[CitationItem]


class ActionUpdateMsg(Strict):
    type: Literal["action_update"] = "action_update"
    confirmation_id: str
    action_type: ActionType
    status: ActionEventStatus
    readback_text: str | None = None
    payload: dict[str, Any] | None = None
    external_id: str | None = None
    url: str | None = None
    backend: Backend | None = None
    reason: str | None = None
    post_check: PostCheck | None = None


class LatencyHops(Strict):
    relay_first_audio_ms: float | None = None
    tool_total_ms: float | None = None
    retrieval_ms: float | None = None
    embed_ms: float | None = None
    knn_ms: float | None = None
    adapter_ms: float | None = None


class LatencyMsg(Strict):
    type: Literal["latency"] = "latency"
    turn_id: int
    ttfa_ms: float | None = None
    hops: LatencyHops
    grounded: bool = False
    cost_est_usd: float | None = None
    readback_matched: bool | None = None  # this turn; None when it proposed nothing
    readback_checks: int = 0  # session totals so far
    readback_mismatches: int = 0
    readback_mismatch_rate: float | None = None


class ReconnectingMsg(Strict):
    type: Literal["reconnecting"] = "reconnecting"
    attempt: int | None = None


class ErrorMsg(Strict):
    type: Literal["error"] = "error"
    code: str
    message: str


class ResumeUpdateMsg(Strict):
    type: Literal["resume_update"] = "resume_update"
    handle: str


class GoAwayMsg(Strict):
    type: Literal["go_away"] = "go_away"
    time_left_ms: float | None = None


ClientMessage = Annotated[
    StartMsg | TextMsg | VadEndMsg | PlaybackStartedMsg | UiDecisionMsg | StopMsg,
    Field(discriminator="type"),
]
ServerMessage = Annotated[
    ReadyMsg
    | TranscriptMsg
    | InterruptedMsg
    | TurnCompleteMsg
    | ToolMsg
    | CitationsMsg
    | ActionUpdateMsg
    | LatencyMsg
    | ReconnectingMsg
    | ErrorMsg
    | ResumeUpdateMsg
    | GoAwayMsg,
    Field(discriminator="type"),
]

# One model per `$defs` entry of contracts/ws-protocol.schema.json (checked by a test).
WS_MODELS: dict[str, type[BaseModel]] = {
    "start": StartMsg,
    "text": TextMsg,
    "vad_end": VadEndMsg,
    "playback_started": PlaybackStartedMsg,
    "ui_decision": UiDecisionMsg,
    "stop": StopMsg,
    "ready": ReadyMsg,
    "transcript": TranscriptMsg,
    "interrupted": InterruptedMsg,
    "turn_complete": TurnCompleteMsg,
    "tool": ToolMsg,
    "citations": CitationsMsg,
    "action_update": ActionUpdateMsg,
    "latency": LatencyMsg,
    "reconnecting": ReconnectingMsg,
    "error": ErrorMsg,
    "resume_update": ResumeUpdateMsg,
    "go_away": GoAwayMsg,
}
