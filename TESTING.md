# Testing catalogueai

## How to run

```powershell
cd catalogueai
.venv\Scripts\python -m pytest            # full suite (about 1 minute)
.venv\Scripts\python -m pytest -v         # one line per test
.venv\Scripts\python -m pytest tests\test_factcheck.py   # just the FACTS ONLY checks
```

Linux / macOS: `.venv/bin/python -m pytest` (same options). Without an install, from the repo root:
`PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider`.

Three tests need tools outside Python and are skipped when they are missing: `test_factcheck_js.py`
and `test_byok_js.py` need `node`, and `test_demo.py` needs `pdftoppm` (poppler-utils).

The tests need the packages in `requirements.txt` (pytest and pypdf, which the PDF assertions
use) installed in `.venv`.

**No network.** The web app tests start a server on 127.0.0.1 and allow connections to that
address only. The autouse `no_network` fixture in `tests/conftest.py` patches
`socket.create_connection` and `socket.socket.connect` to raise, and it removes
`ANTHROPIC_API_KEY`, `USE_SERVER_KEY` and `CATALOGUEAI_PUBLIC_DEMO`. Every LLM test injects a fake
client (the web app tests patch the client factory). Any real network call would fail the test.

## Latest run (2026-12-29, Linux, render-free branch)

Command: `python -m pytest -q -p no:cacheprovider -o addopts=""` in the project venv, with node and
pdftoppm present: **102 passed**, none skipped. `node --check` passes on `demo/config.js` and the
three `web_assets/*.js` files. The Render deploy itself has not run, and the image was not built here.

## Earlier run (2026-12-29, Linux, open-source branch)

Command: `PYTHONPATH=src python3 -m pytest -p no:cacheprovider -o addopts=""`, Python 3.13.18,
node 22, pdftoppm present. The `qrcode` package was not installed and could not be installed in
that environment, so a local stand-in module outside the repository (never committed) drew a blank
square for the QR code, as in the run below. `anthropic` was not installed either; every AI test
uses a fake client.

```
tests/test_byok.py ............................                          [ 28%]
tests/test_byok_js.py .                                                  [ 29%]
tests/test_cli.py .....                                                  [ 34%]
tests/test_demo.py .                                                     [ 35%]
tests/test_factcheck.py .....................                            [ 56%]
tests/test_factcheck_js.py .                                             [ 57%]
tests/test_outputs.py ........                                           [ 65%]
tests/test_publishing.py ...............                                 [ 80%]
tests/test_validation.py ...........                                     [ 91%]
tests/test_webapp.py ........                                            [100%]
============================= 99 passed ==============================
```

## Earlier run (2026-12-29, Linux, before the open-source changes)

Command: `PYTHONPATH=src python3 -m pytest -p no:cacheprovider -o addopts=""` on Linux, Python 3.13, node 22

```
collected 70 items

tests/test_cli.py .....                                                  [  7%]
tests/test_demo.py .                                                     [  8%]
tests/test_factcheck.py .....................                            [ 38%]
tests/test_factcheck_js.py .                                             [ 40%]
tests/test_outputs.py ........                                           [ 51%]
tests/test_publishing.py ...............                                 [ 72%]
tests/test_validation.py ...........                                     [ 88%]
tests/test_webapp.py ........                                            [100%]

============================= 70 passed ==============================
```

**Caveat for this run:** the `qrcode` package was not installed in that environment and could not be
installed, so a local stand-in module (outside the repo, never committed) drew a blank square in
place of the QR code. Everything else ran for real. The QR-related assertions check the `wa.me` URL
stored in the PNG metadata, which does not depend on qrcode. Re-run on a machine with
`requirements.txt` installed to cover the real QR rendering.

Previous run (2026-12-27, Windows 11, Python 3.14.4, real qrcode): 59 passed, before the web app,
demo and JS-mirror tests were added.

## What is covered

