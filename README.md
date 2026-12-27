# CatalogueAI (MVP)

Turns a seller's Excel price list, product photos and logo into:

- a print-ready A4 **PDF catalogue** (cover, one section per range, price list, contact page with QR codes)
- an **online catalogue page** (static HTML: search, range filter, sort, product details, enquiry list)
- a 1080x1080 **WhatsApp card** per product, with a QR code that opens a pre-filled WhatsApp enquiry
- a **QR code** for the catalogue link
- a **price list PDF for each dealer** (from the optional "Dealer prices" sheet)
- `whatsapp-messages.txt`: ready-to-paste WhatsApp text for every product
- `manifest.json`: what was published, what was held back, and who approved it

Descriptions are written **only from the facts in the spreadsheet**, and **nothing is published until a person approves it**.

## Quick start

```bash
python3 -m pip install -r requirements.txt
python3 sample/make_sample.py sample                  # fictional sample business + drawn product images
python3 -m catalogueai draft   --xlsx sample/sample-products.xlsx --images sample/images --out work
python3 -m catalogueai review  --out work             # read drafts and any warnings
python3 -m catalogueai approve --out work --all --by "Your name"
python3 -m catalogueai publish --xlsx sample/sample-products.xlsx --images sample/images --out work
# outputs are in work/publish/
```

Local web app (upload, edit, approve, publish, download), bound to 127.0.0.1:

```bash
python3 -m catalogueai serve --xlsx work/input.xlsx --images work/images --out work --port 8765
```

Blank input workbook: `python3 -m catalogueai template my-products.xlsx` (also at `sample/blank-template.xlsx`).

Tests: `python3 -m pytest -q tests` (16 tests, including hosted-mode login and CSRF checks; Excel parsing and errors, the facts guard, AI fallback,
the approval gate, approval reset on changed facts, guarded human edits, and the web app's
upload → approve → publish flow including zip path-traversal and path-escape checks).

## Workbook format

| Sheet | Contents |
|---|---|
| Business | Field / Value rows: Business name (required), Tagline, Phone, WhatsApp number, Email, Address, Catalogue URL, Currency, Brand colour (#hex), Logo file |
| Products | SKU, Product name, Category, Price (required); MRP, Sold as, Price unit, Material, Colour, Dimensions, Weight, Features (best first, one per line), Care, Minimum order, Stock, Image file |
| Dealer prices | Optional: Dealer, SKU, Price |

The loader reports row-level errors (missing SKU or price, non-numeric price, duplicate SKU) and
warnings (missing image file, MRP below price, unknown stock value). Missing images get a branded placeholder.

## How copy stays truthful

```
Excel facts ──► writer ──► facts guard ──► draft ──► human approval ──► publish
                (template     (numbers and     (approvals.json,
                 or Claude)    unknown words)   reset if facts change)
```

- **TemplateWriter** (default) only rearranges the seller's own words: a summary from material, colour,
  pack and size, the first three features as highlights (best first, per the product-copy playbook), and
  everything else in a spec table. It cannot invent a fact.
- **ClaudeWriter** (optional, `draft --ai`) polishes wording through the Claude Messages API. Set
  `ANTHROPIC_API_KEY` and `CATALOGUEAI_MODEL`. Its output goes through the guard; if it adds a number or
  an unknown product word, the copy is rejected and the template copy is kept, with the reason recorded.
- **The guard** (`check_against_facts`) flags any number not in the facts and any word longer than three
  letters that is not in the facts or a small list of connecting words. It is a deliberately strict
  heuristic: it catches "5 year warranty" or "award winning", but it cannot judge meaning, so a person
  still approves every product.
- **Approvals** are stored per SKU with a hash of that product's facts. If any fact changes (price, stock,
  features...), the product goes back to draft and is left out of the next publish until re-approved.
  Edited copy is re-checked; approving copy with warnings needs an explicit "approve anyway".

## Layout

```
catalogueai/
  model.py          data types, fact hash
  excel_io.py       workbook reader with validation, template writer
  copywriter.py     TemplateWriter, ClaudeWriter, facts guard, INR formatting (₹1,24,999)
  approval.py       draft/approved/rejected store
  pdf_catalogue.py  ReportLab catalogue and dealer price lists (DejaVu Sans for the ₹ sign)
  cards.py          Pillow WhatsApp cards
  site.py + site_template.html   static catalogue page
  pipeline.py       draft and publish steps
  webapp.py         stdlib web UI (no login: local use only)
  cli.py            command line
sample/             fictional business generator, drawn product images, sample workbook
sample-output/      the published sample run (PDF, cards, dealer price lists, page, texts)
demo/               demo landing page + build script (the private demo page was made from this)
tests/
```

## Known limits of this MVP

- Locally the web app has no login and binds to localhost; hosted, it uses one shared password. It is a single-seller tool.
- The catalogue page's enquiry form prepares a WhatsApp message or email text for the buyer to send;
  it stores and sends nothing itself.
- One PDF design and one page design; brand colour and logo come from the workbook.
- English only. Product names in other scripts need a font with those glyphs (DejaVu covers Latin and ₹).
- The guard is word- and number-based; it is a safety net, not a substitute for review.

## Hosting

Prepared, not deployed: see **DEPLOY.md** (Google Cloud Run in Mumbai, data in a Cloud Storage bucket,
optional Cloudflare proxy for your own domain). Container: `Dockerfile`, entry point
`python -m catalogueai serve-cloud`. Hosted mode needs `CATALOGUEAI_PASSWORD`; the public catalogue is at `/c/`.

## Going live (not done)

1. Hosting for the web app and published catalogues (for example a small container or serverless app plus
   object storage for images and PDFs), with a stable catalogue URL per seller.
2. Seller accounts and login, one workspace per seller, upload size and rate limits.
3. A payment gateway for the plans (the demo shows ₹999 / ₹2,999 / ₹7,999 one-time and ₹999 a month).
4. A real WhatsApp Business number per seller in the workbook; optionally the WhatsApp catalogue API.
5. Optional: an Anthropic API key for AI polish, billed separately from any Claude subscription.
6. Terms of service and a privacy note (sellers upload their own photos and prices).
