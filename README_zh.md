# paperrader

<p align="center"><img src="desktop/build/icon.png" alt="paperrader logo" width="120" /></p>

<p align="center">
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/Python-3.11+-3776AB.svg" alt="Python 3.11+"></a>
  <a href="https://nodejs.org/"><img src="https://img.shields.io/badge/Node.js-22+-339933.svg" alt="Node.js 22+"></a>
  <a href="https://react.dev/"><img src="https://img.shields.io/badge/React-19-61DAFB.svg?logo=react&logoColor=white" alt="React 19"></a>
  <a href="https://www.electronjs.org/"><img src="https://img.shields.io/badge/Electron-45-47848F.svg?logo=electron&logoColor=white" alt="Electron 45"></a>
  <a href="pyproject.toml"><img src="https://img.shields.io/badge/version-0.3.0-blue.svg" alt="Version 0.3.0"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-GPL--3.0--or--later-blue.svg" alt="GPL-3.0-or-later"></a>
</p>

[English](README.md) | [中文](README_zh.md)

`paperrader` 是一套带 Python CLI 和 Electron 桌面预览版的本地科研工作流。它负责调用学术
API、去重与排序，并在本机保存结果；Codex 等 agent 负责设计检索式、筛选、阅读和解读。

这个项目不是托管式科研服务。桌面端与 CLI 共用 Python 检索管线；agent 不编造文献，
也不绕过管线重复实现检索。

## 目录

- [能做什么](#能做什么)
- [快速开始](#快速开始)
- [桌面端](#桌面端)
- [CLI](#cli)
- [可选组件](#可选组件)
- [Agent 工作流](#agent-工作流)
- [数据与集成](#数据与集成)
- [定时话题追踪](#定时话题追踪)
- [配置与文档](#配置与文档)
- [开发](#开发)
- [License](#license)

---

## 能做什么

- 检索 arXiv、OpenAlex、Crossref、Semantic Scholar、Europe PMC、Zenodo 和 DBLP；
  配置 API key 后还可接入 IEEE Xplore 元数据。
- 按 DOI、arXiv ID 和规范化标题去重，并展示评分明细。
- 下载开放获取 PDF；安装可选 PDF 依赖后可抽取全文。
- 在本地保存元数据、报告、PDF 和抽取文本。
- 将文献笔记导出到 Obsidian vault，将文献条目导出到 Zotero。
- 定时追踪已注册话题，通过 arXiv、OpenAlex 和 DBLP 获取新论文。
- 对照返回的元数据核对论文标题或 DOI，无法确认时明确标记，不把漏检当作造假证据。
- 单独查询英文或中文维基百科以了解概念背景，不把百科页面加入论文库或用作引用核验证据。

`paperrader` 只接国外学术源，不检索国内中文文献数据库。

---

## 快速开始

下列命令都在**仓库根目录**执行。两种界面都需要 Python 3.11 或更高版本；桌面预览版
还需要 Node.js 和 pnpm。

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e .            # 需要 PDF 全文抽取时使用 '.[pdf]'
cp .env.example .env
```

Windows PowerShell 下：

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e .
Copy-Item .env.example .env
```

之后选择一种使用方式：

| 界面 | 从这里开始 | 当前可用能力 |
| --- | --- | --- |
| 桌面端 | 先执行 `pnpm --dir desktop install --frozen-lockfile`，再执行 `pnpm --dir desktop dev` | 检索、选择学科与来源、核对引用、查看论文详情 |
| CLI | 执行 `paperrader search "retrieval-augmented generation survey"` | 检索、PDF 下载、文献库、话题追踪、Obsidian/Zotero 导出 |

七个默认检索源不强制要求 API key。Semantic Scholar key 是可选项，用于提高限速；IEEE
Xplore 需要在 `.env` 填写 `IEEE_XPLORE_API_KEY`；建议配置
`PAPERRADER_MAILTO`，让 OpenAlex 和 Crossref 请求更加稳定；使用维基百科背景查询时
则必须配置此项，用来标识请求方。

---

## 桌面端

完成上述 Python 环境安装后，安装前端依赖并打开 **Electron 窗口**：

```bash
pnpm --dir desktop install --frozen-lockfile
pnpm --dir desktop dev
```

首屏就是检索工作区：

1. 输入研究主题，在左侧选择数据源，也可选学科。学科影响排序，**不是**严格的结果过滤器。
2. 点击**检索**，查看各来源进度、排序后的论文、摘要、学科和评分明细。点击结果查看详情；
   **打开论文页面/PDF** 会调用系统浏览器打开来源链接。
3. 切换到**核验引用**，每行输入一篇论文的完整标题或 DOI，最多五条。用 `标题 | DOI`
   同时检查两者。**未检索到不代表该参考文献是 AI 编造的。**
4. 切换到**背景知识**，从中英文维基百科了解概念；这个独立页面需要先配置
   `PAPERRADER_MAILTO`，结果不参与论文打分或引用核验。

`pnpm --dir desktop dev` 是带 Vite 实时服务的开发模式。日常使用可执行
`pnpm --dir desktop start`，它会先构建再直接打开 Electron，不启动开发服务器、启动更轻；
Linux 下还可以用 `make install-desktop-launcher` 安装桌面启动器。详见
[`desktop/README.md`](desktop/README.md)。

右上角可以切换 **中文 / EN**，并通过**帮助**查看应用内说明。Google Scholar 和 ACM DL
按钮仅在浏览器中打开检索，不抓取或导入网页内容。只有配置 `IEEE_XPLORE_API_KEY` 后，
来源列表才会显示 IEEE Xplore。

当前是**开发预览版**，尚无安装包。桌面检索会保存元数据与报告，但暂不下载 PDF、管理话题
或导出到 Obsidian/Zotero；这些功能仍用 CLI 完成。环境与限制见
[`desktop/README.md`](desktop/README.md)。

<details>
<summary>VS Code Ports：预览界面</summary>

运行 `pnpm --dir desktop dev` 后，打开 VS Code 终端面板的 **Ports** 标签页，选择
**Forward a Port**，输入 `5173`，再点击 **Open in Browser**。转发后的 Vite 网页只能
预览布局：普通浏览器没有 Electron 的 Python 桥接，无法执行检索或核验；实际使用请进入
同时打开的 Electron 窗口。

</details>

---

## CLI

Python CLI 不依赖桌面窗口：

```bash
paperrader search "retrieval-augmented generation survey" --limit 10 --download 3
paperrader search "RAG evaluation" --subject computer-science.information-retrieval
paperrader verify "Attention Is All You Need" --sources arxiv
paperrader background "变分自编码器" --language zh
paperrader library --query "retrieval-augmented generation"
paperrader show <doi-or-arxiv-id>
```

CLI 可下载 PDF、查看入库论文、管理订阅话题，并导出到 Obsidian/Zotero；`rader` 是
`paperrader` 的短别名。
使用 `paperrader check-update` 可检查是否有更新的 GitHub Release，加 `--json` 可输出机器可读结果。

Linux、macOS 和 Windows 使用一致的退出码：`0` 表示成功，`1` 表示运行时失败（数据源失败、
未找到入库论文、下载或组件安装失败），`2` 表示命令、输入或配置无效，`130` 表示被中断。
这些码只沿用 POSIX/argparse 的标准含义（真、通用假、用法错误、`128+SIGINT`），不拿
`404`/`500` 等 HTTP 状态码或 `126`/`127` 等 shell 保留码来表达业务错误。
运行 `paperrader exit-codes` 可在命令行直接查看这张表。

<details>
<summary>更多 CLI 命令</summary>

```bash
paperrader search "<主题>" [--limit N] [--download N] [--sources arxiv,openalex,...]
                          [--subject computer-science,medicine,...]
paperrader verify "<论文标题 | DOI>" [--sources arxiv,crossref,...]
paperrader background "<概念>" [--language en|zh]
paperrader library [--query "<关键词>"]
paperrader show <doi-or-arxiv-id-or-key>
paperrader fetch <id>
paperrader obsidian export <id-or-all>
paperrader zotero export <id-or-all>
paperrader exit-codes
paperrader check-update [--json]
paperrader track --help
```

</details>

---

## 可选组件

PDF 全文抽取是可选组件。基础安装仍能下载 PDF 用于 Zotero/Obsidian 导出，但不会抽取全文，
除非先安装该组件。

用 `pdf` extra 安装，或用 CLI 组件管理器：

```bash
pip install -e '.[pdf]'
# 等价做法，也便于稍后卸载：
paperrader components install pdf
```

随时查看或卸载：

```bash
paperrader components status
paperrader components uninstall pdf
```

桌面端顶部栏有“可选组件”入口（包图标），可在其内置 Python 环境中安装、查看或卸载同一组件。
卸载会移除依赖并释放其占用的磁盘空间。

---

## Agent 工作流

让 Codex 在本仓库中执行具体科研任务，例如：

```text
调研 retrieval-augmented generation 的最新进展，下载最相关的五篇论文，
并把简洁的阅读笔记写入我的 Obsidian vault。
```

仓库中的 [`AGENTS.md`](AGENTS.md) 规定了双方职责：agent 设计中英文检索式、调用
`paperrader`、只从返回结果中筛选论文，并依据检索到的摘要或全文写解读；CLI 负责检索、
落库和导出。

```mermaid
flowchart LR
    Q[科研问题] --> A[Agent<br/>检索式与筛选]
    A --> S[paperrader search<br/>七个默认学术源]
    S --> L[(本地文献库<br/>元数据、PDF、全文)]
    L --> R[Agent<br/>阅读与解读]
    R --> E[Obsidian / Zotero]
```

---

## 数据与集成

CLI 默认使用 `./library/`（或 `.env` 中的 `PAPERRADER_LIBRARY`）；桌面端使用 Electron
**用户数据目录下的独立文献库**，在一个界面检索入库的论文不会自动出现在另一界面。
要让日常 CLI 科研保持 Git 工作区只读，可在 `.env` 中将 `PAPERRADER_LIBRARY` 指向
仓库外目录。以下集成目前仍由 **CLI** 执行，不在桌面预览版中。

导出 Markdown 笔记前，配置已有的 Obsidian vault：

```bash
OBSIDIAN_VAULT=/vault/绝对路径
OBSIDIAN_FOLDER=literature
```

笔记写入 `OBSIDIAN_FOLDER`，附件放在笔记目录同级的 `assets/` 子目录。

Zotero 是可选集成。本地读取使用 Zotero 7 桌面 API，不需要 key；写入需要 Zotero Web API
key，以及个人库或群组库 ID：

```bash
ZOTERO_API_KEY=你的_key
ZOTERO_USER_ID=你的用户_ID
# ZOTERO_GROUP_ID=你的群组_ID
```

Collection 映射与查重行为见 [`docs/zotero.md`](docs/zotero.md)。

---

### 本地备份与恢复

使用 `rader backup <新目录>` 备份 SQLite 数据库及关联的 PDF/文本文件，使用
`rader restore <备份目录> <新文献库目录>` 恢复到新目录（不会覆盖现有文献库）。
请阅读[备份范围与限制](docs/lifecycle.md#backup-and-restore-local-library-only)。

## 定时话题追踪

话题追踪与交互式检索是两条独立流程。追踪任务定期查询 arXiv、OpenAlex 和 DBLP，把新命中
记录到 SQLite，并可按话题写入 Zotero collection。

```bash
paperrader track init
paperrader track topic tree
paperrader track topic add <id> --name "..." --parent <parent-id> --any "关键词甲,关键词乙"
paperrader track topic enable <id>
paperrader track check
paperrader track run --dry-run
paperrader track run --sync
paperrader track status
```

`deploy-config/` 提供 Linux 用户级 systemd 示例。这个项目不需要部署服务器、Web 框架或
nginx。安装每日定时追踪：

```bash
cp deploy-config/paperrader-track.service.example ~/.config/systemd/user/paperrader-track.service
# 把 @REPO@ 替换为本仓库的绝对路径，然后：
cp deploy-config/paperrader-track.env.example deploy-config/paperrader-track.env  # 设置你的代理
cp deploy-config/paperrader-track.timer ~/.config/systemd/user/paperrader-track.timer
systemctl --user daemon-reload
systemctl --user enable --now paperrader-track.timer
```

---

## 配置与文档

密钥和本机路径写在 `.env`；数据源限速与地址写在 `cli-config/sources.toml`。不要提交 API key。
安装后的包也会内置默认的 `sources.toml` 和 `topics.example.toml`，因此离开仓库目录也能运行
`paperrader track init|check`；若当前目录存在 `cli-config/sources.toml`，仍优先使用本地文件
（也兼容读取旧的 `config/sources.toml`）。
`docs/` 的技术细节现在统一使用英文；中文快速操作说明留在本 README 和桌面应用的中文帮助中。

- [`docs/README.md`](docs/README.md)：文档索引与数据源说明
- [`docs/search-syntax.md`](docs/search-syntax.md)：检索行为与语法
- [`docs/scoring.md`](docs/scoring.md)：评分维度与分数解释
- [`docs/verification.md`](docs/verification.md)：标题/DOI 引用核对与边界
- [`docs/zotero.md`](docs/zotero.md)：Zotero 配置与同步
- [`cli-config/topics.example.toml`](cli-config/topics.example.toml)：批量注册话题示例
- [`CHANGELOG.md`](CHANGELOG.md)：版本变更记录
- [`SECURITY.md`](SECURITY.md)：私下报告漏洞与安全检查
- [`CONTRIBUTING.md`](CONTRIBUTING.md)：开发流程与反馈说明

---

## 开发

仓库根目录的 Makefile 仅封装日常检查，不替代 Python 或 pnpm 的原有命令：

```bash
make help
make bootstrap      # 只检查前置工具，不自动安装系统软件。
make install        # 显式按锁文件安装 Python 和桌面端依赖。
make preflight      # 离线检查 Python、文档和桌面构建。
make audit-desktop  # 单独联网审计桌面端依赖。
```

也可以直接执行对应命令：

```bash
pip install -e '.[pdf]'
pip install ruff pytest
ruff check .
pytest
```

项目当前版本为 `0.3.0`。排序分数只是透明的阅读优先级启发式，不代表对论文科学质量的
判定；使用结果前应查看评分明细并进行人工筛选。

---

## License

Copyright (C) 2026 autentisitet。以 GPL-3.0-or-later 授权，见 [`LICENSE`](LICENSE)。
源文件包含 SPDX 版权与许可证头。
