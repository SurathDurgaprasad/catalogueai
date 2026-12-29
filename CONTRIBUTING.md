# Contributing to CatalogueAI

Thank you for helping. Small, focused changes are easiest to review.

1. Open an issue first for anything bigger than a small fix, so we can agree on the approach.
2. Fork, create a branch, and set up as in the README (`python3 -m venv .venv`,
   `.venv/bin/pip install -r requirements.txt -e .`).
3. Run the tests: `.venv/bin/python -m pytest`. They make no network calls; keep it that way and
   use a fake client for anything that talks to Claude.
4. Keep the FACTS ONLY rule: copy may only restate what is in the product's own sheet row. If you
   change `factcheck.py`, change `web_assets/factcheck.js` to match (`tests/test_factcheck_js.py`
   checks that they agree).
5. Never commit API keys, `.env` files, or real phone numbers and email addresses. Sample data
   stays invented (`+91 90000 000XX`, `example.com`).
6. Translations: any Telugu, Hindi or Tamil text goes into [NATIVE_REVIEW.md](NATIVE_REVIEW.md)
   with the status "needs native-speaker review". Reviews by native speakers are very welcome.
7. Open a pull request that says what changed and how you tested it.

By contributing you agree that your contribution is licensed under the MIT licence of this project.
