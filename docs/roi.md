# Commercial Viability and ROI

> Indicative; replace with measured cost per query from eval-report.md, check rates against the current Vertex AI pricing page, and validate the operations assumptions with a telecom field-service lead.

## Unit cost per resolved query (design estimate)
Assumptions: about a 2-min session, about 40 s engineer speech, about 45 s model speech, 3–4 turns, about 6k tool-result text tokens.

| Item | Estimate |
|---|---|
| Audio input (≈ $0.0045/min × 2) | ~$0.009 |
| Audio output (≈ $0.018/min × 0.75) | ~$0.0135 |
| Context re-processing across turns (assume ~2×; check billing) | ~$0.010 |
| Tool-result text tokens | ~$0.002 |
| Embeddings + Firestore | < $0.001 |
| Cloud Run (relay + ops APIs) | ~$0.002 |
| **Total** | **≈ $0.035–0.05 (≈ ₹3–4.5)** |

## Value per job (assumptions, to validate)
- **Repeat visits avoided:** a repeat visit costs about ₹600 (engineer time + travel). A 5-point rise in first-time-fix rate on 156k jobs/month avoids ≈ 7,800 visits ≈ **₹47 lakh/month**.
- **Time saved:** ~10 min per job (no KMS search, NOC call or SR form) × ₹300/hr loaded cost ≈ ₹50 per job.
- **Remote fixes:** Wi-Fi channel or ONT reboot fixes done during the visit, verified on the spot, reduce callbacks.

## At scale
1,000 engineers × 6 jobs/day × 26 days ≈ 156k jobs/month; ~1.5 queries per job ≈ 234k queries/month → ≈ $8–12k/month model + infra cost, against ≈ ₹47 lakh/month of avoided repeat visits plus engineer time saved.

## Cost levers
Short replies; context compression; mic closed between turns (push-to-talk option); GA model / provisioned throughput at scale.
