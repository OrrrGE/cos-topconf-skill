#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""领域 Skill 增量同步工具（支持 Zotero 本地 API / 本地文件夹 / 混合源）。

读取同目录的 source_config.json，提供增量发现与原文导出：
  python corpus_sync.py new                           # 列出尚未建卡的新增核心文献/资料
  python corpus_sync.py list [--role core|frontier]   # 列出当前源中全部去重条目
  python corpus_sync.py dump --new -o _work           # 一键导出所有待补新条目
  python corpus_sync.py dump KEY1 KEY2 -o _work       # 导出指定条目
  python corpus_sync.py fulltext KEY [-o out.txt]     # 查看/导出单篇原文（用于回查数字）
  python corpus_sync.py notes KEY                     # 查看配套笔记（二手线索）

零强制第三方依赖；Zotero 连接强制绕过系统代理（ProxyHandler({})）。
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import shutil
import subprocess
import sys
import textwrap
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_DIR = SCRIPT_DIR.parent
CONFIG_FILE = SCRIPT_DIR / "source_config.json"
DEFAULT_PAPERS_DIR = SKILL_DIR / "references" / "papers"
PAGE_SIZE = 100
MIN_PREFIX_LEN = 25
SUPPORTED_EXTS = {".pdf", ".md", ".markdown", ".txt", ".tex", ".html", ".htm", ".docx", ".pptx"}
NOTE_SUFFIXES = ("_notes.md", ".notes.md", "_note.md", ".note.md")
_NO_PROXY = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def load_config() -> dict:
    if not CONFIG_FILE.exists():
        sys.exit(f"[sync] 找不到 {CONFIG_FILE}，请先配置数据源。")
    return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))


def norm_title(title: str) -> str:
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", title.lower())


def same_paper(a: str, b: str) -> bool:
    if not a or not b:
        return False
    short, long_ = sorted((a, b), key=len)
    if short == long_:
        return True
    min_len = 10 if re.search(r"[\u4e00-\u9fff]", short) else MIN_PREFIX_LEN
    return len(short) >= min_len and long_.startswith(short)


def wrap_text(text: str, width: int = 160) -> str:
    return "\n".join(
        textwrap.fill(line, width=width, break_long_words=False, break_on_hyphens=False) if len(line) > width else line
        for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    )


def html_to_text(raw: str) -> str:
    raw = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", "", raw)
    text = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</h[1-6]>|</li>|</tr>", "\n", raw)
    text = re.sub(r"(?i)</t[dh]>", " | ", text)
    text = re.sub(r"<[^>]+>", "", text)
    return re.sub(r"\n{3,}", "\n\n", html.unescape(text)).strip()


def is_peer_reviewed(venue: str) -> bool:
    v = (venue or "").strip().lower()
    return bool(v) and not any(m in v for m in ("arxiv", "biorxiv", "medrxiv", "ssrn", "preprint"))


def make_id(prefix: str, seed: str) -> str:
    return f"{prefix}-{hashlib.sha1(seed.encode('utf-8')).hexdigest()[:6].upper()}"


# ----------------------------------------------------------------------------
# Zotero 访问（只读，绕过系统代理）
# ----------------------------------------------------------------------------
def _zget(api: str, path: str, **params) -> tuple[int, dict, bytes]:
    q = urllib.parse.urlencode([(k, v) for k, v in params.items() if v is not None], doseq=True)
    url = f"{api}{path}" + (f"?{q}" if q else "")
    try:
        with _NO_PROXY.open(urllib.request.Request(url), timeout=60) as resp:
            return resp.status, dict(resp.headers.items()), resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers.items()), exc.read()
    except urllib.error.URLError as exc:
        sys.exit(
            f"[zotero] 连不上 {api}：{exc}\n"
            "请确认 Zotero 已启动，且勾选了「允许此计算机上的其他应用程序与 Zotero 通讯」。"
        )


