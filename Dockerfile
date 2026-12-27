# CatalogueAI web app. Settings come from the environment (see DEPLOY.md).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    CATALOGUEAI_DATA=/data PORT=8080

# DejaVu provides the ₹ sign for PDFs and cards
RUN apt-get update \
 && apt-get install -y --no-install-recommends fonts-dejavu-core \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir openpyxl Pillow reportlab qrcode

COPY catalogueai ./catalogueai
RUN useradd --uid 10001 --create-home app && mkdir -p /data && chown app /data
USER app

EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request,os;urllib.request.urlopen(f'http://127.0.0.1:{os.environ[\"PORT\"]}/healthz')"
CMD ["python", "-m", "catalogueai", "serve-cloud"]