| File | Tests | Covers |
|---|---|---|
| `test_validation.py` | 11 | A clean sample gives no issues; Excel row numbers are kept (header = row 1); missing photo; duplicate SKU (names the first row); dealer price above MRP; blank required fields; non-numeric price; report shows `Row N` for every issue and the problem count; clean-sheet report; type parsing |
| `test_factcheck.py` | 21 | Template copy passes the checker for every sample product and restates sheet facts; **hallucination is caught** (parametrised): invented numbers ("5-year warranty", "12 litres"), materials (copper, cast iron), superlatives ("best", "most durable", "unbeatable") and claims ("dishwasher safe", "ISO certified", "BPA-free"); a claim is allowed when it is in the row ("Induction compatible"); violation text names the offending words; the LLM prompt carries only the row's facts; **hallucinating LLM copy is rejected and replaced with template copy**, with the rejected text and violations recorded; faithful LLM copy is kept; an LLM error falls back to the template; writer selection (no key gives template, key gives LLM via an injected client factory, `CATALOGUEAI_COPY_MODE=template` forces the template) |
| `test_outputs.py` | 8 | Config read from env (default placeholder number); PDF has a cover with the business name and "Product Catalogue", every category and SKU, and embedded photos; `wa.me` URL uses digits only and its prefilled text has the SKU and name; one 1080x1350 PNG share card per product, with the QR URL and SKU in PNG metadata; web catalogue has a search input, category filters, embedded JSON with every SKU, copied images, WhatsApp links, server-rendered cards and no `fetch(`; HTML escaping (no script injection from sheet text); shareable `?q=`/`?category=` links, status live region and empty state; price lists: xlsx and PDF per tier, headers, tier prices, discount **formula** `=IF(F{r}=0,0,1-G{r}/F{r})`, Arial font, PDF lists every SKU |
| `test_publishing.py` | 15 | Build goes to `drafts/<id>` with a manifest (file list and content hash); build id contains the date; an invalid sheet stops the build and nothing is written; publish refuses an unapproved build; approve records the approver, the time and the hash; approver name required; unknown build; approve refuses a build edited since it was created; publish copies to `published/<id>` with an identical hash and leaves drafts intact; publish defaults to the latest build; **an edit after approval invalidates it** (modify, add or delete a file: 3 cases); a rewritten `approval.json` hash is still caught by the manifest check; `list` shows draft/approved |
| `test_cli.py` | 5 | End to end through `main()`: sample, validate, build, publish refused (exit 2), approve, list, publish; `validate` on the seeded bad sheet exits 1 with row numbers; `build` on a bad sheet exits 1; approving an unknown build exits 2; `template` writes a blank workbook |
| `test_webapp.py` | 8 | Local web app: upload (sheet + zip of photos), check, build, preview a draft, publish refused before approval, approval needs a name, approve, publish, public `/c/` page, CSS and PDF; a bad sheet shows row-numbered problems and no build is made; template download; zip upload flattened (no `../` escape, non-images skipped); hosted mode: login required, wrong password refused, cross-site and Origin-less posts refused, allowed origin accepted, drafts need the login, price lists and the manifest not reachable from `/c/` (`..` and `%2e%2e`); refuses a public address without a password |
| `test_factcheck_js.py` | 1 | The demo page's `factcheck.js` flags exactly the same (kind, text) violations as `factcheck.py` for 11 phrases x 12 sample products (skipped without node) |
| `test_demo.py` | 1 | `demo/build_demo.py` builds the landing page from a fresh sample build; no placeholders left; the "Free and open source" section and GitHub link present, no pricing; the key dialog (password field, "Remember on this device") and `config.js` present; every image it references exists (skipped without pdftoppm) |
| `test_byok.py` | 28 | Bring your own key: the `X-Anthropic-Key` header key builds the client; no header gives template copy even when the server has `ANTHROPIC_API_KEY`; the server key only with `USE_SERVER_KEY=1` (logged in) or a 127.0.0.1 server, never in the public demo; malformed headers ignored; error text scrubbed of the key; a rejected key stops after one call; a missing SDK falls back. `/api/copy`: template without a key, AI with one, the key absent from responses, headers, access logs and every file a build writes; bad input refused (400/415); CORS for the GitHub Pages origin and localhost with the key header, other origins refused; rate limit (429). Dashboard key panel present and never prefilled; `/assets/byok.js` served. Public demo: a visit creates nothing, posts without Origin refused, each browser its own workspace and drafts, sessions expire and are capped, path-like cookies ignored, public bind allowed only in demo mode |
| `test_byok_js.py` | 1 | `byok.js` in node with a stand-in DOM: never prefilled, empty save shows a field error and focuses it, save without "Remember" uses sessionStorage only, with it localStorage only, the input is cleared and the key never appears in the message, the header carries the key, remove clears both stores and returns to template mode, a non `sk-ant-` key warns, `apiBase` trailing slash trimmed (skipped without node) |
| `test_render.py` | 3 | `render.yaml` is one free Docker web service with health check `/healthz`, `CATALOGUEAI_PUBLIC_DEMO=1`, `USE_SERVER_KEY=0` and no key; the Dockerfile listens on `${PORT:-7860}` as a non-root user; no Hugging Face files are left |

