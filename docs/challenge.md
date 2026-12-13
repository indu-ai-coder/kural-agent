# The challenge, and how Kural meets it point by point

Kural is an entry for **Build with Google Gemini (Hack2skill)**, Problem Statement 1: **Voice-Powered Enterprise Knowledge & Decision Agent**. Part 1 below maps every requirement of the brief to what Kural does and where the evidence is. Part 2 is the brief itself, as published by the organisers, so this repo is self-contained.

Numbers come from [eval-report.md](eval-report.md), [spike-report.md](spike-report.md), [roi.md](roi.md) and [prompt-log.md](prompt-log.md). Gaps are stated as gaps.

## Part 1: requirement → evidence

### "What you decide to build"
| The brief asks for | Kural's answer | Where |
|---|---|---|
| **1. Target user and setting** | Telecom field engineers of a broadband and DTH operator in Chennai, at customers' homes, street cabinets and poles, and in the van. Hands busy, street noise, Tamil / Tanglish / English. | [README](../README.md#target-user-and-setting), [architecture §1](architecture.md#1-target-user-and-setting) |
| **2. Operational friction** | Fault knowledge is split across English SOPs, manuals and tickets and Tamil/Tanglish NOC and field chats; the engineer searches on a phone, calls the NOC, then fills a separate SR form, which leads to repeat visits. | [README](../README.md#operational-friction), [architecture §2](architecture.md#2-operational-friction) |
| **3. Action execution path** | Spoken intent → `search_knowledge` / `run_diagnostics` → `propose_*` → spoken read-back → "yes" → deterministic `ConfirmationGuard` → adapter (Google Sheets SR, or a remote fix through the Network Ops API) → automatic post-check after a fix. | [README](../README.md#action-execution-path), [architecture §5](architecture.md#5-action-execution-path) with step-by-step sequences for [Raise](architecture.md#51-raise-step-by-step-service-request-into-google-sheets) and [Fix](architecture.md#52-fix-step-by-step-remote-fix-with-a-post-check), [contracts/data-models.md](../contracts/data-models.md) |
| **4. Commercial viability** | Measured model cost 1.24 US cents (≈ ₹1.1) per turn, design estimate ₹3.0–4.3 per resolved query, against ≈ ₹600 for a repeat visit; a 1,000-engineer model and pricing. Assumptions to validate with an operator. | [README](../README.md#commercial-viability), [roi.md](roi.md) |

### Key capabilities
| Capability | How Kural does it | Measured / shown |
|---|---|---|
| **Native real-time voice**, sub-second, turn-taking, interruptions | One Gemini Live native-audio session per user (`gemini-3.8-live`, Vertex AI); the browser streams 16 kHz audio and flushes playback the moment the model is interrupted. Typed input also works. | Time to first audio p50 **1.28 s** (Day-1 test) and **1.65 s** on Cloud Run without tools; **3.0 s** with tools. Model stops **481 ms** after an interruption; playback flushed in **0.2 ms**. Sub-second is met for barge-in, not for first audio: a stated gap. |
| **Vernacular and code-switched fluency** | Tamil, Tanglish and English in and out; the reply follows the engineer's language and script; Chennai place names said the local way (prompt v8). | Voice eval on two real voices: language match **76 % quiet / 75 % noisy** (judge). The misses are short English replies after a Tamil turn, and script drift; they are the target of the next prompt version. |
| **Cross-language retrieval** | Every search embeds the spoken query **and** an English rewrite in one batch, runs a vector search for each and fuses them (RRF). | English question → Tamil NOC chat: **1.00** of gold chunks in the top 5. Tamil/Tanglish question → English SOP: 0.72 (chunk). Doc Recall@5 **0.98** overall. |
| **Multi-source enterprise knowledge** | 43 documents → 100 chunks: 9 SOPs, 6 device manuals, 10 trouble tickets, 12 NOC/field chats, 6 wiki pages; 27 English, 12 Tamil, 4 mixed. Plus live sources: service records, diagnostics, van stock, open SRs. | [data/corpus/](../data/corpus/), [eval-report.md](eval-report.md) |
| **Intelligent search and synthesis** | The answer joins sources in one spoken sentence (for example an English SOP threshold, a Tamil NOC chat about the same cabinet and an August ticket); the service's cabinet is ranked up. | Screenshot [E54](screenshots/E54-know-fibre-svc88107.png); judge "grounded" **90 % / 89 %**. |
| **Grounded action execution** | Raise a service request in **Google Sheets** (real system of record); run a remote fix (ONT reboot, Wi-Fi band move, DTH entitlement resync) on the mock Network Ops API, then re-check the line and report before → after; check van stock. | Screenshots [E52](screenshots/E52-sheet-sr-row.png), [E56](screenshots/E56-raise-sr-20001.png), [E57](screenshots/E57-fix-verified-svc88112.png). Voice eval: right outcome **100 % / 96 %**; post-check as expected **17 of 18**. |
| **Trust and safety** | Sources on screen for every answer; word-for-word spoken read-back; a deterministic guard (no LLM decides) refuses unclear or same-turn yeses, duplicates and expired actions; idempotent writes; no customer names, phones or addresses anywhere. | **0 writes without a spoken yes in 103 of 103** real-voice turns; privacy **100 %**; fixes reported honestly **17/17**. Read-back said word for word in 23 of 34 Cloud Run checks (the guard still protects the write): a stated gap. |
| **Acoustic and field resilience** | Native audio model chosen on Day 1 by testing in street noise; asks again instead of guessing a misheard ID. | **10/10** clips understood in ~10 dB street noise (2.5 Flash: 8/10). Voice eval in noise: right outcome 96 %, strict task completion 44 % (quiet 48 %). |

### Expected output (the demonstration)
| The demo should include | In Kural's video and app |
|---|---|
| Live voice interaction with natural turn-taking and **at least one interruption** | The engineer interrupts Kural mid-sentence in the Fix flow ([E57](screenshots/E57-fix-verified-svc88112.png)); the conversation marks it "interrupted by engineer". |
| At least one interaction **in a non-English language or code-switched speech**, ideally with background noise | Tanglish (Know, Raise) and Tamil (DTH, [E55](screenshots/E55-know-dth-svc88124.png)); the voice eval adds ~10 dB street noise. |
| A **grounded response** showing how the input was understood and connected to organisational information | Sources panel with the documents behind each answer, a **TA + EN** tag when a Tamil chat answers an English or Tanglish question, and the tools that ran. |
| At least one **real backend action** (a mock is acceptable) | A real row in Google Sheets (SR-20001), and a remote fix on the mock Network Ops API, verified by the post-check. |
| **Visible response latency** | Latency chip per turn (time to first audio), with the time per hop (tools, search, model) on click. |
| **Measurable value**: latency, task completion, time saved, accuracy, language coverage, cost per resolved query, ROI | Latency, retrieval recall, voice-eval task completion and language match, cost per turn: [eval-report.md](eval-report.md). Time saved, cost per resolved query and ROI: [roi.md](roi.md) (estimates). |

### Optional extension (bonus)
| The brief offers | Status |
|---|---|
| Capture knowledge spoken by employees into the knowledge base | **Designed, not built.** The tool contract `capture_field_note` (propose → read-back → yes → supervisor review queue) is in [contracts/tools_stretch.json](../contracts/tools_stretch.json), off by default (`ENABLE_FIELD_NOTES=false`); there is no handler yet. |

### Honest gaps, all published in the eval report
- **Strict task completion 48 % / 44 %:** the right action happens, but answers often leave out an expected detail (34 of 46 failure reasons).
- **Language match about 75 %** and **safety line first in 5 of 13** judged turns: the targets of the next prompt version.
- **Sub-second first audio** only without tools in the Day-1 test; with tool calls it is about 3 s.

---

## Part 2: the brief (as published by the organisers)

> **Problem Statement**
>
> Organizations hold valuable knowledge across documents, support tickets, project wikis, chat conversations and other enterprise sources. Employees often struggle to find the right information quickly, and then have to switch to another system to act on it: raise a ticket, check stock, log a fault, update a record. This is especially true for field teams, plant and site staff, and regional teams who work away from a desk, are more comfortable in their own language than in English, and cannot stop to type.
>
> Much of this knowledge is written in English, which creates a barrier for people who think and speak in regional languages or mix languages naturally. Important insights stay buried across systems, while employees lose time searching, piecing information together and manually carrying out the follow-up steps.
>
> The opportunity goes beyond answering questions faster. A real-time voice agent can let employees ask in the language they actually speak, get a grounded answer, and trigger the next step through connected systems, all hands-free and in the flow of work.
>
> **What Participants Are Asked to Build**
>
> Build a real-time, voice-to-voice AI Knowledge & Decision Agent using native audio-to-audio capabilities of Gemini (such as the Gemini Live API on Google Cloud) that helps employees access organizational knowledge and act on it across multiple enterprise data sources.
>
> The agent must be action-oriented, not a passive Q&A chatbot. It should handle natural spoken dialogue, including mid-sentence interruptions, regional accents and code-switched speech such as Hinglish or Tanglish. It should understand intent, retrieve and synthesize relevant knowledge (including content written in a different language from the question), respond in the user's language, and execute a real follow-up action in a connected system, such as a ticketing tool, inventory database, work-order system or CRM.
>
> You may target any high-impact sector, for example Retail, eCommerce, Manufacturing, Tech & Media, Telecom, Professional Services, Life Sciences & Healthcare, Fintech, Insurance, MSME Logistics, Field Services or Hospitality.
>
> **What You Decide to Build**
>
> You choose the industry, business challenge and use case. In your submission, define:
> 1. Target User & Setting: Who uses your voice agent, and in what physical environment (plant floor, retail counter, vehicle, field site)?
> 2. Operational Friction: What exact business bottleneck are you solving?
> 3. Action Execution Path: How does spoken intent connect to retrieved knowledge and then to a database or API action?
> 4. Commercial Viability: How does your solution create measurable, scalable ROI and hold up on unit economics at scale?
>
> **Key Capabilities**
> - Native real-time voice experience: Voice as the primary interaction, with sub-second responses, natural turn-taking and smooth handling of mid-sentence interruptions. Text, documents, images or other modalities where they add value.
> - Vernacular and code-switched fluency: Understand questions asked in Indic languages, local dialects or mixed-language speech, and answer in the language the user prefers.
> - Cross-language retrieval: Retrieve and synthesize answers from sources written in a different language from the spoken query.
> - Multi-source enterprise knowledge: Connect documents, support tickets, wikis, chats and other relevant organizational sources.
> - Intelligent search and synthesis: Combine information from multiple sources into a coherent, useful spoken response.
> - Grounded action execution: Turn the answer into a downstream action, such as raising a ticket, checking or updating inventory, logging a fault, creating a work order or updating a record.
> - Trust and safety: Cite sources for verification and confirm important actions with the user (for example, a spoken read-back) before executing them.
> - Acoustic and field resilience: Maintain reliable understanding in noisy plant, field or on-the-move environments.
>
> **Expected Output**
>
> A functional prototype or agentic workflow that shows how Gemini can help users interact with and act on enterprise knowledge through real-time voice.
>
> The demonstration should include:
> - A live voice interaction with natural turn-taking and at least one interruption.
> - At least one interaction in a language other than English, or in code-switched speech, ideally with realistic background noise.
> - A grounded response that shows how the input was understood and connected to relevant organizational information.
> - At least one real backend action triggered by the spoken request (a mocked system is acceptable).
> - Visible response latency.
>
> Submissions should show measurable value and commercial viability, such as response latency, task completion rate, time saved finding information, answer accuracy, language coverage, and cost per resolved query or overall ROI at scale.
>
> **Optional Extension (Bonus)**
>
> Solutions may also show how knowledge, feedback or ideas spoken by employees can be captured and structured into the organization's knowledge base, or turned into personalized, shareable outputs. This is optional and is not required to qualify.
