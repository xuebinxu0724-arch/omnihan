#!/usr/bin/env bash
set -euo pipefail

APP_DIR="${OMNIHAN_APP_DIR:-/opt/omnihan}"
REPO_URL="${OMNIHAN_REPO_URL:-https://github.com/xuebinxu0724-arch/omnihan.git}"
DOMAIN="${OMNIHAN_DOMAIN:-}"
GEMINI_KEY="${GEMINI_API_KEY:-}"
GEMINI_MODEL_VAL="${GEMINI_MODEL:-gemini-3.5-flash-lite}"
ACCESS_CODE="${OMNIHAN_ACCESS_CODE:-}"
RATE_MIN="${OMNIHAN_RATE_LIMIT_PER_MIN:-12}"
RATE_DAY="${OMNIHAN_RATE_LIMIT_PER_DAY:-200}"

if [[ "${EUID:-$(id -u)}" -ne 0 ]]; then
  echo "请使用 root 权限运行（例如在命令前加 sudo）"
  exit 1
fi

if [[ -z "${DOMAIN}" ]]; then
  read -r -p "请输入已解析到本机公网 IP 的域名（例如 hanzi.example.com）: " DOMAIN < /dev/tty
fi
if [[ -z "${GEMINI_KEY}" ]]; then
  read -r -p "请输入 GEMINI_API_KEY（免费 AI Studio Key）: " GEMINI_KEY < /dev/tty
fi
if [[ -z "${ACCESS_CODE}" ]]; then
  read -r -p "请输入访问口令（给朋友分享用，留空则不设口令）: " ACCESS_CODE < /dev/tty || true
fi

if [[ -z "${DOMAIN}" || -z "${GEMINI_KEY}" ]]; then
  echo "ERROR: OMNIHAN_DOMAIN 和 GEMINI_API_KEY 不能为空"
  exit 1
fi

# 1. Add 2GB swap on 2GiB lightweight servers so Docker build & RapidOCR never OOM
MEM_MB="$(awk '/MemTotal/ {print int($2/1024)}' /proc/meminfo)"
SWAP_MB="$(awk '/SwapTotal/ {print int($2/1024)}' /proc/meminfo)"
if [[ "${MEM_MB}" -le 2600 && "${SWAP_MB}" -lt 1024 && ! -f /swapfile ]]; then
  echo "==> 检测到内存 ${MEM_MB} MB，自动创建 2GB Swap 防止构建内存不足..."
  fallocate -l 2G /swapfile 2>/dev/null || dd if=/dev/zero of=/swapfile bs=1M count=2048 status=none
  chmod 600 /swapfile
  mkswap /swapfile >/dev/null
  swapon /swapfile
  grep -q '/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

# 2. Install git / curl / Docker if missing
if ! command -v git >/dev/null 2>&1 || ! command -v curl >/dev/null 2>&1; then
  echo "==> 安装基础工具 git / curl..."
  if command -v apt-get >/dev/null 2>&1; then
    apt-get update -y && apt-get install -y git curl ca-certificates
  elif command -v dnf >/dev/null 2>&1; then
    dnf install -y git curl ca-certificates
  elif command -v yum >/dev/null 2>&1; then
    yum install -y git curl ca-certificates
  fi
fi

if ! command -v docker >/dev/null 2>&1; then
  echo "==> 安装 Docker 与 Docker Compose..."
  curl -fsSL https://get.docker.com | sh
  systemctl enable --now docker
fi

# 3. Clone or update OmniHan repository
if [[ -d "${APP_DIR}/.git" ]]; then
  echo "==> 更新已有代码目录 ${APP_DIR}..."
  git -C "${APP_DIR}" pull --ff-only
else
  echo "==> 克隆万字识仓库到 ${APP_DIR}..."
  git clone "${REPO_URL}" "${APP_DIR}"
fi

# 4. Write secure .env file
ENV_FILE="${APP_DIR}/deploy/aliyun/.env"
umask 077
cat > "${ENV_FILE}" <<EOF
OMNIHAN_DOMAIN=${DOMAIN}
GEMINI_API_KEY=${GEMINI_KEY}
GEMINI_MODEL=${GEMINI_MODEL_VAL}
OMNIHAN_ACCESS_CODE=${ACCESS_CODE}
OMNIHAN_RATE_LIMIT_PER_MIN=${RATE_MIN}
OMNIHAN_RATE_LIMIT_PER_DAY=${RATE_DAY}
EOF
chmod 600 "${ENV_FILE}"
echo "==> 已写入配置文件 ${ENV_FILE} (权限 600)"

# 5. Build and launch OmniHan + Caddy auto HTTPS
echo "==> 正在构建 10 万字库镜像并启动万字识 + Caddy 自动 HTTPS（首次约 3~5 分钟）..."
cd "${APP_DIR}/deploy/aliyun"
docker compose up -d --build
docker image prune -f >/dev/null 2>&1 || true

echo "==> 等待服务就绪..."
for _ in $(seq 1 30); do
  if curl -fsS http://127.0.0.1:8080/api/health >/dev/null 2>&1; then
    break
  fi
  sleep 2
done

echo ""
echo "================================================================"
echo "万字识 OmniHan 阿里云香港版部署完成！"
echo "访问地址：https://${DOMAIN}/"
if [[ -n "${ACCESS_CODE}" ]]; then
  echo "访问口令：${ACCESS_CODE}（输入一次 30 天免重复登录）"
fi
echo "防刷限流：单 IP 每分钟 ${RATE_MIN} 次 / 每天 ${RATE_DAY} 次（离线识字与查字不限）"
echo ""
echo "后续一键升级命令："
echo "  sudo bash ${APP_DIR}/deploy/aliyun/upgrade_hk_server.sh"
echo ""
echo "请确认阿里云防火墙已放行 TCP 80 和 TCP 443（以及可选 UDP 443）端口！"
echo "================================================================"
