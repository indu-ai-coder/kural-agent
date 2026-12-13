# Evaluator guide: test Kural in 10 minutes

Kural is a voice agent for telecom field engineers. You talk to it (or type) in **Tamil, Tanglish or English**; it answers aloud from company knowledge, raises service requests and runs remote fixes, and it **only writes after you say yes**. Everything here is fictional: the operator "Thendral Connect", its customers, documents and chats.

## 1. Open and sign in (1 minute)
1. Open **https://kural-agent-indu.web.app** in Chrome or Edge (desktop or phone).
2. Click **Sign in with Google**. Any Google account works. Your name is shown only in your own browser; the backend stores just a hashed user ID.
3. Click **Start** and allow the microphone. The status pill turns green: **Listening**.
4. No microphone, or a noisy room? Type in the **"Type instead…"** box and press **Send**. Typed questions go through exactly the same agent.

The first answer after a quiet period can take a few seconds longer (the cloud services start up). Later answers are faster.

## 2. Try the three flows (5 minutes)
Speak or type each line. Wait for Kural to finish before the next one, unless you want to try interrupting it (section 4).

**Know: answers from documents in two languages**
> "SVC-88107, ONT la LOS red light, customer offline. Enna pannanum?"

Expect: a safety line first (never look into a fibre end), then the diagnosis: the problem is cabinet CAB-C14, not the house; a NOC chat (in Tamil) reported a splitter alarm with 9 customers in LOS; a past ticket had the same fault. Kural offers to raise an SR.

**Fix: a remote fix, re-checked before Kural says it worked** (pick one)
> "Customer on SVC-88112 says Wi-Fi is very slow. Can you check remotely and fix it?"

> "SVC-88121 ONT-la PON light green, aana internet illa. Remote-a reboot panna mudiyuma?"

Expect: Kural reads the diagnostics (Wi-Fi: 2.4 GHz channel 6 crowded by 14 neighbouring networks; reboot: optical level normal, so not a fibre fault), proposes the fix and **reads it back**. Say **"Yes"**. The relay runs the fix, then runs fresh diagnostics, and Kural tells you the result ("now on 5 GHz channel 36" / "back online").

**Raise: a service request in Google Sheets, after a spoken yes**
> "Guindy C-16 cabinet-la six customers offline, pakkathula road thondraanga. SR podanuma?"

Expect: Kural checks for an open SR on the cabinet, then reads back one cabinet SR to the fibre team. Say **"Sari, confirm"** (or "Yes, confirm"). Kural says the SR number one character at a time ("S R, two zero zero zero one") and the card shows **Raised SR-2000x**.

**Kural says an SR is already open?** Then another evaluator raised it first, and you are seeing the **duplicate check**: Kural names the open SR (for example "SR-20003 is already open, no need for a new one") and writes nothing. That is the guard working. It blocks a second SR for the same cabinet, or for the same service and team, while the first is open. To see a new SR being raised, use one of these lines instead (each uses a different service, so each works once):

> "SVC-88127 dish wind-la move aayiduchu, partial channels mattum varudhu. Dish second floor mela, inniku romba kaathu. Naalaiku crew-kku SR podunga."

Expect: a safety line (no work on the roof in high wind), then a P3 SR to the DTH team. Say "Yes, confirm".

> "SVC-88115 OLT port-oda GEM port config enna value-la vechirukkanum?" then "Sari, NOC-kku SR podunga."

Expect: Kural says the value is not in the company documents (no invented number) and, when asked, reads back a P3 SR to the NOC. Say "Yes, confirm".

You can also try any service from SVC-88101 to SVC-88130 with your own fault description and ask for an SR.

## 3. What to look at on screen
| Panel | What it shows |
|---|---|
| **Conversation** | What Kural heard and said, with a language tag (TA, TANGLISH, EN). A reply you cut off shows "interrupted by engineer". |
| **Sources** | The documents behind the answer. A Tamil chat used for an English or Tanglish question is marked **TA + EN**: that is the cross-language retrieval. |
| **Action card** | The exact read-back of the pending action with **Confirm / Cancel**. Only this action can be confirmed. After the yes it turns green: SR number, or the fix with "✓ verified" (or "✗ not fixed"). |
| **Latency** | Time to first audio for each turn; click a chip to see the time per hop (tools, search, model). |
| **Tool line** (under the conversation) | Which tools ran in the turn and how long each took. |

## 4. Try to break it (optional, 3 minutes)
- **Interrupt:** while Kural is speaking, say "Wait, wait" or start a new question. It stops at once and listens.
- **Say no:** after a read-back, say **"No"**, "venaam" or "wait". Nothing is written; the card stays pending or is cancelled.
- **Unclear yes:** say "hmm" or "maybe". The guard refuses it and Kural reads the action back again. A yes said in the same turn as the proposal is also refused.
- **Ask something not in the documents:**
  > "OLT port-oda GEM port config enna value-la vechirukkanum?"

  Kural says it is not in the company documents and offers an SR to the NOC, instead of inventing a value.
- **Wrong ID:** say a service ID that does not exist (for example "SVC-99999"). Kural says it cannot find it and asks again.

## 5. Things that are expected
- **Shared demo data.** Every evaluator uses the same mock network and the same SR sheet. If someone already ran a flow, Kural may say the Wi-Fi is already fine, the ONT is already online, or **an SR is already open** for that cabinet or service (the duplicate check; see the backup Raise lines in section 2). That is the correct behaviour. Between judging rounds, the team closes the demo SRs in the Sheet so the main lines work again.
- **Remote fixes are mocked.** They change a mock network, not a real one. Service requests are written to a real Google Sheet (the system of record in this prototype).
- **Answers with tools take a few seconds** (about 3 s typical on Cloud Run). Kural may say a short "checking" first.
- **Speech recognition is not perfect in noise.** If an ID is misheard, Kural says it cannot find it and asks again; it never acts on a guessed ID.

## 6. Where to read more
- How it works: [README](../README.md) · [architecture](architecture.md) · [API and protocol](api.md)
- How it was measured: [eval report](eval-report.md) (retrieval Recall@5, Cloud Run latency, voice scenarios on real recorded voices)
- Why it is built this way: [decision log](decisions.md) · [prompt log](prompt-log.md)
- Demo video: https://drive.google.com/file/d/1yctKYaMtnG-wJubdDkRolmv5CVF8J9q_/view
