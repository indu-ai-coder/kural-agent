"""Replay comparison: acknowledgement counting, script matching, run tags."""

from __future__ import annotations

import pytest
from compare import ack_count, opens_with_ack, script_ok, sentences, summarise, tamil_share
from replay import run_tag


def test_sentences_split_glued_transcripts():
    assert sentences("Oru nimisham, check panren.Oru nimisham, check panren.") == [
        "Oru nimisham, check panren.",
        "Oru nimisham, check panren.",
    ]


@pytest.mark.parametrize(
    ("text", "count"),
    [
        ("Oru nimisham, check panren.", 1),  # one sentence, two phrases: counts once
        ("Oru nimisham, check panren.Oru nimisham, check panren.Oru nimisham, check panren.", 3),
        ("ஒரு நிமிஷம், செக் பண்றேன். SOP படி, power check பண்ணுங்க.", 1),
        ("SOP padi, drop cable-la power measure pannunga.", 0),
        ("One moment, checking.One moment, checking. I cannot access open requests.", 2),
        ("", 0),
    ],
)
def test_ack_count(text, count):
    assert ack_count(text) == count


def test_opens_with_ack():
    assert opens_with_ack("Paakuren. SOP padi power check pannunga.")
    assert not opens_with_ack("SOP padi power check pannunga. Checking stock now.")


def test_tamil_share_and_script_rules():
    assert tamil_share("SOP படி") == pytest.approx(3 / 6)  # ப + ட + vowel sign ி
    assert tamil_share("1234 ...") is None
    assert script_ok("ta", "ஆப்டிகல் பவர் செக் பண்ணுங்க") is True
    assert script_ok("ta", "Optical power check pannunga") is False
    assert script_ok("en", "Check the optical power first.") is True
    assert script_ok("en", "ஆப்டிகல் பவர் செக் பண்ணுங்க") is False
    assert script_ok("tanglish", "ONT la power check pannunga") is True
    assert script_ok("xx", "anything") is None


def test_summarise_counts_turns_and_skips_errors():
    rows = [
        {"lang": "ta", "agent_transcript": "Oru nimisham.Oru nimisham.", "ttfa_ms": "1000",
         "turn_ms": "3000", "tool_calls": "", "error": ""},
        {"lang": "en", "agent_transcript": "Check the drop cable power.", "ttfa_ms": "800",
         "turn_ms": "2000", "tool_calls": "[x]", "error": ""},
        {"lang": "en", "agent_transcript": "", "ttfa_ms": "", "turn_ms": "", "error": "Timeout"},
    ]  # fmt: skip
    s = summarise("run", rows)
    assert (s.turns, s.errors) == (2, 1)
    assert s.ttfa_p50 == 900 and s.turn_p50 == 2500
    assert (s.acks, s.ack_turns, s.repeat_turns, s.open_ack_turns) == (2, 1, 1, 1)
    assert s.ack_no_tool_turns == 1
    assert (s.script_ok, s.script_judged) == (1, 2)  # 'ta' reply in Latin letters fails


@pytest.mark.parametrize(
    ("variant", "prompt", "voice", "tag"),
    [
        ("default", "live_system_v3", "Kore", "v3_kore"),
        ("tools", "live_system_v2", "", "tools_v2"),
        ("think0-tools", "live_system_v3", "Aoede", "think0-tools_v3_aoede"),
    ],
)
def test_run_tag(variant, prompt, voice, tag):
    assert run_tag(variant, prompt, voice) == tag
