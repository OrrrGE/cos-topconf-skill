<p align="center">
  <a href="./README.md">中文</a> | <strong>English</strong>
</p>

# cos-topconf-skill (`cos顶会skill`)

> **A Domain Research & Top-Venue Paper-Writing Skill Factory — distill any curated set of research papers or technical materials into a standalone, mechanically verified, anti-defensive Agent Skill.**

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](./LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-green.svg)](https://www.python.org/)
[![Agents](https://img.shields.io/badge/Agents-Antigravity%20%7C%20Claude%20Code%20%7C%20Codex%20%7C%20opencode-purple.svg)](#installation)

`cos-topconf-skill` is a **meta-skill** that automates turning a specific research domain's literature (from Zotero, local folders, BibTeX/CSV manifests, arXiv/URLs, or mixed sources) into a reusable, installable **Domain Research Skill**. Every generated domain skill masters the field's technical paradigms, experimental conventions, top-venue writing logic, idea generation & novelty checking, mock peer review, incremental updates, and **anti-defensive** writing & critique discipline.

---

## Why This Meta-Skill?

Feeding a folder of PDFs to an LLM with "summarize these papers" usually fails in five predictable ways:
1. **Hallucinated numbers & misread tables**: Mixing up table rows/columns, inventing baseline numbers, or conflating unreviewed preprints with peer-reviewed community consensus.
2. **No structural writing awareness**: Missing venue-specific abstract/introduction move patterns, evidence norms for claiming gaps, and standard reviewer checklists.
3. **Defensive writing & sycophantic feedback**: Hedged prose (*"may potentially"*, *"to some extent"*), apologetic intros, and flattering idea reviews (*"great idea with lots of potential!"*) instead of blunt collision and flaw detection.
4. **No incremental maintenance**: Adding 5 new papers next month forces starting over from scratch.
5. **Agent lock-in**: Different skill directories across Antigravity, Claude Code, Codex, and opencode.

`cos-topconf-skill` solves all five with a structured 7-phase engineering pipeline and deterministic Python verifiers.

---

## Pipeline Overview

```mermaid
flowchart LR
    A["Phase 0<br/>Source & Tier Selection"] --> B["Phase 1<br/>Dedup Export + Domain Schema"]
    B --> C["Phase 2<br/>Pilot → Parallel Deep-Read<br/>cards.py validate"]
    C --> D["Phase 3<br/>Synthesize 6 Reference Manuals<br/>cards.py check-refs"]
    D --> E["Phase 4<br/>Assemble Target SKILL.md<br/>cards.py check-skill"]
    E --> F["Phase 5<br/>Clean-Room 3-Task QA<br/>Patch Exposed Defects"]
    F --> G["Phase 6<br/>Sample-Size Audit +<br/>Multi-Agent Install"]
```

---

## Key Features

### 1. Flexible Multi-Source Ingestion (User-Chosen & Mixable)

| Source | Capabilities |
|---|---|
| **Zotero Local Library** | Read-only local API (`127.0.0.1:23119`) with mandatory proxy bypass; lists collections & tags so you pick Core vs. Frontier tiers |
| **Local Folders** | Supports `.pdf`, `.md`, `.txt`, `.tex`, `.docx`, `.pptx`, `.html`; automatically pairs companion `*_notes.md` files as secondary clues |
| **Bibliography Manifests** | Parses `.bib`, `.csv`, and `.json` lists; matches local PDFs or optionally fetches URLs with explicit consent |
| **arXiv IDs / URLs** | Protected by an explicit `--allow-network` guardrail (offline by default) |
| **Hybrid / Merged** | Combine multiple sources with `merge`, automatically deduplicating by normalized title while preferring peer-reviewed versions |

Includes cross-discipline adaptation guides (AI/ML, Systems/Security, Theory, HCI, Bio/Med) and non-paper technical materials (tech reports, engineering docs, reading notes).

### 2. Five Operational Modes in Every Generated Domain Skill

| Mode | What It Does | Grounded References |
|---|---|---|
| **(A) Domain Q&A** | Paradigm map, technical lineage, crowding assessment, white-space list | `paradigms.md`, `corpus_stats.md`, `frontier.md` |
| **(B) Idea Brainstorming & Novelty Check** | Gap mining → Subarea × Pattern matrix → **two-pass novelty check (mechanism + selling point)** → compute-tiered feasibility & MVE | `idea_playbook.md`, `paradigms.md`, `frontier.md` |
| **(C) Experimental Design & Result Analysis** | Datasets/splits, categorized baselines with cited table numbers (scale & leakage checks), ablations, efficiency & reviewer checklist; **every suggestion carries paper title, section/table locator, and original baseline selection rationale** | `datasets_metrics.md`, `reviewer_lens.md`, Cards §4/§8 |
| **(D) Section Writing & Polishing** | Venue- and paper-type-aware drafting with move annotations and verbatim phrase bank; unrun numbers marked `[TODO]` (zero fabrication) | `writing_style.md`, `anti_defensive.md`, Cards §5/§6 |
| **(E) Mock Peer Review** | Section- and table-specific critique ranked Fatal → Major → Minor with concrete fixes; refuses numeric scoring when experimental results are absent | `reviewer_lens.md`, `datasets_metrics.md` |

### 3. Two-Level Mechanical Verification Against Hallucination

- **Card-level (`cards.py validate`)**: Enforces 8 fixed sections and a domain-controlled `subareas` vocabulary; verifies Section 6 verbatim quotes (both English and CJK supported) and Section 4 **bolded numbers** directly against `fulltext.txt` and column-aligned `layout.txt`.
- **Synthesis-level (`cards.py check-refs`)**: Verifies that every cited `KEY` exists, every verbatim quote matches source text, and zero temporary `_work/` paths leak into final reference files.
- **Strict Core vs. Frontier Separation**: Preprints go into `frontier.md` (with a top one-line index table) strictly as frontier signals, never mixed into peer-reviewed statistics. AI notes are bannered as secondary clues only; scanned or unreadable PDFs are flagged rather than fabricated.

### 4. Built-In Anti-Defensive Discipline

- **Writing**: Treats a paper as a press release rather than a lab log — claim first, evidence next; zero stacked hedging (*"may potentially"*, *"to some extent"*); no apologetic introductions; insight-driven method framing (*"We observe X, hence Y"*); Limitations isolated to the Limitations section and framed as scope + consequence + actionable future direction. **Hard bottom line: confidence ≠ exaggeration** — narrow claims or frame evidence-backed trade-offs instead of hedging or overclaiming.
- **Collaboration**: First sentence delivers a direct verdict (*Build / Revise / Drop*), names exact collision keys (`KEY ShortName`) and the single fatal flaw, and bans sycophantic filler or boilerplate disclaimers.

### 5. Clean-Room Acceptance Testing & Incremental Sync

- Spawns a **fresh, zero-context subagent** relying solely on the generated domain skill to execute three chained tests (`1_ideas.md` → `2_experiment_plan.md` → `3_intro_and_review.md`), fixes exposed issues, and delivers an explicit **sample-size blind-spot report** (highlighting venues/subareas with ≤ 2 papers).
- Every generated domain skill ships with `scripts/corpus_sync.py` so adding new papers later only requires incremental card generation and targeted synthesis updates.

---

## Installation

### Requirements

- Python 3.10+ (core scripts require **zero mandatory third-party packages** — stdlib handles Zotero, text, DOCX, PPTX, HTML, and BibTeX).
- For local PDF extraction, install `pymupdf` (`pip install pymupdf`) and/or `pdftotext` (poppler) for high-accuracy table-aligned `layout.txt`.

### Install Across Agents

```bash
git clone https://github.com/OrrrGE/cos-topconf-skill.git
cd cos-topconf-skill

python install.py --list                       # Inspect target paths and install status
python install.py antigravity claude           # Install globally for Antigravity & Claude Code
python install.py all                          # Install for Antigravity, Claude Code, Codex, opencode
python install.py claude --project /path/proj  # Project-local install
```

| Agent | Global Directory | Project Directory |
|---|---|---|
| Antigravity | `~/.gemini/config/skills/cos-topconf-skill` | `.agents/skills/cos-topconf-skill` |
| Claude Code | `~/.claude/skills/cos-topconf-skill` | `.claude/skills/cos-topconf-skill` |
| Codex | `~/.codex/skills/cos-topconf-skill` | `.codex/skills/cos-topconf-skill` |
| opencode | `~/.config/opencode/skills/cos-topconf-skill` | `.opencode/skills/cos-topconf-skill` |

---

## Quick Start

After installing, start a new conversation in your agent and prompt:

> "Use `cos-topconf-skill` (`cos顶会skill`) to build a domain research and top-venue paper-writing skill for **RL for LLM Reasoning (RLVR)**."

The agent will guide you through:
1. Choosing your data source(s) and Core vs. Frontier tiering rules;
2. Deduplicating/exporting texts and approving the domain's controlled `subareas` schema;
3. Running a 2–3 paper pilot before full parallel deep-reading & mechanical validation;
4. Synthesizing the 6 domain reference manuals and passing `check-refs`;
5. Running clean-room 3-task QA, patching defects, and outputting sample-size gaps plus one-command installation.

---

## Repository Layout

```text
.
├── README.md                          # Chinese documentation
├── README_EN.md                       # English documentation
├── LICENSE                            # MIT License
├── install.py                         # Multi-agent installer (Antigravity / Claude Code / Codex / opencode)
└── cos-topconf-skill/                 # Installable meta-skill package
    ├── SKILL.md                       # Main orchestration entry (Phase 0–6, guardrails, progressive routing)
    ├── scripts/
    │   ├── corpus_ingest.py           # Multi-source discovery, dedup, fulltext & layout extraction
    │   ├── init_domain_skill.py       # Domain skill scaffolder
    │   └── cards_engine.py            # Validation, reference checking, stats, section slicing engine
    ├── references/
    │   ├── intake_sources.md          # Multi-source intake & quality-check guide
    │   ├── domain_adaptations.md      # Cross-discipline & non-paper material adaptations
    │   ├── phase1_reading.md          # Schema design, pilot & parallel deep-reading protocol
    │   ├── anti_defensive_core.md     # Anti-defensive writing & collaboration constitution
    │   ├── phase2_synthesis.md        # Specifications for the 6 synthesized reference manuals
    │   └── phase3_assembly_qa.md      # Target SKILL.md assembly, clean-room QA & delivery
    └── assets/
        ├── card_template.md           # Parameterized 8-section paper/material card template
        ├── domain_skill_template.md   # Blueprint for generated domain SKILL.md (Modes A–E)
        ├── corpus_sync_template.py    # Incremental sync script copied into generated skills
        └── install_template.py        # Multi-agent installer template for generated skills
```

---

## Privacy & Security Notes

- All scripts run locally with zero telemetry. Zotero local API access (`127.0.0.1:23119`) is strictly read-only and bypasses system proxies.
- Network fetching requires explicit `--allow-network` opt-in.
- If you later share a **generated domain skill** publicly, remove its `_work/` directory and sanitize any local paths in `scripts/source_config.json`.

## License

[MIT License](./LICENSE)

## Acknowledgements

Special thanks to the [LINUX DO](https://linux.do) community (https://linux.do) for its open sharing spirit, inspiration, and support.
