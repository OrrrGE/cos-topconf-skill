---
name: cos-topconf-skill
description: >-
  cos顶会skill：从用户提供的某一研究方向顶会论文或专业资料（支持 Zotero 本地库、本地文件夹 PDF/MD/DOCX/PPTX/TXT/TEX、
  BibTeX/CSV/JSON 清单、arXiv/URL 列表或混合多源，由用户自选）自动精读、机械回查并提炼出一个独立的领域科研与顶会写作 Skill。
  产出的领域 Skill 掌握该方向的范式脉络、实验惯例、顶会行文逻辑与句式、idea 构思与查新、模拟审稿，且自带 anti-defensive（反防御）
  写作与协作规范及增量更新能力。Use this skill whenever the user wants to build or distill a domain-specific
  academic research and top-venue paper-writing skill from a collection of papers or study materials.
---

# cos顶会skill — 领域科研与顶会写作 Skill 工厂

本 Skill 把「学习一个具体研究方向的顶会论文/资料 → 提炼成可复用、可校验、自带反防御的领域科研 Skill」固化为标准流水线。

**输入**：用户指定的具体研究方向 + 用户自选来源的论文或技术资料（Zotero / 本地文件夹 / 文献清单 / arXiv·URL / 混合源）。
**输出**：一个独立、跨 Agent 可安装的目标领域 Skill（含 5 大工作模式 A–E、逐篇精读卡片、6 份跨文献参考手册、自动统计表、反防御规范、机械回查与增量更新脚本、洁净室三项验收输出与 `install.py`）。

文中所有脚本路径均相对于本 `SKILL.md` 所在目录（记为 `<META>`）；产出的目标项目根目录记为 `<OUT>`，其内部可安装目录为 `<OUT>/<slug>/`。

## 目录（按阶段渐进加载，不要一次全读）

| 文件 | 用途 | 何时读 |
|---|---|---|
| `references/intake_sources.md` | 6 种数据源接入、Zotero 代理绕过、分层去重与导出质检 | Phase 0–1 必读 |
| `references/domain_adaptations.md` | 不同学科（AI/系统/理论/HCI/生医）与非论文资料的 Schema 微调 | Phase 1 定制 Schema 时读 |
| `references/phase1_reading.md` | 受控词表设计、规模分档、试点与并行精读 prompt、切片与 frontier 汇总 | Phase 1–2 必读 |
| `references/anti_defensive_core.md` | 反防御核心宪法（写作六条、底线、黑名单、协作规范、十问自检） | Phase 3 及汇报时必读 |
| `references/phase2_synthesis.md` | 6 大综合文件撰写规范、单一真相源约束、`check-refs` 回查 | Phase 3 必读 |
| `references/phase3_assembly_qa.md` | 组装目标 `SKILL.md`、洁净室三项验收、缺陷清单、样本盲区与安装 | Phase 4–6 必读 |
| `scripts/corpus_ingest.py` | 统一多源探查、去重、全文+版面提取与 `manifest.json` 导出 | Phase 1 执行 |
| `scripts/init_domain_skill.py` | 一键初始化目标领域 Skill 目录、脚本、卡片模板与 `install.py` | Phase 1 执行 |
| `scripts/cards_engine.py` | 卡片校验 / 回查 / 统计 / 切片引擎（会被复制到目标 Skill 作为 `cards.py`） | 自动复制 |
| `assets/*` | 卡片模板、目标 `SKILL.md` 蓝图、`corpus_sync` 模板、`install.py` 模板 | 自动复制 / Phase 4 读蓝图 |

## 不可违反的底线（全程生效）

