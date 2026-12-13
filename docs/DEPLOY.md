# Deploying Accord to Google Cloud Run

> **Status:** `needs-human`: the owner runs the one-time GCP bootstrap, then deploys either from the laptop
> (`make deploy`) or with GitHub Actions `workflow_dispatch`. Both paths run the same script, [`infra/deploy.sh`](../infra/deploy.sh).

## Architecture on Cloud Run

| Service | Image Target | Ingress / Auth | Persistence |
|---|---|---|---|
| `accord-mockbiz` | `apps/mockbiz/Dockerfile` (`prod`) | Private (`--no-allow-unauthenticated`); only `accord-api-runtime` has `roles/run.invoker` | Cloud Firestore database `mockbiz` |
| `accord-api` | `apps/api/Dockerfile` (`prod`) | Public HTTPS + WebSocket (`--timeout=3600` for voice sessions) | Cloud Firestore database `accord` |
| `accord-web` | `apps/web/Dockerfile` (`prod`, nginx on `:8080`) | Public HTTPS; nginx serves the SPA and forwards `/api/*` (REST + voice WebSocket) to `accord-api` | Stateless |

How the pieces connect:

- **Firestore.** Both services get `GOOGLE_CLOUD_PROJECT=<project>` and `FIRESTORE_DATABASE=<name>`, and their
  Firestore clients use both values. Without them the clients would fall back to the emulator project id and the `(default)` database.
- **api → mockbiz.** The api runs with `MOCKBIZ_AUTH=google_id_token`: every mockbiz call carries a Google ID token
  for the api's runtime service account, with the mockbiz URL as audience, which private Cloud Run requires. Locally it stays `none`.
- **browser → api.** The browser only talks to `accord-web`. nginx forwards `/api` to the URL in `API_UPSTREAM`
  (set to the `accord-api` URL at deploy time), so requests are same-origin, no CORS is needed, and the voice panel's
  `wss://<web host>/api/v1/voice/...` URL works.

## Live voice

`GEMINI_MODE=live` defaults to `GEMINI_BACKEND=vertex`: the api calls the Vertex AI Live API as its own runtime
service account (`roles/aiplatform.user`), in `GEMINI_VERTEX_LOCATION` (default `us-central1`, where
`gemini-live-2.5-flash-native-audio` is served), billed to the project. No API key is involved.
`GEMINI_BACKEND=api_key` uses the Gemini Developer API with `accord-gemini-api-key` instead; that needs AI Studio
credits on the key's project.

```bash
PROJECT_ID=your-gcp-project-id GEMINI_MODE=live make deploy
```

## Security notice: `ACCORD_ENV=demo` vs `ACCORD_ENV=prod`

- **`ACCORD_ENV=prod`** disables `/api/v1/auth/dev-login` and `/api/v1/admin/*` non-prod routes completely. **Do not deploy `ACCORD_ENV=prod` until an external Identity Provider (OIDC / Firebase Auth / Cloud IAP) is wired up**, otherwise users cannot sign in.
- **`ACCORD_ENV=demo`** keeps dev-login enabled solely for interactive demos against seeded tenants (`t_acme` / `t_globex`). **Risk:** anyone with the public demo URL can obtain a demo JWT for seeded personas; restrict access via Cloud Run IAM, Cloud IAP, or tear down the demo service after presentations.
- Never store credentials in GitHub secrets as JSON keys; deployment uses **Workload Identity Federation (WIF)** and runtime secrets come from **Google Secret Manager** (`accord-jwt-secret`, plus `accord-gemini-api-key` when `GEMINI_MODE=live`).

## One-time setup (owner laptop, Git Bash on Windows)

```bash
gcloud auth login
gcloud config set project your-gcp-project-id

export PROJECT_ID="your-gcp-project-id"
export GITHUB_REPO="somu325/Accord"
export REGION="asia-south1"
make gcp-setup            # = bash infra/setup-gcp.sh

openssl rand -hex 32 | gcloud secrets versions add accord-jwt-secret --data-file=-
# only for live voice:
printf '%s' "$GEMINI_API_KEY" | gcloud secrets versions add accord-gemini-api-key --data-file=-
```

The script creates its own Workload Identity pool (`accord-github`, provider `accord-github-oidc`), so it never
reuses or changes a `github-pool` that other repositories in the same project may already trust.
For GitHub Actions deploys, add the Secrets (`GCP_WIF_PROVIDER`, `GCP_DEPLOY_SA`) and Variables (`GCP_PROJECT_ID`,
`GCP_AR_REPO`, `API_RUNTIME_SA`, `MOCKBIZ_RUNTIME_SA`) that the script prints.

## Deploying

From the laptop (Docker running, `gcloud` logged in as a project owner):

```bash
PROJECT_ID=your-gcp-project-id REGION=asia-south1 make deploy   # optional: ACCORD_ENV=demo GEMINI_MODE=fake
```

From GitHub: **Actions** → **deploy** → **Run workflow**, choose `environment` (`demo` or `prod`), `region` and
`gemini_mode`. The URLs appear in the Step Summary.

Either way, the script builds and pushes the three prod images. It then deploys mockbiz, grants the api's service account
`roles/run.invoker` on mockbiz, deploys the api, and finally deploys the web service pointed at the api.
It prints the web and api URLs. Open the **web** URL.

Quick check after a deploy:

```bash
curl -s "$WEB_URL/api/v1/health"   # or /health on the api URL directly
```

## Teardown

```bash
gcloud run services delete accord-web accord-api accord-mockbiz --region="${REGION}" --quiet
```
