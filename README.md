# 万字识（OmniHan）

> **全能汉字识别与 10 万字查字台** — 集「10 万字开源全字库无缺字渲染 + Unihan/IDS 本地离线字典 + Gemini 多模态识字」于一体，覆盖日常截图、拍照、手写、生僻字、古籍碑帖与书法行草。

## 当前已实现（Phase 1）

- **102,999 字本地离线字典（`data/omnihan.db`）**
  - 基于 Unicode 最新官方 **Unihan** 与 **BabelStone IDS** 构建，完整覆盖 CJK 基本区 + 扩展区 A–J + 兼容区。
  - 支持毫秒级离线检索：**单字直查、Unicode 码位（`U+30EDE`）、拼音（`biang`）、多偏旁拼字（如输入 `日月` 出 `明`）、笔画过滤**。
  - 完整字卡：读音（普通话/粤拼）、Unicode 区块、康熙部首与笔画、IDS 拆字部件跳转、简繁与异体字跳转、康熙页码/仓颉码与释义。
- **10 万字开源全字库渲染链（零豆腐块 `□`）**
  - 主力黑/宋/楷：`Noto Sans SC` + `Noto Serif SC` + `LXGW WenKai（霞鹜文楷）`
  - 扩展区 A–I 兜底：`Plangothic（遍黑体 P1/P2）` + `Jigmo（字雲 1/2/3）`
  - 前端支持一键切换 **黑体 / 宋体 / 楷体** 对比浏览。
- **Gemini 多模态识字工作台**
  - 支持 **全局 `Cmd+V` 粘贴截图**、拖拽上传与 **鼠标框选单字局部**。
  - 支持 **仿宣纸米字格手写画板**（撤销、笔粗调节）。
  - 支持 **碑帖黑底白字反色** 与 **对比度增强** 预处理。
  - 内置 4 种场景模式：**日常通用 / 生僻异体 / 古籍碑帖 / 书法行草**，输出 Top-5 候选字卡 + 笔势/语境理由，并联动本地 IDS 拆字表交叉验证。

---

## 快速开始（macOS / Linux）

### 1. 克隆仓库并安装依赖

```zsh
git clone https://github.com/xuebinxu0724-arch/omnihan.git
cd omnihan
uv venv && source .venv/bin/activate
uv pip install -e .
```

### 2. 获取 10 万字全字库与离线字典（任选一种）

- **方式 A：从你的 Google Drive `OmniHan_Assets/` 一键同步（最快，免重新编译）**
  ```zsh
  chmod +x scripts/sync_from_gdrive.sh
  pon && ./scripts/sync_from_gdrive.sh
  ```
- **方式 B：从开源官方直链重新下载并本地构建字典**
  ```zsh
  pon && python3 scripts/fetch_assets.py && python3 scripts/build_dict_db.py
  ```

### 3. 配置 Gemini API Key（可选，不配也可离线查 10 万字）

在 `~/.omnihan.env`（或项目根目录 `.env`）写入：

```env
GEMINI_API_KEY=your_gemini_api_key
GEMINI_MODEL=gemini-2.5-flash
```

### 4. 启动服务

```zsh
pon && omnihan
```

浏览器打开 `http://127.0.0.1:8790` 即可使用。

---

## 路线图

- **Phase 1（已完成）**：全字库资产包 + 102,999 字 Unihan/IDS 离线库 + Gemini 多模态识字 Web 工作台。
- **Phase 2（规划中）**：接入本地 `RapidOCR` 整页切字 + 基于全字库构建 10 万字形向量检索库（`SigLIP + FAISS`），补齐超生僻字视觉召回。
- **Phase 3（规划中）**：macOS `LaunchAgent` 后台自启 + 全局截屏快捷键呼出 + 古籍/书法专项微调。
