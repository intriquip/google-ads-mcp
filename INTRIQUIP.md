# Intriquip fork notes

Fork of [googleads/google-ads-mcp](https://github.com/googleads/google-ads-mcp), deployed read-only to Cloud Run.
The full setup history and how the AIOS uses it: AIS-OS `references/google-ads-mcp.md`.

## What differs from upstream

| File | Change | Why |
|---|---|---|
| `intriquip/tools_config.yaml` | Allowlists the 3 read tools; `labels` and `assets` off | Upstream turns the write tools on by default |
| `Dockerfile` | `ENV GOOGLE_ADS_MCP_TOOLS_CONFIG=...` | Use our config. Startup fails if the file is missing |
| `Dockerfile` | `uv pip install --system ".[firestore]"` | OAuth and audit storage in Firestore |
| `pyproject.toml` | `fastmcp[tasks]==4.2.5` | Exact pin. The Dockerfile patches FastMCP internals, so bumps get tested first |
| `tests/intriquip_readonly_test.py` | New | Proves only the 3 read tools load, and a missing config fails closed |
| `.github/dependabot.yml` | New | Weekly dependency PRs against `intriquip-deploy` |

Keep upstream's own files (including `ads_mcp/tools_config.yaml`) unchanged so merges stay clean.

## Upgrading from upstream

```bash
git fetch upstream
git switch -c intriquip-upgrade-YYYYMM upstream/main
git cherry-pick <the Intriquip commits>
python3 -m venv .venv && .venv/bin/pip install -e ".[firestore]" pytest
.venv/bin/python -m pytest -q tests --ignore=tests/smoke
```

Read upstream's README and release notes for new tools or namespaces. New ones stay off until listed in `intriquip/tools_config.yaml`.

## Redeploy on Cloud Run

Run in Cloud Shell as a project Owner. Project `handy-math-509200-e2`, region `us-central1`, service `google-ads-mcp`.

### 0. Before you start

Everyone who uses the connector has a working passkey. If the new version can't read the stored connections, people must reconnect, and Google requires a passkey for a new Ads sign-in. A new passkey can take up to 7 days to work. See AIS-OS `references/google-ads-mcp.md`, Passkey requirement.

### 1. Note the current revision (for rollback)

```bash
gcloud config set project handy-math-509200-e2
PREV=$(gcloud run services describe google-ads-mcp --region us-central1 \
  --format='value(status.latestReadyRevisionName)')
echo "$PREV"
```

Write `$PREV` down.

### 2. Get the code and build a versioned image

```bash
rm -rf ~/google-ads-mcp-intriquip
git clone -b intriquip-upgrade https://github.com/intriquip/google-ads-mcp ~/google-ads-mcp-intriquip
cd ~/google-ads-mcp-intriquip
TAG="intriquip-$(git rev-parse --short HEAD)"
IMAGE="us-central1-docker.pkg.dev/handy-math-509200-e2/mcp-servers/google-ads-mcp:$TAG"
gcloud builds submit --tag "$IMAGE" .
```

The build must end `STATUS: SUCCESS`. The Dockerfile's FastMCP patch step fails the build if FastMCP isn't 4.x or the patched line moved.

### 3. Deploy with Firestore audit logging

Existing settings (service account, secrets, OAuth storage) carry over. This adds the audit store, keeping records 1 year.

```bash
gcloud run services update google-ads-mcp \
  --region us-central1 \
  --image "$IMAGE" \
  --update-env-vars="GOOGLE_ADS_MCP_AUDIT_STORAGE_TYPE=firestore,GOOGLE_ADS_MCP_AUDIT_STORAGE_FIRESTORE_PROJECT=handy-math-509200-e2,GOOGLE_ADS_MCP_AUDIT_STORAGE_FIRESTORE_DATABASE=(default),GOOGLE_ADS_MCP_AUDIT_STORAGE_TTL_SECONDS=31536000"
```

Audit records hold the tool name, customer ID, redacted arguments, timing and opaque OAuth IDs, no email or name. They're stored unencrypted so they stay queryable. Firestore doesn't delete expired records, it only hides them. At our volume that's fine; revisit in a year.

### 4. Check it

```bash
curl -s -o /dev/null -w '%{http_code}\n' \
  https://google-ads-mcp-345452768497.us-central1.run.app/.well-known/oauth-authorization-server
gcloud run services logs read google-ads-mcp --region us-central1 --limit=50
```

- The metadata URL returns `200`. Logs show Streamable HTTP startup on 8080, no errors.
- In Claude: `customers_list_accessible_customers` returns `2774380020`. A small `search_search` query works.
- The tool list shows exactly 3 tools. No `labels_*` or `assets_*`.
- Logs show a `tool_call` audit event. Firestore (console, `(default)` database) shows a new audit collection.
- ChatGPT app: rescan tools and confirm the same 3 read tools.

### 5. Roll back if anything fails

```bash
gcloud run services update-traffic google-ads-mcp --region us-central1 --to-revisions="$PREV=100"
```

## After a good deploy

- Make the deployed code the `intriquip-deploy` branch, and tag the old one first (`deployed-2026-09`).
- Set the fork's default branch to `intriquip-deploy`. Dependabot only reads `dependabot.yml` from the default branch.
- Turn on Dependabot in the fork: Settings, Code security, Dependabot version updates.
- Upstream review: quarterly, or when a Dependabot PR touches `fastmcp` or `google-ads`.
