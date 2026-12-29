# Hosting catalogueai

Status: everything below is prepared. Nothing is deployed and no account has been created. Each
account is opened by you; each deploy step waits for your yes.

The hosted app is the same engine as the CLI: `catalogueai serve-cloud` runs the web UI
(`src/catalogueai/webapp.py`) over a workspace folder at `CATALOGUEAI_DATA` (default `/data`), with
`input/`, `drafts/<build-id>/` and `published/<build-id>/` inside it.

## Recommended setup

| Part | Service | Why |
|---|---|---|
| Web app (upload, build, approve, publish) and the public catalogue page | Google Cloud Run, Mumbai (asia-south1) | Runs the Python container as is (ReportLab and Pillow need a real Python runtime); scales to zero, so it costs nothing while idle |
| Seller data (sheet, photos, draft and published builds) | Cloud Storage bucket mounted at `/data` | No code change: the app keeps writing files; data survives restarts and redeploys |
| App password | Secret Manager | Never in code, chat or the repository |
| Your own domain | Cloudflare DNS + a small Worker proxy (`deploy/cloudflare-worker/`) | Same Cloudflare account and domain as PelliVerse; HTTPS included |
| Source | Private GitHub repository | Same GitHub account as the other products; tests run on every push (`.github/workflows/test.yml`) |
| Payments (later) | Razorpay | Same account and KYC as PelliVerse; not wired in yet |

Why not Cloudflare Workers alone, like PelliVerse: Workers run JavaScript, and this app's PDF and image
generation is Python with native libraries. Cloudflare's container product could work later, but I haven't
checked its current limits or prices, so I'm not recommending it now.

## What it costs at launch

Cloud Run prices read on cloud.google.com on Dec 27, 2026 (request-based billing):
first 180,000 vCPU-seconds, 360,000 GiB-seconds and 2 million requests each month are free.
A publish run takes about 3 seconds, and a page view a few milliseconds, so a handful of sellers stays
inside the free tier. Storage for a few hundred photos and PDFs is a few hundred MB, which costs a few
rupees a month. Cloud Build and Artifact Registry have small free allowances too; I haven't checked
their exact current limits.

Google Cloud needs a billing account with a card even for free-tier use. Set a budget alert
(for example ₹500 a month) when you create it.

## Accounts you open (in this order)

1. **Google Cloud**: create a project (e.g. `catalogueai-prod`), link a billing account, add a budget alert.
   Install the gcloud CLI on your laptop, or use Cloud Shell in the browser, and run `gcloud auth login`.
2. **GitHub**: done. The private repository `catalogueai` exists; CI (`.github/workflows/test.yml`) runs
   the tests on every push.
3. **Cloudflare + domain** (shared with PelliVerse): only needed for a custom address like
   `catalogue.yourdomain.in`. The app works on its `run.app` address without it.

## Deploy steps

From the repository root, with your project and a globally unique bucket name:

```bash
PROJECT_ID=catalogueai-prod BUCKET=catalogueai-data-yourname ./deploy/cloudrun.sh
```

The script pauses before every step and shows what it will create:

1. Enables Cloud Run, Cloud Build, Artifact Registry, Secret Manager and Cloud Storage.
2. Creates a private bucket in Mumbai (public access blocked).
3. Creates a service account that can use only that bucket and the password secret.
4. Asks you to type the app password (hidden) and stores it in Secret Manager.
5. Builds the container from source and deploys one instance, scaling to zero when idle,
   with the bucket mounted at `/data`.
6. Prints the app address and checks `/healthz`.

Then open the address, sign in as `admin` with your password, upload the product sheet and photos
(files or one .zip), build, preview the draft, approve it with your name, and publish. Buyers use
`<address>/c/` (and `<address>/c/catalogue.pdf`).

Business details on the outputs come from environment variables, not the sheet. Set them on the
service before the first build (they are placeholders until then):

```bash
gcloud run services update catalogueai --region asia-south1 \
  --update-env-vars "CATALOGUEAI_BUSINESS_NAME=Your Business,CATALOGUEAI_WHATSAPP_NUMBER=+91 9xxxx xxxxx,CATALOGUEAI_CONTACT_EMAIL=sales@yourdomain.in"
```

Optional AI copy: add an `anthropic-api-key` secret and `--set-secrets ANTHROPIC_API_KEY=anthropic-api-key:latest`,
and build the image with `--build-arg EXTRAS=llm`. Without a key the deterministic template writer is used.

### Custom domain (optional)

1. In `deploy/cloudflare-worker/wrangler.toml`, set `ORIGIN` to the Cloud Run address and the route to
   your sub-domain.
2. `npx wrangler deploy` from that folder (signed in to your Cloudflare account).
3. Redeploy the app with `ALLOWED_ORIGINS=https://catalogue.yourdomain.in ./deploy/cloudrun.sh`, so forms
   sent from the custom domain are accepted.

## Security in hosted mode

- The app refuses to start on a public address unless `CATALOGUEAI_PASSWORD` is set.
- Everything except `/c/` (the latest published build's web catalogue and its `catalogue.pdf`) and
  `/healthz` needs the login. Drafts, dealer price lists, the manifest and the sheet are never served publicly.
- Form posts must come from the app's own page (Origin check), which blocks cross-site form tricks.
- Uploaded zips are flattened to image files only; paths outside the data folder can't be reached.
- Publishing still needs an approved build whose content hash is unchanged, exactly as on the CLI.
- The container runs as a non-root user.
- `max-instances=1` keeps one writer for the files; this is a single-seller setup.
- Check once after the first deploy: a build is written to `drafts/.tmp-*` and then renamed. On a
  Cloud Storage mount, folder renames are not atomic. If a build ever shows up half-written, switch
  the data volume to a bucket with hierarchical namespace enabled, or to a Filestore/NFS volume.

## Tested

- Automated (`tests/test_webapp.py`, no network): login required for everything but `/c/` and
  `/healthz`, wrong password refused, cross-site and Origin-less posts refused in hosted mode,
  allowed custom-domain origin accepted, drafts and price lists not reachable from `/c/` (including
  `..` and `%2e%2e` paths), zip uploads flattened, refusal to bind a public address without a password,
  and a full upload -> build -> approve -> publish run through the UI.
- Not tested here: building and running the container (no Docker in this environment), an actual
  Cloud Run deploy, the Cloud Storage mount and the Cloudflare proxy. main's earlier container run
  (Dec 27) was for main's previous engine, so build and run the image once before deploying:
  `docker build -t catalogueai . && docker run --rm -p 8080:8080 -e CATALOGUEAI_PASSWORD=test-only-pass catalogueai`,
  then open http://127.0.0.1:8080/.

## Before selling to other sellers (not built yet)

- One workspace per seller with real accounts and logins (for example Supabase Auth, shared with PelliVerse)
  instead of one shared password.
- Razorpay checkout for the plans, and a webhook that unlocks a seller's plan.
- Upload limits per plan (25, 100, 500 products) enforced in the app.
- Per-product approval and in-app copy edits (the current flow approves a whole build).
- Terms, privacy and refund pages.
