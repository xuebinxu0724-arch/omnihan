#!/usr/bin/env bash
set -euo pipefail

SERVICE_NAME="${OMNIHAN_SERVICE_NAME:-omnihan}"
REGION="${OMNIHAN_REGION:-us-central1}"
MODEL="${GEMINI_MODEL:-gemini-2.5-flash}"

if [[ -z "${GEMINI_API_KEY:-}" ]]; then
  echo "ERROR: 请先设置环境变量 GEMINI_API_KEY"
  echo "示例: export GEMINI_API_KEY=你的密钥"
  exit 1
fi

ENV_VARS="GEMINI_API_KEY=${GEMINI_API_KEY},GEMINI_MODEL=${MODEL}"
if [[ -n "${OMNIHAN_ACCESS_CODE:-}" ]]; then
  ENV_VARS="${ENV_VARS},OMNIHAN_ACCESS_CODE=${OMNIHAN_ACCESS_CODE}"
else
  echo "提示: 未设置 OMNIHAN_ACCESS_CODE，部署后网页将公开访问。建议设置访问口令保护你的 Gemini API 额度。"
fi

echo "==> 启用所需的 Google Cloud API (Cloud Run & Cloud Build)..."
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com --quiet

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
