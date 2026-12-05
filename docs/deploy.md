# Deploy (T17): Cloud Run + Firebase Hosting

Everything runs in **one project and one region**: `kural-agent-indu`, `us-central1`. The Live model `gemini-3.8-live` and Firestore are both in that region (decision 28).

| Piece | Where | Access |
|---|---|---|
| `kural-relay` (FastAPI WebSocket) | Cloud Run, SA `kural-relay@` | Public URL. The app itself checks the Firebase ID token in the first message (4401 if missing or invalid) and the browser `Origin` (`ALLOWED_ORIGINS`). |
| `ops-mock` (mock field-ops REST + `/ui` pages) | Cloud Run, SA `kural-mock@` | **Private.** `roles/run.invoker` is granted only to `kural-relay@` (plus project owners). |
| web (static) | Firebase Hosting, `https://kural-agent-indu.web.app` | Public. Firebase Auth Google sign-in. |
| Firestore (default) | us-central1 | Service accounts only. `firestore.rules` deny all browser access. TTL on `pending_actions.expires_at`. |

Images are built by **Cloud Build** with its own SA, `kural-build@`, and stored in the **Artifact Registry** repo `kural`. There are **no secrets** anywhere: Vertex AI, Firestore and the relay → ops-mock calls all use service-account identity (the relay fetches a Google ID token from the metadata server for ops-mock).

## Service accounts and roles (least privilege, no editor/owner)
| SA | Roles |
|---|---|
| `kural-relay@` | `roles/aiplatform.user` and `roles/datastore.user` (project); `roles/run.invoker` on the **ops-mock service only**. Firebase token checks use Google's public keys, so no Firebase IAM role is needed. |
| `kural-mock@` | `roles/datastore.user` (project) |
| `kural-build@` | `roles/logging.logWriter` (project); `roles/artifactregistry.writer` on repo `kural`; `roles/storage.objectViewer` on `gs://kural-agent-indu_cloudbuild` (the uploaded source) |

## Prerequisites (once)
- gcloud logged in as a project owner (`gcloud auth login`) and the Firebase CLI logged in (`firebase login`).
- Node/npm with `web/node_modules` installed (`npm ci` in `web/`).
- `web/.env`: the Firebase web config (`VITE_FIREBASE_*`). `VITE_RELAY_WS_URL` in it is overridden at build time.
- `.env.deploy`: copy `.env.deploy.example`. It is gitignored and contains no secrets.

## Deploy
The script is bash. Run it from **Git Bash** on Windows (or use the wrapper `.\scripts\deploy.ps1 <target>` from PowerShell), or from **Cloud Shell**. In Cloud Shell, first create `web/.env` and run `npm ci` in `web/`. Every step can be re-run safely.

```bash
./scripts/deploy.sh iam     # APIs, 3 service accounts + roles, Artifact Registry repo, build bucket
./scripts/deploy.sh mock    # build + deploy ops-mock (private), grant relay SA run.invoker on it
./scripts/deploy.sh relay   # build + deploy kural-relay, check that no *_EMULATOR_HOST is set, GET /health
./scripts/deploy.sh web     # build web with VITE_RELAY_WS_URL=wss://<relay>/ws; firebase deploy hosting + firestore rules
./scripts/deploy.sh ttl     # Firestore TTL policy on pending_actions.expires_at
./scripts/deploy.sh urls    # print the URLs
./scripts/deploy.sh all     # all of the above, in order
```

What `relay` sets:
- `--timeout 3600` (long WebSockets), `--session-affinity`, `--concurrency 20`, 1 vCPU / 1 GiB.
- `--min-instances 0 --max-instances 3` by default (see Cost).
- Its env comes from `--env-vars-file`, which **replaces** all variables, so `FIREBASE_AUTH_EMULATOR_HOST` / `FIRESTORE_EMULATOR_HOST` can never be left over; the script also checks this.
- `ALLOWED_ORIGINS` = `https://kural-agent-indu.web.app,https://kural-agent-indu.firebaseapp.com` (+ `EXTRA_ORIGINS`).
- `OPS_MOCK_URL` = the ops-mock Cloud Run URL. The `*.web.app` and `*.firebaseapp.com` domains are already authorised in Firebase Auth by default.

