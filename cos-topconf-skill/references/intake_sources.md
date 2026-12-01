# 多源语料接入、分层与去重规范

本文件指导 Phase 0–1 的数据源选择、探查、分层（核心 vs 辅助）、去重与标准化导出。所有命令默认在 `cos-topconf-skill` 目录或其脚本路径下执行。

## 1. 给用户展示的数据源选项

在 Phase 0 访谈时，一次性向用户提供以下 6 种接入方式（可单选或多选混合），不要帮用户猜：

| 选项 | 数据源 | 适用场景 | 对应命令 |
|---|---|---|---|
| **A** | **Zotero 本地库** | 平时用 Zotero 管理论文、打了会议标签或分了目录（含 AI 笔记） | `corpus_ingest.py zotero ...` |
| **B** | **本地文件夹** | 本地存了一批 PDF、Markdown、TXT、LaTeX、Word、PPT、HTML 资料 | `corpus_ingest.py folder ...` |
| **C** | **文献清单文件** | 有 `.bib` / `.csv` / `.json` 清单（可搭配本地 PDF 目录或联网下载） | `corpus_ingest.py bib ...` |
| **D** | **arXiv ID / URL 列表** | 只有一批 arXiv 编号、论文 PDF 链接或技术文档/博客 URL（需用户许可联网） | `corpus_ingest.py urls ...` |
| **E** | **对话直接提供** | 少量资料直接粘贴路径或文本 | 先归档到 `_work/raw/`，再走 `folder` |
| **F** | **混合多源** | 如「Zotero 核心顶会 + 本地新下 PDF + 几篇 arXiv 前沿」 | 各源分别导出后用 `corpus_ingest.py merge` 合并 |

## 2. 语料分层原则（核心铁律）

任何研究方向的语料都必须明确分成两层（除非用户明确要求全部作为核心）：

1. **核心语料（`role: core`）**
   - 构成：同行评审顶会/顶刊论文，或用户指定的最权威主要材料。
   - 处理：导出到 `_work/corpus/{key}/`，**逐篇全文精读（含附录）**，生成严格校验的 8 节卡片（`references/papers/{key}.md`）。
   - 用途：**社区范式、实验惯例、写作规范、频次统计的唯一依据。**
2. **辅助 / 前沿语料（`role: frontier` 或 `foundational`）**
   - 构成：arXiv 等未评审预印本、奠基性早期经典文献、外围参考材料。
   - 处理：导出到 `_work/frontier/{key}/`，生成结构化摘要写入 `references/frontier.md`（若用户把某篇关键奠基工作提升为卡片，frontmatter 标 `role: foundational`，不计入核心频次表）。
   - 用途：仅作为**前沿信号**（正在占哪些坑）或**技术谱系起点**，**绝不混入社区共识或频次统计**。
3. **二手笔记纪律**
   - Zotero 里的 AI 笔记（自动生成的摘要/精读笔记）、本地配套笔记（`*_notes.md`）都只是阅读线索。
   - `corpus_ingest.py` 会自动把它们写入 `notes.md` 并加警示横幅；**所有数字、表号、数据集、基线和逐字引用必须回到 `fulltext.txt` / `layout.txt` 核实**。

## 3. 各数据源实操命令与排坑

### 3.1 Zotero 本地库（`127.0.0.1:23119`）

**硬性前提**：
- Zotero 必须处于运行状态，且勾选「设置 → 高级 → 允许此计算机上的其他应用程序与 Zotero 通讯」。
- **必须绕过系统代理**，否则 `127.0.0.1:23119` 连接会被代理断开。`corpus_ingest.py` 已内置 `ProxyHandler({})` 且严格只读不写；若手工用 curl 调试必须加 `curl.exe --noproxy "*"`。

**两步操作**：
1. 先探查用户的分类与标签，展示给用户勾选哪些算核心、哪些算辅助：
   ```bash
   python scripts/corpus_ingest.py zotero collections
   python scripts/corpus_ingest.py zotero tags
   ```
