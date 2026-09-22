#!/usr/bin/env bash
# Build MedGemma into an image and deploy it to Cloud Run GPU.
#
#   PROJECT=your-project-id deploy/medgemma/deploy.sh
#
# The service is private (IAM only) and capped at one L4 instance that scales
# to zero, so spend is bounded at roughly $1.16/hour while in use and nothing
# when idle. Idle instances linger up to ~15 minutes before shutting down,
# and that time is billed.
#
# Reach it through an authenticated local proxy rather than a public URL:
#
#   gcloud run services proxy sihha-medgemma --region us-central1 --port 8081
#   SIHHA_LLM_ENDPOINT=http://localhost:8081/v1 SIHHA_LLM_MODEL=sihha-medgemma ...
set -euo pipefail

: "${PROJECT:?set PROJECT to your GCP project id}"
REGION="${REGION:-us-central1}"
IMAGE="$REGION-docker.pkg.dev/$PROJECT/sihha/medgemma:1.5-4b-q8"
HERE="$(cd "$(dirname "$0")" && pwd)"

gcloud services enable run.googleapis.com cloudbuild.googleapis.com \
    artifactregistry.googleapis.com --project "$PROJECT"

gcloud artifacts repositories describe sihha --location "$REGION" --project "$PROJECT" \
    >/dev/null 2>&1 \
  || gcloud artifacts repositories create sihha --repository-format docker \
       --location "$REGION" --project "$PROJECT"

# Built in Cloud Build, not locally: pulling and pushing 5 GB is faster from
# inside Google's network than over a home connection.
gcloud builds submit "$HERE" --tag "$IMAGE" --project "$PROJECT" --timeout 3600

gcloud run deploy sihha-medgemma \
    --image "$IMAGE" --project "$PROJECT" --region "$REGION" \
    --gpu 1 --gpu-type nvidia-l4 --no-gpu-zonal-redundancy \
    --cpu 4 --memory 16Gi --no-cpu-throttling \
    --min-instances 0 --max-instances 1 --concurrency 4 --timeout 900 \
    --no-allow-unauthenticated
