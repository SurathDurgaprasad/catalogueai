# Hosting CatalogueAI for free

Nothing here needs a card or a paid plan. Two parts, each optional:

| Part | Where | What it is |
|---|---|---|
| Demo page | GitHub Pages | `demo/` built into a static page: the sample PDF, cards, price lists, the facts check and the sample catalogue |
| Web app (upload, build, approve, publish) | A Hugging Face Space, Docker SDK, free CPU basic | The same engine as the CLI, in public demo mode |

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
and the page calls no server at all. To turn it on, deploy the Space (below) and add a repository
variable (Settings > Secrets and variables > Actions > Variables):

- `CATALOGUEAI_API_BASE` = `https://YOUR-USER-YOUR-SPACE.hf.space`

The workflow then writes that address into `config.js`. Visitors paste their own Claude key in the
"Your Claude key" dialog; the page sends one product row to `POST /api/copy` with the key in the
`X-Anthropic-Key` header. The server allows browser calls from `https://surathdurgaprasad.github.io`
and from `localhost`; add other origins with `CATALOGUEAI_CORS_ORIGINS`.

## 2. Web app on a Hugging Face Space

The Space is built from the root `Dockerfile`: Python 3.12, listens on `${PORT:-7860}`, runs as
uid 1000, no secrets inside. `hf-space/README.md` holds the Space settings (`sdk: docker`,
`app_port: 7860`, `license: mit`).

1. On huggingface.co, create a new Space: SDK **Docker**, blank template, hardware **CPU basic**
   (free), public.
2. Create an access token with write access to that Space (Settings > Access Tokens).
3. In this GitHub repository add:
   - secret `HF_TOKEN`: the token;
   - variable `HF_SPACE`: `your-user/your-space-name`.
4. Actions > `deploy-hf-space` > Run workflow. It copies the repository, puts
   `hf-space/README.md` in place of `README.md`, adds `ENV CATALOGUEAI_PUBLIC_DEMO=1` to the
   Dockerfile, and pushes to the Space. Without the secret or the variable it stops with a notice
   and pushes nothing.

What the public demo mode does (`CATALOGUEAI_PUBLIC_DEMO=1`):

- No login. Each browser gets its own private workspace, found by a random cookie, created on its
  first form post. Other visitors can't see it, not even its `/c/` catalogue.
- Workspaces are deleted 2 hours after their last use (`CATALOGUEAI_DEMO_TTL_HOURS`). At most 200 at
  once (`CATALOGUEAI_DEMO_MAX_SESSIONS`); uploads up to 20 MB (`CATALOGUEAI_DEMO_MAX_UPLOAD_MB`).
- Form posts must come from the app's own page, and are rate limited per visitor.
- AI descriptions only with the visitor's own key. The server's `ANTHROPIC_API_KEY` is never used,
  even with `USE_SERVER_KEY=1`, so the demo can't spend your money. Don't add an Anthropic key to
  the Space's secrets.
- The app can be shown in the Space page's frame on huggingface.co.

Free Space hardware keeps no files across restarts, which suits a demo. For a shop's real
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
Pages workflow nor the Space deploy has run yet. Build and run the image once before relying on it:
`docker build -t catalogueai . && docker run --rm -p 7860:7860 -e CATALOGUEAI_PUBLIC_DEMO=1 catalogueai`.
