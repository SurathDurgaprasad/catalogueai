# catalogueai web app (hosted mode). Settings come from the environment (see DEPLOY.md).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    CATALOGUEAI_DATA=/data PORT=8080

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
# Runtime dependencies come from pyproject.toml (openpyxl, pillow, reportlab, qrcode).
# Build with --build-arg EXTRAS=llm to include the optional Anthropic copy writer.
ARG EXTRAS=""
RUN pip install --no-cache-dir ".${EXTRAS:+[$EXTRAS]}"

RUN useradd --uid 10001 --create-home app && mkdir -p /data && chown app /data
USER app

EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request,os;urllib.request.urlopen(f'http://127.0.0.1:{os.environ[\"PORT\"]}/healthz')"
CMD ["catalogueai", "serve-cloud"]
