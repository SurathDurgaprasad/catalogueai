# CatalogueAI

**Turn the Excel product sheet you already keep into a finished sales kit: a PDF catalogue, an
online catalogue with WhatsApp enquiry, a WhatsApp QR card for every product and a price list for
each dealer tier.** Free and open source, built for small manufacturers, wholesalers and shops.

<!-- add a screenshot here: docs/screenshot.png (the demo page or the web app) -->

**Live demo:** coming soon (link placeholder)

## What it does

You give it one product sheet (`.xlsx`) and a folder of photos. It:

1. **Checks every row** before building anything: missing photos, duplicate SKUs, a dealer price
   above MRP, blank required fields, prices that are not numbers. Every problem shows its Excel row.
2. **Writes short descriptions from your own facts only.** A template writer is the default. With
   your own Claude API key, Claude writes them instead. Either way a facts checker rejects any
   number, material, claim ("dishwasher safe", "ISO certified", "warranty") or superlative ("best",
   "premium") that is not in that product's row, and falls back to the template.
3. **Builds everything from that one sheet:**
   - a **PDF catalogue**: cover, one section per category, product cards with photos;
   - a **static web catalogue**: plain HTML, CSS and JS, with search, category filters, a WhatsApp
     enquiry button per product and an enquiry list for several products at once. It works offline;
   - a **WhatsApp QR card** per product (1080 x 1350 PNG) whose QR code opens a prefilled enquiry;
   - a **dealer price list** per tier, as `.xlsx` (with a live discount formula) and PDF.
4. **Waits for a person to approve.** Builds go to `drafts/` with a content hash. Publishing refuses
   a build that is not approved, or that changed after approval.

All sample data is invented: "Sahara Kitchenware (Sample)", its products, the phone numbers
(`+91 90000 000XX`, placeholders) and the `example.com` emails are not real.

## Features

- Command line and a small web app (upload, check, build, preview, approve, publish).
- Row-numbered validation and a blank template workbook with a "How to fill" sheet.
- FACTS ONLY copy, checked on every build, AI or template.
- Approve-before-publish with tamper detection (any edit after approval cancels it).
- Dealer price lists stay private; only the buyer catalogue and its PDF are public.
- Optional AI descriptions with your own Claude key; no key, no AI, no cost.
- A static demo page for GitHub Pages and a Docker image with a `render.yaml` for a free Render web service.

## Bring your own Claude key

AI-written descriptions are optional. CatalogueAI never ships with a key and never spends anyone
else's money.

- **In the web app and on the demo page**, open "Your Claude API key", paste a key from
  https://platform.claude.com/settings/keys and press "Save key". It is kept in your browser only:
  for this tab (sessionStorage), or on this device when you tick "Remember on this device"
  (localStorage). "Remove key" forgets it.
- The key is sent only with your own AI requests (a build, or "Write with Claude"), in the
  `X-Anthropic-Key` header, never in a URL. The server builds an Anthropic client for that one
  request, then drops it. It never writes the key to disk, never logs it and never sends it back;
  error messages are scrubbed of it.
- Without a key the app runs in **template mode** and says so: "Template mode: add your Claude key
  for AI-written results".
- Your Claude usage is billed to your own Anthropic account. The model is `claude-opus-5-5`
  (change it with `CATALOGUEAI_MODEL`).
- **Command line:** the CLI uses `ANTHROPIC_API_KEY` from your environment. The web app ignores
  that variable unless you opt in with `USE_SERVER_KEY=1`, or run it only on `127.0.0.1`. The
  public demo mode never uses it.

Only that product's sheet fields go to Claude, with an instruction to use those facts only.

## Run it locally

Needs Python 3.12 or newer.

Linux / macOS:

```bash
git clone https://github.com/SurathDurgaprasad/catalogueai.git
cd catalogueai
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt -e .
.venv/bin/catalogueai sample input
.venv/bin/catalogueai serve            # http://127.0.0.1:8765
```

Windows (PowerShell):

```powershell
git clone https://github.com/SurathDurgaprasad/catalogueai.git
cd catalogueai
py -3 -m venv .venv
.venv\Scripts\pip install -r requirements.txt -e .
.venv\Scripts\catalogueai sample input
.venv\Scripts\catalogueai serve
```

