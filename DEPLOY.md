# Hosting CatalogueAI

Status (Dec 27, 2026): everything below is prepared and tested locally. Nothing is deployed and no
account has been created. Each account is opened by you; each deploy step waits for your yes.

## Recommended setup

| Part | Service | Why |
|---|---|---|
| Web app (upload, approve, publish) and public catalogue pages | Google Cloud Run, Mumbai (asia-south1) | Runs the Python container as is (ReportLab and Pillow need a real Python runtime); scales to zero, so it costs nothing while idle |
| Seller data (workbook, photos, approvals, published files) | Cloud Storage bucket mounted at `/data` | No code change: the app keeps writing files; data survives restarts and redeploys |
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
2. **GitHub** (if not already done for PelliVerse): a private repository `catalogueai`; connect it to Claude
   so I can push this code.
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

Then open the address, sign in as `admin` with your password, upload a price list and photos,
approve, and publish. Buyers use `<address>/c/`. Put that link in the workbook's **Catalogue URL**
field before you publish, so the PDF's QR code points to it.

### Custom domain (optional)

1. In `deploy/cloudflare-worker/wrangler.toml`, set `ORIGIN` to the Cloud Run address and the route to
   your sub-domain.
2. `npx wrangler deploy` from that folder (signed in to your Cloudflare account).
3. Redeploy the app with `ALLOWED_ORIGINS=https://catalogue.yourdomain.in ./deploy/cloudrun.sh`, so forms
   sent from the custom domain are accepted.

## Security in hosted mode

- The app refuses to start on a public address unless `CATALOGUEAI_PASSWORD` is set.
- Everything except `/c/` (the published catalogue page and its PDF) and `/healthz` needs the login.
  Dealer price lists, approvals and the workbook are never served publicly.
- Form posts must come from the app's own page (Origin check), which blocks cross-site form tricks.
- Uploaded zips are flattened to image files only; paths outside the data folder can't be reached.
- The container runs as a non-root user.
- `max-instances=1` keeps one writer for the files; this is a single-seller setup.

## Tested here (Dec 27)

- 16 automated tests, including login, cross-site post blocking, public versus private files,
  and refusal to start without a password.
- The container image built and ran: health check, 401 without login, upload of the sample workbook and
  photos, approve, publish, public page and PDF at `/c/`, dealer list not reachable, runs as uid 10001.
- Not tested: an actual Cloud Run deploy and the Cloud Storage mount, since no Google Cloud account
  exists yet. The `gcloud` flags were checked against the installed gcloud's help.

## Before selling to other sellers (not built yet)

- One workspace per seller with real accounts and logins (for example Supabase Auth, shared with PelliVerse)
  instead of one shared password.
- Razorpay checkout for the plans, and a webhook that unlocks a seller's plan.
- Upload limits per plan (25, 100, 500 products) enforced in the app.
- Terms, privacy and refund pages.
