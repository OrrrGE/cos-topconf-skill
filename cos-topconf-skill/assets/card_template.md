# 论文 / 资料卡片模板与填写规范（{{DOMAIN_NAME}}）

每篇核心论文（或核心技术资料）一张卡片，文件名 `references/papers/{key}.md`。卡片是所有综合文件（`paradigms.md` / `datasets_metrics.md` / `writing_style.md` / `anti_defensive.md` / `idea_playbook.md` / `reviewer_lens.md`）的唯一事实来源，因此：

- **只写原文里能找到的东西。** 配套笔记（如 Zotero AI 笔记、读书笔记）只当阅读线索，任何数字、数据集名、基线名、引文都必须回到原文核实。
- 原文里找不到的字段写 `未报告`，不要推测，不要用模型背景知识补。
- 写完后必须运行校验：`python scripts/cards.py validate {key} --corpus-dir <导出目录>`，有 ERROR 就改到通过。

## frontmatter（机器统计用，格式必须严格）

每个字段单行。列表用 `[a, b, c]` 单行写法；没有就写 `[]`。名称尽量遵循下方规范写法，方便跨文献统计。

```yaml
---
key: KEY_ID
title: "Full Paper or Document Title"
short_name: ShortName
venue: ICLR                # 会议/期刊/来源简称（如 ICLR / NeurIPS / CVPR / ACL / SIGIR / Nature / TechReport / Doc）
year: 2026
track: Main                # Oral / Spotlight / Main / Findings / Short / Resource / Survey / TechReport；原文未写填 Main
role: core                 # core | foundational（奠基工作，不计入核心频次表）
paper_type: method         # method | benchmark | method+benchmark | survey | reproducibility | analysis | tech_report | doc
subareas: [subarea-1]      # 从下方受控词表选 1–3 个，最主要的放第一个
training_free: false       # 方法主体无需训练/微调任何参数才填 true；benchmark/survey/doc 填 false
plug_and_play: false       # 能不改动地套在现有框架/模型上才填 true；benchmark/survey/doc 填 false
backbones: []              # 本文方法自身使用的核心模型/底座/平台（带规模或版本）；被当作对手的放 baselines
train_data: []             # 训练/微调用的数据集或语料；无训练写 []
eval_datasets: []          # 评测用的 benchmark / 数据集 / 测试套件
metrics: []                # 评测指标（带上 @k 等关键参数）
baselines: []              # 主结果表里对比的方法（不是 Related Work 提过的所有工作）
code: 未报告                # 原文给出的代码/数据仓库地址；没有写 未报告
---
```

### subareas 受控词表（{{DOMAIN_NAME}}）

| 值 | 含义 |
|---|---|
{{SUBAREAS_TABLE}}

确实都不贴切时可以写 `other:<英文短语>`。

### 名称规范写法

{{NAMING_NORMS}}

## 正文结构（标题必须原样保留，脚本按编号抽取）

