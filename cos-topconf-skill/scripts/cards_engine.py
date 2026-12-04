#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""通用论文/资料卡片引擎：校验、回查、统计、按节抽取、一键切片、Skill 合规检查。零第三方依赖。

用法：
  python cards.py validate [KEY ...] --corpus-dir DIR [--frontier-dir DIR]
  python cards.py check-refs --corpus-dir DIR [--frontier-dir DIR]
  python cards.py stats [-o references/corpus_stats.md]
  python cards.py section <1-8> [KEY ...] [--grep REGEX] [-o FILE]
  python cards.py dump-sections -o _work/sections
  python cards.py index
  python cards.py check-skill

配置读取自同目录的 domain_schema.json 和 aliases.json（缺省时使用内置通用配置）。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
PAPERS_DIR = SKILL_DIR / "references" / "papers"
SCHEMA_FILE = Path(__file__).resolve().parent / "domain_schema.json"
ALIASES_FILE = Path(__file__).resolve().parent / "aliases.json"

DEFAULT_SCHEMA = {
    "domain_name": "Generic Research Domain",
    "required_fields": [
        "key", "title", "short_name", "venue", "year", "track", "role",
        "paper_type", "subareas", "training_free", "plug_and_play",
        "backbones", "train_data", "eval_datasets", "metrics", "baselines", "code",
    ],
    "list_fields": ["subareas", "backbones", "train_data", "eval_datasets", "metrics", "baselines"],
    "subareas": {},
    "stat_fields": [
        {"field": "subareas", "title": "子方向", "min_count": 1},
        {"field": "eval_datasets", "title": "评测数据集 / benchmark", "min_count": 2},
        {"field": "metrics", "title": "评测指标", "min_count": 2},
        {"field": "backbones", "title": "方法使用的模型 / 底座 / 工具", "min_count": 2},
        {"field": "baselines", "title": "被当作基线的方法", "min_count": 2},
        {"field": "train_data", "title": "训练数据 / 构建语料", "min_count": 2},
    ],
    "show_training_flags": True,
    "min_quotes_paper": 3,
    "min_quotes_material": 2,
    "max_quote_words_en": 40,
    "max_quote_chars_cjk": 85,
    "min_fragment_chars": 10,
}

SECTIONS = {
    1: "元信息",
    2: "问题设定",
    3: "方法",
    4: "实验",
    5: "写作",
    6: "可复用的句子",
    7: "局限与未来方向",
    8: "核实备注",
}

FORBIDDEN_REF_PATTERNS = [
    (r"(?<![A-Za-z0-9_])_work/", "包含中间目录 `_work/` 的失效路径引用"),
    (r"(?<![A-Za-z0-9_/-])\bs[1-8]\.md\b", "引用了临时切片文件 `s1.md`–`s8.md`（正式 reference 不得指向临时切片）"),
    (r"(?<![A-Za-z0-9_/-])\bgaps\.md\b", "引用了临时汇总文件 `gaps.md`"),
    (r"(?<![A-Za-z0-9_/-])\bindex\.txt\b", "引用了临时索引文件 `index.txt`（请改用 `cards.py index`）"),
]


def load_schema() -> dict:
    schema = dict(DEFAULT_SCHEMA)
    if SCHEMA_FILE.exists():
        loaded = json.loads(SCHEMA_FILE.read_text(encoding="utf-8"))
        schema.update(loaded)
    return schema


# ----------------------------------------------------------------------------
# 卡片解析
# ----------------------------------------------------------------------------
def _split_list(raw: str) -> list[str]:
    items, buf, quote = [], "", ""
    for ch in raw:
        if quote:
            if ch == quote:
                quote = ""
            else:
                buf += ch
        elif ch in "\"'":
            quote = ch
        elif ch == ",":
            items.append(buf.strip())
            buf = ""
        else:
            buf += ch
    items.append(buf.strip())
    return [i for i in items if i]


def _scalar(raw: str):
    value = re.sub(r"\s+#.*$", "", raw).strip().strip("\"'")
    if value.lower() in ("true", "false"):
        return value.lower() == "true"
    return int(value) if value.isdigit() else value


def parse_card(path: Path) -> tuple[dict, str]:
    """返回 (frontmatter, 正文)。frontmatter 仅支持单行 key: value 和单行 [a, b] 列表。"""
    text = path.read_text(encoding="utf-8")
    match = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", text, re.S)
    if not match:
        raise ValueError("缺少 frontmatter（文件必须以 --- 开头）")
    meta: dict = {}
    for line in match.group(1).splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if ":" not in line or line[0] in " \t-":
            raise ValueError(f"frontmatter 只支持单行写法，这行不合法：{line!r}")
        name, raw = line.split(":", 1)
        raw = raw.strip()
        list_match = re.match(r"^\[(.*)\]\s*(#.*)?$", raw)
        meta[name.strip()] = _split_list(list_match.group(1)) if list_match else _scalar(raw)
    return meta, match.group(2)


def split_sections(body: str) -> dict[int, str]:
    parts = re.split(r"^## (\d)\.\s*(.+?)\s*$", body, flags=re.M)
    return {int(parts[i]): parts[i + 2].strip() for i in range(1, len(parts) - 2, 3)}


def card_paths(keys: list[str] | None = None) -> list[Path]:
    if keys:
        return [PAPERS_DIR / f"{k}.md" for k in keys]
    if not PAPERS_DIR.exists():
        return []
    return sorted(p for p in PAPERS_DIR.glob("*.md") if not p.name.startswith("_"))


def load_cards(keys: list[str] | None = None) -> list[tuple[dict, str]]:
    return [parse_card(p) for p in card_paths(keys)]


# ----------------------------------------------------------------------------
# 文本归一化与回查（同时兼容英文与中文语料）
# ----------------------------------------------------------------------------
def squash(text: str) -> str:
    """仅保留小写字母、数字和 CJK 汉字，抹平换行、连字符断词、连字与标点差异。"""
    norm = unicodedata.normalize("NFKC", text).lower()
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", norm)


def _is_cjk_heavy(text: str) -> bool:
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    return cjk > max(4, len(text) * 0.25)


def _find_fulltext_files(key: str, dirs: list[Path]) -> list[Path]:
    found = []
    for d in dirs:
        for fname in ("fulltext.txt", "layout.txt"):
            p = d / key / fname
            if p.exists():
                found.append(p)
    return found


def check_structure(meta: dict, body: str, stem: str, schema: dict) -> tuple[list[str], list[str]]:
    errors, warnings = [], []
    for name in schema["required_fields"]:
        if name not in meta:
            errors.append(f"frontmatter 缺字段 {name}")
    for name in schema["list_fields"]:
        if name in meta and not isinstance(meta[name], list):
            errors.append(f"{name} 必须是单行列表 [a, b]")
    if str(meta.get("key", "")) != stem:
        errors.append(f"key={meta.get('key')} 与文件名 {stem} 不一致")

    vocab = schema.get("subareas") or {}
    allowed_subareas = set(vocab.keys()) if isinstance(vocab, dict) else set(vocab)
    subs = meta.get("subareas") or []
    if isinstance(subs, list) and not subs:
        errors.append("subareas 不能为空")
    elif allowed_subareas:
        for sub in subs:
            if isinstance(sub, str) and sub not in allowed_subareas and not sub.startswith("other:"):
                errors.append(f"subareas 不在 domain_schema.json 受控词表里：{sub}")

    sections = split_sections(body)
    for num, title in SECTIONS.items():
        if num not in sections:
            errors.append(f"缺少章节「## {num}. {title}」")
        elif len(sections[num]) < 15:
            warnings.append(f"章节 {num} 内容过短")

    # 软提示：实验型论文的第 4 节应保留原文小节/表号，便于后续实验建议精准回溯
    sec4 = sections.get(4, "")
    is_non_exp = str(meta.get("paper_type", "")).lower() in ("note", "doc", "slides", "web_doc", "survey")
    if sec4 and not is_non_exp and "不适用" not in sec4:
        if not re.search(r"(?:§\s*\d|Section\s+\d|Sec\.\s*\d|Table\s+\d|Fig(?:ure)?\.?\s*\d|Appendix\s+[A-Z0-9]|第\s*\d+\s*节|表\s*\d)", sec4, re.I):
            warnings.append("第 4 节未检测到原文小节号或表/图号（如 §4.1 / Table 1），建议补充以便实验建议回溯原文")
    return errors, warnings


def check_quotes(section: str, squashed_texts: list[str], meta: dict, schema: dict) -> tuple[list[str], list[str]]:
    errors, warnings = [], []
    quotes = re.findall(r"^>\s*[\"“「](.+?)[\"”」]\s*(?:—|-|–|$)", section, flags=re.M)
    is_non_paper = str(meta.get("paper_type", "")).lower() in ("note", "doc", "slides", "web_doc", "tech_report")
    min_q = schema.get("min_quotes_material", 2) if is_non_paper else schema.get("min_quotes_paper", 3)
    if len(quotes) < min_q:
        errors.append(f"第 6 节只识别到 {len(quotes)} 句引用（至少需要 {min_q} 句，格式：> \"原句\" —〔功能：…〕）")
    min_frag = schema.get("min_fragment_chars", 10)
    max_en = schema.get("max_quote_words_en", 40)
    max_cjk = schema.get("max_quote_chars_cjk", 85)
    for quote in quotes:
        if _is_cjk_heavy(quote):
            if len(quote) > max_cjk:
                warnings.append(f"中文引用超过 {max_cjk} 字：{quote[:35]}…")
        elif len(quote.split()) > max_en:
            warnings.append(f"英文引用超过 {max_en} 词：{quote[:50]}…")
        for fragment in re.split(r"\[?(?:\.\.\.|…)\]?", quote):
            sq = squash(fragment)
            frag_threshold = min(6, min_frag) if _is_cjk_heavy(fragment) else min_frag
            if len(sq) >= frag_threshold and not any(sq in txt for txt in squashed_texts):
                errors.append(f"引用在原文里找不到（必须逐字摘录）：{fragment.strip()[:70]}")
    return errors, warnings


def check_numbers(section: str, raw_texts: list[str]) -> list[str]:
    """第 4 节加粗的数字必须在 fulltext.txt 或 layout.txt 中原样出现。"""
    haystacks = [re.sub(r"\s+", "", unicodedata.normalize("NFKC", raw)) for raw in raw_texts]
    missing = []
    for bold in re.findall(r"\*\*([^*\n]+)\*\*", section):
        for number in re.findall(r"\d+(?:\.\d+)?", bold):
            if len(number) >= 2 and not any(number in h for h in haystacks):
                missing.append(number)
    return [f"第 4 节加粗数字在原文里找不到：{', '.join(sorted(set(missing)))}"] if missing else []


def cmd_validate(args) -> None:
    schema = load_schema()
    dirs = [Path(d) for d in (args.corpus_dir, args.frontier_dir) if d]
    failed = 0
    paths = card_paths(args.keys)
    if not paths:
        sys.exit("未找到任何卡片文件（references/papers/*.md）。")

    for path in paths:
        if not path.exists():
            print(f"[ERROR] {path.stem}: 卡片不存在")
            failed += 1
            continue
        try:
            meta, body = parse_card(path)
        except ValueError as exc:
            print(f"[ERROR] {path.stem}: {exc}")
            failed += 1
            continue
        errors, warnings = check_structure(meta, body, path.stem, schema)
        sections = split_sections(body)
        ft_files = _find_fulltext_files(path.stem, dirs)
        if ft_files:
            raw_texts = [f.read_text(encoding="utf-8", errors="replace") for f in ft_files]
            sq_texts = [squash(t) for t in raw_texts]
            q_err, q_warn = check_quotes(sections.get(6, ""), sq_texts, meta, schema)
            errors += q_err + check_numbers(sections.get(4, ""), raw_texts)
            warnings += q_warn
        else:
            warnings.append("没有原文可对照，跳过引用句和数字回查（请传 --corpus-dir 指定导出目录）")
        failed += bool(errors)
        status = "ERROR" if errors else "OK"
        print(f"[{status}] {path.stem} {meta.get('short_name', '')}")
        for msg in errors:
            print(f"    ERROR {msg}")
        for msg in warnings:
            print(f"    warn  {msg}")
    print(f"-- {failed} 张卡片未通过" if failed else f"-- 全部通过（{len(paths)} 张）")
    sys.exit(1 if failed else 0)


# ----------------------------------------------------------------------------
# check-refs：核查综合文件里的逐字引用、key 存在性、临时路径泄漏
# ----------------------------------------------------------------------------
def _known_frontier_keys() -> set[str]:
    frontier = SKILL_DIR / "references" / "frontier.md"
    if not frontier.exists():
        return set()
    text = frontier.read_text(encoding="utf-8")
    keys = set(re.findall(r"^### ([A-Za-z0-9][A-Za-z0-9._-]{2,31})\s", text, flags=re.M))
    keys |= set(re.findall(r"^\|\s*`?([A-Za-z0-9][A-Za-z0-9._-]{2,31})`?\s*\|", text, flags=re.M))
    return keys


def cmd_check_refs(args) -> None:
    schema = load_schema()
    dirs = [Path(d) for d in (args.corpus_dir, args.frontier_dir) if d]
    card_keys = {p.stem for p in card_paths()}
    known = card_keys | _known_frontier_keys()
    fulltext_cache: dict[str, list[str]] = {}
    bad = 0

    ref_dir = SKILL_DIR / "references"
    skip_files = {"card_template.md", "corpus_stats.md"}
    min_frag = schema.get("min_fragment_chars", 10)

    for path in sorted(ref_dir.glob("*.md")):
        if path.name in skip_files:
            continue
        text = path.read_text(encoding="utf-8")
        file_errors = []

        # 1. 检查禁止的中间文件引用（防止 _work/ 或 s1.md 等泄漏到成品）
        for pat, desc in FORBIDDEN_REF_PATTERNS:
            for m in re.finditer(pat, text):
                line_no = text.count("\n", 0, m.start()) + 1
                file_errors.append(f"L{line_no} {desc}：{m.group(0)}")

        # 2. 检查反引号引用 `KEY ShortName` 中的 KEY（识别类似 Zotero 8 字符、DOC-XXXXXX、arXiv-...、WEB-XXXXXX）
        cited_candidates = re.findall(
            r"`((?:[A-Z0-9]{8}|DOC-[A-Z0-9]{6}|WEB-[A-Z0-9]{6}|BIB-[A-Z0-9]{6}|CSV-[A-Z0-9]{6}|LST-[A-Z0-9]{6}|arXiv-\d{4}\.\d{4,5}(?:v\d+)?))\s+[^`\n]+`",
            text,
        )
        for key in sorted(set(cited_candidates)):
            if key not in known:
                file_errors.append(f"引用了不存在的 key：{key}")

        # 3. 回查逐字引用 > "原句" — KEY 简称
        quotes = re.findall(
            r"^\s*>\s*[\"“「](.+?)[\"”」]\s*[—–-]+\s*`?([A-Za-z0-9][A-Za-z0-9._-]{2,31})\b",
            text,
            flags=re.M,
        )
        for quote, key in quotes:
            if key not in known:
                file_errors.append(f"引用句指向未知 key：{key}")
                continue
            if key not in fulltext_cache:
                ft_files = _find_fulltext_files(key, dirs)
                fulltext_cache[key] = [squash(f.read_text(encoding="utf-8", errors="replace")) for f in ft_files]
            if not fulltext_cache[key]:
                file_errors.append(f"{key}: 在 --corpus-dir / --frontier-dir 中找不到原文可对照")
                continue
            for fragment in re.split(r"\[?(?:\.\.\.|…)\]?", quote):
                sq = squash(fragment)
                frag_threshold = min(6, min_frag) if _is_cjk_heavy(fragment) else min_frag
                if len(sq) >= frag_threshold and not any(sq in txt for txt in fulltext_cache[key]):
                    file_errors.append(f"引用在原文里找不到 ({key})：{fragment.strip()[:80]}")

        bad += len(file_errors)
        status = "ERROR" if file_errors else "OK"
        print(f"[{status}] {path.name}: {len(quotes)} 句逐字引用")
        for msg in file_errors:
            print(f"    ERROR {msg}")

    print(f"-- 发现 {bad} 处问题" if bad else "-- 所有综合文件校验通过")
    sys.exit(1 if bad else 0)


# ----------------------------------------------------------------------------
# stats：从 frontmatter 动态生成频次表（自动适配任意年份与自定义统计字段）
# ----------------------------------------------------------------------------
def load_aliases() -> dict[str, dict[str, str]]:
    if not ALIASES_FILE.exists():
        return {}
    raw = json.loads(ALIASES_FILE.read_text(encoding="utf-8"))
    return {
        field: {alias.lower(): canon for canon, aliases in table.items() for alias in [canon, *aliases]}
        for field, table in raw.items()
        if not field.startswith("_") and isinstance(table, dict)
    }


def canonical(value: str, table: dict[str, str]) -> str:
    return table.get(value.lower(), value)


def frequency(cards: list[dict], field: str, aliases: dict) -> list[tuple[str, list[dict]]]:
    table = aliases.get(field, aliases.get("models", {}) if field in ("backbones", "baselines") else {})
    display: dict[str, str] = {}
    users: dict[str, list[dict]] = defaultdict(list)
    for meta in cards:
        vals = meta.get(field) or []
        if not isinstance(vals, list):
            vals = [vals]
        for name in {canonical(str(v), table) for v in vals if str(v).strip()}:
            folded = name.lower()
            display.setdefault(folded, name)
            if meta not in users[folded]:
                users[folded].append(meta)
    return sorted(((display[k], v) for k, v in users.items()), key=lambda kv: (-len(kv[1]), kv[0].lower()))


def freq_table(cards: list[dict], field: str, aliases: dict, min_count: int, years: list) -> list[str]:
    year_cols = [str(y) for y in years]
    header = "| 名称 | 篇数 | " + " | ".join(year_cols) + " | 使用的文献（key） |"
    sep = "|---|---" + "|---" * len(year_cols) + "|---|"
    rows = [header, sep]
    tail = []
    for name, metas in frequency(cards, field, aliases):
        if len(metas) < min_count:
            tail.append(f"{name} ({metas[0]['key']})")
            continue
        by_year = Counter(m.get("year") for m in metas)
        keys = ", ".join(f"{m['key']} {m.get('short_name', '')}".strip() for m in sorted(metas, key=lambda m: str(m["key"])))
        yc = " | ".join(str(by_year.get(y, 0)) for y in years)
        rows.append(f"| {name} | {len(metas)} | {yc} | {keys} |")
    if len(rows) == 2:
        rows.append("| （无达到阈值的条目） | 0 | " + " | ".join("0" for _ in years) + " | - |")
    if tail:
        rows += ["", f"仅出现 1 次（{len(tail)} 个）：" + "；".join(tail)]
    return rows


def cmd_stats(args) -> None:
    schema = load_schema()
    cards = [meta for meta, _ in load_cards()]
    if not cards:
        sys.exit("references/papers/ 下没有卡片，无法生成统计。")
    core = [m for m in cards if str(m.get("role", "core")) == "core"]
    if not core:
        core = cards
    aliases = load_aliases()
    years = sorted({m.get("year") for m in core if m.get("year") not in (None, "", "未报告")}, key=str)

    out = [
        "# 语料统计（自动生成，勿手改）",
        "",
        "由 `python scripts/cards.py stats -o references/corpus_stats.md` 从卡片 frontmatter 生成。",
        "新增卡片后重跑。频次只统计 `role: core` 的语料，**这些数字是本语料内的频次，不是全领域的统计**。",
        "",
        f"核心语料 {len(core)} 篇；奠基/其他卡片 {len(cards) - len(core)} 篇（不计入下表）。",
        "",
        "## 来源 / 会议 × 年份",
        "",
        "| 会议/来源 | " + " | ".join(str(y) for y in years) + " | 合计 | 样本量提示 |",
        "|---" + "|---" * len(years) + "|---|---|",
    ]
    venues: dict[str, Counter] = defaultdict(Counter)
    for m in core:
        venues[str(m.get("venue") or "未标注")][m.get("year")] += 1
    for venue, counter in sorted(venues.items(), key=lambda kv: -sum(kv[1].values())):
        total = sum(counter.values())
        hint = "样本不足（≤2），该会议/来源的写作结论不可靠" if total <= 2 else ("偏少（3–4），慎作普遍规律" if total <= 4 else "")
        yc = " | ".join(str(counter.get(y, 0)) for y in years)
        out.append(f"| {venue} | {yc} | {total} | {hint} |")

    out += ["", "## 文献 / 材料类型", "", "| 类型 | 篇数 |", "|---|---|"]
    out += [f"| {k} | {v} |" for k, v in Counter(str(m.get("paper_type", "unknown")) for m in core).most_common()]

    if schema.get("show_training_flags", True):
        flags = Counter()
        for m in core:
            y = m.get("year", "未知")
            flags[(y, "training_free")] += bool(m.get("training_free"))
            flags[(y, "plug_and_play")] += bool(m.get("plug_and_play"))
            flags[(y, "n")] += 1
        out += ["", "## training-free / plug-and-play", "", "| 年份 | 篇数 | training-free | plug-and-play |", "|---|---|---|---|"]
        for y in sorted({m.get("year", "未知") for m in core}, key=str):
            out.append(f"| {y} | {flags[(y, 'n')]} | {flags[(y, 'training_free')]} | {flags[(y, 'plug_and_play')]} |")

    for spec in schema.get("stat_fields", []):
        out += ["", f"## {spec['title']}", ""] + freq_table(core, spec["field"], aliases, int(spec.get("min_count", 2)), years)

    text = "\n".join(out) + "\n"
    if args.output:
        Path(args.output).write_text(text, encoding="utf-8")
        print(f"已写入 {args.output}（{len(core)} 篇核心语料）", file=sys.stderr)
    else:
        print(text)


# ----------------------------------------------------------------------------
# section / index / dump-sections
# ----------------------------------------------------------------------------
def format_section(number: int, keys: list[str] | None = None, grep: str | None = None) -> str:
    chunks = []
    for meta, body in load_cards(keys):
        content = split_sections(body).get(number)
        if content is None:
            continue
        if grep and not re.search(grep, content, re.I):
            continue
        subs = ", ".join(str(s) for s in (meta.get("subareas") or []))
        header = f"### {meta['key']} | {meta.get('short_name', '')} | {meta.get('venue', '')} {meta.get('year', '')} | {subs}"
        if grep:
            content = "\n".join(l for l in content.splitlines() if re.search(grep, l, re.I))
        chunks.append(f"{header}\n{content}\n")
    return "\n".join(chunks)


def cmd_section(args) -> None:
    text = format_section(args.number, args.keys or None, args.grep)
    if args.output:
        Path(args.output).write_text(text, encoding="utf-8")
    else:
        print(text)


def format_index() -> str:
    lines = []
    cards = load_cards()
    cards.sort(key=lambda c: ((c[0].get("subareas") or [""])[0], str(c[0].get("year", "")), str(c[0].get("key", ""))))
    for meta, _ in cards:
        flags = "".join(f for f, on in (("T", meta.get("training_free")), ("P", meta.get("plug_and_play"))) if on)
        subs = ", ".join(str(s) for s in (meta.get("subareas") or []))
        lines.append(
            f"{meta['key']} | {meta.get('venue', '-')} {meta.get('year', '-')} {meta.get('track', '')} | "
            f"{meta.get('paper_type', '-')} | {subs} | {flags or '-'} | {meta.get('short_name', '')} | {meta.get('title', '')}"
        )
    return "\n".join(lines) + ("\n" if lines else "")


def cmd_index(args) -> None:
    print(format_index(), end="")


def cmd_dump_sections(args) -> None:
    """一次性将所有卡片按节切出到临时目录（供跨论文综合阶段使用）。"""
    out_dir = Path(args.output)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "index.txt").write_text(format_index(), encoding="utf-8")
    for num in sorted(SECTIONS):
        (out_dir / f"s{num}.md").write_text(format_section(num), encoding="utf-8")

    # 汇总 gaps.md（每篇的一句话定位 + 第 7 节作者自述与读者观察）
    gap_chunks = ["# 全语料一句话定位与局限/弱点汇总（临时工作文件，供综合阶段使用）\n"]
    for meta, body in load_cards():
        h1 = re.search(r"^#\s+(.+)$", body, flags=re.M)
        one_line = h1.group(1).strip() if h1 else meta.get("title", "")
        s7 = split_sections(body).get(7, "（无第 7 节）")
        subs = ", ".join(str(s) for s in (meta.get("subareas") or []))
        gap_chunks.append(
            f"## {meta['key']} {meta.get('short_name', '')} ({meta.get('venue', '')} {meta.get('year', '')} | {subs})\n"
            f"- **定位**：{one_line}\n\n{s7}\n"
        )
    (out_dir / "gaps.md").write_text("\n".join(gap_chunks), encoding="utf-8")
    print(f"已导出切片到 {out_dir}（index.txt, s1.md–s8.md, gaps.md）", file=sys.stderr)


