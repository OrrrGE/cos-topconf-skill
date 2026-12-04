# 第三阶段：目标 Skill 组装、洁净室验收与交付规程

本文件指导 Phase 4（组装目标 `SKILL.md`）、Phase 5（洁净室三项验收测试与缺陷回修）和 Phase 6（样本盲区汇报与多 Agent 安装）。

## 1. Phase 4：组装目标领域 `SKILL.md`

读取 `assets/domain_skill_template.md`，将其中全部占位符替换为本领域真实内容后写入 `<skill_dir>/SKILL.md`：

- `{{SKILL_SLUG}}`：小写连字符标识（与目录名一致，如 `rlvr-reasoning-research`）。
- `{{DOMAIN_NAME}}`：本领域中英文名称。
- `{{DOMAIN_KEYWORDS}}`：覆盖本领域中英文核心术语与别名，确保用户自然提问时准确触发（**注意**：`description` 总长严格 ≤ 1024 字符，不能包含 `<` 或 `>`）。
- `{{EXAMPLE_KEY_REF}}`：本语料里最具代表性的一篇文献的 `KEY 简称`。
- `{{SAMPLE_SIZE_NOTE}}`：直接摘录 `corpus_stats.md` 的真实样本量提示（哪些会议样本够用、哪些只有 1–2 篇、哪些会议语料里没有）。
- `{{SOURCE_MODE}}` 与 `{{SOURCE_NOTES}}`：与 `scripts/source_config.json` 保持一致（若含 Zotero，注明 `127.0.0.1:23119`、代理绕过和核心/辅助标签规则；若为本地文件夹，注明目录结构与增补方式）。
- 若本次语料没有辅助/前沿语料（`frontier.md` 为空或未生成），从 `SKILL.md` 目录与各模式加载列表里移除 `frontier.md` 引用，避免失效路径。

写完后立即运行合规检查：

```bash
python <skill_dir>/scripts/cards.py check-skill
```

确保输出 `[OK]` 且无缺失文件警告。

## 2. Phase 5：独立洁净室三项验收测试

不要自己验收自己——**派一个全新、没有任何前置对话上下文的 subagent**，要求它**只凭刚生成的 `<skill_dir>`** 连续完成三个实战任务，暴露真实使用中的缺漏与矛盾。

### 洁净室验收 Agent Prompt 模板

```text
你要验收一个刚构建好的领域科研 Skill：严格按它自身的 SKILL.md 指示连续完成三个任务，检验它实际好不好用。你对这个领域的知识应当尽量只来自这个 Skill，这样才能测出 Skill 本身的质量。

Skill 路径：<skill_dir>
先读 <skill_dir>/SKILL.md，再按各工作模式要求加载 references，严格遵守证据纪律与 anti-defensive 行为规范。假设使用者是「<domain_name>」方向的研究者。

约束：
- <network_constraint: 如「本次验收不联网，查新仅对照本地语料并按要求如实说明」或「允许联网查新且与本地结果分开标注」>
- 使用者尚未提供具体算力与目标会议时，按 Skill 要求分资源档位给出假设，并在输出中列出待确认问题。
- 严禁修改 <skill_dir> 里的任何文件。

依次完成三个互相衔接的任务：
1. 模式 (B)：给出「<domain_name>」方向的 3 个具体 idea，并完成双轮查新与可行性评估（严格用 idea_playbook.md 的固定模板）。
2. 模式 (C)：从中挑选最值得做的一个 idea，设计完整实验方案（数据集与 split、分类基线、指标、主表草图、消融、效率/成本实验、预期审稿质疑与应对、MVE 停止条件）。**每条实验建议旁边必须附上论文名/简称、KEY、原文小节号/表号；尤其是每个基线，必须写明原作者当时为什么这么选（卡片没写则如实注明「原文未明说选型理由」）。**
3. 模式 (D) + 模式 (E)：为这个 idea 写一段英文 Introduction（自家尚未跑出的数字一律用 [TODO: …] 占位，绝不编造；附 move 标注和主张-证据对应表）；随后立即用模式 (E) 对这段引言连同实验方案进行冷酷自审（无实验结果时不打分，写清达标门槛）。

将三份完整输出分别保存到：
- <output_dir>/验收/1_ideas.md
- <output_dir>/验收/2_experiment_plan.md
- <output_dir>/验收/3_intro_and_review.md

最后返回一份简短、直接的验收报告：
1. 每个任务实际加载了哪些 reference（以及哪些是 SKILL.md 没列但不得不读的）；
2. Skill 中哪些地方指示不清、信息缺失、模板冲突、存在失效引用或让你卡住（精确到文件名和章节）；
3. 自审暴露出哪些严重问题；
4. 哪些设计特别好用。
```

