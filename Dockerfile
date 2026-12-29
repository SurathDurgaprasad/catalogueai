# CatalogueAI web app (upload, check, build, approve, publish).
# Runs as is on a free Hugging Face Space (Docker SDK, CPU basic) or on any Docker host.
# No secrets in this file. At run time set either CATALOGUEAI_PASSWORD (a private app with a
# login) or CATALOGUEAI_PUBLIC_DEMO=1 (a public demo with a private, temporary workspace per
# visitor). Visitors bring their own Claude key; see README.md.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    CATALOGUEAI_DATA=/data

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
# Runtime dependencies come from pyproject.toml (openpyxl, pillow, reportlab, qrcode), plus the
# Anthropic SDK for AI descriptions with the visitor's key. Build with --build-arg EXTRAS= to leave it out.
ARG EXTRAS=llm
RUN pip install --no-cache-dir ".${EXTRAS:+[$EXTRAS]}"

# Hugging Face Spaces run containers as uid 1000.
RUN useradd --uid 1000 --create-home user && mkdir -p /data && chown user /data
USER user

EXPOSE 7860
HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request,os;urllib.request.urlopen('http://127.0.0.1:' + (os.environ.get('PORT') or '7860') + '/healthz')"
CMD ["sh", "-c", "exec env PORT=\"${PORT:-7860}\" catalogueai serve-cloud"]
