#!/usr/bin/env bash
# Deploys CatalogueAI to Google Cloud Run with its data in a Cloud Storage bucket.
#
# Run it yourself, after `gcloud auth login`, from the repository root:
#   PROJECT_ID=your-project BUCKET=your-unique-bucket-name ./deploy/cloudrun.sh
# It stops before each step that creates something and asks you to press Enter.
# Nothing here needs a card number or password in the script; the app password is
# typed into Secret Manager by you (hidden input).
set -euo pipefail

: "${PROJECT_ID:?set PROJECT_ID}"
: "${BUCKET:?set BUCKET (globally unique, e.g. catalogueai-data-yourname)}"
REGION="${REGION:-asia-south1}"          # Mumbai
SERVICE="${SERVICE:-catalogueai}"
SA_NAME="${SA_NAME:-catalogueai-run}"
SA="${SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com"
ALLOWED_ORIGINS="${ALLOWED_ORIGINS:-}"   # e.g. https://catalogue.yourdomain.in when using the Cloudflare proxy

step() { echo; echo "== $1"; read -r -p "Press Enter to run this step (Ctrl+C to stop) "; }

gcloud config set project "$PROJECT_ID"

step "Enable Cloud Run, Cloud Build, Artifact Registry, Secret Manager and Cloud Storage APIs"
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com \
  secretmanager.googleapis.com storage.googleapis.com

step "Create the private data bucket gs://$BUCKET in $REGION"
gcloud storage buckets create "gs://$BUCKET" --location="$REGION" --uniform-bucket-level-access \
  --public-access-prevention || echo "(bucket may already exist)"

step "Create service account $SA and let it use only this bucket and the password secret"
gcloud iam service-accounts create "$SA_NAME" --display-name="CatalogueAI on Cloud Run" || true
gcloud storage buckets add-iam-policy-binding "gs://$BUCKET" --member="serviceAccount:$SA" --role=roles/storage.objectUser

step "Store the app login password in Secret Manager (you type it; it is not shown)"
if ! gcloud secrets describe catalogueai-password >/dev/null 2>&1; then
  read -r -s -p "New CatalogueAI password (16+ characters): " PW; echo
  printf '%s' "$PW" | gcloud secrets create catalogueai-password --data-file=- --replication-policy=automatic
  unset PW
fi
gcloud secrets add-iam-policy-binding catalogueai-password --member="serviceAccount:$SA" \
  --role=roles/secretmanager.secretAccessor

step "Build from source and deploy $SERVICE (one instance, scales to zero when idle)"
gcloud run deploy "$SERVICE" --source . --region "$REGION" \
  --service-account "$SA" --allow-unauthenticated \
  --execution-environment gen2 --cpu 1 --memory 1Gi --concurrency 20 \
  --min-instances 0 --max-instances 1 --timeout 300 \
  --add-volume "name=data,type=cloud-storage,bucket=$BUCKET,mount-options=uid=10001;gid=10001;implicit-dirs" \
  --add-volume-mount volume=data,mount-path=/data \
  --set-env-vars "CATALOGUEAI_DATA=/data,CATALOGUEAI_ALLOWED_ORIGINS=$ALLOWED_ORIGINS" \
  --set-secrets CATALOGUEAI_PASSWORD=catalogueai-password:latest

URL=$(gcloud run services describe "$SERVICE" --region "$REGION" --format='value(status.url)')
echo
echo "Deployed: $URL  (login: admin + your password)"
echo "Public catalogue once published: $URL/c/"
curl -fsS "$URL/healthz" && echo "  <- health check"
