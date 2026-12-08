#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
REMOTE="${OMNIHAN_GDRIVE_REMOTE:-gdrive:OmniHan_Assets}"

mkdir -p "$ROOT_DIR/data/fonts" "$ROOT_DIR/data/raw"

echo "==> Syncing runtime fonts from $REMOTE/fonts/ ..."
rclone copy "$REMOTE/fonts" "$ROOT_DIR/data/fonts" \
  --include "noto-sans-sc/NotoSansSC-Regular.otf" \
  --include "noto-sans-sc/NotoSansSC-Bold.otf" \
  --include "noto-serif-sc/NotoSerifSC-Regular.otf" \
  --include "lxgw-wenkai/LXGWWenKai-Regular.ttf" \
  --include "plangothic/PlangothicP1-Regular.ttf" \
  --include "plangothic/PlangothicP2-Regular.ttf" \
  --include "jigmo/Jigmo.ttf" \
  --include "jigmo/Jigmo2.ttf" \
  --include "jigmo/Jigmo3.ttf" \
  --disable-http2 --transfers 4 --checkers 8 --progress

echo "==> Syncing prebuilt 100k SQLite dictionary from $REMOTE/dictionaries/ ..."
rclone copy "$REMOTE/dictionaries/omnihan.db" "$ROOT_DIR/data/" \
  --disable-http2 --progress

echo "==> Sync complete! Ready to run OmniHan."