def _zpaged(api: str, path: str, **params) -> list[dict]:
    out, start = [], 0
    while True:
        st, hdrs, body = _zget(api, path, limit=PAGE_SIZE, start=start, **params)
        if st != 200:
            raise LookupError(f"{path} -> HTTP {st}")
        batch = json.loads(body.decode("utf-8"))
        out.extend(batch)
        total = int(hdrs.get("Total-Results") or hdrs.get("total-results") or len(out))
        start += PAGE_SIZE
        if not batch or start >= total:
            return out


def _zotero_records(zcfg: dict) -> list[dict]:
    api = zcfg.get("api", "http://127.0.0.1:23119/api/users/0")
    core_tags = set(zcfg.get("core_tags") or [])
    core_cols = set(zcfg.get("core_collections") or [])
    fr_prefixes = list(zcfg.get("frontier_tag_prefixes") or [])
    fr_cols = set(zcfg.get("frontier_collections") or [])
    all_core = bool(zcfg.get("all_core"))

    raw = []
    for it in _zpaged(api, "/items/top"):
        d = it["data"]
        venue = next((str(d[f]).strip() for f in ("conferenceName", "proceedingsTitle", "publicationTitle", "repository") if d.get(f)), "")
        tags = [t["tag"] for t in d.get("tags", [])]
        cols = d.get("collections", [])
        is_fr_tag = any(t.startswith(p) for t in tags for p in fr_prefixes)
        if all_core:
            role = "core"
        elif core_tags and (set(tags) & core_tags):
            role = "core"
        elif core_cols and (set(cols) & core_cols) and (is_peer_reviewed(venue) or not is_fr_tag):
            role = "core"
        elif (fr_cols and (set(cols) & fr_cols)) or is_fr_tag:
            role = "frontier"
        elif not core_tags and not core_cols:
            role = "core" if is_peer_reviewed(venue) else "frontier"
        else:
            continue
        raw.append(
            {
                "id": d["key"],
                "source": "zotero",
                "zotero_api": api,
                "role": role,
                "title": re.sub(r"\s+", " ", d.get("title", "")).strip(),
                "venue": venue,
                "date": d.get("date", ""),
                "tags": tags,
                "collections": cols,
                "alias_ids": [],
            }
        )
    return raw


# ----------------------------------------------------------------------------
# 本地文件夹访问
# ----------------------------------------------------------------------------
def _folder_records(fcfg: dict) -> list[dict]:
    recs = []
    pairs = [
        *((d, "core") for d in (fcfg.get("core_dirs") or [])),
        *((d, "frontier") for d in (fcfg.get("frontier_dirs") or [])),
        *((d, "auto") for d in (fcfg.get("dirs") or [])),
    ]
    for root_str, default_role in pairs:
        root = Path(root_str)
        if not root.exists():
            continue
        for p in sorted(root.rglob("*")):
            if not p.is_file() or p.name.startswith(".") or p.name.startswith("~$"):
                continue
            if p.suffix.lower() not in SUPPORTED_EXTS or any(p.name.lower().endswith(s) for s in NOTE_SUFFIXES):
                continue
            role = default_role
            if role == "auto":
                parts_low = [seg.lower() for seg in p.relative_to(root).parts[:-1]]
                role = "frontier" if any(k in seg for seg in parts_low for k in ("frontier", "aux", "preprint", "arxiv", "辅助", "前沿")) else "core"
            recs.append(
                {
                    "id": make_id("DOC", f"{p.name}:{p.stat().st_size}"),
                    "source": "folder",
                    "file_path": str(p.resolve()),
                    "role": role,
                    "title": p.stem.replace("_", " ").strip(),
                    "venue": "",
                    "date": "",
                    "tags": [],
                    "collections": [],
                    "alias_ids": [],
                }
            )
    return recs


