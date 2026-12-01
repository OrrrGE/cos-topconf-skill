#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""cos顶会skill 多源语料探查、去重与标准化导出工具。

支持的数据源（可单选或混合合并）：
  1. zotero  — 连接本地 Zotero API（127.0.0.1:23119，只读，强制绕过系统代理）
  2. folder  — 扫描本地文件夹（支持 PDF / Markdown / TXT / LaTeX / HTML / DOCX / PPTX）
  3. bib     — 解析 BibTeX (.bib) / CSV / JSON 文献清单（关联本地文件或可选联网拉取）
  4. urls    — 从 arXiv ID / 论文或技术资料 URL 列表拉取（需显式 --allow-network）
  5. merge   — 合并多个来源的 manifest.json 并按归一化标题去重

标准化导出结构（每条语料一个目录）：
  {output}/{role_bucket}/{doc_id}/
    ├── fulltext.txt   # 160 字符折行后的全文（防长行截断）
    ├── layout.txt     # 保留版面的文本（PDF 表格列对齐，可用时生成）
    ├── meta.json      # 统一元信息 + 提取质量报告（含扫描件告警）
    └── notes.md       # 配套笔记（带二手信息警示横幅）

无强制第三方依赖（仅 Python 标准库即可运行 Zotero / 文本 / DOCX / PPTX / HTML / BibTeX）；
提取 PDF 文本按优先级自动尝试：Zotero 索引 -> PyMuPDF (fitz) -> pypdf -> pdfplumber -> pdftotext。
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import os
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

ZOTERO_BASE = os.environ.get("ZOTERO_API", "http://127.0.0.1:23119/api/users/0")
PAGE_SIZE = 100
MIN_PREFIX_LEN = 25
SUPPORTED_EXTS = {".pdf", ".md", ".markdown", ".txt", ".tex", ".html", ".htm", ".docx", ".pptx"}
NOTE_SUFFIXES = ("_notes.md", ".notes.md", "_note.md", ".note.md")
USER_AGENT = "cos-topconf-skill/1.0 (academic-corpus-ingest)"

# 绕过系统代理的 opener（Zotero 127.0.0.1:23119 必须使用）
_NO_PROXY_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
# 正常网络请求 opener（仅在显式 --allow-network 时使用）
_NET_OPENER = urllib.request.build_opener()


# ----------------------------------------------------------------------------
# 通用工具
# ----------------------------------------------------------------------------
def norm_title(title: str) -> str:
    """归一化标题（兼容英文与中文），用于去重。"""
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", title.lower())


def same_paper(a: str, b: str) -> bool:
    """归一化标题相同，或较短者满足最小前缀长度且为较长者前缀。"""
    if not a or not b:
        return False
    short, long_ = sorted((a, b), key=len)
    if short == long_:
        return True
    min_len = 10 if re.search(r"[\u4e00-\u9fff]", short) else MIN_PREFIX_LEN
    return len(short) >= min_len and long_.startswith(short)


def make_id(prefix: str, seed: str) -> str:
    """生成稳定可读的文档 ID（仅字母数字短横线）。"""
    digest = hashlib.sha1(seed.encode("utf-8")).hexdigest()[:6].upper()
    return f"{prefix}-{digest}"


def wrap_text(text: str, width: int = 160) -> str:
    """按 160 字符折行，避免单行过长被阅读工具截断。"""
    lines = []
    for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if len(line) > width:
            lines.append(textwrap.fill(line, width=width, break_long_words=False, break_on_hyphens=False))
        else:
            lines.append(line)
    return "\n".join(lines)


