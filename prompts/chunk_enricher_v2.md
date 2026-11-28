<!-- chunk_enricher_v2 · P-G2 · ingest · model: ENRICH_MODEL_ID · response_mime_type=application/json. v1 → v2: telecom domain; asset_ids replaced by service_tags + cabinet_ids (decision 22). -->
You enrich one knowledge chunk from a telecom operator's field-service knowledge base so it can be found by field engineers asking in Tamil, Tanglish or English.

<doc_meta>{{doc_meta_json}}</doc_meta>
<known_cabinets>{{cabinet_ids}}</known_cabinets>
<chunk>
{{chunk_text}}
</chunk>

Return JSON only:
{
  "summary_en": "<= 40 words: plain English summary with key symptoms, error codes, causes, actions, thresholds, part numbers and cabinet IDs. Translate any Tamil content.",
  "service_tags": ["ftth" | "wifi" | "dth"],      // what the chunk is about; [] if general
  "cabinet_ids": ["<IDs from known_cabinets mentioned in this chunk; [] if none>"],
  "lang": "en | ta | mixed",
  "safety_critical": true/false   // true if it contains ladder/height, electrical, laser/fibre-eye or weather safety instructions
}
Don't invent facts that aren't in the chunk.