def deduplicate(records: list[dict]) -> list[dict]:
    groups: list[tuple[str, list[dict]]] = []
    for r in records:
        nt = norm_title(r["title"])
        for i, (gt, members) in enumerate(groups):
            if same_paper(nt, gt):
                members.append(r)
                groups[i] = (max(nt, gt, key=len), members)
                break
        else:
            groups.append((nt, [r]))
    out = []
    for _, grp in groups:
        grp.sort(key=lambda r: (r["role"] == "core", is_peer_reviewed(r.get("venue", "")), len(r["title"])), reverse=True)
        head = dict(grp[0])
        head["alias_ids"] = sorted({r["id"] for r in grp[1:] if r["id"] != head["id"]})
        out.append(head)
    out.sort(key=lambda r: (r["role"], r.get("venue", ""), r["title"]))
    return out


def load_all_records(cfg: dict) -> list[dict]:
    mode = cfg.get("mode", "folder")
    recs = []
    if mode in ("zotero", "mixed"):
        recs.extend(_zotero_records(cfg.get("zotero") or {}))
    if mode in ("folder", "mixed"):
        recs.extend(_folder_records(cfg.get("folder") or {}))
    return deduplicate(recs)


# ----------------------------------------------------------------------------
# 文本提取
# ----------------------------------------------------------------------------
def _pdf_layout(pdf_path: Path) -> str | None:
    exe = shutil.which("pdftotext")
    if not exe:
        return None
    res = subprocess.run([exe, "-layout", "-enc", "UTF-8", str(pdf_path), "-"], capture_output=True, timeout=180, check=False)
    return res.stdout.decode("utf-8", errors="replace") if res.returncode == 0 else None


def _extract_file(path: Path) -> tuple[str, str | None, str]:
    ext = path.suffix.lower()
    if ext == ".pdf":
        layout = _pdf_layout(path)
        try:
            import fitz  # type: ignore

            with fitz.open(path) as doc:
                text = "\n".join(p.get_text("text") for p in doc)
                if not layout:
                    layout = "\n\n--- PAGE BREAK ---\n\n".join(p.get_text("text", sort=True) for p in doc)
                return text, layout, "pymupdf"
        except Exception:
            pass
        for mod_name in ("pypdf", "PyPDF2"):
            try:
                mod = __import__(mod_name)
                return "\n".join((p.extract_text() or "") for p in mod.PdfReader(str(path)).pages), layout, mod_name
            except Exception:
                continue
        exe = shutil.which("pdftotext")
        if exe:
            res = subprocess.run([exe, "-enc", "UTF-8", str(path), "-"], capture_output=True, timeout=180, check=False)
            if res.returncode == 0:
                return res.stdout.decode("utf-8", errors="replace"), layout, "pdftotext"
        raise LookupError(f"无法提取 PDF：{path}，请安装 pymupdf 或 pypdf。")
    if ext == ".docx":
        with zipfile.ZipFile(path) as zf:
            root = ET.fromstring(zf.read("word/document.xml"))
        ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
        return "\n\n".join("".join(t.text for t in p.findall(".//w:t", ns) if t.text) for p in root.findall(".//w:p", ns)), None, "docx"
    if ext == ".pptx":
        slides = []
        with zipfile.ZipFile(path) as zf:
            names = sorted((n for n in zf.namelist() if re.match(r"ppt/slides/slide\d+\.xml$", n)), key=lambda s: int(re.search(r"slide(\d+)\.xml", s).group(1)))
            for idx, name in enumerate(names, 1):
                root = ET.fromstring(zf.read(name))
                ts = [el.text.strip() for el in root.iter() if el.tag.endswith("}t") and el.text and el.text.strip()]
                if ts:
                    slides.append(f"## Slide {idx}\n" + "\n".join(ts))
        return "\n\n".join(slides), None, "pptx"
    raw = path.read_text(encoding="utf-8", errors="replace")
    return (html_to_text(raw), None, "html") if ext in (".html", ".htm") else (raw, None, ext.lstrip("."))


