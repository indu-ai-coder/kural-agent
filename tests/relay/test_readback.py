"""Spoken read-back vs the guard's readback_text (decision 48): critical values must match."""

from __future__ import annotations

import pytest

from kural.relay.readback import check_readback

FIX = "Move the Wi-Fi of SVC-88112 to 2.4 GHz channel 1. Confirm?"
SR = (
    "Raise a P1 service request to the fibre team for cabinet CAB-C14: ONT LOS due to CAB-C14 "
    "splitter alarm. Confirm?"
)


def test_the_t12_live_mismatch_is_caught():
    spoken = (
        "Wi-Fi-யில் 2.4 GHz band-ல் நெறைய interference இருக்கு, அதனால இதை stable-ஆ இருக்கிற "
        "5 GHz band-க்கு மாத்தலாம்."
    )  # the B3 run: proposal 2.4 GHz channel 1, spoken "move to 5 GHz"
    result = check_readback(spoken, FIX)
    assert not result.matched and "channel 1" in result.missing


def test_describing_the_current_state_is_not_a_conflict():
    spoken = (
        "2.4 GHz band-la channel 6 congested-aa irukku. Move the Wi-Fi of SVC-88112 to 2.4 GHz "
        "channel 1. Confirm pannalama?"
    )
    assert check_readback(spoken, FIX).matched
    wrong = "2.4 GHz band-la channel 6 congested. SVC-88112 Wi-Fi-a channel 11-ku mathalam."
    result = check_readback(wrong, FIX)
    assert not result.matched and "channel 11" in result.conflicts


def test_a_noc_chat_mention_is_not_a_team():
    assert check_readback("NOC chat-la sonnanga. " + SR, SR).matched


def test_a_verbatim_read_back_matches_even_inside_tamil():
    spoken = "Move the Wi-Fi of SVC-88112 to 2.4 GHz channel 1. சரியா? Confirm pannalama?"
    assert check_readback(spoken, FIX).matched


def test_sr_read_back_needs_priority_team_and_target():
    good = "Raise a P1 service request to the fibre team for cabinet CAB-C14. Confirm pannalama?"
    assert check_readback(good, SR).matched
    tamil_paraphrase = "CAB-C14 ஸ்ப்ளிட்டர் அலாரம் காரணமாக C-14 கேபினெட்டுக்கு P1 SR ரைஸ் செய்யலாமா?"
    result = check_readback(tamil_paraphrase, SR)
    assert not result.matched and "fibre" in result.missing  # the team was never said
    wrong_priority = "Raise a P2 service request to the fibre team for cabinet CAB-C14."
    result = check_readback(wrong_priority, SR)
    assert not result.matched and "p2" in result.conflicts and "p1" in result.missing


def test_the_existing_sr_question_does_not_match_a_new_sr():
    """The A2 run: spoken "update SR-20004?" while the pending action was a new SR."""
    spoken = "CAB-C14 splitter alarm-kaga already SR-20004 open-la irukku. Idhe SR-ah update panna sollalama?"  # noqa: E501
    result = check_readback(spoken, SR)
    assert not result.matched and "sr-20004" in result.conflicts


def test_ids_survive_spacing_and_case():
    spoken = "raise a p1 service request to the FIBRE team for cabinet cab c14, confirm?"
    assert check_readback(spoken, SR).matched


T15_READBACK = (
    "Raise a P2 service request to the fibre team for service SVC-88107: Patch cord replaced "
    "but LOS persists, -31.2 dBm. Confirm?"
)
T15_SPOKEN = (
    "சர்வீஸ் SVC 88107 க்காக, பைபர் டீமிற்கு ஒரு P2 சர்வீஸ் ரிக்வஸ்ட் ரைஸ் செய்யலாமா? "
    "பேட்ச் கார்டு மாற்றியும் LOS சரியாகவில்லை, -31.2 dBm."
)


def test_tamil_team_words_match_the_t15_live_read_back():
    """T15 live turn 8: right values said in Tamil, wrongly counted as a mismatch."""
    assert check_readback(T15_SPOKEN, T15_READBACK).matched


def test_a_different_tamil_team_name_still_mismatches():
    spoken = T15_SPOKEN.replace("பைபர் டீமிற்கு", "என்ஓசி டீமிற்கு")
    result = check_readback(spoken, T15_READBACK)
    assert not result.matched and "fibre" in result.missing and "noc" in result.conflicts


@pytest.mark.parametrize(
    ("spoken", "team"),
    [
        ("ஃபைபர் டீமுக்கு SR", "fibre"),
        ("fiber team-ku SR", "fibre"),
        ("fibre டீம்-க்கு", "fibre"),
        ("என் ஓ சி டீம்", "noc"),
        ("NOC டீமிற்கு", "noc"),
        ("டிடிஎச் டீம்", "dth"),
        ("சி.பி.இ டீமுக்கு", "cpe"),
    ],
)
def test_team_spellings(spoken, team):
    from kural.relay.readback import _values

    assert _values(spoken)["team"] == {team}


def test_a_tamil_team_word_without_team_is_not_a_team():
    from kural.relay.readback import _values

    assert _values("பைபர் கேபிள் கட் ஆகியிருக்கு")["team"] == set()  # "fibre cable", no team


def test_priority_and_record_ids_stay_strict_in_tamil():
    p1 = T15_SPOKEN.replace("P2", "P1")
    assert check_readback(p1, T15_READBACK).conflicts == ["p1"]
    extra_sr = T15_SPOKEN + " SR-20004 ஏற்கனவே இருக்கு."
    assert "sr-20004" in check_readback(extra_sr, T15_READBACK).conflicts
