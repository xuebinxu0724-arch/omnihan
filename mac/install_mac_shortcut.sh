#!/usr/bin/env bash
set -euo pipefail

RAW_BASE="${OMNIHAN_RAW_BASE:-https://raw.githubusercontent.com/xuebinxu0724-arch/omnihan/main}"
BIN_DIR="$HOME/.local/bin"
BIN_PATH="$BIN_DIR/omnihan-snap"
ENV_FILE="$HOME/.omnihan.env"
SERVICE_NAME="万字识截屏识字"
WORKFLOW_DIR="$HOME/Library/Services/${SERVICE_NAME}.workflow"

mkdir -p "$BIN_DIR"

SCRIPT_DIR=""
if [[ -n "${BASH_SOURCE[0]:-}" && -f "${BASH_SOURCE[0]:-}" ]]; then
  SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
fi

if [[ -n "$SCRIPT_DIR" && -f "$SCRIPT_DIR/omnihan-snap" ]]; then
  echo "==> 从本地仓库安装 omnihan-snap 到 $BIN_PATH ..."
  cp "$SCRIPT_DIR/omnihan-snap" "$BIN_PATH"
else
  echo "==> 从 GitHub 下载 omnihan-snap 到 $BIN_PATH ..."
  curl -fsSL "${RAW_BASE}/mac/omnihan-snap" -o "$BIN_PATH"
fi
chmod 755 "$BIN_PATH"

DEFAULT_URL="${OMNIHAN_URL:-https://omnihan-958324863992.us-central1.run.app}"
ACCESS_CODE="${OMNIHAN_ACCESS_CODE:-}"

if [[ -n "$ACCESS_CODE" || ! -f "$ENV_FILE" ]]; then
  if [[ -z "$ACCESS_CODE" && -r /dev/tty ]]; then
    read -r -p "请输入万字识访问口令（无口令请直接回车）: " ACCESS_CODE < /dev/tty || true
  fi
  umask 077
  cat > "$ENV_FILE" <<EOF
OMNIHAN_URL="${DEFAULT_URL}"
OMNIHAN_ACCESS_CODE="${ACCESS_CODE}"
OMNIHAN_ENGINE="${OMNIHAN_ENGINE:-hybrid}"
OMNIHAN_MODE="${OMNIHAN_MODE:-general}"
EOF
  chmod 600 "$ENV_FILE"
  echo "==> 已写入配置文件 $ENV_FILE (权限 600)"
else
  echo "==> 保留现有配置文件 $ENV_FILE"
fi

if [[ "$(uname -s)" == "Darwin" ]]; then
  echo "==> 生成 macOS 全局快速操作：${WORKFLOW_DIR}"
  rm -rf "$WORKFLOW_DIR"
  mkdir -p "$WORKFLOW_DIR/Contents"

  cat > "$WORKFLOW_DIR/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
	<key>NSServices</key>
	<array>
		<dict>
			<key>NSBackgroundColorName</key>
			<string>background</string>
			<key>NSIconName</key>
			<string>NSActionTemplate</string>
			<key>NSMenuItem</key>
			<dict>
				<key>default</key>
				<string>万字识截屏识字</string>
			</dict>
			<key>NSMessage</key>
			<string>runWorkflowAsService</string>
		</dict>
	</array>
</dict>
</plist>
PLIST

  cat > "$WORKFLOW_DIR/Contents/document.wflow" <<'WFLOW'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
	<key>AMApplicationBuild</key>
	<string>523</string>
	<key>AMApplicationVersion</key>
	<string>2.10</string>
	<key>AMDocumentVersion</key>
	<string>2</string>
	<key>actions</key>
	<array>
		<dict>
			<key>action</key>
			<dict>
				<key>AMAccepts</key>
				<dict>
					<key>Container</key>
					<string>List</string>
					<key>Optional</key>
					<true/>
					<key>Types</key>
					<array>
						<string>com.apple.cocoa.string</string>
					</array>
				</dict>
				<key>AMActionVersion</key>
				<string>2.0.3</string>
				<key>AMApplication</key>
				<array>
					<string>Automator</string>
				</array>
				<key>AMParameterProperties</key>
				<dict>
					<key>COMMAND_STRING</key>
					<dict/>
					<key>CheckedForUserDefaultShell</key>
					<dict/>
					<key>inputMethod</key>
					<dict/>
					<key>shell</key>
					<dict/>
					<key>source</key>
					<dict/>
				</dict>
				<key>AMProvides</key>
				<dict>
					<key>Container</key>
					<string>List</string>
					<key>Types</key>
					<array>
						<string>com.apple.cocoa.string</string>
					</array>
				</dict>
				<key>ActionBundlePath</key>
				<string>/System/Library/Automator/Run Shell Script.action</string>
				<key>ActionName</key>
				<string>Run Shell Script</string>
				<key>ActionParameters</key>
				<dict>
					<key>COMMAND_STRING</key>
					<string>export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
