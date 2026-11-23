# Commercial Viability and ROI

> Indicative; replace with measured cost per query from eval-report.md and check rates against the current Vertex AI pricing page.

## Unit cost per resolved query (design estimate)
Assumptions: about a 2-min session, about 40 s user speech, about 45 s model speech, 3–4 turns, about 6k tool-result text tokens.

| Item | Estimate |
|---|---|
| Audio input (≈ $0.0045/min × 2) | ~$0.009 |
| Audio output (≈ $0.018/min × 0.75) | ~$0.0135 |
| Context re-processing across turns (assume ~2×; check billing) | ~$0.010 |
| Tool-result text tokens | ~$0.002 |
| Embeddings + Firestore | < $0.001 |
| Cloud Run | ~$0.002 |
| **Total** | **≈ $0.035–0.05 (≈ ₹3–4.5)** |

## Value per query
- Time saved: ~10 min × ₹400/hr loaded technician cost ≈ ₹67
- Downtime avoided: line downtime often ₹10k+/hr (cite a source or mark as an assumption)

## At scale
500 technicians × 8 queries/day × 26 days ≈ 104k queries/month → ≈ $4–5k/month model + infra cost, against ≈ ₹70 lakh/month of labour time value.

## Cost levers
Short replies; context compression; mic closed between turns (push-to-talk option); GA model / provisioned throughput at scale.