def _fetch_item_payload(rec: dict) -> tuple[str | None, str | None, list[dict], dict]:
    if rec["source"] == "folder":
        p = Path(rec["file_path"])
        notes = []
        for s in NOTE_SUFFIXES:
            cand = p.with_name(p.stem + s)
            if cand.exists() and cand != p:
                notes.append({"id": cand.name, "tags": ["companion-note"], "text": cand.read_text(encoding="utf-8", errors="replace")})
        try:
            text, layout, src = _extract_file(p)
            return text, layout, notes, {"chars": len(text), "has_layout": bool(layout), "source": src}
        except Exception as exc:
            return None, None, notes, {"error": str(exc)}

    # Zotero
    api = rec["zotero_api"]
    pdfs, notes = [], []
    for k in [rec["id"], *rec.get("alias_ids", [])]:
        for ch in _zpaged(api, f"/items/{k}/children"):
            d = ch["data"]
            if d["itemType"] == "attachment" and d.get("contentType") == "application/pdf":
                pdfs.append(d["key"])
            elif d["itemType"] == "note":
                notes.append({"id": d["key"], "tags": [t["tag"] for t in d.get("tags", [])], "text": html_to_text(d.get("note", ""))})
    best_t, best_l, best_m = None, None, {"error": f"{rec['id']} 无可用 PDF 全文"}
    for pk in pdfs:
        st, _, body = _zget(api, f"/items/{pk}/fulltext")
        st_u, _, ubody = _zget(api, f"/items/{pk}/file/view/url")
        pdf_path = None
        if st_u == 200:
            up = urllib.parse.unquote(urllib.parse.urlparse(ubody.decode("utf-8", errors="replace").strip()).path)
            if re.match(r"^/[A-Za-z]:", up):
                up = up[1:]
            if Path(up).exists():
                pdf_path = Path(up)
        if st == 200:
            j = json.loads(body.decode("utf-8"))
            t = j.get("content", "")
            l = _pdf_layout(pdf_path) if pdf_path else None
            m = {"chars": len(t), "has_layout": bool(l), "source": "zotero-index", "pdf_key": pk}
        elif pdf_path:
            try:
                t, l, src = _extract_file(pdf_path)
                m = {"chars": len(t), "has_layout": bool(l), "source": src, "pdf_key": pk}
            except Exception as exc:
                continue
        else:
            continue
        if best_t is None or len(t) > len(best_t):
            best_t, best_l, best_m = t, l, m
    return best_t, best_l, notes, best_m


# ----------------------------------------------------------------------------
# 增量比对与子命令
# ----------------------------------------------------------------------------
def _carded(papers_dir: Path) -> tuple[set[str], list[str]]:
    keys, titles = set(), []
    for p in papers_dir.glob("*.md") if papers_dir.exists() else []:
        keys.add(p.stem)
        m = re.search(r'^title:\s*"?(.+?)"?\s*$', p.read_text(encoding="utf-8"), flags=re.M)
        if m:
            titles.append(norm_title(m.group(1)))
    return keys, titles


