#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一键初始化目标研究领域的 Skill 骨架。

从 cos-topconf-skill/assets/ 和 scripts/cards_engine.py 生成一个独立的领域 Skill 项目：
  {output_dir}/
    ├── {skill_slug}/
    │   ├── references/
    │   │   ├── papers/
    │   │   └── card_template.md    # 已注入本领域的 subareas 受控词表与命名规范
    │   └── scripts/
    │       ├── cards.py            # 复制自 cards_engine.py
    │       ├── corpus_sync.py      # 复制自 assets/corpus_sync_template.py
    │       ├── domain_schema.json  # 本领域受控词表、必填字段与统计配置
    │       ├── source_config.json  # 本领域数据源配置（用于后续增量更新）
    │       └── aliases.json        # 统计别名表初始模板
    ├── install.py                  # 复制并定制 SKILL_NAME 的多 agent 安装脚本
    ├── _work/                      # 中间产物目录
    └── 验收/                        # 洁净室三项验收输出目录

用法：
  python init_domain_skill.py \\
    --output-dir D:/skills/rlvr-skill \\
    --slug rlvr-reasoning-research \\
    --domain "LLM 强化学习推理（RLVR）" \\
    --schema-file _work/domain_schema.json \\
    --source-config _work/source_config.json
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from pathlib import Path

META_SKILL_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = META_SKILL_DIR / "assets"
CARDS_ENGINE = Path(__file__).resolve().parent / "cards_engine.py"


def validate_slug(slug: str) -> None:
    if not re.match(r"^[a-z0-9-]+$", slug) or slug.startswith("-") or slug.endswith("-") or "--" in slug:
        sys.exit(f"[ERROR] --slug '{slug}' 必须是小写字母、数字和连字符（hyphen-case），例如 'llm-rl-research'")
    if len(slug) > 64:
        sys.exit(f"[ERROR] --slug 超过 64 字符：{len(slug)}")


def render_subareas_table(subareas: dict[str, str]) -> str:
    if not subareas:
        return "| `core-method` | 核心方法（请在正式精读前按语料补全受控词表） |\n| `benchmark` | Benchmark / 数据集 |\n| `survey-analysis` | 综述 / 分析 / 复现 |"
    rows = [f"| `{k}` | {v} |" for k, v in subareas.items()]
    return "\n".join(rows)