1. **数据源由用户选，不替用户猜**：Phase 0 必须先给出清晰的多源选项让用户选择并确认核心 vs 辅助分层。
2. **联网与大批量 token 消耗前必须征得确认**：未获明确许可不得传 `--allow-network`；核心语料 ≥ 13 篇必须先做试点再全量铺开。
3. **事实零编造、双级机械校验**：所有卡片必须通过 `cards.py validate`（逐字引用与第 4 节加粗数字回查原文）；所有综合文件必须通过 `cards.py check-refs`（KEY 存在、逐字引用核对、零 `_work/` 临时路径泄漏）。提取失败或被拦截的文献如实列为待补，绝不凭标题脑补。
4. **核心语料与辅助/前沿语料严格分离**：预印本与外围资料只进 `frontier.md` 当「前沿信号」，严禁混入社区共识与频次统计；配套 AI 笔记只当阅读线索，一切回原文核实。
5. **反防御贯穿构建与交付**：汇报进度与验收缺陷时直接给结论、点出样本盲区与未修问题，不讨好、不粉饰、不堆免责声明。

## 执行流程（Phase 0 → Phase 6）

### Phase 0：需求访谈与数据源选择

先读 `references/intake_sources.md`。用**一轮清晰简洁的提问**向用户确认以下 4 项（用户首轮已说清的跳过）：

1. **研究方向与目标标识**：具体研究方向名称、目标 Skill 英文短名（hyphen-case，如 `rlvr-reasoning-research`）、输出项目目录路径。
2. **材料来源（让用户选择，支持多选混合）**：
   - **A. Zotero 本地库**（先跑 `corpus_ingest.py zotero collections` 与 `tags`，列出分类/标签给用户勾选）
   - **B. 本地文件夹**（提供目录路径，支持 PDF / MD / TXT / TEX / DOCX / PPTX / HTML）
   - **C. 文献清单文件**（`.bib` / `.csv` / `.json`，可选搭配本地 PDF 目录）
   - **D. arXiv ID / 论文或技术资料 URL 列表**
   - **E. 对话直接提供路径或粘贴材料**
   - **F. 混合多源**
3. **分层与场景偏好**：哪些材料算核心顶会/主语料、哪些算辅助/前沿信号（或全部核心）；主要面向顶会投稿还是综合学习/技术写作；目标会议（如有）。
4. **权限与安装选项**：是否允许联网（用于下载 URL 或后续 idea 查新）；完成后是否直接通过 `install.py` 安装到 Antigravity / Claude Code / Codex / opencode。

### Phase 1：语料标准化导出、质检与领域 Schema 定型

1. 按 `references/intake_sources.md` 运行 `scripts/corpus_ingest.py` 完成探查、去重与标准化导出到 `<OUT>/_work/`（生成 `corpus/{key}/`、`frontier/{key}/`、`manifest.json`）。
2. 检查 `manifest.json`：向用户汇报核心/辅助篇数、去重合并项、提取失败项及扫描件告警（`scanned_warning`）。
3. 读 `references/domain_adaptations.md` 与 `references/phase1_reading.md` 第 1 节，基于语料标题/会议/类型起草 `<OUT>/_work/domain_schema.json`（含 8–18 个 `subareas` 受控词表与命名规范）及 `<OUT>/_work/source_config.json`，请用户快速确认。
4. 运行脚手架初始化目标 Skill 骨架：
   ```bash
   python <META>/scripts/init_domain_skill.py \
     --output-dir "<OUT>" --slug "<slug>" --domain "<domain_name>" \
     --schema-file "<OUT>/_work/domain_schema.json" \
     --source-config "<OUT>/_work/source_config.json"
   ```

### Phase 2：试点精读 → 全量并行建卡、统计与切片

按 `references/phase1_reading.md` 执行：

