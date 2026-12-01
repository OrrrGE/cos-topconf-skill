# 跨学科与非论文资料适配指南

`cos顶会skill` 的核心骨架（8 节卡片 + 机械回查 + 6 大综合手册 + 5 工作模式 + Anti-defensive）适用于任何研究方向，但不同学科和材料形态的 frontmatter 字段、实验重心与写作结构存在差异。在 Phase 1 制定 `domain_schema.json` 前按本指南微调，**不要生搬硬套 AI/ML 术语到其他领域**。

## 1. 按研究学科的微调映射

| 学科 / 方向 | `backbones` 字段语义 | `eval_datasets` / `metrics` 语义 | `show_training_flags` | 写作与审稿重点微调 |
|---|---|---|---|---|
| **AI / ML / NLP / CV / IR / 多模态** | 骨干模型 / VLM / LLM / 检索器 / 生成器 | Benchmark、数据集、nDCG / Acc / F1 / Pass@1 等 | `true`（关注 training-free / plug-and-play） | 重点关注饱和基准、同底座/同数据公平对比、效率（延迟/显存/token）、LLM-judge 人工核验 |
| **系统 / 体系结构 / 数据库 / 安全（OSDI, SOSP, SIGMOD, CCS, IEEE S&P）** | 硬件平台 / 引擎 / 框架 / OS / 协议栈 | Workload / Trace / 基准测试（YCSB, TPC-H, SPEC, CVE 集）；吞吐、P99 延迟、内存、开销 | `false`（改关注 deployability / compatibility） | 卡片第 3 节侧重「系统架构、关键抽象、不变量/安全模型」；第 4 节侧重端到端吞吐-延迟曲线、扩展性、开销分解与真实故障/攻击评测 |
| **理论计算机 / 统计机器学习理论（STOC, FOCS, COLT, NeurIPS Theory）** | 核心数学工具 / 证明技术（如 PAC-Bayes、信息论下界） | 问题类 / 假设条件；样本复杂度、遗憾界（Regret）、收敛率、tightness | `false` | 卡片第 3 节写「主定理陈述、核心假设与证明主干」；第 4 节写「上下界对比、紧性（tightness）与数值验证」；`datasets_metrics.md` 侧重假设清单、已知界对照表与开放问题 |
| **HCI / 可视化 / 软件工程实证（CHI, UIST, VIS, ICSE, FSE）** | 原型系统 / 研究工具 / 分析框架 | 被试规模（N）、用户研究设计（within/between-subject）、任务完成率、NASA-TLX、质性编码 | `false` | 重点记录伦理/IRB、招募偏差、效应量与统计检验（ANOVA / Wilcoxon）、生态效度（ecological validity） |
| **生物 / 医学 / 材料 / 科学计算（Nature, Science, Cell, Bioinformatics）** | 实验平台 / 测序或表征技术 / 模拟与预测模型 | 队列规模、样本来源、独立外部验证集、AUROC / Sensitivity / 湿实验验证 | 按需 | 重点关注数据泄漏（患者级/分子骨架级划分）、批次效应、外部队列泛化、统计检验与可重复性 |

## 2. 自定义 `domain_schema.json` 示例（以系统方向为例）

在 `domain_schema.json` 中保持 `required_fields` 简洁兼容，仅调整 `subareas`、`naming_norms`、`stat_fields` 的中文标题和 `show_training_flags`：

```json
{
  "domain_name": "LLM 推理系统与服务引擎",
  "skill_slug": "llm-serving-systems-research",
  "show_training_flags": false,
  "subareas": {
    "kv-cache-mgmt": "KV Cache 管理、压缩与换出",
    "scheduling-batching": "连续批处理、调度与抢占",
    "prefill-decode-disagg": "Prefill/Decode 分离架构",
    "speculative-decoding": "投机解码与并行采样",
    "kernel-quantization": "算子融合、低比特量化与通信优化",
    "benchmark-trace": "负载基准与真实 Trace 分析"
  },
  "stat_fields": [
    {"field": "subareas", "title": "子方向", "min_count": 1},
    {"field": "eval_datasets", "title": "评测负载 / Trace", "min_count": 2},
    {"field": "metrics", "title": "性能指标（TTFT / TPOT / 吞吐等）", "min_count": 2},
    {"field": "backbones", "title": "测试模型与硬件平台", "min_count": 2},
    {"field": "baselines", "title": "对比系统引擎", "min_count": 2}
  ]
}
```

## 3. 非论文资料（技术报告 / 博客 / 文档 / 读书笔记 / 课件）的适配

当用户提供的语料包含技术报告、开源文档、架构博文或非顶会资料（或纯资料混合语料）时：

1. **分类标明**：在卡片 frontmatter 中将 `paper_type` 设为 `tech_report`、`doc`、`slides` 或 `note`，`venue` 填实际机构/来源（如 `Anthropic Engineering`、`DeepSeek TechReport`、`Internal Doc`）。
2. **8 节标题保持不变**（保证 `cards.py` 抽取与统计零改动），内容自然映射：
   - 第 2 节「问题设定」→ 解决什么工程/业务/知识痛点、依据是什么现象或瓶颈；
   - 第 3 节「方法」→ 核心架构、关键机制、设计取舍与前提条件；
   - 第 4 节「实验」→ 若含基准测试或线上实测则照实记录并加粗原文数字；若为纯概念/文档材料，写 `不适用（非实验类材料）` 并记录文中的案例或佐证；
   - 第 5 节「写作」→ 记录其论证结构、开头钩子、图示类型与行文风格，使成品 skill 同样掌握这类材料的表达逻辑；
   - 第 6 节「可复用的句子」→ 至少摘录 2 句（`min_quotes_material: 2`），支持英文和中文原文逐字回查。
3. **综合文件不强行硬套「会议差异」**：若语料主要是技术报告或企业文档，`writing_style.md` 第 8 节改写为「不同来源/载体的写作风格差异」，`reviewer_lens.md` 的质疑维度侧重技术可行性、边界条件、基准公平性与工程落地质疑。
