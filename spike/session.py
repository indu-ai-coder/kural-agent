"""Live session config shared by every spike mode (mic, replay, bargein).

`Variant` holds the knobs we compare at the Day-1 gate. Defaults leave the server defaults
untouched, so a run without flags measures the plain config the relay will start from.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from google import genai
from google.genai import types

from kural.shared import prompts
from kural.shared.config import Settings

MIC_MIME = "audio/pcm;rate=16000"

_START = {
    "high": types.StartSensitivity.START_SENSITIVITY_HIGH,
    "low": types.StartSensitivity.START_SENSITIVITY_LOW,
}
_END = {
    "high": types.EndSensitivity.END_SENSITIVITY_HIGH,
    "low": types.EndSensitivity.END_SENSITIVITY_LOW,
}
SENSITIVITIES = tuple(_START)


class SessionEnded(Exception):
    """The Live session ended normally (go_away or clean close): stop without a traceback."""


@dataclass(frozen=True)
class Variant:
    """Session settings under test; None means "server default" (or VAD_SILENCE_MS)."""

    silence_ms: int | None = None
    start_sensitivity: str | None = None
    end_sensitivity: str | None = None
    thinking_budget: int | None = None
    tools: list[types.Tool] = field(default_factory=list, compare=False)

    def tag(self) -> str:
        """Short label for CSV rows and file names, e.g. "default" or "sil300-endhigh-think0"."""
        parts = []
        if self.silence_ms is not None:
            parts.append(f"sil{self.silence_ms}")
        if self.start_sensitivity:
            parts.append(f"start{self.start_sensitivity}")
        if self.end_sensitivity:
            parts.append(f"end{self.end_sensitivity}")
        if self.thinking_budget is not None:
            parts.append(f"think{self.thinking_budget}")
        if self.tools:
            parts.append("tools")
        return "-".join(parts) or "default"


def make_client(settings: Settings) -> genai.Client:
    """Vertex AI client using ADC (no API keys)."""
    return genai.Client(
        vertexai=True,
        project=settings.google_cloud_project,
        location=settings.google_cloud_location,
    )


def build_config(settings: Settings, variant: Variant | None = None) -> types.LiveConnectConfig:
    """Live config: audio out, both transcriptions, system prompt, server VAD, optional tools."""
    variant = variant or Variant()
    speech = None
    if settings.live_voice_name:
        speech = types.SpeechConfig(
            voice_config=types.VoiceConfig(
                prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=settings.live_voice_name)
            )
        )
    vad = types.AutomaticActivityDetection(
        silence_duration_ms=variant.silence_ms or settings.vad_silence_ms,
        start_of_speech_sensitivity=_START.get(variant.start_sensitivity or ""),
        end_of_speech_sensitivity=_END.get(variant.end_sensitivity or ""),
    )
    thinking = None
    if variant.thinking_budget is not None:
        thinking = types.ThinkingConfig(thinking_budget=variant.thinking_budget)
    return types.LiveConnectConfig(
        response_modalities=[types.Modality.AUDIO],
        system_instruction=prompts.load("live_system", settings.prompt_live_system),
        input_audio_transcription=types.AudioTranscriptionConfig(),
        output_audio_transcription=types.AudioTranscriptionConfig(),
        speech_config=speech,
        realtime_input_config=types.RealtimeInputConfig(automatic_activity_detection=vad),
        thinking_config=thinking,
        tools=variant.tools or None,
    )


def add_variant_args(parser) -> None:  # noqa: ANN001 (argparse.ArgumentParser)
    """CLI flags for the Variant knobs (shared by all modes)."""
    parser.add_argument("--silence-ms", type=int, help="override VAD_SILENCE_MS for this run")
    parser.add_argument("--start-sensitivity", choices=SENSITIVITIES, help="server VAD start")
    parser.add_argument("--end-sensitivity", choices=SENSITIVITIES, help="server VAD end")
    parser.add_argument(
        "--thinking-budget", type=int, help="ThinkingConfig.thinking_budget (0 = no thinking)"
    )


def variant_from_args(args, tools: list[types.Tool] | None = None) -> Variant:  # noqa: ANN001
    """Build a Variant from parsed CLI flags."""
    return Variant(
        silence_ms=args.silence_ms,
        start_sensitivity=args.start_sensitivity,
        end_sensitivity=args.end_sensitivity,
        thinking_budget=args.thinking_budget,
        tools=tools or [],
    )
