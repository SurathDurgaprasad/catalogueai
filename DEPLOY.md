# Hosting CatalogueAI for free

Nothing here needs a card or a paid plan. Two parts, each optional:

| Part | Where | What it is |
|---|---|---|
| Demo page | GitHub Pages | `demo/` built into a static page: the sample PDF, cards, price lists, the facts check and the sample catalogue |
| Web app (upload, build, approve, publish) | A free Render web service (Docker, `render.yaml`) | The same engine as the CLI, in public demo mode |

You can also run the web app on your own computer (`catalogueai serve`) or on any Docker host.

## 1. Demo page on GitHub Pages

The workflow `.github/workflows/pages.yml` installs the package on a clean runner, runs
`python demo/build_demo.py _site` (a fresh sample build, with `pdftoppm` for the PDF page pictures)
and deploys `_site`. All paths are relative, so it works under `/catalogueai/`.

1. Make the repository public. The deploy job is skipped while it is private.
2. Settings > Pages > Build and deployment > Source: **GitHub Actions**.
3. Push to `main`, or run the `pages` workflow from the Actions tab.

The page is then at `https://surathdurgaprasad.github.io/catalogueai/`.

By default the page is in **template mode**: "Write with Claude" explains that no server is set,
and the page calls no server at all. To turn it on, deploy the Render service (below) and add a repository
variable (Settings > Secrets and variables > Actions > Variables):

- `CATALOGUEAI_API_BASE` = `https://catalogueai.onrender.com` (your service's address, no slash at the end)

Then run the `pages` workflow again (Actions > pages > Run workflow). It writes that address into `config.js`. Visitors paste their own Claude key in the
"Your Claude key" dialog; the page sends one product row to `POST /api/copy` with the key in the
`X-Anthropic-Key` header. The server allows browser calls from `https://surathdurgaprasad.github.io`
and from `localhost`; add other origins with `CATALOGUEAI_CORS_ORIGINS`.

## 2. Web app on Render (free, no card)

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/SurathDurgaprasad/catalogueai)

The service is built from the root `Dockerfile`: Python 3.12, listens on `$PORT` (Render sets it,
usually 10000; 7860 when unset), runs as a non-root user (uid 1000), no secrets inside.
`render.yaml` (a Render Blueprint) describes one free web service: `runtime: docker`, `plan: free`,
health check `/healthz`, a new deploy on every push to `main`, and two settings:
`CATALOGUEAI_PUBLIC_DEMO=1` and `USE_SERVER_KEY=0`.

1. Sign up at render.com with your GitHub account. No card is asked for.
2. Press the button above, or in the Render dashboard choose New > Blueprint.
3. Pick this repository (`SurathDurgaprasad/catalogueai`) and press Apply.
4. When the deploy is live, open `https://catalogueai.onrender.com/healthz` (Render shows the exact
   address on the service page); it answers `ok`.
5. Point the demo page at it: set the `CATALOGUEAI_API_BASE` variable as in part 1 and run the
   `pages` workflow again.

The free plan's limits, in plain words:

- 750 free instance hours a month per Render workspace, shared by all your free services. A
  sleeping service uses none.
- After 15 minutes with no visits the service sleeps. The next visit wakes it, which takes about a
  minute, so the first "Write with Claude" after a quiet spell is slow.
- No disk is kept: files are lost on every restart, redeploy or sleep. Demo workspaces are
  temporary anyway.
- 512 MB of memory and 0.1 CPU, so big uploads and builds are slow.
- With no payment method on the account, Render suspends free services when the hours run out
  instead of charging. **Don't add a payment method if you want it to stay free.**

What the public demo mode does (`CATALOGUEAI_PUBLIC_DEMO=1`):

- No login. Each browser gets its own private workspace, found by a random cookie, created on its
  first form post. Other visitors can't see it, not even its `/c/` catalogue.
- Workspaces are deleted 2 hours after their last use (`CATALOGUEAI_DEMO_TTL_HOURS`). At most 200 at
  once (`CATALOGUEAI_DEMO_MAX_SESSIONS`); uploads up to 20 MB (`CATALOGUEAI_DEMO_MAX_UPLOAD_MB`).
- Form posts must come from the app's own page, and are rate limited per visitor.
- AI descriptions only with the visitor's own key. The server's `ANTHROPIC_API_KEY` is never used,
  even with `USE_SERVER_KEY=1`, so the demo can't spend your money. Don't add an Anthropic key to
  the Render service's environment.
- The app can't be shown in a frame on another site (`X-Frame-Options: DENY`).

The free Render service keeps no files across restarts, which suits a demo. For a shop's real
catalogue, run it yourself (below).

## 3. Run it yourself

On your own computer, with no login (local only):

```bash
.venv/bin/catalogueai serve --workspace .        # http://127.0.0.1:8765
```

On a server, with a password, in Docker:

```bash
docker build -t catalogueai .
docker run --rm -p 7860:7860 -v catalogueai-data:/data \
  -e CATALOGUEAI_PASSWORD=choose-a-long-password catalogueai
```

Then open http://127.0.0.1:7860/ and sign in as `admin` (or `CATALOGUEAI_USER`). Put it behind
HTTPS before using it over the internet, because the login is HTTP Basic.

Set your own details before the first build (the defaults are placeholders):
`CATALOGUEAI_BUSINESS_NAME`, `CATALOGUEAI_WHATSAPP_NUMBER`, `CATALOGUEAI_CONTACT_EMAIL`.

If you want a private hosted app to use your own key without pasting it in the browser, set
`ANTHROPIC_API_KEY` and `USE_SERVER_KEY=1`. Only logged-in users can then use it.

## Security notes

- Without `CATALOGUEAI_PASSWORD` (and without the demo mode), the app refuses to listen on
  anything but localhost.
- With a password, everything except `/c/`, `/healthz`, `/assets/byok.js` and `/api/copy` needs
  the login. Drafts, dealer price lists, the manifest and the sheet are never served publicly.
- `/api/copy` reads no stored data. It writes one fact-checked description from the product row it
  is sent, with the caller's own key, or the template without one.
- Visitor keys come only in the `X-Anthropic-Key` header, are used for that request and are not
  stored, logged or returned.
- Uploaded zips are flattened to image files only; paths outside the data folder can't be reached.
- Publishing still needs an approved build whose content hash is unchanged, exactly as on the CLI.
- The container runs as a non-root user (uid 1000). Run one instance: the app keeps one writer
  per workspace.

## Not tested here

The container was not built (no Docker in the environment where this was written), and neither the
Pages workflow nor the Render deploy has run yet. Build and run the image once before relying on it:
`docker build -t catalogueai . && docker run --rm -p 7860:7860 -e CATALOGUEAI_PUBLIC_DEMO=1 catalogueai`.
