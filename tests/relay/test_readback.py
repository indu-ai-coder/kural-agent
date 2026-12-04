"""Spoken read-back vs the guard's readback_text (decision 48): critical values must match."""

from __future__ import annotations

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
