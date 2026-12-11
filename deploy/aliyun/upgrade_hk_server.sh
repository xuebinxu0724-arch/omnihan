#!/usr/bin/env bash
set -euo pipefail

APP_DIR="${OMNIHAN_APP_DIR:-/opt/omnihan}"
cd "${APP_DIR}"
echo "==> 拉取万字识最新代码..."
git pull --ff-only

echo "==> 重建镜像并无缝重启（自动保留现有 .env 配置与 HTTPS 证书）..."
cd "${APP_DIR}/deploy/aliyun"
docker compose up -d --build
docker image prune -f >/dev/null 2>&1 || true

echo "==> 校验本地健康状态..."
sleep 3
curl -fsS http://127.0.0.1:8080/api/health && echo ""
echo "==> 升级完成！"
