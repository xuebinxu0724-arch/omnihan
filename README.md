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
- **汉字七体演变对照（甲骨 → 金文 → 篆 → 隶 → 楷 → 行 → 草）**
  - 集成 7 套开源古文字与书法字库：**镜原甲骨 Oracular**（SIL OFL，1,959 商代甲骨）、**敬峰中山王篆 JFZSKSealScript**（SIL OFL，3,014 战国金文）、**说文小篆**（开元小篆 OFL + 數位發展部 CNS11643 全字庫 OGDL，11,000+ 小篆）、**古隶 UnYetgul**（GPL）、**钟齐马善政毛笔楷书 / 霞鹜文楷**（OFL）、**钟齐志莽行书**（OFL）、**钟齐流江毛草**（OFL）。
  - 基于真实字库 `cmap` 智能简繁互映（不拿现代黑体冒充缺字），点击任意书体可在大米字格中高清放大赏析。
- **动态笔顺动画 + 描红临摹 + 普通话/粤语朗读**
  - 内置 `Make Me a Hanzi` 9,574 字标准矢量笔顺，一键播放动态笔画动画或直接在米字格上描红临摹；支持浏览器原生普通话/粤语朗读。
- **古籍竖排还原 + 句读标点 + 白话译文**
  - 新增「古籍竖排 · 句读译文」识别模式与一键「古文句读 · 译文」，支持从右至左竖排自动还原、宣纸竖排/横排切换、通假典故简注及点字即查。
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

## 一键部署到阿里云中国香港轻量服务器（国内免梯子直连 + 自动 HTTPS）

适合自己与朋友直接打开使用（免 ICP 备案，继续免费使用 Gemini，自带 Caddy 自动 HTTPS 与单 IP 防刷限流）：

1. 购买阿里云 **中国香港** 轻量应用服务器（建议 2 核 2G 起，系统选 Ubuntu 24.04），防火墙放行 `80` 和 `443` 端口；
2. 将域名 A 记录解析到服务器公网 IP；
3. SSH 登录后一行命令全自动安装（自动配 2GB Swap + Docker + Caddy 自动 HTTPS）：

```bash
curl -fsSL https://raw.githubusercontent.com/xuebinxu0724-arch/omnihan/main/deploy/aliyun/install_hk_server.sh | sudo OMNIHAN_DOMAIN="你的域名" GEMINI_API_KEY="你的Gemini密钥" OMNIHAN_ACCESS_CODE="你自定义的口令" bash
```

后续一键升级：
```bash
sudo bash /opt/omnihan/deploy/aliyun/upgrade_hk_server.sh
```

---

## Mac 全局截屏直连云端（零本地字库，约 12 KB）

无需克隆仓库，直接在 Mac 终端一键安装 `omnihan-snap` 命令与原生「快速操作」服务：

```bash
curl -fsSL https://raw.githubusercontent.com/xuebinxu0724-arch/omnihan/main/mac/install_mac_shortcut.sh | OMNIHAN_URL="你的CloudRun地址" OMNIHAN_ACCESS_CODE="你的口令" bash
```

安装完成后，在 **系统设置 → 键盘 → 键盘快捷键 → 服务 → 通用** 中给「万字识截屏识字」绑定任意全局快捷键（如 `⌥⌘O`）：
- 按快捷键框选屏幕任意生僻字 / 书法 / 碑帖，自动直连云端识别并将结果复制到剪贴板；
- 弹出系统原生字卡（读音 / 码位 / 笔画 / 中文释义 / 候选字），点「打开完整字卡」直跳网页版七体演变页；
- 自动探测本机代理状态（开启代理自动走代理，关闭代理自动直连），临时截图用完即删。

---

## 路线图

- **Phase 1 & 1.5（已完成）**：10 万字全字库资产包 + 102,999 字 Unihan/IDS/说文中文词典 + Gemini 多模态识字 + 手机拍照与生僻字收藏本 + Cloud Run 生产部署。
- **Phase 2（已完成）**：10 万字形视觉向量检索库 + RapidOCR 整页自动切框 + 极速/Pro/纯离线三引擎切换 + `503` 自动重试。
- **Phase 3（已完成）**：✅ 书法演变对照 + ✅ Mac 全局截屏直连快捷键 + ✅ PWA 手机原生 App 化。
- **Phase 4（已完成）**：✅ **甲骨/金文升级七体演变 + 9,574 字动态笔顺与描红 + 语音朗读** + ✅ **古籍竖排句读与白话翻译** + ✅ **每日一字 API 与高清七体图（联动小米电视 AI 大屏）**。