Not in `all`:
- **Ingest:** the knowledge base (`kb_chunks`, vector index) and seed data are already in this Firestore from the local runs (T05–T07). To re-run them: `uv run python -m kural.ingest.run --corpus data/corpus` and `uv run python scripts/seed.py`, with ADC pointing at the project.
- **Sheets (T19, decision 62):** the relay gets `SR_BACKEND` and `SHEETS_SPREADSHEET_ID` from `.env.deploy` (example: `sheets`). The sheet must be shared with `kural-relay@<project>.iam.gserviceaccount.com` as Editor and the Sheets API enabled; the relay authenticates as its service account (no keys). Van stock (`STOCK_BACKEND`) and remote fixes (`NETOPS_BACKEND`) stay on ops-mock. Prepare or reset the sheet from the laptop:
  ```powershell
  uv run python scripts/sheets_setup.py           # tabs, headers, VanStock seed; prints the URL; safe to re-run
  uv run python scripts/sheets_setup.py --reset   # before a demo take: clears SR rows, next SR is SR-20001
  ```
  With `SR_BACKEND=sheets`, the ops-mock `/ui/service-requests` page and `get_service.open_requests` do not see Sheets SRs (they count ops-mock's own); `get_open_requests` and the duplicate-SR rule read the sheet.

## Demo: opening the private ops-mock `/ui` pages
ops-mock stays private. While recording, open a local authenticated tunnel with your own gcloud login:
```powershell
gcloud run services proxy ops-mock --region us-central1 --port 8081 --project kural-agent-indu
# then browse http://localhost:8081/ui/service-requests  (and /ui/services/SVC-88107)
```
The relay sets `OPS_MOCK_PUBLIC_URL=http://localhost:8081`, so the SR links on the action card ("Raised SR-2xxxx") open through the same proxy. Stop it with Ctrl+C. Don't run a local ops-mock on 8081 at the same time.

## Checks
- `curl https://<relay>/health` → `{"status":"ok"}`. Cloud Run reserves some paths ending in `z`, so use `/health` there, not `/healthz`.
- `curl -i https://<ops-mock>/ui/service-requests` → **403** (private).
- Open `https://kural-agent-indu.web.app`, sign in with Google, press Start, then type "SVC-88107 ONT la LOS red light, enna pannanum?". You should get a spoken answer with sources and a latency chip.
- `gcloud run services describe kural-relay --region us-central1 --format "yaml(spec.template.spec.containers[0].env)"` shows no secrets and no `*_EMULATOR_HOST`.

## Rollback
```bash
gcloud run revisions list --service kural-relay --region us-central1
gcloud run services update-traffic kural-relay --region us-central1 --to-revisions <REVISION>=100
```
Web: Firebase console → Hosting → Release history → ⋮ → Roll back.

## Cost
- The relay is request-billed with `min-instances 0`. A WebSocket counts as an open request, so CPU is allocated for the whole session. The trade-off is a cold start (a few seconds) on the first connect after idle.
- **While recording the demo,** set `RELAY_MIN_INSTANCES="1"` and re-run `deploy.sh relay`. This avoids the cold start but adds a fixed idle cost per day (see docs/roi.md). **Set it back to 0 afterwards.**
- ops-mock: min 0, max 2.
- The real cost per conversation is the Live API audio tokens, shown per turn as `cost_est_usd` in the latency event.
- **After judging,** delete the services:
  ```bash
  gcloud run services delete kural-relay ops-mock --region us-central1
  ```
  Firestore data and images stay.

## Troubleshooting
| Symptom | Cause / fix |
|---|---|
| WS closes **4401** | Not signed in, or the token expired. The app refreshes it once and retries; then sign in again. Check that `FIREBASE_PROJECT_ID` = the project. |
| WS closes right after connect, relay log says origin not allowed | The page origin is not in `ALLOWED_ORIGINS`. Add it to `EXTRA_ORIGINS` and re-run `deploy.sh relay`. |
| Tool calls fail with `unavailable` / 403 to ops-mock | `kural-relay@` lacks `run.invoker` on ops-mock: re-run `deploy.sh mock`. |
| Live session fails to open (404 / model not found) | Region mismatch: `GOOGLE_CLOUD_LOCATION` must be a region that serves `LIVE_MODEL_ID` (us-central1). |
| `gcloud builds submit` permission errors | Re-run `deploy.sh iam`. The build SA needs the three roles listed above. The first build in a new project can take a minute for IAM to propagate; retry. |
| `firebase deploy` "site not found" | Open Firebase console → Hosting → Get started once (creates the default site), then retry. |

## Evidence screenshots (docs/evidence-log.md)
- Cloud Run services list (kural-relay, ops-mock).
- Relay revision details: timeout 3600 s, session affinity, min instances.
- ops-mock Security tab: authentication required.
- Artifact Registry `kural` images.
- Firestore vector index READY and TTL policy.
- Firebase Hosting release.
- The web.app page with a spoken answer.
