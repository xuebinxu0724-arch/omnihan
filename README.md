# 万字识（OmniHan）

> **全能汉字识别与 10 万字查字台** — 集「10 万字开源全字库无缺字渲染 + 10 万字形视觉向量检索 + RapidOCR 整页自动切框 + Unihan/IDS/说文离线字典 + Gemini 多模态识字」于一体，支持 **Google Cloud Run 全云端运行**，零本地占用，Mac / 手机 / iPad 浏览器打开即用。

## 当前已实现（Phase 2 全能双引擎版）

- **10 万字形视觉向量检索库（`data/glyph_index.npz`）**
  - 使用开源全字库渲染近 **10 万个 Unicode 汉字**（含楷体辅助原型），提取 144 维多方向笔画梯度 + 网格密度特征。
  - 纯 CPU 毫秒级召回 Top-10 形近字，专治大模型对 Unicode 扩展区 B–I 超生僻字的误判，且支持**完全离线 0 API 消耗识字**。
- **整页自动文字框检测（`RapidOCR` ONNX）**
  - 拍照/上传整页古籍、文档或招牌后，点「自动检测文字框」自动标出每处文字区域（高置信度绿框、疑难区红框），点任意框即可局部精识，并同步给出离线全文供「点字即查」。
- **三档识别引擎自由切换 + 瞬时 `503` 自动重试**
  - **极速双引擎**：`gemini-3.5-flash-lite` + 10 万字形向量并行融合（默认免费极速）
  - **Pro 疑难精识**：`gemini-2.5-pro` + 10 万字形（专攻极难草书/古籍碑帖）
  - **纯离线本地（0 API）**：`RapidOCR` + 10 万字形向量库，无外部 API 费用也能识字
- **102,999 字内置离线字典（`data/omnihan.db`）**
  - 整合 Unicode **Unihan** + **BabelStone IDS** + **18,694 字新华/《说文解字》中文详细释义**。
  - 支持单字、Unicode 码位、拼音、IDS 多偏旁拼字、笔画、中文词义毫秒反查，并支持「我的生僻字本」收藏与导出 Markdown。
- **书法五体演变对照（篆 → 隶 → 楷 → 行 → 草）**
  - 集成 5 套开源书法字库：**说文小篆**（开元小篆 OFL + 數位發展部 CNS11643 全字庫 OGDL，11,000+ 正统小篆）、**古隶 UnYetgul**（GPL）、**钟齐马善政毛笔楷书 / 霞鹜文楷**（OFL）、**钟齐志莽行书**（OFL）、**钟齐流江毛草**（OFL）。
  - 基于真实字库 `cmap` 智能简繁互映（不拿现代黑体冒充缺字），点击任意书体可在大米字格中高清放大赏析。
- **10 万字开源全字库渲染链（零豆腐块 `□`）**
  - `Noto Sans SC` + `Noto Serif SC` + `LXGW WenKai（霞鹜文楷）` + `Plangothic（遍黑体 P1/P2）` + `Jigmo（字雲 1/2/3）`。

---

## 一键部署 / 升级到 Google Cloud Run

在 Google Cloud Shell（https://shell.cloud.google.com/）执行：

**首次部署：**
```bash
gcloud config set project 你的PROJECT_ID && git clone https://github.com/xuebinxu0724-arch/omnihan.git && cd omnihan && export GEMINI_API_KEY="你的免费Key" && export OMNIHAN_ACCESS_CODE="你自定义的口令" && ./scripts/deploy_cloud_run.sh
```

**已部署版本一键无缝升级（自动保留现有云端 Key、模型与口令）：**
```bash
gcloud config set project 你的PROJECT_ID && cd ~/omnihan && git pull && ./scripts/deploy_cloud_run.sh
```

---

## 路线图

- **Phase 1 & 1.5（已完成）**：10 万字全字库资产包 + 102,999 字 Unihan/IDS/说文中文词典 + Gemini 多模态识字 + 手机拍照与生僻字收藏本 + Cloud Run 生产部署。
- **Phase 2（已完成）**：10 万字形视觉向量检索库 + RapidOCR 整页自动切框 + 极速/Pro/纯离线三引擎切换 + `503` 自动重试。
- **Phase 3（进行中）**：✅ **书法五体演变对照（篆/隶/楷/行/草）**；待续：PWA 手机原生 App 化 + Mac 全局截屏快捷键直达。