```markdown
# {short_name}: {一句话中文定位：做了什么、凭什么成立/中稿}

## 1. 元信息
- **标题句式**：如「Name: 名词短语副标题」「疑问句」「陈述句」，说明副标题里放了什么（任务 / 方法 / 卖点）
- **会议/来源与年份**：
- **文献/材料类型**：

## 2. 问题设定
- **任务定义**：输入、输出、问题边界或对象粒度
- **声称的 gap**：现有方法/方案哪里不行（用作者原始逻辑）
- **gap 的证据类型**：pilot study / 统计数据 / 失败案例图 / 理论证明 / 工程瓶颈实测 / 引用他人结论 / 无证据直接断言。写明位置（Fig. 1、Table 1、§1 第 3 段）与具体内容

## 3. 方法
- **核心 insight（一句话）**：
- **模块组成 / 核心设计**：每个模块或阶段一行，写清输入输出与职责
- **training-free / plug-and-play**：
- **核心模型 / 底座 / 工具（backbone）**：
- **训练数据 / 构建语料**：规模、来源、构造方式；无训练写 `无（training-free）` 或 `不适用`
- **算力 / 硬件环境**：GPU/CPU 型号与数量、训练时长、batch size；未写填 `未报告`

## 4. 实验
- **数据集与 split / 测试环境**：注明原文小节/表号（如 `§4.1, Table 1`）
- **指标**：注明出处小节（如 `§4.1`）
- **基线**：按类别分组列出，**每组或代表基线注明原文小节/表号（如 `§4.1 / Table 2`）以及作者选择/分组这批基线的理由**（如「代表纯文本上限 / 同 backbone 免训练对照 / SOTA 端到端流水线」；原文未明说选型理由则写 `原文未明说选型理由`）
- **主结果**：3–6 条，每条格式 `[§小节 / Table N / Fig. N] 说明，本文 = **数字**，最强基线 X = **数字**`。**注意：只有原文里原样出现的数字才能加粗；自己计算的差值不要加粗并注明「（自算）」**
- **消融项**：逐项列出消了什么、掉多少，注明原文小节/表号（如 `§4.3, Table 4`）
- **效率 / 成本指标**：延迟、吞吐、显存、存储、API 成本等，注明原文小节/表号；没做写 `未报告效率实验`
- **分析实验类型**：超参敏感性、跨分布泛化、可视化、错误分析、case study、人工评测等，每项附原文小节/图/表号（含附录如 `Appendix B.2`）
- **实验章节顺序**：保留原文小节编号顺序列出（如 `§4.1 Setup → §4.2 Main Results → §4.3 Ablation → §4.4 Efficiency → §4.5 Analysis`）

## 5. 写作
- **摘要句子功能拆解**：逐句编号，`S1 [背景]`、`S2 [现有局限]`、`S3 [核心 insight/方法]`、`S4 [主结果]` … 每句一行，功能标签 + 10 字以内概括（非论文材料可拆解开头导语/Executive Summary）
- **引言 move**：逐段编号，`P1 [背景]`、`P2 [主流范式]`、`P3 [带证据的局限]`、`P4 [insight]`、`P5 [方法]`、`P6 [结果]`、`P7 [贡献]` … 照原文实际段落结构写，不要套模板
- **Figure 1 类型**：范式对比图 / pilot 结果图 / 方法总览图 / 性能-效率散点图 / 任务示例图 / 系统架构图 / 无
- **贡献列表写法**：几条、是否 bullet、每条开头动词、是否带数字
- **Related Work 分组**：小节标题原样列出，注明位置（引言后 / 实验后 / 附录 / 无）
- **方法章节符号习惯**：核心变量、对象、目标函数等怎么记
- **Limitations**：位置（独立章节 / 结论末尾 / 附录 / 无）、篇幅、是正面写成未来方向还是防御式

## 6. 可复用的句子
3–5 句原文短句（英文每句不超过 40 词，中文不超过 85 字；必须逐字照录自原文，不要改写或拼接），格式：

> "原句" —〔功能：提出问题 / 揭示局限 / 点出 insight / 介绍方法 / 描述结果 / 陈述贡献 / 承认局限〕（§位置）

## 7. 局限与未来方向
- **作者自述**：Limitations / Future Work / Conclusion 里明说的局限与未来方向
- **读者观察**：作者没承认、但审稿人会攻击的弱点（明确标出这是读者判断），例如饱和基准、基线不公平、缺效率对比、训练/评测泄漏、主张超证据、依赖闭源模型、无方差/显著性

## 8. 核实备注
- 配套笔记（如 AI 笔记）与原文不一致之处（没有写「无」）
- 原文未找到、因此填了 `未报告` 的字段
- 原文提取造成的不确定（如表格错位、公式丢失）及原文自身的前后数字矛盾
```

## 篇幅与特殊类型适配

- 正文 900–1600 字（中文为主，专业术语、数据集名、模型名、英文句式保留原文）。
- `benchmark` / `survey` / `analysis` / `tech_report` / `doc` 论文保留相同 8 个一级编号标题（脚本按编号抽取），仅将第 3 节内容灵活写为「构建流程 / 分类框架 / 核心论点架构」，第 4 节写为「评测发现 / 对比实证 / 案例证据」，无实验的材料写 `不适用（非实验类材料）`。