## Manual checks done (2026-12-27)

- Ran the real CLI (`.venv\Scripts\catalogueai`): `sample`, then `validate` (clean sheet: "No problems found", exit 0; `--with-errors` sheet: 4 row-numbered problems, exit 1), then `build`, then `publish` (refused, not approved), then `approve`, then editing `web/index.html`, then `publish` (refused, content hash mismatch). `list` showed "approval invalid (edited after approval)". A second, untouched build was approved and published to `published/<id>`.
- Looked at a share card PNG. Photo, SKU tag, name, size/material, "MRP Rs. 1,899", MOQ and QR code all render.
- Rendered the PDF catalogue (6 pages: cover plus 5 category sections) and the Gold price list to images with pypdfium2 and reviewed them. **Found and fixed:** the price-list table overflowed the right margin by about 1 mm. I changed the column widths and confirmed the fix in a new render.
- Took headless Edge screenshots of the web catalogue at 1300 px and 390 px. With `?category=Storage&q=steel`, the Storage tab was highlighted, the search box was prefilled, and it showed "Showing 2 of 12 products in Storage" (container set and masala box). The copper bottle was correctly hidden.
- I did not scan the QR codes with a phone. The tests check the URL encoded into the card (stored in PNG metadata, and the same string passed to `qrcode`).
- Scanned the repo for hardcoded keys (`sk-ant`, literal `api_key=`), non-placeholder phone numbers and non-`example.com` emails. None found.

## Known gaps

- **The LLM path was never called for real.** No API key was used. It is tested only with fake clients, so real Anthropic responses and SDK compatibility are unverified.
- The fact checker uses vocabulary lists (materials, claims, superlatives, number words), not natural-language understanding. A new kind of claim that is not in the lists (for example "lasts a generation") would pass. A false positive only causes a fallback to template copy.
- The price-list xlsx discount column is a formula without cached values. LibreOffice was not available to recalculate it, so tools that read cached values (pandas, `data_only=True`) see `None` until the file is opened in Excel.
- The web app was tested through HTTP requests only, not in a browser, and the container image was not
  built here (no Docker). The demo landing page's JavaScript was parsed but not run in a browser.
- Browser behaviour of the search and filter UI is not covered by automated tests. It was checked manually once, by screenshot. The empty state (`?q=zzz`) was not checked visually.
- The 2026-12-29 redesign (web catalogue enquiry list, web app page, demo landing page, PDF and card layout) was not seen in a browser. Its JavaScript was syntax-checked and run against a minimal stand-in DOM only, and the PDF pages and cards were looked at as rendered images.
- The approval integrity check is hash-based, with no signatures. Someone with write access who edits the files, `manifest.json` and `approval.json` together could forge an approval. It is meant for a local workflow.
- PDFs and PNG cards show prices as "Rs." because the built-in reportlab fonts have no rupee sign. The web catalogue shows ₹.
- Fonts on the share cards depend on Windows fonts (Bahnschrift, Segoe UI) and fall back to Pillow's default font elsewhere.
- Output is English only. NATIVE_REVIEW.md lists 0 strings.
- The key dialog, "Write with Claude", the dashboard key panel and the public demo sessions were
  tested through HTTP requests and a node stand-in DOM, not in a real browser. A real Claude call
  with a visitor key, the Render deploy and the Pages workflow have not run yet.

## Run on Linux with packages installed (2026-12-29)

Node 24.24, Python 3.13, on a cloud machine with each project's listed packages installed.

With `qrcode` installed: `PYTHONPATH=src python3 -m pytest -o addopts=""`: 70 passed.