Open http://127.0.0.1:8765, press "Load the sample sheet and photos" (or upload your own sheet
and photos, as files or one `.zip`), read the check, build, preview, approve with your name and
publish. The published buyer catalogue is served at `/c/` and `/c/catalogue.pdf`.

### Command line

```bash
C=.venv/bin/catalogueai        # Windows: .venv\Scripts\catalogueai

$C sample input                                   # sample products.xlsx + drawn photos
$C template my-products.xlsx                      # blank sheet with a "How to fill" sheet
$C sample bad --with-errors                       # sample sheet seeded with problems
$C validate input/products.xlsx --photos input/photos       # exit code 1 if problems
$C build input/products.xlsx --photos input/photos --workspace .   # -> drafts/<build-id>
$C list --workspace .
$C approve <build-id> --by "Meera Test" --workspace .
$C publish [<build-id>] --workspace .             # default: the latest build
```

Exit codes: `0` success, `1` validation problems, `2` a refusal (not approved, edited after
approval, unknown build). Add `--copy-mode template` to `build` to skip the AI writer.

Example validation report:

```
Validation report: 4 problem(s) found

Row 3 [KW-TAW-002]  missing_photo  photo: Photo 'kw-taw-002-missing.png' not found in photos/
Row 5 [KW-FRY-003]  duplicate_sku  sku: SKU 'KW-FRY-003' duplicates row 4
Row 7 [KW-STO-006]  price_above_mrp  dealer_price_bronze: Dealer price 1099 in 'dealer_price_bronze' is above MRP 999
Row 9 [KW-STO-008]  blank_required  name: Required field 'name' is blank
```

The web catalogue also accepts links with a filter applied, for example
`web/index.html?category=Storage&q=steel`.

### Sheet format (`Products` sheet, header in row 1)

| Column | Required | Notes |
|---|---|---|
| `sku` | yes | must be unique (case-insensitive) |
| `name`, `category`, `size`, `material` | yes | text |
| `mrp` | yes | number |
| `dealer_price_<tier>` | yes | one column per tier (for example `dealer_price_gold`); each must be <= MRP |
| `moq` | yes | whole number >= 1 |
| `photo` | yes | file name inside the photos folder |
| `facts` | no | semicolon-separated facts; the copy may only restate these and the fields above |

### The demo page

```bash
.venv/bin/python demo/build_demo.py      # writes demo/index.html, demo/catalogue/, demo/assets/
```

It needs `pdftoppm` (poppler-utils) for the PDF page pictures. Open `demo/index.html` in a browser.
`demo/config.js` sets `apiBase`: empty means template mode only (the page calls no server); set it
to a CatalogueAI server, such as your free Render service, to turn on "Write with Claude".

## Run the tests

```bash
.venv/bin/python -m pytest              # Windows: .venv\Scripts\python -m pytest
```

The tests make no network calls; every AI call goes to a fake client. Some tests need tools outside
Python and are skipped without them: the JavaScript checks need `node`, the demo page build needs
`pdftoppm`. See [TESTING.md](TESTING.md).

## Deploy for free

- **Demo page on GitHub Pages:** `.github/workflows/pages.yml` builds the demo page and publishes it
  on every push to `main` once the repository is public and Pages is set to "GitHub Actions".
- **Web app on Render** (free web service, Docker, no card): see "Deploy the backend free on Render"
  below. It runs in public demo mode: no login, a private workspace per visitor that is deleted
  after 2 hours, visitors' own Claude keys only.
- **Your own computer or server:** `docker build -t catalogueai . && docker run -p 7860:7860 -e CATALOGUEAI_PASSWORD=choose-one catalogueai`.

Step by step, with every setting: [DEPLOY.md](DEPLOY.md).

## Deploy the backend free on Render

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/SurathDurgaprasad/catalogueai)

`render.yaml` describes one free Docker web service (health check `/healthz`, public demo mode,
`USE_SERVER_KEY=0`, no secrets).

1. Sign up at render.com with your GitHub account. No card is needed.
2. Press the button above, or in the Render dashboard choose New > Blueprint.
3. Pick this repository and press Apply. Render builds the `Dockerfile` and redeploys on every push
   to `main`.
4. Check `https://catalogueai.onrender.com/healthz` (the exact address is on the service page) says `ok`.
5. Point the GitHub Pages front end at it: in this repository, Settings > Secrets and variables >
   Actions > Variables, add `CATALOGUEAI_API_BASE` = your service's address (for example
   `https://catalogueai.onrender.com`), then run the `pages` workflow again from the Actions tab.
   (Or set `apiBase` in `demo/config.js` for a page you build yourself.)

