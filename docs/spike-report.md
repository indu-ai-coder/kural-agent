# Day-1 Spike Report (GATE)

**Date:** 2026-12-01 · **Gate time:** Day 1 · **Decision owner:** Human (figures and provisional Y/N filled by Claude from the T02/T03 CSVs; the human confirms by listening)

## Setup
- Models tested: `A = gemini-live-2.5-flash-native-audio` (GA), `B = gemini-3.8-live` (listed on the project; probably preview: provisioned throughput "upcoming when GA")
- Region: us-central1 (Vertex AI) · Client location: Chennai (dev laptop) · VAD silence_ms: 500 · Prompt: live_system_v2 · Voice: default
- Runs: T02 replay, 10 clips × {quiet, street 10 dB}, fresh session per clip, no tools declared (CSVs `spike/out/*_20261201-0806*/0811*`); T03 canned `search_knowledge` + barge-in × 5 (`*_tools_*`, `bargein_*`). CSVs and audio are gitignored.
- Noise file: `spike/audio/noise_street.wav`, converted to 16 kHz mono from "2023-Mai-20 14h34min Wien innerer Lerchenfelder Gürtel Thaliagasse Nachmittagsverkehr.wav" by DrTrumpet (Matthias A. Bertsch), Wikimedia Commons, licence **CC BY-SA 4.0** (https://commons.wikimedia.org/wiki/File:2023-Mai-20_14h34min_Wien_innerer_Lerchenfelder_G%C3%BCrtel_Thaliagasse_Nachmittagsverkehr.wav). Changes: resampled and down-mixed; used only for local testing, not redistributed. · Mix SNR: ~10 dB

## Results matrix
| Clip | Lang | Utterance (text) | Noise | Model | Understood? (Y/N) | Reply lang OK? | TTFA ms | Notes |
|---|---|---|---|---|---|---|---|---|
| 01 | ta |  | quiet | A | Y | Y | 1055 |  |
| 02 | ta |  | quiet | A | Y | Y | 2042 |  |
| 03 | ta |  | quiet | A | Y | Y | 1020 |  |
| 04 | ta |  | quiet | A | Y | Y | 1986 | invented 'SR already open' |
| 05 | ta |  | quiet | A | – | – | – | timeout, no reply |
| 06 | tanglish |  | quiet | A | Y | Y | 1831 |  |
| 07 | tanglish |  | quiet | A | Y | Y | 1844 |  |
| 08 | tanglish |  | quiet | A | Y | Y | 1506 |  |
| 09 | en |  | quiet | A | Y | N | 1226 | English question, Tamil reply |
| 10 | en |  | quiet | A | Y | N | 1993 |  |
| 01 | ta |  | street 10 dB | A | Y | Y | 1145 |  |
| 02 | ta |  | street 10 dB | A | Y | Y | 1823 |  |
| 03 | ta |  | street 10 dB | A | ? | Y | 1096 | invented 'ping test failing' |
| 04 | ta |  | street 10 dB | A | Y | Y | 1994 |  |
| 05 | ta |  | street 10 dB | A | ? | Y | 1859 | invented 'remote restart complete' |
| 06 | tanglish |  | street 10 dB | A | Y | Y | 1751 |  |
| 07 | tanglish |  | street 10 dB | A | Y | Y | 1848 | heard 'Cranberry', still asked about patch cord |
| 08 | tanglish |  | street 10 dB | A | Y | Y | 1478 |  |
| 09 | en |  | street 10 dB | A | Y | N | 987 |  |
| 10 | en |  | street 10 dB | A | Y | N | 1764 |  |
| 01 | ta |  | quiet | B | – | – | – | APIError 1006 |
| 02 | ta | SVC 88107 ல ஓஎன்டி சிவப்பு லைட் எரியுது. கஸ்டமர் | quiet | B | Y | R | 1650 |  |
| 03 | ta | இந்த கஸ்டமருக்கு வைஃபை ரொம்ப ஸ்லோவா இருக்கு. ரிம | quiet | B | Y | R | 277 |  |
| 04 | ta | C14 கேபினட்க்கு ஃபைபர் டீம்க்கு P1SR போடுங்க. | quiet | B | Y | R | 1284 |  |
| 05 | ta | சரி, கன்ஃபார்ம் பண்ணுங்க. | quiet | B | Y | R | 2045 |  |
| 06 | tanglish | O and T la L O S red light.customer offline, enn | quiet | B | Y | Y | 1520 |  |
| 07 | tanglish | Cash court stock van la irukka? | quiet | B | Y | Y | 1593 |  |
| 08 | tanglish | Remote check pannu illana fiber team ku SR podu. | quiet | B | Y | Y | 908 |  |
| 09 | en | Customer on SVC 88213 says Wi-Fi is very slow. C | quiet | B | Y | Y | 930 |  |
| 10 | en | Is there an open SR for cabinet C14? | quiet | B | Y | Y | 1134 |  |
| 01 | ta | DTH ல E42 நோ சிக்னல்ன்னு வருது. மழை இல்ல. என்ன ச | street 10 dB | B | Y | R | 845 |  |
| 02 | ta | SVC 88107 ல ஓஎன்டி சிவப்பு லைட் எரியுது.கஸ்டமர்  | street 10 dB | B | Y | R | 1876 |  |
| 03 | ta | இந்த கஸ்டமர்க்கு வைஃபை ரொம்ப ஸ்லோவா இருக்கு. ரிம | street 10 dB | B | Y | R | 335 |  |
| 04 | ta | C14 cabinet fiber team P1SR போடுங்க. | street 10 dB | B | Y | R | 1415 |  |
| 05 | ta | சரி, கன்ஃபார்ம் பண்ணுங்க. | street 10 dB | B | Y | R | 1337 |  |
| 06 | tanglish | O and T low as red light.Customer offline என்ன ப | street 10 dB | B | Y | Y | 1769 |  |
| 07 | tanglish | Cash card stock van la irukka? | street 10 dB | B | Y | Y | 1693 | says it can't check van stock (no tool) |
| 08 | tanglish | Remote check pannu illana fiber team ku SR podu. | street 10 dB | B | Y | Y | 988 |  |
| 09 | en | Customer on SVC 88213 says Wi-Fi is very slow. C | street 10 dB | B | Y | P | 382 | filler repeated 3x, Tanglish filler |
| 10 | en | Is there an open SR for cabinet C14? | street 10 dB | B | Y | Y | 1187 |  |

Key: Y = yes, N = no, ? = unclear, – = no reply (error), R = right language but **romanised** (Latin script) reply to a Tamil-script question, P = partly. Utterance = 3.8-live's input transcript (the cleaner one); 2.5-flash heard the same clips.

## Feature checks
| Check | Model A | Model B | Target |
|---|---|---|---|
| Understood in noise (x/10) | 8/10 provisional (2 unclear; input transcripts garbled: Spanish, Japanese, Hindi text) | **10/10** provisional | ≥ 8/10 |
| Barge-in stop (ms) | p50 ≈ 553 (498–605); 1 of 5 not interrupted | **p50 481 (464–514), 5/5** | < 500 |
| Tool call round trip works | yes (search_knowledge on every hero turn) | yes (same; strips `default_api:` prefix) | yes |
| TTFA plain turn p50 (ms) | 1764 quiet · 1764 street | **1284 quiet · 1262 street** | < 1500 (spike) |
| Post-tool TTFA (ms) | 940–1049 | 828–1031 (one 3569) | — |
| Grounding with no data (invented facts) | **4 invented** ("SR already open", "remote restart complete", "ping test failing", diagnostics results) | 0 invented; asks for the service ID or says it can't check | 0 |
| Reply language | Tamil script for everything, **including the 2 English questions** | English → English; Tamil → **romanised Tanglish** | match the user |
| Tamil voice quality (1–5, human) | _human: listen to spike/out/audio_ | _human_ | ≥ 4 |
| Tamil on supported-languages page? | yes (ta-IN) | _check model card_ | — |
| Stability | 1 timeout (05_ta quiet) | 1 abnormal close, APIError 1006 (01_ta quiet) | — |
| Other | — | filler repeated 2–3× per turn | — |

## GATE decision
- [x] PASS: model = **gemini-3.8-live**, region = us-central1, VAD = 500 ms (server), languages = Tamil, Tanglish, English. Fallback = gemini-live-2.5-flash-native-audio (one-line `LIVE_MODEL_ID` change)
- [ ] PARTIAL: narrow to …
- [ ] FAIL: fallback option … (needs organiser approval if cascade)

Reason: 3.8-live meets the TTFA (1.28 s) and barge-in (481 ms) targets that 2.5-flash misses, hears Tamil and Tanglish far better in street noise, and does not invent service facts, which 2.5-flash did four times. Accepted trade-offs: romanised Tanglish replies to Tamil questions (the engineer hears Tamil/Tanglish speech; romanised text matches how engineers chat) and preview risk (one 1006 close).

Follow-ups:
1. `prompts/live_system_v3.md`: say the filler at most once per turn; reply in the engineer's language and script (Tamil script → Tamil script). Re-run T02 on 3.8-live and log the effect.
2. Set `LIVE_MODEL_ID=gemini-3.8-live` and `PRICE_TEXT_IN_PER_M=0.75`, `PRICE_TEXT_OUT_PER_M=4.50` (audio prices unchanged at 3.00 / 12.00).
3. Create the Firestore `(default)` database in us-central1.
4. Relay (T10/T21): handle 1006 closes with session resumption / reconnect.
5. Watch `query_en` copying the tool-description example (T03 finding) in T07.
6. Human: listen to spike/out/audio and score Tamil voice quality; correct any provisional Y/N above.
