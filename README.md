<p align="center">
  <strong>中文</strong> | <a href="./README_EN.md">English</a>
</p>

# cos顶会skill (`cos-topconf-skill`)

> **把某一研究方向的顶会论文或专业资料，自动提炼成一个自带「反防御」写作与科研能力的专属 Agent Skill。**

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](./LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-green.svg)](https://www.python.org/)
[![Agents](https://img.shields.io/badge/Agents-Antigravity%20%7C%20Claude%20Code%20%7C%20Codex%20%7C%20opencode-purple.svg)](#安装)

`cos顶会skill` 是一个**元 Skill（Domain Research Skill Factory）**。给它任意具体研究方向的论文或技术资料（支持 Zotero 本地库、本地文件夹、BibTeX/CSV、arXiv/URL 或混合多源），它会按标准化七阶段流水线完成语料去重、逐篇精读建卡、机械原文回查、跨文献统计与综合、洁净室三项验收，最终输出一个**独立、可安装、可增量更新的领域科研与顶会写作 Skill**。

---

## 为什么做这个 Skill？

把一堆论文直接丢给大模型「帮我总结一下」，通常会遇到五个痛点：
1. **幻觉与串行**：编造基线数字、把表格行列看错、把 arXiv 预印本混成顶会共识；
2. **只讲知识点，不学顶会写法**：不知道该领域顶会摘要/引言的 move 结构、gap 证据惯例和审稿人必问实验；
3. **防御式写作与讨好式评价**：写论文爱堆 `"may potentially / to some extent"`、引言提前道歉；评 idea 只会夸「很有潜力」，不说撞车和致命漏洞；
4. **一次性消耗**：下次新看 5 篇顶会，还得从头再喂一遍；
5. **跨 Agent 难复用**：Antigravity、Claude Code、Codex、opencode 目录各不相同。

`cos顶会skill` 用一套带机械校验与反防御内核的工程流水线解决以上全部问题。

---

## 工作流总览

```mermaid
flowchart LR
    A["Phase 0<br/>选择数据源与分层"] --> B["Phase 1<br/>去重导出 + 领域 Schema"]
    B --> C["Phase 2<br/>试点 → 并行精读建卡<br/>cards.py validate"]
    C --> D["Phase 3<br/>跨文献综合 6 大手册<br/>cards.py check-refs"]
    D --> E["Phase 4<br/>组装目标 SKILL.md<br/>cards.py check-skill"]
    E --> F["Phase 5<br/>洁净室三项实战验收<br/>发现缺陷即刻回修"]
    F --> G["Phase 6<br/>样本盲区报告 +<br/>多 Agent 一键安装"]
```

---

## 核心特性

### 1. 多源输入，由用户自选（支持混合合并）

| 数据源 | 说明 |
|---|---|
| **Zotero 本地库** | 只读访问本地 API（`127.0.0.1:23119`），强制绕过系统代理，自动列出分类与标签供勾选核心 vs 前沿语料 |
| **本地文件夹** | 支持 `.pdf` / `.md` / `.txt` / `.tex` / `.docx` / `.pptx` / `.html`，自动配对同名 `*_notes.md` 伴随笔记 |
| **文献清单** | 解析 `.bib` / `.csv` / `.json`，匹配本地 PDF 或经用户许可后联网拉取 |
| **arXiv ID / URL 列表** | 需显式传入 `--allow-network`（默认禁用外部网络，防越权下载） |
| **混合多源** | 多来源导出后一键 `merge`，按归一化标题去重并优先保留同行评审顶会正本 |

> 跨学科自适应（AI/ML、系统/安全、理论、HCI、生医）与非论文资料（技术报告、架构文档、笔记）均内置适配指南，不硬套单一学科术语。

### 2. 产出的领域 Skill 具备五大工作模式

| 模式 | 能力 | 加载知识底座 |
|---|---|---|
| **(A) 领域问答** | 主流范式、技术谱系、方向拥挤度、空白清单 | `paradigms.md` + `corpus_stats.md` + `frontier.md` |
| **(B) Idea 构思与查新** | 挖 gap →「子方向 × 模式」组合 → **机制 + 卖点双轮查新** → 按算力档位评估可行性与 MVE | `idea_playbook.md` + `paradigms.md` + `frontier.md` |
| **(C) 实验设计与结果解读** | 数据集/split、分类基线与历史数值（核对 0–1 / 0–100 刻度与防泄漏）、消融/效率/审稿必问清单；**每条建议随附论文名、原文小节/表号及原作者基线选型理由** | `datasets_metrics.md` + `reviewer_lens.md` + 卡片 §4/§8 |
| **(D) 分章节写作与润色** | 按会议与论文类型写标题/摘要/引言/方法/实验/Limitations，附 move 标注与原文句式库；缺数用 `[TODO]` 占位零编造 | `writing_style.md` + `anti_defensive.md` + 卡片 §5/§6 |
| **(E) 模拟审稿** | 逐章逐表按「致命 → 重要 → 次要」抓漏洞、列缺失实验与漏引；无实验结果稿件拒打分，仅给达标门槛 | `reviewer_lens.md` + `datasets_metrics.md` |

### 3. 双级机械回查，杜绝幻觉

- **卡片级校验（`cards.py validate`）**：强制 8 节固定结构 + 受控子方向词表；将第 6 节原文短句（中英文兼容）与第 4 节加粗数字逐条回查 `fulltext.txt` 与表格列对齐的 `layout.txt`。
- **综合级回查（`cards.py check-refs`）**：校验全部综合手册里的 `KEY` 存在性、逐字引文真实性，并自动拦截 `_work/` 等临时路径泄漏。
- **核心与前沿严格隔离**：预印本只进带一行式索引表的 `frontier.md` 作为前沿信号，不混入频次统计；AI 笔记仅作线索，一切回原文核实；提取失败或扫描件 PDF 如实列出待补，绝不脑补。

### 4. 内置 Anti-defensive（反防御）

- **写作规范**：论文是学术发布会而非实验流水账——结论先行、禁堆模糊词、引言不提前道歉、方法用 `"We observe X, hence Y"` 驱动、局限集中进 Limitations 并写成具体未来方向；**铁底线：自信 ≠ 夸大**，证据只覆盖局部时收窄主张或切换有表支撑的维度写 trade-off，绝不造假也不加对冲词。
- **协作规范**：评价 idea / 草稿时第一句即给结论（`做 / 改了再做 / 不做`），直接点名撞车 `KEY` 与唯一最致命漏洞，禁用讨好开头与免责废话。

### 5. 洁净室三项验收 + 后续增量更新

- 产出领域 Skill 后，自动派发**全新无上下文的 subagent** 仅凭该 Skill 跑通「3 个 idea → 完整实验方案 → 引言撰写并模式 E 自审」，暴露缺陷就地修补，并输出样本盲区清单（指出哪些会议/子方向 ≤ 2 篇需补文献）。
- 每个产出 Skill 自带 `scripts/corpus_sync.py`，后续新添论文只需跑 `new` 即可只补新卡片并增量更新综合文件。

---

## 安装

> **命名说明**：Agent Skills 规范要求目录名与 frontmatter `name` 为小写连字符格式，因此安装标识为 `cos-topconf-skill`，在对话中直接说 **`cos顶会skill`** 即可触发。

### 环境要求

- Python 3.10+（核心脚本**零强制第三方依赖**，仅标准库即可运行 Zotero / 文本 / DOCX / PPTX / HTML / BibTeX）
- 提取本地 PDF 建议安装 `pymupdf`（`pip install pymupdf`）或系统 `pdftotext`（poppler），以获得更精准的表格对齐 `layout.txt`

### 一键安装到各 Agent

```bash
git clone https://github.com/OrrrGE/cos-topconf-skill.git
cd cos-topconf-skill

python install.py --list                      # 查看各 Agent 目标路径与安装状态
python install.py antigravity claude          # 安装到 Antigravity 与 Claude Code（用户级全局生效）
python install.py all                         # 同时安装到 Antigravity / Claude Code / Codex / opencode
python install.py claude --project /path/proj # 仅安装到指定项目目录
```

| Agent | 用户级目录 | 项目级目录 |
|---|---|---|
| Antigravity | `~/.gemini/config/skills/cos-topconf-skill` | `.agents/skills/cos-topconf-skill` |
| Claude Code | `~/.claude/skills/cos-topconf-skill` | `.claude/skills/cos-topconf-skill` |
| Codex | `~/.codex/skills/cos-topconf-skill` | `.codex/skills/cos-topconf-skill` |
| opencode | `~/.config/opencode/skills/cos-topconf-skill` | `.opencode/skills/cos-topconf-skill` |

---

## 快速上手

安装完成后，在任意新对话中直接触发：

> 「用 `cos顶会skill` 帮我做一个 **LLM 强化学习推理（RLVR）** 方向的科研与顶会写作 skill。」

Agent 将按以下步骤与你协作：
1. 询问并让你选择数据源（Zotero / 本地文件夹 / BibTeX / URL / 混合）及核心 vs 前沿分层；
2. 探查去重后导出全文，为你起草该领域的 `subareas` 受控词表供确认；
3. 试点精读（语料较大时先跑 2–3 篇验证质量与开销）→ 全量并行建卡并机械校验；
4. 跨文献综合 6 大参考手册并跑 `check-refs` 核查；
5. 派发洁净室 Agent 跑三项实战验收、修补缺陷并输出样本盲区报告与安装命令。

---

## 仓库结构

```text
.
├── README.md                          # 中文文档
├── README_EN.md                       # English documentation
├── LICENSE                            # MIT License
├── install.py                         # 一键安装脚本（Antigravity / Claude Code / Codex / opencode）
└── cos-topconf-skill/                 # 成品元 Skill（可安装目录）
    ├── SKILL.md                       # 主控入口（Phase 0–6、硬底线、渐进加载路由）
    ├── scripts/
    │   ├── corpus_ingest.py           # 多源探查 / 去重 / 全文与版面导出
    │   ├── init_domain_skill.py       # 目标领域 Skill 一键脚手架
    │   └── cards_engine.py            # 通用卡片校验 / 回查 / 统计 / 切片引擎
    ├── references/
    │   ├── intake_sources.md          # 6 种数据源接入与导出质检规范
    │   ├── domain_adaptations.md      # 跨学科与非论文资料适配指南
    │   ├── phase1_reading.md          # Schema 设计、试点与并行精读规程
    │   ├── anti_defensive_core.md     # 反防御核心宪法
    │   ├── phase2_synthesis.md        # 6 大综合手册撰写规范与 check-refs 闸门
    │   └── phase3_assembly_qa.md      # 目标 SKILL 组装、洁净室三项验收与交付规程
    └── assets/
        ├── card_template.md           # 通用 8 节卡片模板（按领域自动注入受控词表）
        ├── domain_skill_template.md   # 目标领域 SKILL.md 蓝图（A–E 五模式 + 反防御 + 增量更新）
        ├── corpus_sync_template.py    # 复制到成品 Skill 的增量同步脚本
        └── install_template.py        # 复制到成品 Skill 的多 Agent 安装脚本模板
```

---

## 隐私与安全说明

- 所有脚本默认纯本地运行、无任何遥测；Zotero 接口严格只读本地 `127.0.0.1:23119` 且绕过系统代理。
- 联网抓取受显式 `--allow-network` 门禁保护，未经确认不会主动外连。
- 使用本 Skill 生成专属领域 Skill 时，若需对外公开分享**产出的领域 Skill**，建议先移除其中的 `_work/` 临时目录，并脱敏 `scripts/source_config.json` 中的本地路径。

## License

[MIT License](./LICENSE)

## 致谢

感谢 [LINUX DO 社区](https://linux.do)（https://linux.do）提供的开放交流氛围、灵感启发与支持。