Free-tier limits: 750 free instance hours a month per Render workspace, shared by all free services
(a sleeping service uses none); the service sleeps after 15 minutes with no traffic and takes about a
minute to wake; no files are kept across restarts, redeploys or sleep; 512 MB of memory and 0.1 CPU.
Without a payment method on the account, Render suspends free services when the hours run out
instead of charging. **Don't add a payment method if you want it to stay free.**

## Settings (environment variables)

| Variable | Default | Purpose |
|---|---|---|
| `ANTHROPIC_API_KEY` | unset | CLI only: turns on the AI writer. The web app ignores it unless `USE_SERVER_KEY=1` or it runs on 127.0.0.1 |
| `USE_SERVER_KEY` | unset | `1` lets a hosted web app use `ANTHROPIC_API_KEY` for logged-in users when no visitor key is sent. Off by default, never in the public demo |
| `CATALOGUEAI_MODEL` | `claude-opus-5-5` | Model for the AI writer |
| `CATALOGUEAI_COPY_MODE` | `auto` | `template` forces the template writer |
| `CATALOGUEAI_BUSINESS_NAME` | `Sahara Kitchenware (Sample)` | Shown on every output |
| `CATALOGUEAI_WHATSAPP_NUMBER` | `+91 90000 00001` (**placeholder**) | Used for `wa.me` links and QR codes. Set your real number |
| `CATALOGUEAI_CONTACT_EMAIL` | `sales@example.com` | Contact line on the outputs |
| `CATALOGUEAI_APPROVER` | unset | Default approver name |
| `CATALOGUEAI_DATA` | `/data` | Workspace folder for `serve-cloud` |
| `PORT` | `7860` | Port for `serve-cloud` |
| `CATALOGUEAI_PASSWORD` | unset | Login password for a private hosted app |
| `CATALOGUEAI_USER` | `admin` | Login user name |
| `CATALOGUEAI_PUBLIC_DEMO` | unset | `1`: public demo, no login, a private temporary workspace per browser |
| `CATALOGUEAI_DEMO_TTL_HOURS` | `2` | How long a demo workspace is kept after its last use |
| `CATALOGUEAI_DEMO_MAX_SESSIONS` | `200` | Most demo workspaces at once |
| `CATALOGUEAI_DEMO_MAX_UPLOAD_MB` | `20` | Upload limit in demo mode |
| `CATALOGUEAI_API_PER_MINUTE` | `30` | `/api/copy` requests per minute per visitor |
| `CATALOGUEAI_CORS_ORIGINS` | unset | Extra browser origins allowed to call `/api/copy` (GitHub Pages and localhost are built in) |
| `CATALOGUEAI_ALLOWED_ORIGINS` | unset | Extra origins allowed to post the web app's forms (a custom domain) |
| `CATALOGUEAI_ACCESS_LOG` | unset | Print request lines (never headers) |

`.env.example` lists them. `.env` is not loaded automatically; set the variables in your shell.

## Project structure

```
src/catalogueai/
  cli.py            command line (sample, template, validate, build, approve, list, publish, serve, serve-cloud)
  webapp.py         standard-library web app: dashboard, key panel, /api/copy, login, public demo sessions
  copywriter.py     template writer, Claude writer, per-request key handling, fallback
  factcheck.py      FACTS ONLY checker
  loader.py, validate.py, sample.py, models.py, config.py
  publishing.py     build into drafts/, manifest and content hash, approve, publish, list
  outputs/          pdf_catalogue.py, web.py, sharecards.py, pricelists.py
  web_assets/       styles.css and app.js (buyer catalogue), factcheck.js (browser mirror), byok.js (your key)
demo/               landing_template.html, build_demo.py, config.js
tests/              pytest suite (no network)
.github/workflows/  test.yml, pages.yml
render.yaml         Render Blueprint: the free web service for the web app
```

## Contributing

Bug reports, fixes and ideas are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md). Output is English
only today. Any Telugu, Hindi or Tamil text must be listed in [NATIVE_REVIEW.md](NATIVE_REVIEW.md)
with the status "needs native-speaker review"; native speakers who can review strings are very
welcome.

## Licence

MIT. See [LICENSE](LICENSE).
