# catalogueai

catalogueai is a Python command-line tool for a small manufacturer or distributor. It turns a
product Excel sheet and a folder of photos into sales material:

1. **PDF catalogue**: a cover page, one section per category, and product cards with photos.
2. **Static web catalogue**: plain HTML, CSS and JS. You can search it and filter it by category,
   it works offline from `file://`, and each product has a WhatsApp enquiry button.
3. **WhatsApp QR share cards**: one 1080x1350 PNG per product with the photo, name, MRP and a QR
   code. The QR code links to a `wa.me` URL with a prefilled enquiry message.
4. **Dealer price lists**: one per price tier, as both `.xlsx` (with a live discount formula) and PDF.

All sample data is invented. The example company "Sahara Kitchenware (Sample)", its products,
the phone numbers (`+91 90000 000XX`) and the `example.com` emails are not real.

## The rules it enforces

- **Validation before anything is built.** The tool reports missing photos, duplicate SKUs, a
  dealer price above MRP, blank required fields and non-numeric prices. Every problem is shown
  with its Excel row number.
- **FACTS ONLY copy.** Product copy comes from a deterministic template writer by default. An
  optional LLM writer is used when `ANTHROPIC_API_KEY` is set. All copy goes through a fact
  checker, which rejects any number, material, claim (for example "dishwasher safe", "ISO
  certified" or "warranty") or superlative (for example "best", "premium" or "most durable")
  that is not in that product's own row. Rejected LLM copy is replaced with template copy, and
  `copy-report.json` records the rejection.
- **Approve before publish.** Builds go to `drafts/<build-id>/` with a `manifest.json` that holds
  the file hashes and a content hash. `catalogueai approve` records who approved the build and
  when. `catalogueai publish` refuses unless the build is approved and its content hash still
  matches. Any edit, added file or deleted file after approval invalidates the approval.
  "Publish" only copies the build to a local `published/` folder. Nothing is uploaded.

## Setup (Windows 11, Python 3.14)

```powershell
cd catalogueai
py -3.14 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m pip install -e .
copy .env.example .env   # optional; edit values. Never commit .env
```

Everything is installed into `.venv`. Nothing is installed globally.

## Usage

```powershell
$C = ".venv\Scripts\catalogueai"   # or: .venv\Scripts\python -m catalogueai

& $C sample input                                    # sample products.xlsx + drawn photos
& $C sample bad --with-errors                        # sample sheet seeded with problems
& $C validate input\products.xlsx --photos input\photos       # exit code 1 if problems
& $C build input\products.xlsx --photos input\photos --workspace .   # -> drafts\<build-id>
& $C list --workspace .
& $C approve <build-id> --by "Meera Test" --workspace .
& $C publish [<build-id>] --workspace .              # default: the latest build
```

Exit codes: `0` means success, `1` means validation problems, and `2` means a refusal (not
approved, edited after approval, unknown build).

Example validation report:

```
Validation report: 4 problem(s) found

Row 3 [KW-TAW-002]  missing_photo  photo: Photo 'kw-taw-002-missing.png' not found in photos/
Row 5 [KW-FRY-003]  duplicate_sku  sku: SKU 'KW-FRY-003' duplicates row 4
Row 7 [KW-STO-006]  price_above_mrp  dealer_price_bronze: Dealer price 1099 in 'dealer_price_bronze' is above MRP 999
Row 9 [KW-STO-008]  blank_required  name: Required field 'name' is blank
```

The web catalogue also accepts links that open with a filter already applied, for example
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

The generated sample workbook also has a "How to fill" sheet with an example row.

## Environment variables

Secrets come from environment variables only. See `.env.example`.

| Variable | Default | Purpose |
|---|---|---|
| `ANTHROPIC_API_KEY` | unset | Turns on the optional LLM copy writer. Without it, the template writer is used. |
| `CATALOGUEAI_MODEL` | `claude-opus-5-5` | Model used by the LLM writer |
| `CATALOGUEAI_COPY_MODE` | `auto` | Set to `template` to force the deterministic writer even when a key is set |
| `CATALOGUEAI_BUSINESS_NAME` | `Sahara Kitchenware (Sample)` | Shown on every output |
| `CATALOGUEAI_WHATSAPP_NUMBER` | `+91 90000 00001` (placeholder) | Used for `wa.me` links and QR codes |
| `CATALOGUEAI_CONTACT_EMAIL` | `sales@example.com` | Contact line on the outputs |
| `CATALOGUEAI_APPROVER` | unset | Approver name used when `--by` is not given |

`.env` is not loaded automatically. Set the variables in your shell, for example
`$env:CATALOGUEAI_WHATSAPP_NUMBER = "+91 90000 00042"`.

## Architecture

```
src/catalogueai/
  cli.py            argparse CLI (sample / validate / build / approve / list / publish)
  sample.py         invented sample sheet (openpyxl) + Pillow-drawn product photos
  loader.py         xlsx -> RawRow (keeps the Excel row number) -> Product
  validate.py       row-numbered validation issues + text report
  copywriter.py     CopyWriter interface: TemplateCopyWriter (default), AnthropicCopyWriter
                    (optional, injected client); generate_copy() runs the fact check and falls back
  factcheck.py      FACTS ONLY checker: numbers, materials, claims and superlatives must appear in the row
  outputs/
    pdf_catalogue.py  reportlab: cover, category sections, photo cards
    web.py            static HTML; cards are rendered on the server side, plus embedded JSON data
    sharecards.py     wa.me URL builder + Pillow/qrcode PNG cards (URL also stored in PNG metadata)
    pricelists.py     per-tier xlsx (Arial, formula discount column) + PDF table
  web_assets/       styles.css, app.js (search/filter; makes no network requests)
  publishing.py     build into drafts/, manifest + content hash, approve, publish, list
```

Build folder layout: `catalogue.pdf`, `web/`, `share-cards/`, `price-lists/`, `source/products.xlsx`,
`validation-report.txt`, `copy-report.json`, `manifest.json`, and `approval.json` once approved.
The content hash is a SHA-256 over the sorted `path<TAB>sha256` lines of every file except
`manifest.json` and `approval.json`.

The LLM writer sends only that product's sheet fields, with an instruction to use those facts
only. It calls the Anthropic Messages API (`claude-opus-5-5`, low effort, server-side refusal
fallback). Any error or refusal falls back to the template, and the fact checker still runs on
everything the writer returns.

## Languages and native review

All output is currently in English. Every Telugu, Hindi or Tamil string must be listed in
[NATIVE_REVIEW.md](NATIVE_REVIEW.md) with the status "needs native-speaker review". There are
**0 such strings** today.

## Testing

See [TESTING.md](TESTING.md). Run the tests with `.venv\Scripts\python -m pytest`.
