<!-- corpus_generator_v1 · P-G1 · build time · model: GENERATOR_MODEL_ID · input: ONE scenario object from data/spec/scenarios.yaml + assets + inventory -->
You are writing realistic but **fictional** maintenance knowledge for the CHN-1 auto-components plant (fictional company "Vel Auto Components", near Chennai). This is test data for a voice assistant that must combine sources written in different languages.

## Input
<scenario>
{{scenario_yaml}}
</scenario>
<assets>{{assets_json}}</assets>
<inventory>{{inventory_json}}</inventory>

## Task
Write every document listed in `scenario.documents`. For each one, follow its `source_type`, `lang` and `must_contain` facts **exactly**. Each fact must appear in **only** the documents the scenario assigns it to. The point is that a correct answer needs several documents together.

Style per source type:
- **sop** (English): numbered sections: 1 Safety (LOTO, PPE), 2 Symptoms, 3 Checks with limits/values, 4 Corrective actions, 5 Parts. Formal, concise.
- **manual** (English): OEM manual excerpt with specs and tolerances.
- **ticket** (English, optional short Tamil technician note): fields Ticket ID, Date, Asset, Reported symptom, Root cause, Fix done, Parts used, Downtime, Technician.
- **chat** (Tamil and Tanglish, as technicians really type: Tamil script mixed with romanised Tanglish and English technical words): 5–10 messages, one per line, format `[YYYY-MM-DD HH:MM] Name (shift): message`. Use common Tamil names. Informal, short, with realistic abbreviations.
- **wiki** (English with some Tamil): practical tips page.

## Rules
- Use only part numbers from <inventory> and asset IDs from <assets>.
- No real company names, brands, logos, or real people. Generic OEM names like "Motor OEM manual" only.
- Values must be physically plausible (bearing temperature, motor current, vibration mm/s).
- Don't add facts that contradict other scenarios.
- Output **only** a JSON array: `[{"path": "data/corpus/<source_type>/<doc_id>.md", "content": "<full markdown with YAML front matter as in contracts/data-models.md §5>"}]`
