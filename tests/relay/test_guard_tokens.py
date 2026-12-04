"""Spoken-confirmation token check (data-models §4): deterministic, no `\\b`, NFC."""

from __future__ import annotations

import unicodedata

import pytest

from kural.relay.guard_tokens import AFFIRMATIONS, NEGATIONS, check, tokens


@pytest.mark.parametrize(
    "text",
    [
        "sari, podunga",
        "Seri seri",
        "ok confirm",
        "OKAY.",
        "yes go",
        "problem illa, podunga",  # neutral phrase: "illa" here means "no problem"
        "parava illa, pannunga",
        "no problem, do it, yes",
        "சரி",
        "சரி, போடுங்க",
        "ஓகே",
        "பிரச்சனை இல்ல, சரி",
        "aamaa, confirm",
    ],
)
def test_explicit_yes_passes(text: str) -> None:
    assert check(text).passed, check(text)


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("hmm", "no_explicit_confirmation"),
        ("what?", "no_explicit_confirmation"),
        ("", "no_explicit_confirmation"),
        ("book the slot", "no_explicit_confirmation"),  # "ok" inside "book" is not a token
        ("ok wait venam", "negation"),
        ("illai, venam", "negation"),
        ("sari, but stop", "negation"),
        ("no", "negation"),
        ("வேண்டாம்", "negation"),
        ("சரி, நில்லு", "negation"),
        ("problem illa", "no_explicit_confirmation"),  # neutral alone is not a yes
    ],
)
def test_no_yes_or_any_negation_fails(text: str, reason: str) -> None:
    result = check(text)
    assert not result.passed and result.reason == reason


def test_tokens_split_on_whitespace_and_punctuation_and_keep_tamil_intact() -> None:
    assert tokens("Okay, SARI!  podunga.") == ["okay", "sari", "podunga"]
    assert tokens("சரி") == ["சரி"]  # a `\b` regex would cut at the vowel sign
    assert tokens("(yes)-go") == ["yes", "go"]


def test_nfc_normalisation_makes_decomposed_tamil_match() -> None:
    decomposed = unicodedata.normalize("NFD", "போடுங்க")  # ோ → ே + ா
    assert decomposed != "போடுங்க" and check(decomposed).passed


def test_lists_are_the_contract_lists() -> None:
    assert {"sari", "podunga", "ok", "சரி", "ஓகே"} <= AFFIRMATIONS
    assert {"venam", "illa", "wait", "வேண்டாம்", "நில்லு"} <= NEGATIONS
    assert not AFFIRMATIONS & NEGATIONS


@pytest.mark.parametrize("text", ["correct", "Correct.", "கரெக்ட்", "கரெக்ட், போடுங்க"])
def test_correct_is_a_yes(text: str) -> None:
    """T15 live: "கரெக்ட்." was a natural yes but the guard refused it (decision 54)."""
    assert check(text).passed


@pytest.mark.parametrize(
    "text",
    ["not correct", "கரெக்ட் இல்ல", "wrong", "incorrect", "இது தப்பு", "தவறு", "that's wrong, sari"],
)
def test_not_correct_and_wrong_are_refused(text: str) -> None:
    """With "correct" an affirmation, "not correct" must not pass: not/wrong/incorrect/தப்பு/தவறு."""
    result = check(text)
    assert not result.passed and result.reason == "negation"


@pytest.mark.parametrize("text", ["யா, கன்ஃபார்ம் பண்ணலாம்", "எஸ். கன்ஃபார்ம்.", "எஸ்."])
def test_tamil_script_english_yes_passes(text: str) -> None:
    """T18 cloud: real transcripts once refused; English yes in Tamil script (decision 61)."""
    assert check(text).passed, check(text)


@pytest.mark.parametrize("text", ["நோ, வெயிட்", "கன்ஃபார்ம் பண்ண வேண்டாம்", "நாட் கரெக்ட்"])
def test_tamil_script_english_negation_refuses(text: str) -> None:
    """Any negation still wins, including Tamil-script "no"/"wait"/"not" (decision 61)."""
    result = check(text)
    assert not result.passed and result.reason == "negation"


def test_t18_accepted_transcripts_still_pass() -> None:
    assert check("ஓகே. கன்ஃபார்ம்.").passed and check("ஓகே.").passed
