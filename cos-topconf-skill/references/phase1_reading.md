# 第一阶段：Schema 定型、试点与并行精读规程

本文件指导 Phase 1 后半段（领域 Schema 设计）与 Phase 2（逐篇精读建卡 + 前沿摘要 + 统计与切片）。

## 1. 领域 Schema 与受控词表设计

在开始写任何一张卡片前，先通览 `_work/manifest.json` 中全部条目的标题、来源/会议、年份和材料类型，结合 `references/domain_adaptations.md` 为本领域起草 `<output_dir>/_work/domain_schema.json`：

1. **`subareas` 受控词表（8–18 个为宜）**
   - 键名用英文小写短横线（hyphen-case），如 `late-interaction`、`reward-modeling`、`benchmark`、`survey-analysis`。
   - 覆盖当前语料的所有主流子方向，粒度以「能区分研究路线、且不会每篇独成一类」为准；保留 `benchmark` 与 `survey-analysis` 等通用类型键。
   - 若语料中出现极少数无法归类的文献，卡片允许写 `other:<英文短语>`。
2. **`naming_norms`（名称规范写法）**
   - 列出本语料高频 benchmark/数据集的统一拼写（尤其区分版本 V1/V2/V3）、指标的标准写法（带 `@k` 或参数）、常用模型/工具的带规模写法。
3. **`stat_fields` 与 `show_training_flags`**
   - AI/ML/NLP/CV/IR 方向保留默认的 `eval_datasets` / `metrics` / `backbones` / `baselines` / `train_data` 及 `training_free` / `plug_and_play`。
   - 跨学科或非论文技术资料按 `references/domain_adaptations.md` 调整统计字段名称或关闭 `show_training_flags`。

把语料统计概览（核心 N 篇、辅助 M 篇、会议/年份分布、提取告警）连同拟定的 `subareas` 词表发给用户确认，随后运行脚手架：

```bash
python scripts/init_domain_skill.py \
  --output-dir "<output_dir>" \
  --slug "<skill_slug>" \
  --domain "<domain_name>" \
  --schema-file "<output_dir>/_work/domain_schema.json" \
  --source-config "<output_dir>/_work/source_config.json"
```

## 2. 按语料规模分档执行（Pilot-First 策略）

严禁在未验证模板适配度和开销前直接盲目铺开几十篇并行精读：

| 核心语料规模 | 执行策略 |
|---|---|
| **小规模（3–12 篇）** | 跳过单独试点，直接并行（或分 1–2 批）精读全部核心与辅助语料；综合阶段标注小样本提醒，不强行编造会议差异规律。 |
| **中规模（13–35 篇）** | 先跑 **2 篇核心 + 1 篇辅助**试点 → 验证卡片质量与 `cards.py validate` 零 ERROR → 确认无 schema 遗漏后全量并行精读。 |
| **大规模（36+ 篇）** | 先跑 **2–3 篇核心 + 1 篇辅助**试点 → 向用户汇报试点结果与预估开销，让用户确认「全量精读」还是「核心全读 + 辅助按摘要/引言速读」→ 获得点头后再全量并行开跑。 |

**并行调度方式**（按当前运行的 Agent 环境自适应）：
- 若环境支持动态工作流工具（如 `run_workflow` / `Workflow`）：写批处理脚本对 core 与 auxiliary 做 parallel fan-out，每篇独立 subagent。
- 若环境仅支持普通 subagent（如 `invoke_subagent` / `Agent`）：分批（每批 4–8 篇）并行派发独立 subagent，等待完成后再派下一批。
- 若环境不支持 subagent：按顺序逐篇精读并即时校验，每完成 5 篇落盘并汇报进度。

## 3. 核心论文精读 Agent Prompt 模板

向每个精读 subagent 下发以下指令（替换尖括号变量）：

