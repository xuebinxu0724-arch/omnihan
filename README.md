# 万字识（OmniHan）

> **全能汉字识别与 10 万字查字台** — 集「10 万字开源全字库无缺字渲染 + Unihan/IDS 本地离线字典 + Gemini 多模态识字」于一体，支持**全云端运行（Google Cloud Run）**，零本地空间占用，Mac / 手机 / iPad 浏览器打开即用。

## 当前已实现（Phase 1 + Cloud Run 生产部署）

- **102,999 字内置离线字典（`data/omnihan.db`）**
  - 基于 Unicode 最新官方 **Unihan** 与 **BabelStone IDS** 构建，完整覆盖 CJK 基本区 + 扩展区 A–J + 兼容区。
  - 支持毫秒级检索：**单字直查、Unicode 码位（`U+30EDE`）、拼音（`biang`）、多偏旁拼字（如输入 `日月` 出 `明`）、笔画过滤**。
  - 完整字卡：读音（普通话/粤拼）、Unicode 区块、康熙部首与笔画、IDS 拆字部件跳转、简繁与异体字跳转、康熙页码/仓颉码与释义。
- **10 万字开源全字库渲染链（零豆腐块 `□`）**
  - 主力黑/宋/楷：`Noto Sans SC` + `Noto Serif SC` + `LXGW WenKai（霞鹜文楷）`
  - 扩展区 A–I 兜底：`Plangothic（遍黑体 P1/P2）` + `Jigmo（字雲 1/2/3）`
  - 支持一键切换 **黑体 / 宋体 / 楷体** 对比浏览，浏览器强缓存 30 天。
- **Gemini 多模态识字工作台**
  - 支持 **全局 `Cmd+V` 粘贴截图**、拖拽上传与 **鼠标框选单字局部**。
  - 支持 **仿宣纸米字格手写画板**（撤销、笔粗调节）。
  - 支持 **碑帖黑底白字反色** 与 **对比度增强** 预处理。
  - 内置 4 种场景模式：**日常通用 / 生僻异体 / 古籍碑帖 / 书法行草**，输出 Top-5 候选字卡 + 笔势/语境理由，并联动 IDS 拆字表交叉验证。
- **云端安全保护**：支持配置 `OMNIHAN_ACCESS_CODE` 访问口令（HttpOnly 签名 Cookie，解锁一次 30 天免输），防止公网盗刷你的 Gemini API Key。

---

## 推荐方式：Google Cloud Run 纯云端部署（本机零占用）

最省事的方法是直接在浏览器打开 **Google Cloud Shell**（无需在 Mac 安装 `gcloud` 或 Docker）：

1. 打开 https://shell.cloud.google.com/（确保已选中你的 Google Cloud 项目）
2. 执行以下命令（替换成你自己的 `GEMINI_API_KEY` 和想设的网页解锁口令）：

```bash
git clone https://github.com/xuebinxu0724-arch/omnihan.git && cd omnihan
export GEMINI_API_KEY="你的_GEMINI_API_KEY"
export OMNIHAN_ACCESS_CODE="你自定义的访问口令"
./scripts/deploy_cloud_run.sh
```

首次部署会在云端自动下载 10 万字精简字库并编译 `omnihan.db` 打进容器镜像（约 2–3 分钟）。完成后终端会打印 `Service URL: https://omnihan-xxxx.a.run.app`，在电脑、手机、iPad 浏览器收藏即可随时使用！

> Cloud Run 已配置 `--min-instances 0`，不用时自动缩容到 0，个人用量基本落在 GCP 免费额度内。

---

## 可选方式：本机运行（离线查字）

```zsh
git clone https://github.com/xuebinxu0724-arch/omnihan.git
cd omnihan
uv venv && source .venv/bin/activate
uv pip install -e .
python3 scripts/fetch_assets.py --runtime-only && python3 scripts/build_dict_db.py
omnihan
```

---

## 路线图

- **Phase 1（已完成）**：全字库资产包 + 102,999 字 Unihan/IDS 离线库 + Gemini 多模态识字 Web 工作台 + Google Cloud Run 一键云端部署。
- **Phase 2（规划中）**：接入 `RapidOCR` 整页切字 + 基于全字库构建 10 万字形向量检索库（`SigLIP + FAISS`），补齐超生僻字视觉召回。
- **Phase 3（规划中）**：古籍/书法专项微调与快捷截屏直达。