"$HOME/.local/bin/omnihan-snap"</string>
					<key>CheckedForUserDefaultShell</key>
					<true/>
					<key>inputMethod</key>
					<integer>0</integer>
					<key>shell</key>
					<string>/bin/zsh</string>
					<key>source</key>
					<string></string>
				</dict>
				<key>BundleIdentifier</key>
				<string>com.apple.RunShellScript</string>
				<key>CFBundleVersion</key>
				<string>2.0.3</string>
				<key>CanShowSelectedItemsWhenRun</key>
				<false/>
				<key>CanShowWhenRun</key>
				<true/>
				<key>Category</key>
				<array>
					<string>AMCategoryUtilities</string>
				</array>
				<key>Class Name</key>
				<string>RunShellScriptAction</string>
				<key>InputUUID</key>
				<string>8C1A4B2E-9F60-4C8A-A9A1-100000000001</string>
				<key>Keywords</key>
				<array>
					<string>Shell</string>
					<string>Script</string>
				</array>
				<key>OutputUUID</key>
				<string>8C1A4B2E-9F60-4C8A-A9A1-100000000002</string>
				<key>UUID</key>
				<string>8C1A4B2E-9F60-4C8A-A9A1-100000000003</string>
				<key>UnlocalizedApplications</key>
				<array>
					<string>Automator</string>
				</array>
				<key>arguments</key>
				<dict>
					<key>0</key>
					<dict>
						<key>default value</key>
						<integer>0</integer>
						<key>name</key>
						<string>inputMethod</string>
						<key>required</key>
						<string>0</string>
						<key>type</key>
						<string>0</string>
						<key>uuid</key>
						<string>0</string>
					</dict>
					<key>1</key>
					<dict>
						<key>default value</key>
						<string></string>
						<key>name</key>
						<string>source</string>
						<key>required</key>
						<string>0</string>
						<key>type</key>
						<string>0</string>
						<key>uuid</key>
						<string>1</string>
					</dict>
					<key>2</key>
					<dict>
						<key>default value</key>
						<false/>
						<key>name</key>
						<string>CheckedForUserDefaultShell</string>
						<key>required</key>
						<string>0</string>
						<key>type</key>
						<string>0</string>
						<key>uuid</key>
						<string>2</string>
					</dict>
					<key>3</key>
					<dict>
						<key>default value</key>
						<string></string>
						<key>name</key>
						<string>COMMAND_STRING</string>
						<key>required</key>
						<string>0</string>
						<key>type</key>
						<string>0</string>
						<key>uuid</key>
					<string>3</string>
					</dict>
					<key>4</key>
					<dict>
						<key>default value</key>
						<string>/bin/sh</string>
						<key>name</key>
						<string>shell</string>
						<key>required</key>
						<string>0</string>
						<key>type</key>
						<string>0</string>
						<key>uuid</key>
						<string>4</string>
					</dict>
				</dict>
				<key>isViewVisible</key>
				<integer>1</integer>
				<key>location</key>
				<string>309.000000:253.000000</string>
				<key>nibPath</key>
				<string>/System/Library/Automator/Run Shell Script.action/Contents/Resources/Base.lproj/main.nib</string>
			</dict>
			<key>isViewVisible</key>
			<integer>1</integer>
		</dict>
	</array>
	<key>connectors</key>
	<dict/>
	<key>workflowMetaData</key>
	<dict>
		<key>applicationBundleIDsByPath</key>
		<dict/>
		<key>applicationPaths</key>
		<array/>
		<key>inputTypeIdentifier</key>
		<string>com.apple.Automator.nothing</string>
		<key>outputTypeIdentifier</key>
		<string>com.apple.Automator.nothing</string>
		<key>presentationMode</key>
		<integer>11</integer>
		<key>processesInput</key>
		<false/>
		<key>serviceInputTypeIdentifier</key>
		<string>com.apple.Automator.nothing</string>
		<key>serviceOutputTypeIdentifier</key>
		<string>com.apple.Automator.nothing</string>
		<key>serviceProcessesInput</key>
		<false/>
		<key>systemImageName</key>
		<string>NSActionTemplate</string>
		<key>useAutomaticInputType</key>
		<false/>
		<key>workflowTypeIdentifier</key>
		<string>com.apple.Automator.servicesMenu</string>
	</dict>
</dict>
</plist>
WFLOW

  /System/Library/CoreServices/pbs -flush 2>/dev/null || true
fi

echo ""
echo "==> 正在测试云端万字识连通性..."
"$BIN_PATH" --health || true

echo ""
echo "=========================================================="
echo "安装完成！（零本地字库，仅占用约 12 KB）"
echo "1. 绑定全局快捷键："
echo "   打开「系统设置 → 键盘 → 键盘快捷键 → 服务 → 通用」"
echo "   找到「万字识截屏识字」，点击右侧「添加快捷键」（推荐 ⌥⌘O）"
echo "2. 终端随时直连用法："
echo "   omnihan-snap                交互截屏并识字"
echo "   omnihan-snap --calligraphy  书法/碑帖模式截屏"
echo "   omnihan-snap --offline      纯离线 0-API 引擎"
echo "   omnihan-snap --clipboard    识别剪贴板里的图片"
echo "=========================================================="