```text
你要为一篇核心文献/资料写一张结构化精读卡片。这张卡片是本领域科研 Skill 的唯一事实来源，后续所有跨文献统计与结论都从它出发，准确性压倒一切：原文里找不到的东西一律写「未报告」，绝不推测，绝不用模型背景知识补。

文献：<title>
ID（key）：<key>
frontmatter 预设：venue: <venue>，year: <year>，role: <role>，track 默认 <track>。若 PDF 首页页眉/页脚写明了 Oral / Spotlight / Findings / Short / Resource / Survey 等，以原文为准。

## 材料（位于 <work_dir>/corpus/<key>/）
- fulltext.txt：全文（已按 160 字符折行）。必须从头读到尾，附录也要读——训练数据、算力、额外消融、Limitations 经常在附录。文件较长时分段读完，不要只读开头。
- layout.txt（如有）：保留版面的文本，表格列对齐。读主结果表、消融表、效率表数字时优先用它（先搜 "Table N" 定位），防止看错行列。
- meta.json：元信息。
- notes.md：配套笔记（如 AI 笔记），属于二手信息，只当线索；任何数字、名称、结论必须回原文核实，发现不一致记入第 8 节。

## 步骤
1. 先读 <skill_dir>/references/card_template.md，严格遵守 frontmatter 单行格式、8 个固定章节标题、受控词表和名称规范。
2. 读完全文后，把卡片写入 <skill_dir>/references/papers/<key>.md。
3. 运行机械校验直至零 ERROR：
   python <skill_dir>/scripts/cards.py validate <key> --corpus-dir <work_dir>/corpus
   - 若第 6 节引用句报错「原文里找不到」：回 fulltext.txt 逐字复制原句，不要改写或拼接两句。
   - 若第 4 节加粗数字报错「原文里找不到」：只加粗原文里原样出现的数字；自己算出的差值不要加粗，并注明「（自算）」。

## 易错点清单
- eval_datasets、baselines、backbones、train_data 只列这篇文献实际用到的，名称遵循模板规范。
- baselines 只列主结果表里的对比方法，不是 Related Work 里提过的所有工作。
- backbones 写本文方法自身使用的模型/底座；被当作对手的模型放 baselines。
- 第 4 节「实验」的每一项（数据集/split、基线、主结果、消融、效率、分析实验）都要保留原文小节号与表/图号（如 `§4.1`、`Table 2`、`Appendix B.1`）；尤其是**基线**一项，必须记录作者在设置小节里**为什么选这批基线、各自代表什么对照维度**（原文未明说则写「原文未明说选型理由」），方便后续出实验建议时直接回查原文。
- 主结果每条带 Table / Fig. 编号，并核对行（方法）与列（数据集/指标）。
- 第 5 节「写作」是本 Skill 的核心资产：摘要逐句、引言逐段按原文真实结构标注功能，不要套模板，段数句数要对得上。
- 第 6 节挑有复用价值的句式（立题、指局限、点 insight、报结果、写局限），不要挑平淡的事实句。
- 第 7 节必须把「作者自述」和「读者观察（审稿人视角弱点）」分开写。
- 只写这一张卡片文件，不要上网检索，不要修改其他文件。

完成后返回简短 JSON/要点：key、short_name、validate_passed、一句话定位、作者自述局限、读者观察弱点、笔记不一致之处、未报告字段。
```

## 4. 辅助 / 前沿语料摘要 Agent Prompt 模板

```text
读一篇辅助语料，返回结构化摘要（不写卡片文件）。它属于「<role_desc: 预印本前沿信号，不代表社区共识 | 奠基/谱系文献>」。

文献：<title>
ID（key）：<key>（日期：<date>）
材料位置：<work_dir>/frontier/<key>/（读完 fulltext.txt 正文，附录可略读；查表用 layout.txt；notes.md 只当线索）。

严格返回以下字段（只写原文有的内容，数字带表/图号，没有写「未报告」）：
- key / short_name / venue_status（原文标明的发表状态或 arXiv preprint）
- relevance（high / medium / low，衡量与「<domain_name>」的相关度）
- subareas（从 domain_schema.json 词表选 1–3 个）
- training_free（true / false）
- core_insight（一句话中文）
- method_summary（2–3 句中文）
- eval_datasets / baselines
- key_result（1–2 个最关键结果，带 Table/Fig. 编号）
- signal（具体说明：接的是哪类前作留下的问题，它的出现意味着哪个方向正在变挤或刚被打开）
- stated_limitations（作者明说的局限）

不要上网检索，不要写文件。
```

## 5. 失败处理与异常记录

- 若个别文献因 PDF 损坏、安全策略拦截、超时而未能建卡，**严禁编造或用二手笔记替代**。
- 将失败的 `key`、标题和原因记录到 `_work/failed_items.json`，在最终交付报告和 `README.md` 中明示为「待补项」，后续可通过 `corpus_sync.py new` 单独补跑。

## 6. 汇总、统计与切片（进入第二阶段前的必经闸门）

全量卡片完成后，按顺序执行以下 5 步：

1. **全量校验**（必须全部 OK）：
   ```bash
   python <skill_dir>/scripts/cards.py validate --corpus-dir <work_dir>/corpus
   ```
2. **整理别名表**：先跑一次 `cards.py stats` 预览频次表，检查是否存在同物异名（如大小写、括号带规模、缩写差异），只将确认完全等价的名称写入 `<skill_dir>/scripts/aliases.json`（不同版本号保持分开）。
3. **正式生成 `corpus_stats.md`**：
   ```bash
   python <skill_dir>/scripts/cards.py stats -o <skill_dir>/references/corpus_stats.md
   ```
4. **一键切片供跨论文综合使用**：
   ```bash
   python <skill_dir>/scripts/cards.py dump-sections -o <work_dir>/sections
   ```
   这一步生成 `index.txt`、`s1.md`–`s8.md`、`gaps.md`（均为临时工作文件，成品 references 严禁引用它们）。
5. **汇总 `references/frontier.md`**：
   - 按 `relevance`（`high` → `medium` → `low`）分组写入所有辅助语料摘要。
   - **顶部必须放一张一行式快速索引表**（`Key | 简称 | 日期/状态 | 相关度 | 子方向 | 一句话信号`），方便后续查新和模拟审稿快速定位，无需通读几百行正文！
   - 开头用醒目提示注明：「本文件收录预印本与辅助谱系文献，仅作前沿信号与谱系参考，不代表同行评审社区共识。」
