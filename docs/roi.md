# Commercial Viability and ROI

> Indicative. **All figures are in INR.** Vertex AI list prices (published in US dollars) are converted at **₹85 per US dollar**; check them against the current Vertex AI pricing page. Replace the estimates with the measured cost per query from eval-report.md, and validate the operations assumptions with a telecom field-service lead.

## Unit cost per resolved query (design estimate)
Assumptions: about a 2-min session, about 40 s engineer speech, about 45 s model speech, 3–4 turns, about 6k tool-result text tokens. Audio input is billed for the whole 2 minutes because the mic streams the session (push-to-talk lowers this).

| Item | Basis | Estimate |
|---|---|---|
| Audio input | ≈ ₹0.38 per minute × 2 min | ~₹0.77 |
| Audio output | ≈ ₹1.53 per minute × 0.75 min | ~₹1.15 |
| Context re-processing across turns | assume ~2× (check billing) | ~₹0.85 |
| Tool-result text tokens | ~6k tokens | ~₹0.17 |
| Embeddings + Firestore | 2 embeddings, 2 KNN queries, a few writes | < ₹0.09 |
| Cloud Run (relay + ops APIs) | per-request share | ~₹0.17 |
| **Total** | | **≈ ₹3.0–4.3 per query** |

## Value per customer visit (assumptions, to validate)
- **Repeat visits avoided:** a repeat visit costs about ₹600 (engineer time + travel). A 5-point rise in first-time-fix rate on 156k customer visits/month avoids ≈ 7,800 visits ≈ **₹47 lakh/month**.
- **Time saved:** ~10 min per customer visit (no KMS search, NOC call or SR form) × ₹300/hr loaded cost ≈ ₹50 per visit.
- **Remote fixes:** Wi-Fi channel or ONT reboot fixes done during the visit, verified on the spot, reduce callbacks.

## At scale
1,000 engineers × 6 customer visits/day × 26 days ≈ 156k visits/month; ~1.5 queries per visit ≈ 234k queries/month → **≈ ₹7–10 lakh/month** model + infra cost, against ≈ ₹47 lakh/month of avoided repeat visits plus engineer time saved.

## Value, ROI and revenue model (1,000 engineers)
| Per month | Whole fleet | Per engineer |
|---|---|---|
| Repeat visits avoided (7,800 × ₹600) | ≈ ₹47 lakh | ≈ ₹4,700 |
| Engineer time saved (26,000 h × ₹300) | ≈ ₹78 lakh | ≈ ₹7,800 |
| **Value to the operator** | **≈ ₹1.25 crore** | **≈ ₹12,500** |
| Our running cost (model + cloud) | ≈ ₹7–10 lakh | ₹700–1,000 |
| Price, illustrative SaaS subscription | ₹25 lakh (₹3 crore/year) | ₹2,500 |
| Operator net benefit | ≈ ₹1 crore | ≈ ₹10,000 (5× the price) |

- **ROI:** value is about **12–18×** the running cost; repeat visits alone are about 5–7×.
- **Gross margin** at ₹2,500 per engineer per month: **60–72%** (before the fixed costs below).
- **Go-to-market:** a 3-month pilot with 50 engineers in one zone, measuring first-time-fix rate and time per visit, before fleet rollout.
- **Not yet priced:** always-on relay instance (`min-instances=1`), Firestore storage, Cloud Build, and the one-time integration with the operator's real ticketing and OSS systems.
- The price is a pricing assumption, not a quote; validate it with the operator.

## Cost levers
Short replies; context compression; mic closed between turns (push-to-talk option); GA model / provisioned throughput at scale.