2. 根据用户勾选的条件先预览去重结果，再正式导出：
   ```bash
   python scripts/corpus_ingest.py zotero preview \
     --core-tag "CORE_TAG_1" --core-tag "CORE_TAG_2" \
     --core-collection "COLLECTION_KEY" \
     --frontier-tag-prefix "preprint-"

   python scripts/corpus_ingest.py zotero export \
     --core-tag "CORE_TAG_1" --core-tag "CORE_TAG_2" \
     --core-collection "COLLECTION_KEY" \
     --frontier-tag-prefix "preprint-" \
     -o "<output_dir>/_work"
   ```
   同时把这组参数写入 `<output_dir>/_work/source_config.json`（供成品 skill 的 `corpus_sync.py` 增量更新复用）。

### 3.2 本地文件夹

支持扩展名：`.pdf`、`.md`、`.markdown`、`.txt`、`.tex`、`.html`、`.htm`、`.docx`、`.pptx`。同名 `*_notes.md` / `.notes.md` 自动配对为配套笔记。

```bash
# 先扫描确认文件与分层
python scripts/corpus_ingest.py folder scan --core-dir "D:/papers/topconf" --frontier-dir "D:/papers/arxiv"
# 若用户只给了一个总目录，自动识别 frontier/arxiv/辅助 等子目录为辅助，其余为核心
python scripts/corpus_ingest.py folder scan --dir "D:/papers/my_domain"

# 导出全文、版面文本与 manifest.json
python scripts/corpus_ingest.py folder export \
  --core-dir "D:/papers/topconf" --frontier-dir "D:/papers/arxiv" \
  -o "<output_dir>/_work"
```

### 3.3 BibTeX / CSV / JSON 文献清单

```bash
python scripts/corpus_ingest.py bib scan papers.bib --pdf-dir "D:/pdfs"
python scripts/corpus_ingest.py bib export papers.bib --pdf-dir "D:/pdfs" -o "<output_dir>/_work"
# 若部分条目无本地 PDF 且用户明确许可联网拉取：加 --allow-network
```

### 3.4 arXiv ID / URL 列表

**安全门禁**：未取得用户明确联网许可前，不得传入 `--allow-network`。

```bash
python scripts/corpus_ingest.py urls --file urls.txt --role core --allow-network -o "<output_dir>/_work"
```

### 3.5 混合多源合并

将多个来源分别导出到 `_work/src_a`、`_work/src_b`，再用 `merge` 生成统一去重清单（注意将各源的 `corpus/` 和 `frontier/` 目录统一指向同一 `-o <output_dir>/_work`，各自导出后再合并 manifest，或写为混合 `source_config.json`）：

```bash
python scripts/corpus_ingest.py merge src_a/manifest.json src_b/manifest.json -o "<output_dir>/_work"
```

## 4. 导出后的强制质检（读论文前必做）

打开 `<output_dir>/_work/manifest.json`，逐项检查并向用户如实汇报：

1. **去重核对**：检查 `alias_ids` 非空的条目，确认 arXiv 版与顶会版被正确合并并保留顶会正本，没有误合并不同论文。
2. **提取失败项（`counts.errors > 0`）**：
   - Zotero 条目无 PDF 或未建索引 → 提醒用户在 Zotero 中补附件/重建索引，或安装 `pymupdf`（`pip install pymupdf`）。
   - 本地 PDF 提取失败 → 提示安装 `pymupdf` / `pypdf` 或 `pdftotext`。
3. **扫描件告警（`counts.scanned_warnings > 0`）**：
   - 平均每页字符数 < 150 的 PDF 极可能是纯图片扫描件。立刻列出告知用户（需 OCR 或排除），**绝不允许 agent 凭标题和摘要脑补全文**。
4. **版面文本覆盖率（`has_layout`）**：
   - `layout.txt` 用于核对复杂表格的行列对齐。若缺失 `pdftotext` 且未装 `pymupdf`，提醒精读时对表格数字加倍核查，发现错位记入卡片第 8 节。
5. **生成 `source_config.json`**：
   - 将用户最终确认的数据源配置保存为 `<output_dir>/_work/source_config.json`，传入 `init_domain_skill.py --source-config`，使成品 skill 天生具备增量更新能力。