def render_naming_norms(norms: dict) -> str:
    if not norms:
        return (
            "- **Benchmark / 数据集**：以语料中高频论文的标准写法为准，版本号（如 V1 / V2）分开。\n"
            "- **指标**：保留参数或截断位（如 `Pass@1`、`nDCG@5`、`mAP@50`、`F1`）。\n"
            "- **模型 / 工具**：带参数规模或版本（如 `Qwen2.5-7B`、`Llama-3.1-8B`）。"
        )
    lines = []
    for k, v in norms.items():
        if isinstance(v, list):
            joined = "、".join(f"`{x}`" for x in v)
            lines.append(f"- **{k}**：{joined}；其余用原文名称。")
        else:
            lines.append(f"- **{k}**：{v}")
    return "\n".join(lines)


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="初始化目标研究领域的 Skill 项目骨架")
    parser.add_argument("--output-dir", required=True, help="项目根目录（在其下创建 {slug}/、install.py、_work/、验收/）")
    parser.add_argument("--slug", required=True, help="目标 Skill 的 hyphen-case 名称（用于目录名与 frontmatter name）")
    parser.add_argument("--domain", required=True, help="研究方向中文/英文名称")
    parser.add_argument("--schema-file", help="自定义 domain_schema.json 路径（含 subareas、naming_norms 等）")
    parser.add_argument("--source-config", help="数据源配置 JSON 路径（写入 scripts/source_config.json 供增量更新使用）")
    parser.add_argument("--force", action="store_true", help="允许覆盖已存在的模板文件（不会删除已有 papers/*.md）")
    args = parser.parse_args()

    validate_slug(args.slug)
    out_root = Path(args.output_dir).resolve()
    skill_dir = out_root / args.slug
    scripts_dir = skill_dir / "scripts"
    refs_dir = skill_dir / "references"
    papers_dir = refs_dir / "papers"

    for d in (scripts_dir, papers_dir, out_root / "_work", out_root / "验收"):
        d.mkdir(parents=True, exist_ok=True)

    # 1. 加载或构造 domain_schema.json
    if args.schema_file:
        schema = json.loads(Path(args.schema_file).read_text(encoding="utf-8"))
    else:
        schema = {
            "domain_name": args.domain,
            "skill_slug": args.slug,
            "required_fields": [
                "key", "title", "short_name", "venue", "year", "track", "role",
                "paper_type", "subareas", "training_free", "plug_and_play",
                "backbones", "train_data", "eval_datasets", "metrics", "baselines", "code",
            ],
            "list_fields": ["subareas", "backbones", "train_data", "eval_datasets", "metrics", "baselines"],
            "subareas": {
                "core-method": "核心方法与架构创新",
                "training-data": "训练策略与数据构建",
                "efficiency": "效率优化、压缩与加速",
                "benchmark": "Benchmark / 评测集",
                "survey-analysis": "综述、复现与诊断分析",
            },
            "naming_norms": {},
            "stat_fields": [
                {"field": "subareas", "title": "子方向", "min_count": 1},
                {"field": "eval_datasets", "title": "评测数据集 / benchmark", "min_count": 2},
                {"field": "metrics", "title": "评测指标", "min_count": 2},
                {"field": "backbones", "title": "方法使用的模型 / 底座 / 工具", "min_count": 2},
                {"field": "baselines", "title": "被当作基线的方法", "min_count": 2},
                {"field": "train_data", "title": "训练数据 / 构建语料", "min_count": 2},
            ],
            "show_training_flags": True,
        }
    schema.setdefault("domain_name", args.domain)
    schema.setdefault("skill_slug", args.slug)
    (scripts_dir / "domain_schema.json").write_text(json.dumps(schema, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # 2. source_config.json（增量更新配置）
    if args.source_config:
        src_cfg = json.loads(Path(args.source_config).read_text(encoding="utf-8"))
    else:
        src_cfg = {
            "_comment": "配置增量更新来源：支持 zotero / folder / mixed，按实际数据源填写。",
            "mode": "folder",
            "zotero": {
                "api": "http://127.0.0.1:23119/api/users/0",
                "core_tags": [],
                "core_collections": [],
                "frontier_tag_prefixes": [],
                "frontier_collections": [],
            },
            "folder": {
                "core_dirs": [],
                "frontier_dirs": [],
                "dirs": [],
            },
        }
    (scripts_dir / "source_config.json").write_text(json.dumps(src_cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # 3. aliases.json（仅不存在或 --force 时写）
    aliases_dst = scripts_dir / "aliases.json"
    if not aliases_dst.exists() or args.force:
        aliases_starter = {
            "_comment": "cards.py stats 用的别名表：{字段: {规范名: [别名...]}}。models 同时用于 backbones 和 baselines。只合并确定是同一个对象的写法；不同版本号保持分开。",
            "eval_datasets": {},
            "metrics": {},
            "models": {},
        }
        aliases_dst.write_text(json.dumps(aliases_starter, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # 4. 复制 cards.py 和 corpus_sync.py
    shutil.copy2(CARDS_ENGINE, scripts_dir / "cards.py")
    sync_tpl = ASSETS_DIR / "corpus_sync_template.py"
    if sync_tpl.exists():
        shutil.copy2(sync_tpl, scripts_dir / "corpus_sync.py")

    # 5. 渲染 card_template.md
    card_tpl = (ASSETS_DIR / "card_template.md").read_text(encoding="utf-8")
    rendered_card = (
        card_tpl.replace("{{DOMAIN_NAME}}", args.domain)
        .replace("{{SUBAREAS_TABLE}}", render_subareas_table(schema.get("subareas") or {}))
        .replace("{{NAMING_NORMS}}", render_naming_norms(schema.get("naming_norms") or {}))
    )
    card_dst = refs_dir / "card_template.md"
    if not card_dst.exists() or args.force:
        card_dst.write_text(rendered_card, encoding="utf-8")

    # 6. 渲染 install.py
    install_tpl = (ASSETS_DIR / "install_template.py").read_text(encoding="utf-8")
    rendered_install = install_tpl.replace("{{SKILL_SLUG}}", args.slug).replace("{{DOMAIN_NAME}}", args.domain)
    (out_root / "install.py").write_text(rendered_install, encoding="utf-8")

    print(f"[OK] 已初始化领域 Skill 骨架：{skill_dir}")
    print(f"     - 卡片脚本：{scripts_dir / 'cards.py'}")
    print(f"     - 增量同步：{scripts_dir / 'corpus_sync.py'}")
    print(f"     - 领域模式：{scripts_dir / 'domain_schema.json'}")
    print(f"     - 卡片模板：{card_dst}")
    print(f"     - 安装脚本：{out_root / 'install.py'}")


if __name__ == "__main__":
    main()
