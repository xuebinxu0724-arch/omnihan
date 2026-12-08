#!/usr/bin/env bash
set -euo pipefail

SERVICE_NAME="${OMNIHAN_SERVICE_NAME:-omnihan}"
REGION="${OMNIHAN_REGION:-us-central1}"
MODEL="${GEMINI_MODEL:-gemini-3.5-flash-lite}"

if [[ -z "${GEMINI_API_KEY:-}" ]]; then
  echo "ERROR: 请先设置环境变量 GEMINI_API_KEY"
  echo "示例: export GEMINI_API_KEY=你的密钥"
  exit 1
fi

PROJECT_ID="$(gcloud config get-value project 2>/dev/null || true)"
if [[ -z "${PROJECT_ID}" || "${PROJECT_ID}" == "(unset)" ]]; then
  echo "ERROR: 未设置默认 GCP 项目，请先执行: gcloud config set project 你的PROJECT_ID"
  exit 1
fi

ENV_VARS="GEMINI_API_KEY=${GEMINI_API_KEY},GEMINI_MODEL=${MODEL}"
if [[ -n "${OMNIHAN_ACCESS_CODE:-}" ]]; then
  ENV_VARS="${ENV_VARS},OMNIHAN_ACCESS_CODE=${OMNIHAN_ACCESS_CODE}"
else
  echo "提示: 未设置 OMNIHAN_ACCESS_CODE，部署后网页将公开访问。建议设置访问口令保护你的 Gemini API 额度。"
fi

echo "==> 启用所需的 Google Cloud API (Cloud Run / Cloud Build / Compute)..."
gcloud services enable \
  run.googleapis.com \
  cloudbuild.googleapis.com \
  artifactregistry.googleapis.com \
  compute.googleapis.com \
  --quiet

PROJECT_NUMBER="$(gcloud projects describe "${PROJECT_ID}" --format='value(projectNumber)')"
DEFAULT_SA="${PROJECT_NUMBER}-compute@developer.gserviceaccount.com"

echo "==> 为默认构建服务账号 (${DEFAULT_SA}) 补齐 Cloud Build 权限..."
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

echo "==> 等待 IAM 权限生效 (15s)..."
sleep 15

echo "==> 正在构建并部署 ${SERVICE_NAME} 到 Google Cloud Run (${REGION})..."
echo "    (首次构建会自动在云端下载 10 万字开源字库并编译字典，约需 2-3 分钟)"
gcloud run deploy "${SERVICE_NAME}" \
  --source . \
  --region "${REGION}" \
  --platform managed \
  --allow-unauthenticated \
  --memory 1Gi \
  --cpu 1 \
  --min-instances 0 \
  --max-instances 3 \
  --timeout 120 \
  --set-env-vars "${ENV_VARS}"
