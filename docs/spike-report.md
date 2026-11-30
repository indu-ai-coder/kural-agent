# Day-1 Spike Report (GATE)

**Date:** 2026-11-23 · **Gate time:** 18:00 IST · **Decision owner:** Human

## Setup
- Models tested: `A = gemini-live-2.5-flash-native-audio` (GA), `B = <newest Live model available on the project>`
- Region(s): … · Client location: … · VAD silence_ms: …
- Noise file: `spike/audio/noise_street.wav`, converted to 16 kHz mono from "2023-Mai-20 14h34min Wien innerer Lerchenfelder Gürtel Thaliagasse Nachmittagsverkehr.wav" by DrTrumpet (Matthias A. Bertsch), Wikimedia Commons, licence **CC BY-SA 4.0** (https://commons.wikimedia.org/wiki/File:2023-Mai-20_14h34min_Wien_innerer_Lerchenfelder_G%C3%BCrtel_Thaliagasse_Nachmittagsverkehr.wav). Changes: resampled and down-mixed; used only for local testing, not redistributed. · Mix SNR: ~10 dB

## Results matrix
| Clip | Lang | Utterance (text) | Noise | Model | Understood? (Y/N) | Reply lang OK? | TTFA ms | Notes |
|---|---|---|---|---|---|---|---|---|
| 01 | ta | … | quiet | A | | | | |

## Feature checks
| Check | Model A | Model B | Target |
|---|---|---|---|
| Understood in noise (x/10) | | | ≥ 8/10 |
| Barge-in stop (ms) | | | < 500 |
| Tool call round trip works | | | yes |
| TTFA plain turn p50 (ms) | | | < 1500 (spike) |
| Tamil voice quality (1–5, human) | | | ≥ 4 |
| Tamil on supported-languages page? | | | — |

## GATE decision
- [ ] PASS: model = …, VAD = …, languages = …
- [ ] PARTIAL: narrow to …
- [ ] FAIL: fallback option … (needs organiser approval if cascade)

Reason:
