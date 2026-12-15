# AGENTS.md

本仓库是本地科研工作流 CLI（`paperrader`）。你（Codex）是 agent 的大脑，负责判断与内容；
CLI 是确定性手脚，负责执行。不要让 CLI 自己编造文献，也不要绕过 CLI 去重复实现检索逻辑。

## 工作区只读约束（重要）

区分两种场景：

- **实际科研工作**（帮用户检索、读论文、写笔记）：本项目工作区**只读**。
  - 只执行 `paperrader ...` 命令、读取 `.env`；
  - 不新增/修改/删除任何受版本控制的文件（`paperrader/`、`tests/`、`pyproject.toml`、
    `.github/`、`AGENTS.md`、README 等）；
  - 产出只写到 vault（`OBSIDIAN_VAULT`）和本地库（`PAPERRADER_LIBRARY`，默认
    `./library`，已 gitignore）；
  - 若希望连工作目录都彻底只读，把 `PAPERRADER_LIBRARY` 指到仓库外。
- **改进项目本身**（用户明确要求修 bug / 加功能）：才允许修改仓库文件。

---

## 快速上手

```bash
pip install -e '.[pdf]'
cp .env.example .env
```

---

## 常用命令

```bash
paperrader search "<主题>" [--limit N] [--download M] [--sources a,b,...]
paperrader library [--query "关键词"]
paperrader show <doi|arxiv|key>
paperrader fetch <id>
paperrader background "<概念>" [--language en|zh]  # 可选百科背景，不是论文检索
paperrader obsidian export <id|all>
paperrader zotero export <id|all>
paperrader track topic add|rm|tree|enable|disable|set   # 管理 SQLite 话题树
paperrader track check|run [--sync]|sync|status          # 定时话题追踪 → Zotero
```

---

## 数据源

arXiv、OpenAlex、Crossref、Semantic Scholar、Europe PMC、Zenodo、DBLP；配置 key
后可接入 IEEE Xplore。Google Scholar 和 ACM Digital Library 仅供用户从桌面端跳转，
不自动抓取页面。只接国外学术源。

维基百科只作为单独的概念背景查询（使用前配置 `PAPERRADER_MAILTO`），其页面不是论文，
不得作为引用核验的存在性证据，也不得写成论文入库。

---

## 你的职责（agent）

1. 把用户主题拆成合适的中英文检索式，调用 `paperrader search`。
2. 策展：读 `paperrader show` 的摘要/全文，挑出与用户问题最相关的论文。
3. 写解读笔记：严格按下文规范填内容，不自己发明格式。

---

## 笔记规范（在 Obsidian 中应天然好看）

每条笔记固定以下结构（CLI 的 `obsidian export` 会先生成骨架，解读部分由你补写）：

```markdown
---
title: "..."
authors:
  - "..."
year: ...
venue: "..."
doi: "..."
arxiv: "..."
source: "..."
tags: [paperrader, ...]
citation_count: ...
open_access: true/false
score: ...
created: YYYY-MM-DD
---

# 标题

> [!info] Metadata
> **Authors:** ... | **Venue / Year:** ... | **Citations:** ...
> **Links:** [PDF](...) · [landing](...)

## Abstract
原文摘要（不要改写）

## 解读
- **一句话总结**：
- **核心贡献**：
- **方法要点**：
- **与主题的关联**：
- **可能的局限**：

## Local files
- PDF: `![[<目录>/assets/文件名.pdf]]`（如有，CLI 导出时已自动处理）

## Notes
（留给用户，可空）
```

- frontmatter 字段与 CLI 产出保持一致，保证 Dataview 可查询。
- 解读用中文、简洁要点、200 字内；只依据 CLI 提供的摘要/全文，不编造。
- `paperrader obsidian export` 会先按 CLI 元数据生成骨架：`## Abstract`、可选的
  `## Score breakdown`、`## Local files` 与 `## Notes`；`## 解读` 由你阅读后补写。
- **资产约定**：PDF、图片等附件放笔记同级目录的 `assets/` 子文件夹，不散在 vault 根目录；
  笔记内用 `![[<目录>/assets/文件名.pdf]]` 嵌入（CLI 的 `obsidian export` 已自动如此处理）。

---

## 边界

- 不凭空编造文献，一切以 CLI 检索到的元数据为准。
- 密钥只在 `.env`，不打印、不写入任何笔记或代码。
- 实际科研工作中不修改仓库文件。
