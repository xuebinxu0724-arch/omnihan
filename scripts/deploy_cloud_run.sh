#!/usr/bin/env bash
set -euo pipefail

SERVICE_NAME="${OMNIHAN_SERVICE_NAME:-omnihan}"
REGION="${OMNIHAN_REGION:-us-central1}"
MODEL="${GEMINI_MODEL:-gemini-3.5-flash-lite}"

PROJECT_ID="$(gcloud config get-value project 2>/dev/null || true)"
if [[ -z "${PROJECT_ID}" || "${PROJECT_ID}" == "(unset)" ]]; then
  echo "ERROR: 未设置默认 GCP 项目，请先执行: gcloud config set project 你的PROJECT_ID"
  exit 1
fi

SERVICE_EXISTS="false"
if gcloud run services describe "${SERVICE_NAME}" --region "${REGION}" >/dev/null 2>&1; then
  SERVICE_EXISTS="true"
fi

ENV_ARGS=()
if [[ "${SERVICE_EXISTS}" == "true" && "${FORCE_UPDATE_ENV:-0}" != "1" ]]; then
  echo "==> 检测到线上服务 ${SERVICE_NAME} 已存在，将保留现有云端 GEMINI_API_KEY / 模型 / 口令配置进行无缝升级..."
elif [[ -n "${GEMINI_API_KEY:-}" ]]; then
  ENV_VARS="GEMINI_API_KEY=${GEMINI_API_KEY},GEMINI_MODEL=${MODEL}"
  if [[ -n "${OMNIHAN_ACCESS_CODE:-}" ]]; then
    ENV_VARS="${ENV_VARS},OMNIHAN_ACCESS_CODE=${OMNIHAN_ACCESS_CODE}"
  fi
  ENV_ARGS=(--update-env-vars "${ENV_VARS}")
else
  echo "ERROR: 首次部署请先设置环境变量 GEMINI_API_KEY"
  echo "示例: export GEMINI_API_KEY=你的密钥"
  exit 1
fi

if [[ "${SERVICE_EXISTS}" == "false" || "${FORCE_SETUP_IAM:-0}" == "1" ]]; then
  echo "==> 启用所需的 Google Cloud API (Cloud Run / Cloud Build / Compute)..."
  gcloud services enable \
    run.googleapis.com \
    cloudbuild.googleapis.com \
    artifactregistry.googleapis.com \
    compute.googleapis.com \
    --quiet

  PROJECT_NUMBER="$(gcloud projects describe "${PROJECT_ID}" --format='value(projectNumber)')"
  DEFAULT_SA="${PROJECT_NUMBER}-compute@developer.gserviceaccount.com"

  echo "==> 确保默认构建服务账号 (${DEFAULT_SA}) 具备 Cloud Build 权限..."
  for ROLE in \
    roles/cloudbuild.builds.builder \
    roles/serviceusage.serviceUsageConsumer \
    roles/artifactregistry.writer \
    roles/storage.objectAdmin \
    roles/logging.logWriter; do
    gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
      --member="serviceAccount:${DEFAULT_SA}" \
      --role="${ROLE}" \
      --condition=None \
      --quiet >/dev/null
  done

  if [[ "${SERVICE_EXISTS}" == "false" ]]; then
    echo "==> 等待首次 IAM 权限生效 (15s)..."
    sleep 15
  fi
fi

echo "==> 正在构建并部署 ${SERVICE_NAME} 到 Google Cloud Run (${REGION}, 2Gi RAM / 1 vCPU)..."
gcloud run deploy "${SERVICE_NAME}" \
  --source . \
  --region "${REGION}" \
  --platform managed \
  --allow-unauthenticated \
  --memory 2Gi \
  --cpu 1 \
  --min-instances 0 \
  --max-instances 3 \
  --timeout 180 \
  "${ENV_ARGS[@]}"
