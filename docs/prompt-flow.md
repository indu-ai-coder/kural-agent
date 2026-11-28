# Prompt Flow (required submission artifact)

Every LLM call in the system, with its prompt's purpose, inputs, outputs and next step.

```mermaid
flowchart TD
  subgraph BUILD["Build time - offline"]
    PG1["P-G1 Corpus generator - Gemini Pro/Flash<br/>prompt: prompts/corpus_generator_v2.md<br/>in: scenario spec<br/>out: SOPs, manuals, tickets, Tamil NOC chats, wiki"] --> HR["Human review"]
    HR --> PG2["P-G2 Chunk enricher - Gemini Flash<br/>prompt: prompts/chunk_enricher_v2.md<br/>in: chunk text<br/>out: summary_en, service_tags, cabinet_ids, lang, safety_critical"]
    PG2 --> E1["Embedding call<br/>out: vectors to Firestore"]
  end
  subgraph RUNTIME["Runtime - per session"]
    P0["P-0 System instruction + tool schemas<br/>prompts/live_system_vN.md + contracts/tools.json<br/>sent once at session setup"] --> P1
    P1["P-1 Live turn - Gemini Live<br/>in: audio + context<br/>out: intent, language, speech or tool call"]
    P1 -->|small talk / clarify| SPEAK["Spoken reply"]
    P1 -->|knowledge| T1["search_knowledge<br/>query_original + query_en"]
    T1 --> E2["Embedding call x1 batch<br/>KNN + RRF"]
    E2 --> P2["P-2 Live synthesis - same session<br/>in: top-5 chunks with ids<br/>out: grounded answer in user language"]
    P2 --> SPEAK
    P1 -->|service, diagnostics, stock, open SRs| T2["get_service / run_diagnostics /<br/>check_van_stock / get_open_requests"] --> P2
    P1 -->|action| T3["propose_service_request / propose_remote_fix<br/>returns readback_text"]
    T3 --> P3["P-3 Live read-back<br/>out: spoken confirmation question"]
    P3 --> P4["P-4 Live confirm turn<br/>in: user yes/no<br/>out: confirm_action call"]
    P4 --> GUARD{"ConfirmationGuard<br/>deterministic, no LLM"}
    GUARD -->|pass| ADP["Adapter: SR to mock / Google Sheets,<br/>remote fix to ops-mock + post-check"] --> P5["P-5 Live result speech<br/>incl. whether the fix worked"]
    GUARD -->|fail| P3
    P5 --> SPEAK
  end
  subgraph EVAL["Evaluation"]
    PE1["P-E1 Judge - Gemini Pro<br/>prompts/eval_judge_v2.md<br/>in: transcript, chunks, rubric<br/>out: grounded, language-match, cited scores"]
  end
  RUNTIME -. turn logs .-> PE1
```

| ID | Model | Prompt file | Inputs | Outputs | Next step |
|---|---|---|---|---|---|
| P-G1 | Gemini Pro/Flash | corpus_generator_v2.md | one scenario from scenarios.yaml | markdown docs with front matter | human review |
| P-G2 | Gemini Flash | chunk_enricher_v2.md | chunk text + doc metadata | JSON: summary_en, service_tags, cabinet_ids, lang, safety_critical | embed + upsert |
| P-0 | Gemini Live | live_system_vN.md + tools.json | — | session config | P-1 |
| P-1..P-5 | Gemini Live | (same session) | audio, tool results | audio, transcripts, tool calls | tools / speech |
| P-E1 | Gemini Pro | eval_judge_v2.md | user transcript, agent transcript, retrieved chunks | JSON scores + rationale | eval-report.md |
