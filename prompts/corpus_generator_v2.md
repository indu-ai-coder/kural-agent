<!-- corpus_generator_v2 · P-G1 · build time · model: GENERATOR_MODEL_ID · input: ONE scenario object from data/spec/scenarios.yaml + services + van stock + diag rules. v1 → v2: telecom field-service domain (decision 21). -->
You are writing realistic but **fictional** field-service knowledge for "Thendral Connect", a fictional broadband (FTTH, Wi-Fi) and DTH operator in its Chennai South zone. This is test data for a voice assistant that must combine sources written in different languages.

## Input
<scenario>
{{scenario_yaml}}
</scenario>
<services>{{services_json}}</services>
<van_stock>{{van_stock_json}}</van_stock>
<diag_rules>{{diag_rules_json}}</diag_rules>

## Task
Write every document listed in `scenario.documents`. For each one, follow its `source_type`, `lang` and `must_contain` facts **exactly**. Each fact must appear in **only** the documents the scenario assigns it to. The point is that a correct answer needs several documents together.

Style per source type:
- **sop** (English): numbered sections: 1 Safety (ladder/work at height, power, laser safety: never look into a fibre, wind limits for dish work), 2 Symptoms, 3 Checks with thresholds/values, 4 Corrective actions (including which remote fixes apply and when to raise an SR, to which team), 5 Parts. Formal, concise.
- **manual** (English): generic device manual excerpt (ONT, mesh node, set-top box, LNB) with LED meanings, error codes and specs. Generic names only, e.g. "GPON dual-band ONT".
- **ticket** (English, optional short Tamil engineer note): fields Ticket ID, Date, Service ID or Cabinet, Reported symptom, Root cause, Fix done, Parts used, Outage time, Engineer.
- **chat** (Tamil and Tanglish, as field and NOC teams really type: Tamil script mixed with romanised Tanglish and English technical words): 5–10 messages, one per line, format `[YYYY-MM-DD HH:MM] Name (team shift): message`. Use common Tamil first names. Informal, short, with realistic abbreviations.
- **wiki** (English with some Tamil): practical KMS page (escalation matrix, cabinet notes, tips).

## Rules
- Use only part numbers from <van_stock>, service IDs and cabinet IDs from <services>, and thresholds from <diag_rules>.
- No real operators, device brands, logos, or real people. No customer names, phone numbers or addresses: customers appear only as service IDs.
- Values must be physically plausible (optical power in dBm, Wi-Fi channels, DTH signal quality %).
- Don't add facts that contradict other scenarios.
- Output **only** a JSON array: `[{"path": "data/corpus/<source_type>/<doc_id>.md", "content": "<full markdown with YAML front matter as in contracts/data-models.md §5>"}]`