def find_new(cfg: dict, papers_dir: Path) -> tuple[list[dict], list[str], int, int]:
    carded_keys, carded_titles = _carded(papers_dir)
    core = [r for r in load_all_records(cfg) if r["role"] == "core"]
    missing = [
        r for r in core
        if not ({r["id"], *r.get("alias_ids", [])} & carded_keys)
        and not any(same_paper(norm_title(r["title"]), t) for t in carded_titles)
    ]
    core_keys = {k for r in core for k in (r["id"], *r.get("alias_ids", []))}
    orphans = sorted(k for k in carded_keys - core_keys if not k.startswith("arXiv-"))
    return missing, orphans, len(core), len(carded_keys)


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="领域 Skill 增量同步与原文导出")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("new", help="列出尚未建卡的新增核心文献")
    p.add_argument("--papers-dir", default=str(DEFAULT_PAPERS_DIR))
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("list", help="列出当前数据源的全部去重条目")
    p.add_argument("--role", choices=["core", "frontier"])
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("dump", help="导出 fulltext.txt / layout.txt / meta.json / notes.md")
    p.add_argument("keys", nargs="*")
    p.add_argument("--new", action="store_true", help="一键导出所有尚未建卡的新增核心文献")
    p.add_argument("--papers-dir", default=str(DEFAULT_PAPERS_DIR))
    p.add_argument("-o", "--output", required=True)

    p = sub.add_parser("fulltext", help="输出单篇原文（用于回查数字）")
    p.add_argument("key")
    p.add_argument("-o", "--output")

    p = sub.add_parser("notes", help="输出单篇配套笔记（二手线索）")
    p.add_argument("key")

    args = parser.parse_args()
    cfg = load_config()

    if args.cmd == "new":
        missing, orphans, total, carded = find_new(cfg, Path(args.papers_dir))
        if args.json:
            print(json.dumps({"new": missing, "orphan_cards": orphans, "core_total": total, "carded": carded}, ensure_ascii=False, indent=2))
            return
        print(f"核心语料 {total} 篇，已有卡片 {carded} 张，待补 {len(missing)} 篇：")
        for r in missing:
            print(f"{r['id']} | {r.get('venue') or '-'} | {r.get('date', '')[:10] or '-'} | {r['title']}")
        if orphans:
            print(f"已有卡片但不在当前核心源中：{', '.join(orphans)}")
        return

    if args.cmd == "list":
        recs = load_all_records(cfg)
        if args.role:
            recs = [r for r in recs if r["role"] == args.role]
        if args.json:
            print(json.dumps(recs, ensure_ascii=False, indent=2))
        else:
            for r in recs:
                print(f"{r['id']} | [{r['role']}] {r.get('venue') or '-'} | {r['title']}")
            print(f"-- 共 {len(recs)} 条", file=sys.stderr)
        return

    all_recs = load_all_records(cfg)
    by_key = {k: r for r in all_recs for k in (r["id"], *r.get("alias_ids", []))}

    if args.cmd == "dump":
        if args.new:
            targets, _, _, _ = find_new(cfg, Path(args.papers_dir))
        else:
            targets = [by_key[k] for k in args.keys if k in by_key]
        if not targets:
            sys.exit("没有可导出的条目（传 KEY 或加 --new）。")
        out_root = Path(args.output)
        for r in targets:
            bucket = "corpus" if r["role"] == "core" else "frontier"
            dest = out_root / bucket / r["id"]
            dest.mkdir(parents=True, exist_ok=True)
            text, layout, notes, ft_meta = _fetch_item_payload(r)
            if text is not None:
                (dest / "fulltext.txt").write_text(wrap_text(text), encoding="utf-8")
            if layout:
                (dest / "layout.txt").write_text(layout, encoding="utf-8")
            (dest / "meta.json").write_text(json.dumps({**r, "fulltext": ft_meta}, ensure_ascii=False, indent=2), encoding="utf-8")
            note_md = "> 配套笔记为二手信息，只当阅读线索，结论必须回原文核实。\n\n" + "\n\n".join(f"## note {n['id']}\n{n['text']}" for n in notes) if notes else "（无配套笔记）\n"
            (dest / "notes.md").write_text(note_md, encoding="utf-8")
            print(f"{r['id']} | {ft_meta.get('chars', ft_meta.get('error'))} | {r['title'][:60]}")
        return

    rec = by_key.get(args.key)
    if not rec:
        sys.exit(f"在当前数据源中找不到 {args.key}")
    text, _, notes, ft_meta = _fetch_item_payload(rec)
    if args.cmd == "notes":
        if not notes:
            print("（无配套笔记）")
        else:
            for n in notes:
                print(f"## note {n['id']}\n{n['text']}\n")
    elif args.cmd == "fulltext":
        if text is None:
            sys.exit(f"提取失败：{ft_meta.get('error')}")
        if args.output:
            Path(args.output).write_text(wrap_text(text), encoding="utf-8")
            print(f"已写入 {args.output}（{len(text)} chars）", file=sys.stderr)
        else:
            print(text)


if __name__ == "__main__":
    main()
