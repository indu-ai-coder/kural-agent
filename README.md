# Kural: a voice agent for telecom field engineers (Tamil · Tanglish · English)

> A real-time, voice-to-voice **AI Knowledge & Decision Agent** for telecom field service, built on the **Gemini Live API (native audio) on Vertex AI**, **Cloud Run**, **Firestore vector search** and **Firebase**. Engineers fixing broadband, Wi-Fi and DTH faults ask in Tamil, Tanglish or English; Kural answers from company knowledge across languages with sources (Know), raises service requests (Raise) and runs verified remote fixes through network APIs (Fix), each action only after a spoken read-back and confirmation.

🚧 *This README is finished on Day 6 (task DOC-1). Sections to fill in:*

1. Demo video (link) and LinkedIn post (link)
2. The problem: target user and setting, operational friction
3. What it does (30-second version) + screenshot
4. Architecture (diagram from `docs/architecture.md`) and action execution path
5. Quickstart (local) and Deploy (Cloud Run + Firebase) (deploy notes: [docs/deploy.md](docs/deploy.md))
6. Evaluation results (from `docs/eval-report.md`): latency, Recall@5, task completion, language match, cost per query
7. Commercial viability (from `docs/roi.md`)
8. Tools used and the GenAI vs human split (from `docs/tool-usage.md`)
9. Repo map
