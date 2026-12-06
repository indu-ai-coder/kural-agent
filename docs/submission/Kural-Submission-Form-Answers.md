# Kural: submission form answers (Build with Gemini, Hack2skill)

Deadline: the form's "Ending Date" (shown as 06/12/2026 11:59 PM IST). Copy each block into the matching form field.

## Challenges
Voice-Powered Enterprise Knowledge & Decision Agent

## Prototype Brief (430 / 1024)
```
Kural is a real-time voice agent for telecom field engineers, built on the Gemini Live API on Vertex AI. Engineers speak in Tamil, Tanglish or English. Kural answers from company knowledge across languages with sources on screen, raises service requests in Google Sheets and runs verified remote fixes, always after a spoken read-back and "yes". Search uses Gemini embeddings with Firestore, and it runs on Cloud Run and Firebase.
```

## Working prototype link
```
https://kural-agent-indu.web.app/
```
Sign in with any Google account. All data is fictional. Try: "SVC-88107 ONT-la LOS red light, customer offline. Enna pannanum?"

## GitHub public repository link
```
https://github.com/indu-ai-coder/kural-agent
```

## Demo video link
```
https://drive.google.com/file/d/1yctKYaMtnG-wJubdDkRolmv5CVF8J9q_/view?usp=sharing
```
Check in a private browser window that it plays without signing in ("Anyone with the link").

## Share your build journey (975 / 1024)
```
I started with Claude as a design coach and pivoted to telecom field engineers: hands busy, street noise, Tamil/Tanglish/English, knowledge split across SOPs, tickets and Tamil NOC chats. Day 1: I measured before building. Gemini 3.8 Live beat 2.5 Flash (1.3 s vs 1.8 s, 10/10 noisy clips understood, no invented facts). Day 2: I generated and hand-reviewed a fictional knowledge base. A Tamil chat ranked 15th for an English question until dual-language search and a cabinet ranking brought it into the top 5 (Recall@5: 0.98). Days 3-4: a deterministic guard in code. Gemini only proposes; nothing runs without a read-back and a spoken yes, and fixes are re-checked. Then the web app, Firebase sign-in and Cloud Run. Day 5: SRs into Google Sheets, and fixes for what I heard in testing: IDs read as numbers, repeated sentences. Claude Code was my pair programmer: 68 logged decisions, 9 prompt versions, 590 tests. I made the product calls and tested every feature by voice.
```
With Maha: replace the last sentence with "Maha and I made the product calls and tested every feature by voice." (984 characters)

## Upload your prototype deck (PDF, max 5 MB)
File: `docs/submission/Kural-Prototype-Deck.pdf` (12 slides, 0.9 MB, on the event template). Editable source: `Kural-Prototype-Deck.pptx`.

## LinkedIn post (if the form asks for it)
Post link: https://lnkd.in/p/ge4J7bFm

---

## Before you press Submit
- [ ] GitHub repo opens in a private window without signing in
- [ ] Drive video plays in a private window
- [ ] Live app: sign in and ask one question (relay warm)
- [ ] Deck PDF under 5 MB, opens correctly
- [ ] LinkedIn post live; link added to README
- [ ] GCP budget alert set (Billing → Budgets & alerts)