1. **分档试点**：核心 ≤ 12 篇直接开跑；13–35 篇先跑 2 核心 + 1 辅助试点验证通过后再全量；≥ 36 篇试点后汇报预估开销并征求用户确认「全量」还是「核心全读 + 辅助速读」。
2. **逐篇精读**：按 `phase1_reading.md` 模板派发并行 subagent（或 workflow），每篇核心生成 `<OUT>/<slug>/references/papers/{key}.md` 并跑 `cards.py validate {key} --corpus-dir <OUT>/_work/corpus` 到零 ERROR；每篇辅助返回结构化摘要。
3. **汇总与闸门**：
   - 全量校验：`python <OUT>/<slug>/scripts/cards.py validate --corpus-dir <OUT>/_work/corpus`
   - 整理 `scripts/aliases.json`，生成统计：`python <OUT>/<slug>/scripts/cards.py stats -o <OUT>/<slug>/references/corpus_stats.md`
   - 一键切片：`python <OUT>/<slug>/scripts/cards.py dump-sections -o <OUT>/_work/sections`
   - 汇总 `<OUT>/<slug>/references/frontier.md`（顶部必含一行式快速索引表）。

### Phase 3：跨文献综合（6 大参考手册）

读 `references/phase2_synthesis.md` 与 `references/anti_defensive_core.md`，并行（或依次）产出目标 Skill 的 6 份核心参考手册到 `<OUT>/<slug>/references/`：

1. `paradigms.md`（领域范式图谱、谱系、拥挤度、空白清单）
2. `datasets_metrics.md`（实验惯例、基线数值对照、算力表、审稿人必问清单、引用三查）
3. `writing_style.md`（标题/摘要/引言 move/方法/实验/Related Work/Limitations、会议差异、分场景逐字句式库）
4. `anti_defensive.md`（继承反防御宪法 + ≥10 组本领域改写对照 + 正反真实案例 + 收窄法 + 本领域 AI 协作对照）
5. `idea_playbook.md`（本领域 idea 模式 + 子方向×模式矩阵 + gap 库 + 5 步规程含双轮查新 + 统一评估模板 + 3 个真实示范）
6. `reviewer_lens.md`（审稿质疑分类表 + 补实验/调叙事化解方式 + 按类型检查表 + 统一模拟审稿模板 + 严厉度校准 + 十问）

**硬闸门**：跑 `python <OUT>/<slug>/scripts/cards.py check-refs --corpus-dir <OUT>/_work/corpus --frontier-dir <OUT>/_work/frontier`，必须全部 `[OK]`（零未知 KEY、零失效引用句、零 `_work/` 泄漏）。

### Phase 4：组装目标领域 `SKILL.md`

按 `references/phase3_assembly_qa.md` 读取 `assets/domain_skill_template.md`，定制写入 `<OUT>/<slug>/SKILL.md`（5 大模式 A–E + 证据纪律 + 反防御规范 + 增量更新流程），然后运行：

```bash
python <OUT>/<slug>/scripts/cards.py check-skill
```

### Phase 5：洁净室三项验收测试与缺陷回修

按 `references/phase3_assembly_qa.md` 派发一个**全新无前置上下文的 subagent**，仅凭 `<OUT>/<slug>/` 连续完成三项实战验收并写入 `<OUT>/验收/`：
1. 模式 (B)：输出 3 个具体 idea，完成双轮查新与可行性评估（`1_ideas.md`）；
2. 模式 (C)：选最优 idea 设计完整实验方案，每条建议附论文名、原文小节/表号及原作者基线选型理由（`2_experiment_plan.md`）；
3. 模式 (D)+(E)：撰写英文引言（自家数字全用 `[TODO]` 占位，零编造）并用模式 (E) 冷酷自审（`3_intro_and_review.md`）。

根据验收报告核查 8 类高频缺陷，直接修补 `<OUT>/<slug>/` 后重跑 `check-refs` 与 `check-skill`。

### Phase 6：交付、样本盲区清单与多 Agent 安装

1. 在项目根目录写 `<OUT>/README.md`（不放进 `<OUT>/<slug>/` 内部）。
2. 若用户已授权安装，运行 `python <OUT>/install.py <targets>`；否则运行 `--list` 和 `--dry-run` 展示目标路径。
3. 以 anti-defensive 风格输出最终交付报告：语料与校验状态（含待补失败项）、三项验收结论与修补记录、**样本量盲区与建议补充文献清单**、安装与增量更新命令。
