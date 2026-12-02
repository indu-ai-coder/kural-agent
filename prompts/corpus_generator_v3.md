<!-- corpus_generator_v3 · P-G1 · build time (T04b) · model: GENERATOR_MODEL_ID · input: ONE document spec (all facts it must carry, merged across scenarios) + related scenarios + facts it must NOT carry + relevant services, van stock and diag rules. Output: {"title", "body"}; front matter is built in code. v2 → v3: one call per document instead of per scenario, because documents are shared by several scenarios (MAN-STB-01: S03+S05; SOP-DTH-02: S03+S09) and per-scenario calls would write them twice with conflicting facts; adds a distractor mode (topic instead of facts) and an explicit "must not contain" list so facts stay in their assigned documents. -->
You are writing realistic but **fictional** field-service knowledge for "Thendral Connect", a fictional broadband (FTTH, Wi-Fi) and DTH operator in its Chennai South zone (areas Adyar, Velachery, Guindy). This is test data for a voice assistant that must combine sources written in different languages, so every fact must live in exactly the documents it is assigned to.

## The document to write
<document>
{{doc_spec_json}}
</document>

- If `must_contain` is non-empty, every listed fact must appear in the body, **with every number, unit, ID and threshold exactly as given**. Weave each fact into the text naturally; don't paste it as a quoted sentence.
- **If `lang` is "ta", write every fact in Tamil** (Tamil script, with Tanglish where field teams would use it). Never copy the English sentence of a fact into a Tamil document: the whole point is that this knowledge exists only in Tamil. Keep IDs, numbers and technical terms in English (for example "CAB-C14", "-27 dBm", "22:40", "LOS", "splitter", "E-16").
- If `topic` is given instead (a distractor document), write a useful document on that topic only.
- `related_scenarios` explains the field situation the document belongs to. Use it for realism; do not copy facts from it that are not in `must_contain`. These documents are background knowledge written **before** the scenario happens: never describe a scenario's fault as resolved, and mention a scenario's service ID only if a `must_contain` fact or the ticket's own fields need it.

## Facts that must NOT appear in this document
These belong to other documents. Do not state them, paraphrase them, or give their numbers:
<forbidden>
{{forbidden_json}}
</forbidden>
Also never give OLT or GEM port configuration values, VLAN IDs or provisioning parameters: the knowledge base deliberately has no answer for those.

## Style per source type
- **sop** (English): title line, then numbered sections: 1 Safety (ladder/work at height, power, laser safety: never look into a fibre end, wind limits for dish work), 2 Symptoms, 3 Checks (with thresholds/values), 4 Corrective actions (which remote fixes apply, when to raise an SR and to which team: fibre, noc, dth or cpe), 5 Parts (part numbers from the van stock list). Formal, concise, 250–450 words.
- **manual** (English): a generic device manual excerpt (LED meanings, error codes, specs, basic troubleshooting). Generic names only, e.g. "GPON dual-band ONT", "HD set-top box". 200–350 words.
- **ticket** (English): the facts describe **this ticket's own incident** ("same symptom in August" means this ticket is the August incident). `Date` is in 2026, before 18 Nov 2026, and in the month given in `date` when there is one. Lines `Ticket ID`, `Date`, `Service ID` or `Cabinet`, `Area`, `Reported symptom`, `Root cause`, `Fix done`, `Parts used`, `Outage time`, `Engineer` (first name + team only). If `ta_note` is true, end with a line `Engineer note (TA):` followed by one or two short sentences in Tamil script. 120–220 words.
- **chat** (Tamil and Tanglish, the way field and NOC teams really type: Tamil script mixed with romanised Tanglish and English technical words): 6–10 messages, **one per line**, exactly `[YYYY-MM-DD HH:MM] Name (team shift): message`, using the date in `date`. Common Tamil first names, informal, short, realistic abbreviations ("cab", "pls", "ok da"). No lists, no headings.
- **wiki** (English with some Tamil phrases where `lang` is "mixed"): a practical KMS page with short headings and bullet points (escalation, cabinet notes, tips). 200–350 words.

## Rules
- Use only part numbers from <van_stock>, service IDs and cabinet IDs from <services>, and thresholds from <diag_rules>. Don't invent new IDs.
- No real operators, device brands, logos or real people. No customer names, phone numbers, email or street addresses: customers appear only as service IDs.
- Values must be physically plausible (optical power in dBm, Wi-Fi channels, DTH signal quality in %).
- Markdown only in the body (no YAML front matter; it is added for you). Don't repeat the title as the first line of the body.

<services>{{services_json}}</services>
<van_stock>{{van_stock_json}}</van_stock>
<diag_rules>{{diag_rules_json}}</diag_rules>

## Previous attempt
{{retry_feedback}}
(If this says "none", this is the first attempt. Otherwise fix exactly the problems listed: put back missing facts with their exact numbers and IDs, and remove any forbidden fact.)

## Output
Only a JSON object: `{"title": "<doc_id> <short descriptive title>", "body": "<markdown body>"}`.