def html_to_text(raw: str) -> str:
    raw = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", "", raw)
    text = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</h[1-6]>|</li>|</tr>", "\n", raw)
    text = re.sub(r"(?i)</t[dh]>", " | ", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def extract_year(date_str: str) -> int | None:
    m = re.search(r"\b(19\d{2}|20\d{2})\b", str(date_str or ""))
    return int(m.group(1)) if m else None


def is_peer_reviewed(venue: str) -> bool:
    v = (venue or "").strip().lower()
    if not v:
        return False
    preprint_markers = ("arxiv", "biorxiv", "medrxiv", "chemrxiv", "ssrn", "preprint", "openreview preprint")
    return not any(m in v for m in preprint_markers)


def notes_banner(notes: list[dict], default_hint: str = "配套笔记属于二手信息，只当阅读线索，所有结论与数字必须回到原文核实。") -> str:
    if not notes:
        return "（无配套笔记）\n"
    parts = [f"> {default_hint}\n"]
    for n in notes:
        tag_str = ", ".join(n.get("tags") or []) or n.get("source", "note")
        parts.append(f"## note {n.get('id', '')} [{tag_str}]\n\n{n.get('text', '').strip()}\n")
    return "\n".join(parts)


# ----------------------------------------------------------------------------
# 多格式文本与版面提取（PDF / DOCX / PPTX / HTML / TEX / MD / TXT）
# ----------------------------------------------------------------------------
def _pdf_layout_pdftotext(pdf_path: Path) -> str | None:
    exe = shutil.which("pdftotext")
    if not exe:
        return None
    res = subprocess.run(
        [exe, "-layout", "-enc", "UTF-8", str(pdf_path), "-"],
        capture_output=True,
        timeout=180,
        check=False,
    )
    return res.stdout.decode("utf-8", errors="replace") if res.returncode == 0 else None


def extract_pdf(pdf_path: Path) -> dict:
    """多级回退提取 PDF 正文与版面文本。"""
    content = ""
    layout = _pdf_layout_pdftotext(pdf_path)
    total_pages = None
    source = ""
    pdf_title = ""

    # 1. PyMuPDF (fitz)
    try:
        import fitz  # type: ignore

        with fitz.open(pdf_path) as doc:
            total_pages = len(doc)
            pdf_title = (doc.metadata or {}).get("title") or ""
            pages = [page.get_text("text") for page in doc]
            content = "\n".join(pages)
            source = "pymupdf"
            if not layout:
                layout_pages = [page.get_text("text", sort=True) for page in doc]
                layout = "\n\n--- PAGE BREAK ---\n\n".join(layout_pages)
    except Exception:
        pass

    # 2. pypdf / PyPDF2
    if not content:
        for mod_name in ("pypdf", "PyPDF2"):
            try:
                mod = __import__(mod_name)
                reader = mod.PdfReader(str(pdf_path))
                total_pages = len(reader.pages)
                if reader.metadata and getattr(reader.metadata, "title", None):
                    pdf_title = str(reader.metadata.title)
                content = "\n".join((p.extract_text() or "") for p in reader.pages)
                source = mod_name
                break
            except Exception:
                continue

    # 3. pdfplumber
    if not content:
        try:
            import pdfplumber  # type: ignore

            with pdfplumber.open(str(pdf_path)) as pdf:
                total_pages = len(pdf.pages)
                content = "\n".join((p.extract_text() or "") for p in pdf.pages)
                source = "pdfplumber"
        except Exception:
            pass

    # 4. pdftotext CLI
    if not content:
        exe = shutil.which("pdftotext")
        if exe:
            res = subprocess.run(
                [exe, "-enc", "UTF-8", str(pdf_path), "-"],
                capture_output=True,
                timeout=180,
                check=False,
            )
            if res.returncode == 0:
                content = res.stdout.decode("utf-8", errors="replace")
                source = "pdftotext"

    if not content:
        raise LookupError(
            f"无法提取 PDF 文本：{pdf_path}。请安装 pymupdf (`pip install pymupdf`) 或 pypdf，或安装 poppler (`pdftotext`)。"
        )

    chars_per_page = (len(content.strip()) / total_pages) if total_pages else None
    scanned_warning = bool(chars_per_page is not None and chars_per_page < 150)
    return {
        "content": content,
        "layout": layout,
        "total_pages": total_pages,
        "indexed_pages": total_pages,
        "source": source,
        "pdf_title": pdf_title.strip(),
        "scanned_warning": scanned_warning,
    }


def extract_docx(path: Path) -> str:
    """无第三方依赖提取 DOCX 段落与表格文本。"""
    with zipfile.ZipFile(path) as zf:
        xml_bytes = zf.read("word/document.xml")
    root = ET.fromstring(xml_bytes)
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    blocks = []
    for p in root.findall(".//w:p", ns):
        texts = [t.text for t in p.findall(".//w:t", ns) if t.text]
        if texts:
            blocks.append("".join(texts))
    return "\n\n".join(blocks)


def extract_pptx(path: Path) -> str:
    """无第三方依赖按页提取 PPTX 幻灯片文本。"""
    slides = []
    with zipfile.ZipFile(path) as zf:
        names = sorted(
            (n for n in zf.namelist() if re.match(r"ppt/slides/slide\d+\.xml$", n)),
            key=lambda s: int(re.search(r"slide(\d+)\.xml", s).group(1)),
        )
        for idx, name in enumerate(names, 1):
            root = ET.fromstring(zf.read(name))
            texts = [el.text.strip() for el in root.iter() if el.tag.endswith("}t") and el.text and el.text.strip()]
            if texts:
                slides.append(f"## Slide {idx}\n" + "\n".join(texts))
    return "\n\n".join(slides)


def extract_local_file(path: Path) -> dict:
    """统一提取本地单文件全文，返回 {content, layout, source, total_pages, inferred_title, scanned_warning}。"""
    ext = path.suffix.lower()
    if ext == ".pdf":
        data = extract_pdf(path)
        title = data.get("pdf_title") or _infer_title_from_text(data["content"], path.stem)
        return {**data, "inferred_title": title}
    if ext == ".docx":
        content = extract_docx(path)
        return {
            "content": content,
            "layout": None,
            "total_pages": None,
            "indexed_pages": None,
            "source": "docx-xml",
            "inferred_title": _infer_title_from_text(content, path.stem),
            "scanned_warning": False,
        }
    if ext == ".pptx":
        content = extract_pptx(path)
        return {
            "content": content,
            "layout": None,
            "total_pages": None,
            "indexed_pages": None,
            "source": "pptx-xml",
            "inferred_title": _infer_title_from_text(content, path.stem),
            "scanned_warning": False,
        }
    raw = path.read_text(encoding="utf-8", errors="replace")
    if ext in (".html", ".htm"):
        title_m = re.search(r"(?is)<title[^>]*>(.*?)</title>", raw)
        title = html.unescape(title_m.group(1)).strip() if title_m else path.stem
        content = html_to_text(raw)
        return {
            "content": content,
            "layout": None,
            "total_pages": None,
            "indexed_pages": None,
            "source": "html",
            "inferred_title": title or path.stem,
            "scanned_warning": False,
        }
    # .md / .txt / .tex
    title = _infer_title_from_text(raw, path.stem)
    return {
        "content": raw,
        "layout": None,
        "total_pages": None,
        "indexed_pages": None,
        "source": ext.lstrip(".") or "text",
        "inferred_title": title,
        "scanned_warning": False,
    }


def _infer_title_from_text(text: str, fallback: str) -> str:
    # LaTeX \title{...}
    m = re.search(r"\\title\{([^\}]{4,220})\}", text)
    if m:
        return re.sub(r"\s+", " ", m.group(1)).strip()
    # Markdown H1
    for line in text.splitlines()[:30]:
        s = line.strip()
        if s.startswith("# "):
            return s[2:].strip()
    # First clean non-trivial line (useful for PDFs without metadata title)
    for line in text.splitlines()[:15]:
        s = re.sub(r"\s+", " ", line).strip()
        if 10 <= len(s) <= 180 and not re.match(r"^(arXiv:|http|Proceedings|Published|Preprint|\d+$)", s, re.I):
            return s
    return fallback.replace("_", " ").strip()


def infer_material_type(path: Path, text: str = "") -> str:
    ext = path.suffix.lower()
    if ext == ".pptx":
        return "slides"
    if ext in (".md", ".txt"):
        return "note" if len(text) < 8000 else "doc"
    if ext in (".html", ".htm"):
        return "web_doc"
    if ext == ".docx":
        return "doc"
    if re.search(r"\b(abstract|introduction|related work|experiments)\b", text[:6000], re.I):
        return "paper"
    return "doc"


# ----------------------------------------------------------------------------
# 去重与导出落盘
# ----------------------------------------------------------------------------
def _record_priority(rec: dict) -> tuple:
    return (
        rec.get("role") == "core",
        is_peer_reviewed(rec.get("venue", "")),
        rec.get("item_type") == "conferencePaper",
        bool(rec.get("has_pdf") or rec.get("file_path")),
        len(rec.get("title", "")),
    )


def deduplicate_records(records: list[dict]) -> list[dict]:
    """按归一化标题合并重复项，优先保留顶会/核心正本，其余 ID 记入 alias_ids。"""
    groups: list[tuple[str, list[dict]]] = []
    for rec in records:
        nt = norm_title(rec.get("title", ""))
        if not nt:
            groups.append((rec["id"], [rec]))
            continue
        for i, (gtitle, members) in enumerate(groups):
            if same_paper(nt, gtitle):
                members.append(rec)
                groups[i] = (max(nt, gtitle, key=len), members)
                break
        else:
            groups.append((nt, [rec]))

    merged = []
    for _, group in groups:
        group.sort(key=_record_priority, reverse=True)
        head = dict(group[0])
        head["title"] = max((r.get("title", "") for r in group), key=len)
        head["alias_ids"] = sorted({r["id"] for r in group[1:] if r["id"] != head["id"]})
        head["tags"] = sorted({t for r in group for t in r.get("tags") or []})
        head["collections"] = sorted({c for r in group for c in r.get("collections") or []})
        merged.append(head)
    return merged


def write_exported_item(
    out_root: Path,
    rec: dict,
    content: str | None,
    layout: str | None,
    notes: list[dict],
    ft_meta: dict,
) -> dict:
    """将单条语料落盘到 {out_root}/{bucket}/{id}/。"""
    bucket = "corpus" if rec.get("role") == "core" else "frontier"
    target = out_root / bucket / rec["id"]
    target.mkdir(parents=True, exist_ok=True)

    meta = {**rec, "fulltext": ft_meta}
    if content is not None:
        (target / "fulltext.txt").write_text(wrap_text(content), encoding="utf-8")
    if layout:
        (target / "layout.txt").write_text(layout, encoding="utf-8")
    (target / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    (target / "notes.md").write_text(notes_banner(notes), encoding="utf-8")
    return {
        "id": rec["id"],
        "role": rec.get("role", "core"),
        "bucket": bucket,
        "material_type": rec.get("material_type", "paper"),
        "title": rec.get("title", ""),
        "venue": rec.get("venue", ""),
        "year": rec.get("year") or extract_year(rec.get("date", "")),
        "source": rec.get("source", ""),
        "alias_ids": rec.get("alias_ids", []),
        "path": str(target),
        "fulltext": ft_meta,
    }


def save_manifest(out_root: Path, items: list[dict], source_summary: dict) -> Path:
    out_root.mkdir(parents=True, exist_ok=True)
    manifest = {
        "source_summary": source_summary,
        "counts": {
            "total": len(items),
            "core": sum(1 for i in items if i["role"] == "core"),
            "auxiliary": sum(1 for i in items if i["role"] != "core"),
            "errors": sum(1 for i in items if i["fulltext"].get("error")),
            "scanned_warnings": sum(1 for i in items if i["fulltext"].get("scanned_warning")),
        },
        "items": items,
    }
    path = out_root / "manifest.json"
    path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


# ----------------------------------------------------------------------------
# 数据源 1：Zotero 本地 API（只读，强制绕过系统代理）
# ----------------------------------------------------------------------------
def zotero_get(path: str, base: str = ZOTERO_BASE, **params) -> tuple[int, dict, bytes]:
    query = urllib.parse.urlencode([(k, v) for k, v in params.items() if v is not None], doseq=True)
    url = f"{base}{path}" + (f"?{query}" if query else "")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with _NO_PROXY_OPENER.open(req, timeout=60) as resp:
            return resp.status, dict(resp.headers.items()), resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers.items()), exc.read()
    except urllib.error.URLError as exc:
        sys.exit(
            f"[zotero] 连不上 {base}：{exc}\n"
            "请确认 Zotero 已启动，且 设置 → 高级 → 允许此计算机上的其他应用程序与 Zotero 通讯 已勾选。"
        )


def zotero_get_json(path: str, base: str = ZOTERO_BASE, **params):
    status, _, body = zotero_get(path, base=base, **params)
    if status != 200:
        raise LookupError(f"{path} -> HTTP {status}: {body.decode('utf-8', errors='replace')[:200]}")
    return json.loads(body.decode("utf-8"))


def zotero_get_paged(path: str, base: str = ZOTERO_BASE, **params) -> list[dict]:
    out: list[dict] = []
    start = 0
    while True:
        status, headers, body = zotero_get(path, base=base, limit=PAGE_SIZE, start=start, **params)
        if status != 200:
            raise LookupError(f"{path} -> HTTP {status}: {body.decode('utf-8', errors='replace')[:200]}")
        batch = json.loads(body.decode("utf-8"))
        out.extend(batch)
        total = int(headers.get("Total-Results") or headers.get("total-results") or len(out))
        start += PAGE_SIZE
        if not batch or start >= total:
            return out


def zotero_venue(data: dict) -> str:
    for field in ("conferenceName", "proceedingsTitle", "publicationTitle", "repository"):
        if data.get(field):
            return str(data[field]).strip()
    return ""


def zotero_to_record(item: dict) -> dict:
    d = item["data"]
    tags = [t["tag"] for t in d.get("tags", [])]
    date_s = d.get("date", "")
    return {
        "id": d["key"],
        "source": "zotero",
        "material_type": "preprint" if d.get("itemType") == "preprint" else "paper",
        "title": re.sub(r"\s+", " ", d.get("title", "")).strip(),
        "item_type": d.get("itemType", ""),
        "venue": zotero_venue(d),
        "date": date_s,
        "year": extract_year(date_s),
        "authors": [(c.get("lastName") or c.get("name") or "").strip() for c in d.get("creators", [])],
        "url": d.get("url", ""),
        "doi": d.get("DOI", ""),
        "extra": d.get("extra", ""),
        "abstract": d.get("abstractNote", ""),
        "tags": tags,
        "collections": d.get("collections", []),
        "date_added": d.get("dateAdded", ""),
    }


def zotero_classify(
    rec: dict,
    core_tags: set[str],
    core_cols: set[str],
    frontier_prefixes: list[str],
    frontier_cols: set[str],
    all_core: bool,
) -> str | None:
    """根据用户指定规则分类为 core / frontier / foundational / None（忽略）。"""
    if all_core:
        return "core"
    tags = set(rec.get("tags") or [])
    cols = set(rec.get("collections") or [])
    is_frontier_tag = any(t.startswith(p) for t in tags for p in frontier_prefixes)

    if core_tags and (tags & core_tags):
        return "core"
    if core_cols and (cols & core_cols):
        if is_peer_reviewed(rec.get("venue", "")) or not is_frontier_tag:
            return "core"
    if frontier_cols and (cols & frontier_cols):
        return "frontier"
    if is_frontier_tag:
        return "frontier"
    if not core_tags and not core_cols:
        # 用户未限定范围时：同行评审归 core，其余归 frontier
        return "core" if is_peer_reviewed(rec.get("venue", "")) else "frontier"
    return None


def zotero_collect_children(rec: dict, base: str = ZOTERO_BASE) -> tuple[list[dict], list[dict]]:
    pdfs, notes = [], []
    for key in [rec["id"], *rec.get("alias_ids", [])]:
        for child in zotero_get_paged(f"/items/{key}/children", base=base):
            d = child["data"]
            if d["itemType"] == "attachment" and d.get("contentType") == "application/pdf":
                pdfs.append({"key": d["key"], "parent": key, "filename": d.get("filename", "")})
            elif d["itemType"] == "note":
                notes.append(
                    {
                        "id": d["key"],
                        "parent": key,
                        "tags": [t["tag"] for t in d.get("tags", [])],
                        "text": html_to_text(d.get("note", "")),
                    }
                )
    return pdfs, notes


def zotero_local_pdf(att_key: str, base: str = ZOTERO_BASE) -> Path | None:
    status, _, body = zotero_get(f"/items/{att_key}/file/view/url", base=base)
    if status != 200:
        return None
    raw_url = body.decode("utf-8", errors="replace").strip()
    path = urllib.parse.unquote(urllib.parse.urlparse(raw_url).path)
    if re.match(r"^/[A-Za-z]:", path):
        path = path[1:]
    p = Path(path)
    return p if p.exists() else None


def zotero_extract_fulltext(rec: dict, pdfs: list[dict], base: str = ZOTERO_BASE) -> tuple[str, str | None, dict]:
    if not pdfs:
        raise LookupError(f"{rec['id']} 没有 PDF 附件")
    best_content = ""
    best_layout = None
    best_meta: dict = {}
    for pdf in pdfs:
        status, _, body = zotero_get(f"/items/{pdf['key']}/fulltext", base=base)
        pdf_path = zotero_local_pdf(pdf["key"], base=base)
        if status == 200:
            j = json.loads(body.decode("utf-8"))
            content = j.get("content", "")
            layout = _pdf_layout_pdftotext(pdf_path) if pdf_path else None
            total_pages = j.get("totalPages")
            chars_per_page = (len(content.strip()) / total_pages) if total_pages else None
            meta = {
                "chars": len(content),
                "indexed_pages": j.get("indexedPages"),
                "total_pages": total_pages,
                "pdf_key": pdf["key"],
                "pdf_path": str(pdf_path) if pdf_path else None,
                "has_layout": bool(layout),
                "source": "zotero-index",
                "scanned_warning": bool(chars_per_page is not None and chars_per_page < 150),
            }
        elif pdf_path:
            ext = extract_pdf(pdf_path)
            content = ext["content"]
            layout = ext["layout"]
            meta = {
                "chars": len(content),
                "indexed_pages": ext["indexed_pages"],
                "total_pages": ext["total_pages"],
                "pdf_key": pdf["key"],
                "pdf_path": str(pdf_path),
                "has_layout": bool(layout),
                "source": ext["source"],
                "scanned_warning": ext["scanned_warning"],
            }
        else:
            continue
        if len(content) > len(best_content):
            best_content, best_layout, best_meta = content, layout, meta

    if not best_content:
        raise LookupError(f"{rec['id']} 的 PDF 未建索引且找不到本地 PDF 文件，请在 Zotero 中右键重建索引。")
    return best_content, best_layout, best_meta


def cmd_zotero(args) -> None:
    base = args.api or ZOTERO_BASE
    action = args.zaction
    if action == "collections":
        rows = [
            {
                "key": c["key"],
                "name": c["data"]["name"],
                "parent": c["data"].get("parentCollection") or "",
                "num_items": c["meta"].get("numItems"),
            }
            for c in zotero_get_paged("/collections", base=base)
        ]
        if args.json:
            print(json.dumps(rows, ensure_ascii=False, indent=2))
        else:
            for r in rows:
                p = f" (parent={r['parent']})" if r["parent"] else ""
                print(f"{r['key']} | {r['name']}{p} | {r['num_items']} items")
        return

    if action == "tags":
        rows = [
            {"tag": t["tag"], "num_items": t["meta"].get("numItems")}
            for t in zotero_get_paged("/tags", base=base)
        ]
        rows.sort(key=lambda r: -(r["num_items"] or 0))
        if args.json:
            print(json.dumps(rows, ensure_ascii=False, indent=2))
        else:
            for r in rows:
                print(f"{r['tag']} | {r['num_items']}")
        return

    # preview / export
    raw_items = [zotero_to_record(it) for it in zotero_get_paged("/items/top", base=base)]
    records = deduplicate_records(raw_items)
    core_tags = set(args.core_tag or [])
    core_cols = set(args.core_collection or [])
    frontier_prefixes = list(args.frontier_tag_prefix or [])
    frontier_cols = set(args.frontier_collection or [])

    selected = []
    for r in records:
        role = zotero_classify(r, core_tags, core_cols, frontier_prefixes, frontier_cols, args.all_core)
        if role is None:
            if args.include_rest_as:
                role = args.include_rest_as
            else:
                continue
        r["role"] = role
        selected.append(r)

    selected.sort(key=lambda r: (r["role"], r.get("venue", ""), r.get("title", "")))
    if action == "preview":
        if args.json:
            print(json.dumps(selected, ensure_ascii=False, indent=2))
        else:
            for r in selected:
                alias = f" (+{','.join(r['alias_ids'])})" if r.get("alias_ids") else ""
                print(f"{r['id']}{alias} | [{r['role']}] {r['venue'] or '-'} | {r['year'] or '-'} | {r['title']}")
            core_n = sum(1 for r in selected if r["role"] == "core")
            print(f"-- 共 {len(selected)} 条（核心 {core_n}，辅助 {len(selected) - core_n}）", file=sys.stderr)
        return

    # export
    out_root = Path(args.output)
    exported = []
    for r in selected:
        pdfs, notes = zotero_collect_children(r, base=base)
        try:
            content, layout, ft_meta = zotero_extract_fulltext(r, pdfs, base=base)
        except LookupError as exc:
            content, layout, ft_meta = None, None, {"error": str(exc)}
        entry = write_exported_item(out_root, r, content, layout, notes, ft_meta)
        exported.append(entry)
        status = f"{ft_meta.get('chars', 0)} chars" if not ft_meta.get("error") else f"ERROR: {ft_meta['error']}"
        warn = " [SCANNED?]" if ft_meta.get("scanned_warning") else ""
        print(f"{entry['id']} | [{entry['role']}] {status}{warn} | {entry['title'][:65]}")

    mpath = save_manifest(
        out_root,
        exported,
        {
            "type": "zotero",
            "api": base,
            "core_tags": sorted(core_tags),
            "core_collections": sorted(core_cols),
            "frontier_tag_prefixes": frontier_prefixes,
            "frontier_collections": sorted(frontier_cols),
            "all_core": args.all_core,
        },
    )
    print(f"-- 已写入清单 {mpath}（共 {len(exported)} 条）", file=sys.stderr)


# ----------------------------------------------------------------------------
# 数据源 2：本地文件夹（PDF / MD / TXT / TEX / HTML / DOCX / PPTX）
# ----------------------------------------------------------------------------
def _is_companion_note(path: Path) -> bool:
    low = path.name.lower()
    return any(low.endswith(s) for s in NOTE_SUFFIXES)


def _find_companion_notes(path: Path) -> list[dict]:
    notes = []
    for suffix in NOTE_SUFFIXES:
        cand = path.with_name(path.stem + suffix)
        if cand.exists() and cand != path:
            notes.append({"id": cand.name, "source": "local-note", "tags": ["companion-note"], "text": cand.read_text(encoding="utf-8", errors="replace")})
    return notes


def _scan_dir(root: Path, role: str, recursive: bool) -> list[dict]:
    if not root.exists():
        sys.exit(f"[folder] 目录不存在：{root}")
    iterator = root.rglob("*") if recursive else root.glob("*")
    recs = []
    for p in sorted(iterator):
        if not p.is_file():
            continue
        if p.name.startswith(".") or p.name.startswith("~$"):
            continue
        if p.suffix.lower() not in SUPPORTED_EXTS:
            continue
        if _is_companion_note(p):
            continue
        rel = str(p.relative_to(root)).replace("\\", "/")
        recs.append(
            {
                "id": make_id("DOC", f"{p.name}:{p.stat().st_size}"),
                "source": "folder",
                "role": role,
                "file_path": str(p.resolve()),
                "rel_path": rel,
                "title": p.stem.replace("_", " ").strip(),
                "venue": "",
                "year": extract_year(p.stem),
                "date": "",
                "authors": [],
                "tags": [p.parent.name] if p.parent != root else [],
                "collections": [],
                "ext": p.suffix.lower(),
                "size_bytes": p.stat().st_size,
            }
        )
    return recs


def cmd_folder(args) -> None:
    recs: list[dict] = []
    for d in args.core_dir or []:
        recs.extend(_scan_dir(Path(d), "core", not args.no_recursive))
    for d in args.frontier_dir or []:
        recs.extend(_scan_dir(Path(d), "frontier", not args.no_recursive))
    for d in args.dir or []:
        # 自动识别子目录名含 frontier / aux / preprint / ref 的归辅助，其余归核心
        root = Path(d)
        for r in _scan_dir(root, "core", not args.no_recursive):
            parts_low = [seg.lower() for seg in Path(r["rel_path"]).parts[:-1]]
            if any(k in seg for seg in parts_low for k in ("frontier", "aux", "preprint", "arxiv", "foundational", "辅助", "前沿")):
                r["role"] = "frontier"
            recs.append(r)

    if not recs:
        sys.exit("[folder] 未找到支持的文件（PDF/MD/TXT/TEX/HTML/DOCX/PPTX）。请提供 --dir / --core-dir / --frontier-dir。")

    if args.faction == "scan":
        if args.json:
            print(json.dumps(recs, ensure_ascii=False, indent=2))
        else:
            for r in recs:
                kb = r["size_bytes"] // 1024
                print(f"{r['id']} | [{r['role']}] {r['ext']:5s} | {kb:5d} KB | {r['rel_path']}")
            core_n = sum(1 for r in recs if r["role"] == "core")
            print(f"-- 共扫描 {len(recs)} 个文件（核心 {core_n}，辅助 {len(recs) - core_n}）", file=sys.stderr)
        return

    # export
    out_root = Path(args.output)
    enriched = []
    for r in recs:
        p = Path(r["file_path"])
        try:
            ext = extract_local_file(p)
            r["title"] = ext["inferred_title"] or r["title"]
            r["material_type"] = infer_material_type(p, ext["content"])
            r["_content"] = ext["content"]
            r["_layout"] = ext["layout"]
            r["_ft_meta"] = {
                "chars": len(ext["content"]),
                "indexed_pages": ext["indexed_pages"],
                "total_pages": ext["total_pages"],
                "has_layout": bool(ext["layout"]),
                "source": ext["source"],
                "scanned_warning": ext["scanned_warning"],
            }
        except Exception as exc:
            r["material_type"] = "paper" if p.suffix.lower() == ".pdf" else "doc"
            r["_content"] = None
            r["_layout"] = None
            r["_ft_meta"] = {"error": str(exc)}
        enriched.append(r)

    deduped = deduplicate_records(enriched)
    exported = []
    for r in deduped:
        content = r.pop("_content", None)
        layout = r.pop("_layout", None)
        ft_meta = r.pop("_ft_meta", {})
        notes = _find_companion_notes(Path(r["file_path"]))
        entry = write_exported_item(out_root, r, content, layout, notes, ft_meta)
        exported.append(entry)
        status = f"{ft_meta.get('chars', 0)} chars" if not ft_meta.get("error") else f"ERROR: {ft_meta['error']}"
        warn = " [SCANNED?]" if ft_meta.get("scanned_warning") else ""
        print(f"{entry['id']} | [{entry['role']}] {status}{warn} | {entry['title'][:65]}")

    mpath = save_manifest(
        out_root,
        exported,
        {
            "type": "folder",
            "core_dirs": [str(Path(d).resolve()) for d in (args.core_dir or [])],
            "frontier_dirs": [str(Path(d).resolve()) for d in (args.frontier_dir or [])],
            "dirs": [str(Path(d).resolve()) for d in (args.dir or [])],
        },
    )
    print(f"-- 已写入清单 {mpath}（共 {len(exported)} 条）", file=sys.stderr)


# ----------------------------------------------------------------------------
# 数据源 3：BibTeX / CSV / JSON 清单
# ----------------------------------------------------------------------------
def parse_bibtex(text: str) -> list[dict]:
    """轻量零依赖 BibTeX 解析器，提取 citekey 与常用字段。"""
    entries = []
    for m in re.finditer(r"@(\w+)\s*\{\s*([^,\s]+)\s*,", text):
        entry_type = m.group(1).lower()
        if entry_type in ("comment", "preamble", "string"):
            continue
        citekey = m.group(2).strip()
        start = m.end()
        depth = 1
        i = start
        while i < len(text) and depth > 0:
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
            i += 1
        body = text[start : i - 1]
        fields: dict[str, str] = {}
        for fm in re.finditer(r"(\w+)\s*=\s*(?:\{((?:[^{}]|\{[^{}]*\})*)\}|\"([^\"]*)\"|(\d+))", body, re.S):
            val = fm.group(2) if fm.group(2) is not None else (fm.group(3) if fm.group(3) is not None else fm.group(4))
            fields[fm.group(1).lower()] = re.sub(r"\s+", " ", (val or "").replace("{", "").replace("}", "")).strip()
        venue = fields.get("booktitle") or fields.get("journal") or fields.get("venue") or ""
        safe_key = re.sub(r"[^A-Za-z0-9_-]+", "_", citekey)[:28] or make_id("BIB", fields.get("title", citekey))
        entries.append(
            {
                "id": safe_key,
                "source": "bibtex",
                "material_type": "preprint" if "arxiv" in venue.lower() else "paper",
                "title": fields.get("title", citekey),
                "venue": venue,
                "year": extract_year(fields.get("year", "")),
                "date": fields.get("year", ""),
                "authors": [a.strip() for a in fields.get("author", "").split(" and ") if a.strip()],
                "url": fields.get("url", ""),
                "doi": fields.get("doi", ""),
                "abstract": fields.get("abstract", ""),
                "file_hint": fields.get("file", ""),
                "eprint": fields.get("eprint", ""),
                "tags": [],
                "collections": [],
                "role": "core" if is_peer_reviewed(venue) else "frontier",
            }
        )
    return entries


def load_bib_or_table(path: Path) -> list[dict]:
    ext = path.suffix.lower()
    raw = path.read_text(encoding="utf-8", errors="replace")
    if ext == ".bib":
        return parse_bibtex(raw)
    if ext == ".json":
        data = json.loads(raw)
        rows = data if isinstance(data, list) else data.get("items", [])
        out = []
        for idx, r in enumerate(rows, 1):
            title = str(r.get("title") or f"item-{idx}")
            venue = str(r.get("venue") or r.get("booktitle") or r.get("journal") or "")
            out.append(
                {
                    "id": str(r.get("id") or r.get("key") or make_id("LST", title)),
                    "source": "json",
                    "material_type": r.get("material_type", "paper"),
                    "title": title,
                    "venue": venue,
                    "year": extract_year(r.get("year") or r.get("date") or ""),
                    "date": str(r.get("date") or r.get("year") or ""),
                    "authors": r.get("authors") or [],
                    "url": str(r.get("url") or ""),
                    "doi": str(r.get("doi") or ""),
                    "file_hint": str(r.get("file") or r.get("path") or ""),
                    "role": r.get("role") or ("core" if is_peer_reviewed(venue) else "frontier"),
                    "tags": r.get("tags") or [],
                    "collections": [],
                }
            )
        return out
    if ext == ".csv":
        out = []
        with path.open(encoding="utf-8-sig", newline="") as f:
            for idx, r in enumerate(csv.DictReader(f), 1):
                low = {k.lower().strip(): (v or "").strip() for k, v in r.items() if k}
                title = low.get("title") or low.get("name") or f"row-{idx}"
                venue = low.get("venue") or low.get("conference") or low.get("journal") or ""
                out.append(
                    {
                        "id": low.get("id") or low.get("key") or make_id("CSV", title),
                        "source": "csv",
                        "material_type": low.get("material_type") or "paper",
                        "title": title,
                        "venue": venue,
                        "year": extract_year(low.get("year") or low.get("date") or ""),
                        "date": low.get("date") or low.get("year") or "",
                        "authors": [a.strip() for a in low.get("authors", "").split(";") if a.strip()],
                        "url": low.get("url") or low.get("pdf_url") or "",
                        "doi": low.get("doi") or "",
                        "file_hint": low.get("file") or low.get("path") or "",
                        "role": low.get("role") or ("core" if is_peer_reviewed(venue) else "frontier"),
                        "tags": [t.strip() for t in low.get("tags", "").split(",") if t.strip()],
                        "collections": [],
                    }
                )
        return out
    sys.exit(f"[bib] 不支持的清单格式：{ext}（支持 .bib / .csv / .json）")


def _resolve_local_pdf_for_entry(rec: dict, pdf_dir: Path | None) -> Path | None:
    hint = rec.get("file_hint", "")
    if hint:
        # Zotero BibTeX file 字段常为 "desc:/path/to/file.pdf:application/pdf"
        for part in hint.split(";"):
            segs = part.split(":")
            cand = segs[1] if len(segs) >= 2 and not re.match(r"^[A-Za-z]$", segs[0]) else part
            p = Path(cand.strip())
            if p.exists():
                return p
    if pdf_dir and pdf_dir.exists():
        nt = norm_title(rec.get("title", ""))
        for p in pdf_dir.rglob("*"):
            if p.is_file() and p.suffix.lower() in SUPPORTED_EXTS:
                if p.stem.lower() == rec["id"].lower() or same_paper(norm_title(p.stem), nt):
                    return p
    return None


def cmd_bib(args) -> None:
    recs = deduplicate_records(load_bib_or_table(Path(args.file)))
    if args.all_core:
        for r in recs:
            r["role"] = "core"
    pdf_dir = Path(args.pdf_dir) if args.pdf_dir else None

    if args.baction == "scan":
        for r in recs:
            local = _resolve_local_pdf_for_entry(r, pdf_dir)
            loc_str = f"LOCAL:{local.name}" if local else (f"URL:{r['url'][:35]}" if r.get("url") else "NO-FILE")
            print(f"{r['id']} | [{r['role']}] {r['venue'] or '-'} | {r['year'] or '-'} | {loc_str} | {r['title'][:55]}")
        print(f"-- 共 {len(recs)} 条", file=sys.stderr)
        return

    out_root = Path(args.output)
    exported = []
    for r in recs:
        local = _resolve_local_pdf_for_entry(r, pdf_dir)
        content, layout, ft_meta = None, None, {}
        if local:
            try:
                ext = extract_local_file(local)
                content, layout = ext["content"], ext["layout"]
                ft_meta = {
                    "chars": len(content),
                    "total_pages": ext["total_pages"],
                    "has_layout": bool(layout),
                    "source": ext["source"],
                    "file_path": str(local),
                    "scanned_warning": ext["scanned_warning"],
                }
            except Exception as exc:
                ft_meta = {"error": str(exc)}
        elif args.allow_network and (r.get("url") or r.get("eprint")):
            url = r.get("url") or f"https://arxiv.org/pdf/{r['eprint']}.pdf"
            content, layout, ft_meta = _fetch_url_to_text(url, out_root / "_downloads", r["id"])
        else:
            ft_meta = {"error": "未找到本地文件（可指定 --pdf-dir 或在用户许可后加 --allow-network）"}
        entry = write_exported_item(out_root, r, content, layout, [], ft_meta)
        exported.append(entry)
        status = f"{ft_meta.get('chars', 0)} chars" if not ft_meta.get("error") else f"ERROR: {ft_meta['error']}"
        print(f"{entry['id']} | [{entry['role']}] {status} | {entry['title'][:60]}")

    mpath = save_manifest(out_root, exported, {"type": "bib", "file": str(Path(args.file).resolve())})
    print(f"-- 已写入清单 {mpath}（共 {len(exported)} 条）", file=sys.stderr)


# ----------------------------------------------------------------------------
# 数据源 4：arXiv ID / URL 列表（必须显式 --allow-network）
# ----------------------------------------------------------------------------
def _normalize_url_or_arxiv(raw: str) -> tuple[str, str, str]:
    """返回 (doc_id, fetch_url, default_role)。"""
    s = raw.strip()
    m_id = re.match(r"^(?:arxiv:)?(\d{4}\.\d{4,5}(?:v\d+)?)$", s, re.I)
    if m_id:
        aid = m_id.group(1)
        return f"arXiv-{aid}", f"https://arxiv.org/pdf/{aid}.pdf", "frontier"
    m_url = re.search(r"arxiv\.org/(?:abs|pdf)/(\d{4}\.\d{4,5}(?:v\d+)?)", s, re.I)
    if m_url:
        aid = m_url.group(1)
        return f"arXiv-{aid}", f"https://arxiv.org/pdf/{aid}.pdf", "frontier"
    return make_id("WEB", s), s, "core"


def _fetch_url_to_text(url: str, dl_dir: Path, doc_id: str) -> tuple[str | None, str | None, dict]:
    dl_dir.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with _NET_OPENER.open(req, timeout=90) as resp:
            ctype = (resp.headers.get("Content-Type") or "").lower()
            data = resp.read()
    except Exception as exc:
        return None, None, {"error": f"下载失败 {url}: {exc}"}

    if "pdf" in ctype or url.lower().endswith(".pdf") or data[:4] == b"%PDF":
        pdf_path = dl_dir / f"{doc_id}.pdf"
        pdf_path.write_bytes(data)
        try:
            ext = extract_pdf(pdf_path)
            return ext["content"], ext["layout"], {
                "chars": len(ext["content"]),
                "total_pages": ext["total_pages"],
                "has_layout": bool(ext["layout"]),
                "source": f"url+{ext['source']}",
                "url": url,
                "file_path": str(pdf_path),
                "scanned_warning": ext["scanned_warning"],
                "inferred_title": ext.get("pdf_title") or _infer_title_from_text(ext["content"], doc_id),
            }
        except Exception as exc:
            return None, None, {"error": str(exc), "url": url}

    raw_text = data.decode("utf-8", errors="replace")
    if "html" in ctype or "<html" in raw_text[:500].lower():
        title_m = re.search(r"(?is)<title[^>]*>(.*?)</title>", raw_text)
        title = html.unescape(title_m.group(1)).strip() if title_m else doc_id
        text = html_to_text(raw_text)
        return text, None, {"chars": len(text), "source": "url+html", "url": url, "inferred_title": title}
    return raw_text, None, {"chars": len(raw_text), "source": "url+text", "url": url, "inferred_title": _infer_title_from_text(raw_text, doc_id)}


def cmd_urls(args) -> None:
    if not args.allow_network:
        sys.exit("[urls] 需要联网下载，请先取得用户明确许可，再传入 --allow-network。")
    items = list(args.urls or [])
    if args.file:
        for line in Path(args.file).read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if s and not s.startswith("#"):
                items.append(s)
    if not items:
        sys.exit("[urls] 请提供至少一个 URL / arXiv ID，或用 --file 指定列表文件。")

    out_root = Path(args.output)
    exported = []
    for raw in items:
        doc_id, url, default_role = _normalize_url_or_arxiv(raw)
        role = args.role or default_role
        content, layout, ft_meta = _fetch_url_to_text(url, out_root / "_downloads", doc_id)
        title = ft_meta.pop("inferred_title", doc_id)
        rec = {
            "id": doc_id,
            "source": "url",
            "role": role,
            "material_type": "preprint" if doc_id.startswith("arXiv-") else "web_doc",
            "title": title,
            "venue": "arXiv" if doc_id.startswith("arXiv-") else "",
            "year": extract_year(doc_id) or extract_year(title),
            "date": "",
            "authors": [],
            "url": url,
            "tags": [],
            "collections": [],
        }
        entry = write_exported_item(out_root, rec, content, layout, [], ft_meta)
        exported.append(entry)
        status = f"{ft_meta.get('chars', 0)} chars" if not ft_meta.get("error") else f"ERROR: {ft_meta['error']}"
        print(f"{entry['id']} | [{entry['role']}] {status} | {entry['title'][:65]}")

    mpath = save_manifest(out_root, exported, {"type": "urls", "count": len(items)})
    print(f"-- 已写入清单 {mpath}（共 {len(exported)} 条）", file=sys.stderr)


# ----------------------------------------------------------------------------
# 合并多个来源的 manifest.json
# ----------------------------------------------------------------------------
def cmd_merge(args) -> None:
    all_items = []
    sources = []
    for mp in args.manifests:
        data = json.loads(Path(mp).read_text(encoding="utf-8"))
        sources.append(data.get("source_summary", {"manifest": mp}))
        all_items.extend(data.get("items", []))
    deduped = deduplicate_records(all_items)
    out_root = Path(args.output)
    mpath = save_manifest(out_root, deduped, {"type": "merged", "sources": sources})
    print(f"-- 合并完成：{len(all_items)} -> 去重后 {len(deduped)} 条，清单：{mpath}", file=sys.stderr)


# ----------------------------------------------------------------------------
# CLI
# ----------------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="cos顶会skill 多源语料探查与标准化导出")
    sub = parser.add_subparsers(dest="cmd", required=True)

    # zotero
    pz = sub.add_parser("zotero", help="Zotero 本地 API（只读，绕过系统代理）")
    pz.add_argument("zaction", choices=["collections", "tags", "preview", "export"])
    pz.add_argument("--api", help="覆盖默认 API 地址（默认 http://127.0.0.1:23119/api/users/0）")
    pz.add_argument("--core-tag", action="append", help="归为核心语料的标签，可重复")
    pz.add_argument("--core-collection", action="append", help="归为核心语料的分类 key，可重复")
    pz.add_argument("--frontier-tag-prefix", action="append", help="归为前沿信号的标签前缀，可重复")
    pz.add_argument("--frontier-collection", action="append", help="归为前沿信号的分类 key，可重复")
    pz.add_argument("--all-core", action="store_true", help="全部条目归为核心语料")
    pz.add_argument("--include-rest-as", choices=["core", "frontier"], help="未匹配上述条件的其余条目归类")
    pz.add_argument("-o", "--output", default="_work", help="导出目录（export 时使用）")
    pz.add_argument("--json", action="store_true")
    pz.set_defaults(func=cmd_zotero)

    # folder
    pf = sub.add_parser("folder", help="本地文件夹（PDF/MD/TXT/TEX/HTML/DOCX/PPTX）")
    pf.add_argument("faction", choices=["scan", "export"])
    pf.add_argument("--dir", action="append", help="通用目录（自动识别 frontier/辅助 子目录）")
    pf.add_argument("--core-dir", action="append", help="核心语料目录，可重复")
    pf.add_argument("--frontier-dir", action="append", help="辅助/前沿语料目录，可重复")
    pf.add_argument("--no-recursive", action="store_true", help="不递归扫描子目录")
    pf.add_argument("-o", "--output", default="_work", help="导出目录（export 时使用）")
    pf.add_argument("--json", action="store_true")
    pf.set_defaults(func=cmd_folder)

    # bib
    pb = sub.add_parser("bib", help="BibTeX (.bib) / CSV / JSON 文献清单")
    pb.add_argument("baction", choices=["scan", "export"])
    pb.add_argument("file", help="清单文件路径")
    pb.add_argument("--pdf-dir", help="本地 PDF 匹配目录")
    pb.add_argument("--all-core", action="store_true")
    pb.add_argument("--allow-network", action="store_true", help="无本地文件时允许联网下载")
    pb.add_argument("-o", "--output", default="_work")
    pb.set_defaults(func=cmd_bib)

    # urls
    pu = sub.add_parser("urls", help="arXiv ID 或论文/资料 URL 列表")
    pu.add_argument("urls", nargs="*", help="URL 或 arXiv ID")
    pu.add_argument("--file", help="每行一个 URL / arXiv ID 的文本文件")
    pu.add_argument("--role", choices=["core", "frontier"], help="覆盖默认分层")
    pu.add_argument("--allow-network", action="store_true", help="显式确认允许联网拉取")
    pu.add_argument("-o", "--output", default="_work")
    pu.set_defaults(func=cmd_urls)

    # merge
    pm = sub.add_parser("merge", help="合并多个来源导出的 manifest.json 并去重")
    pm.add_argument("manifests", nargs="+")
    pm.add_argument("-o", "--output", required=True)
    pm.set_defaults(func=cmd_merge)

    return parser


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    args = build_parser().parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
