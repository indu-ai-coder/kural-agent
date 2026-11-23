# API and Protocol Reference

The source of truth is `contracts/`. This doc explains it. Keep the two in sync.

## 1. Client ↔ relay WebSocket: `wss://<relay>/ws`
Schema: `contracts/ws-protocol.schema.json`

**Frames**
- **Binary, client → relay:** raw PCM16 LE mono **16 kHz**, 20–40 ms per frame (640–1280 bytes).
- **Binary, relay → client:** raw PCM16 LE mono **24 kHz** model audio.
- **Text:** JSON control/event messages with a `type` field.

**Handshake**
1. Client opens the WS and sends `{"type":"start","id_token":"<firebase>","resume_handle":null,"client_info":{...}}` as the first message (within 5 s or the server closes with code 4401).
2. Relay verifies the token, opens the Live session, replies `{"type":"ready","session_id":"..."}`.
3. Client starts streaming audio frames.

**Client → relay messages:** `start`, `text` (typed fallback), `vad_end` (client energy-VAD end-of-speech, with `t_client_ms`), `playback_started` (first audio chunk of a turn played, with `t_client_ms`), `ui_decision` (Confirm/Cancel tapped on the action card), `stop`.

**Relay → client messages:** `ready`, `transcript` (role user|agent, partial/final), `interrupted`, `turn_complete`, `tool` (name, status, ms), `citations`, `action_update`, `latency`, `reconnecting`, `error`.

**Latency (TTFA)** is measured **on the client**: `playback_started.t_client_ms − vad_end.t_client_ms` for the same turn. The client sends both to the relay, which merges them with server hop timings into the `latency` event and the `turns` doc.

**Close codes:** 4401 auth failed, 4408 start timeout, 4429 rate limited, 4500 upstream (Live) error, 4000 normal.

## 2. Relay ↔ Gemini Live (google-genai SDK, `vertexai=True`)
Check every field name against the current SDK docs on Day 1. Indicative config:
```python
config = types.LiveConnectConfig(
    response_modalities=["AUDIO"],
    system_instruction=prompts.load("live_system", settings.live_prompt_version),
    tools=[types.Tool(function_declarations=load_tools("contracts/tools.json"))],
    input_audio_transcription=types.AudioTranscriptionConfig(),
    output_audio_transcription=types.AudioTranscriptionConfig(),
    speech_config=types.SpeechConfig(voice_config=...),          # LIVE_VOICE_NAME if set
    realtime_input_config=types.RealtimeInputConfig(
        automatic_activity_detection=types.AutomaticActivityDetection(
            silence_duration_ms=settings.vad_silence_ms)),
    context_window_compression=types.ContextWindowCompressionConfig(
        sliding_window=types.SlidingWindow()),
    session_resumption=types.SessionResumptionConfig(handle=resume_handle),
)
# send:    session.send_realtime_input(audio=types.Blob(data=pcm, mime_type="audio/pcm;rate=16000"))
#          session.send_realtime_input(text=...)   (typed fallback; check the method)
# receive: server_content.model_turn.parts[].inline_data (audio), server_content.interrupted,
#          server_content.input_transcription / output_transcription, server_content.turn_complete,
#          tool_call.function_calls[], session_resumption_update, go_away, usage_metadata
# reply:   session.send_tool_response(function_responses=[types.FunctionResponse(id=..., name=..., response={...})])
```

## 3. Tools (Live function declarations)
`contracts/tools.json`: `search_knowledge`, `check_inventory`, `get_open_work_orders`, `propose_work_order`, `propose_part_reservation`, `confirm_action`, *(stretch)* `capture_field_note`. Result shapes: `contracts/data-models.md §Tool results`.

## 4. Mock plant-systems REST API
`contracts/plant-mock.openapi.yaml`. Private Cloud Run service; the relay calls it with a Google ID token (service-to-service IAM).
