# Deployment prompt (T17 · DEP-1): Cloud Run + Firebase

Paste into a fresh Claude Code session at the repo root.

---
**Context:** Kural has four deployables: `relay` (FastAPI WS), `plant-mock` (FastAPI REST), `ingest` (Cloud Run Job), and `web` (static, Firebase Hosting). GCP project and Firebase are already set up (Day 0). Region = `RUN_REGION`, which must equal the Live model's region (`GOOGLE_CLOUD_LOCATION`) unless the spike chose otherwise. Read CLAUDE.md §5–8 first.

**Goal:** `./scripts/deploy.sh all|relay|mock|ingest|web|iam` deploys reproducibly with least privilege, and `docs/deploy.md` documents it (including the exact console screens to screenshot for the evidence log).

**Create / modify**
- `Dockerfile.relay`, `Dockerfile.plant_mock`, `Dockerfile.ingest`: python:3.12-slim, uv, non-root user, `PORT` env, no dev deps; `.dockerignore`.
- `scripts/deploy.sh` (bash, `set -euo pipefail`, reads `.env.deploy`, which is gitignored; add `.env.deploy.example`):
  - **iam**: create service accounts
    - `kural-relay@`: `roles/aiplatform.user`, `roles/datastore.user`, `roles/run.invoker` on plant-mock, `roles/firebaseauth.viewer` if needed for token verification (check; firebase-admin verify usually needs only public keys)
    - `kural-mock@`: `roles/datastore.user`
    - `kural-ingest@`: `roles/aiplatform.user`, `roles/datastore.user`
  - **Artifact Registry** repo `kural` in `RUN_REGION`; build with Cloud Build (`gcloud builds submit --tag ...`) per Dockerfile.
  - **mock**: `gcloud run deploy plant-mock --no-allow-unauthenticated --service-account kural-mock@... --region $RUN_REGION --set-env-vars ...`. The `/ui/*` pages are needed in the demo video: either allow unauthenticated **only** if the organisers are fine with a public mock UI, or open them through `gcloud run services proxy` while recording (default: **proxy**, keep the service private).
  - **relay**: `gcloud run deploy kural-relay --allow-unauthenticated` (auth = Firebase ID token in the app) `--timeout=3600 --session-affinity --min-instances=1 --max-instances=10 --concurrency=20 --cpu=1 --memory=1Gi --no-cpu-throttling` (CPU always allocated: needed for long-lived streaming; note the cost in docs/roi.md), env vars from `.env.deploy` (no secrets).
  - **ingest**: `gcloud run jobs deploy kural-ingest --tasks 1 --max-retries 1 ...`; `gcloud run jobs execute kural-ingest --wait`.
  - **Firestore**: run `scripts/create_vector_index.sh`; deploy `firestore.rules` that **deny all client access** (only service accounts use Firestore).
  - **sheets**: print the relay service account email and remind me to share the "Kural Plant Systems" spreadsheet with it as Editor (no keys or secrets needed).
  - **web**: `firebase.json` + `.firebaserc`; build with `VITE_RELAY_WS_URL=wss://<relay-url>/ws`; `firebase deploy --only hosting`; add the Hosting domain to the relay's `ALLOWED_ORIGINS` and to Firebase Auth authorised domains.
  - Print the final URLs and a checklist.
- `scripts/teardown.sh`: delete services and jobs (keep data) to stop spend after judging.
- `docs/deploy.md`: prerequisites, one-time setup, deploy commands, rollback (`gcloud run services update-traffic --to-revisions`), cost notes (min-instances=1 + always-on CPU ≈ fixed daily cost; set it to 0 after judging), troubleshooting (WS 4401 / origin / region errors).

**Acceptance criteria**
- From a clean shell with `.env.deploy` filled in: `./scripts/deploy.sh all` completes without manual edits.
- Relay `/healthz` returns 200; WS rejects missing tokens with 4401; plant-mock returns 403 without IAM; the ingest job completes and `kb_chunks` count matches the local run.
- Web app on Firebase Hosting: sign-in works, the hero flow works (`scripts/smoke.py` PASS).
- No secrets in the repo, images or env vars (`gcloud run services describe` shows none).
- `docs/deploy.md` lists the evidence screenshots: Cloud Run services list, relay revision details (timeout / affinity / min instances), Artifact Registry images, Firestore vector index READY, Firebase Hosting release, the Sheets spreadsheet sharing dialog (service account as Editor).

**Do not:** grant `roles/editor` or `owner` to service accounts; make plant-mock public by default; hard-code project IDs in Dockerfiles; commit `.env.deploy`.