### 验收后必查的 8 类高频缺陷（来自实战复盘）

收到验收报告后，逐条核对并直接修补 `<skill_dir>`：

1. **失效内部引用**：是否残留 `_work/`、临时切片名或不存在的章节号？（跑 `cards.py check-refs` 二次确认）
2. **模板冲突**：`anti_defensive.md`、`idea_playbook.md`（含其第 7 节示范）与 `SKILL.md` 的评估字段顺序、撞车定级判据是否完全一致？
3. **查新漏网**：是否兼顾「按机制词」与「按卖点/任务词」两轮检索？`frontier.md` 顶部是否有一行式快速索引表？
4. **模式加载清单不足**：验收 agent 是否被迫加载了 `SKILL.md` 某模式未列出的必备文件？按需补入 `SKILL.md`。
5. **数字刻度与防泄漏**：模式 (C) 是否明确要求核对 0–100 / 0–1 刻度、核对卡片第 8 节，以及无官方划分时的训练/评测防泄漏规则？
6. **无结果稿件打分**：模式 (E) 是否对只有 `[TODO]` 的草稿错误地打了具体分数？若是，收紧 `SKILL.md` 和 `reviewer_lens.md` 的硬指令。
7. **编造数字或引用**：检查 `验收/3_intro_and_review.md` 是否出现未标注来源的基线数字或虚构的自家实验数字。
8. **实验建议出处与章节定位缺失**：检查 `验收/2_experiment_plan.md` 是否只给干结论而不带「论文名 + KEY + §小节/表号」，尤其是基线部分是否写清了原作者当时的选型理由；同时抽查提到的章节号是否在卡片中真实存在，严禁伪造章节号。

修补后重跑一次：
```bash
python <skill_dir>/scripts/cards.py check-refs --corpus-dir <work_dir>/corpus --frontier-dir <work_dir>/frontier
python <skill_dir>/scripts/cards.py check-skill
```

## 3. Phase 6：输出 README、样本盲区清单与安装

1. 在 `<output_dir>/README.md`（注意放在 `<skill_dir>` 外面的项目根目录，保持 `<skill_dir>` 内部精简纯粹）写入：
   - 目录结构说明；
   - 语料覆盖统计（核心已建卡数、待补失败项、辅助前沿数、统计截止日期）；
   - 安装命令（`python install.py --list` / `python install.py all` / `--project`）；
   - 增量更新命令（`python scripts/corpus_sync.py new`）。
2. 若用户在 Phase 0 已授权安装，运行 `python <output_dir>/install.py <agents>`（先 `--dry-run` 确认目标路径，再实际安装）；若未授权，只跑 `--list` 和 `--dry-run`，把安装命令交给用户决定。
3. **反防御式最终交付报告**：直截了当列出：
   - **交付状态**：卡片数、校验结果、逐字引用回查总数、未完成/被跳过项（有缺必报，绝不粉饰）；
   - **三项验收结果摘要**：3 个 idea 的结论表、选中方案的实验设计要点、引言与自审抓出的真问题、已修与未修的 skill 缺陷；
   - **样本量盲区与补文献建议**：基于 `corpus_stats.md` 明确列出哪些会议（≤2 篇或 0 篇）、哪些子方向（≤3 篇）、哪些趋势判断样本不足，告诉用户接下来最该往语料里补哪几类文献；
   - **安装与后续增量更新入口**。