# ----------------------------------------------------------------------------
# check-skill：检查本 skill 的 SKILL.md 合规性（Antigravity / Claude Code / Codex 通用）
# ----------------------------------------------------------------------------
def cmd_check_skill(args) -> None:
    skill_md = SKILL_DIR / "SKILL.md"
    errors, warnings = [], []
    if not skill_md.exists():
        sys.exit(f"[ERROR] 找不到 {skill_md}")
    text = skill_md.read_text(encoding="utf-8")
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", text, re.S)
    if not m:
        sys.exit("[ERROR] SKILL.md 缺少 YAML frontmatter")
    fm = m.group(1)
    name_m = re.search(r"^name:\s*(.+)$", fm, flags=re.M)
    if not name_m:
        errors.append("frontmatter 缺少 name")
    else:
        name = name_m.group(1).strip().strip("\"'")
        if not re.match(r"^[a-z0-9-]+$", name) or name.startswith("-") or name.endswith("-") or "--" in name:
            errors.append(f"name '{name}' 必须为小写字母、数字和连字符（hyphen-case）")
        if len(name) > 64:
            errors.append(f"name 超过 64 字符：{len(name)}")

    # 简单提取 description（支持单行或 >- / > 多行块）
    desc_m = re.search(r"^description:\s*(?:[>|]-?\s*\n((?:[ \t]+.*\n?)+)|(.+))$", fm, flags=re.M)
    if not desc_m:
        errors.append("frontmatter 缺少 description")
    else:
        desc = re.sub(r"\s+", " ", (desc_m.group(1) or desc_m.group(2) or "")).strip()
        if len(desc) > 1024:
            errors.append(f"description 超过 1024 字符（当前 {len(desc)}）")
        if "<" in desc or ">" in desc:
            errors.append("description 不能包含尖括号 < 或 >")

    expected_refs = [
        "paradigms.md", "datasets_metrics.md", "writing_style.md",
        "anti_defensive.md", "idea_playbook.md", "reviewer_lens.md",
        "corpus_stats.md", "card_template.md",
    ]
    for rf in expected_refs:
        if not (SKILL_DIR / "references" / rf).exists():
            warnings.append(f"缺少 references/{rf}")

    if errors:
        for e in errors:
            print(f"[ERROR] {e}")
        sys.exit(1)
    for w in warnings:
        print(f"[warn]  {w}")
    print(f"[OK] {skill_md} frontmatter 合规")


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="论文/资料卡片工具：校验 / 回查 / 统计 / 抽取 / 切片")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("validate", help="结构校验 + 引用句与加粗数字回查原文")
    p.add_argument("keys", nargs="*")
    p.add_argument("--corpus-dir", help="核心语料导出目录（含 {key}/fulltext.txt）")
    p.add_argument("--frontier-dir", help="辅助语料导出目录（可选）")
    p.set_defaults(func=cmd_validate)

    p = sub.add_parser("check-refs", help="综合文件逐字引用、key 存在性与失效路径回查")
    p.add_argument("--corpus-dir", required=True, help="核心语料导出目录")
    p.add_argument("--frontier-dir", help="辅助语料导出目录（可选）")
    p.set_defaults(func=cmd_check_refs)

    p = sub.add_parser("stats", help="从 frontmatter 生成频次统计")
    p.add_argument("-o", "--output")
    p.set_defaults(func=cmd_stats)

    p = sub.add_parser("section", help="抽出各卡片的某一节")
    p.add_argument("number", type=int, choices=sorted(SECTIONS))
    p.add_argument("keys", nargs="*")
    p.add_argument("--grep", help="只输出匹配该正则的行")
    p.add_argument("-o", "--output", help="写入文件")
    p.set_defaults(func=cmd_section)

    p = sub.add_parser("dump-sections", help="一次性导出 index.txt / s1..s8.md / gaps.md")
    p.add_argument("-o", "--output", required=True)
    p.set_defaults(func=cmd_dump_sections)

    sub.add_parser("index", help="卡片一览").set_defaults(func=cmd_index)
    sub.add_parser("check-skill", help="检查 SKILL.md 合规性").set_defaults(func=cmd_check_skill)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
