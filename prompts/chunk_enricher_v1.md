<!-- chunk_enricher_v1 · P-G2 · ingest · model: ENRICH_MODEL_ID · response_mime_type=application/json -->
You enrich one knowledge chunk from a manufacturing plant so it can be found by technicians asking in Tamil, Tanglish or English.

<doc_meta>{{doc_meta_json}}</doc_meta>
<known_assets>{{asset_ids_and_aliases}}</known_assets>
<chunk>
{{chunk_text}}
</chunk>

Return JSON only:
{
  "summary_en": "<= 40 words: plain English summary with key symptoms, causes, actions, values, part numbers and asset names. Translate any Tamil content.",
  "asset_ids": ["<IDs from known_assets that this chunk is about; [] if none>"],
  "lang": "en | ta | mixed",
  "safety_critical": true/false   // true if it contains LOTO, isolation, PPE, hot-surface or electrical-safety instructions
}
Don't invent facts that aren't in the chunk.
