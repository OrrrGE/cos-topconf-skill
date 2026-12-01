#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 cos顶会skill（cos-topconf-skill）安装到各个 agent 的 skill 目录。

同一份 SKILL.md（frontmatter 仅含 name + description）可直接用于 Antigravity、Claude Code、Codex、opencode。

  python install.py --list                      # 查看各 agent 目标路径和安装状态
  python install.py antigravity claude          # 安装到指定 agent（用户级，全局生效）
  python install.py all                         # 全部安装
  python install.py claude --project DIR        # 仅安装到指定项目目录
  python install.py all --dry-run

已存在的同名目录会被完整替换，修改请在本目录源文件进行后重装。
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

SKILL_NAME = "cos-topconf-skill"
SOURCE = Path(__file__).resolve().parent / SKILL_NAME
HOME = Path.home()

TARGETS = {
    "antigravity": (HOME / ".gemini" / "config" / "skills", Path(".agents") / "skills"),
    "claude": (HOME / ".claude" / "skills", Path(".claude") / "skills"),
    "codex": (HOME / ".codex" / "skills", Path(".codex") / "skills"),
    "opencode": (HOME / ".config" / "opencode" / "skills", Path(".opencode") / "skills"),
}
IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc")


def destination(agent: str, project: Path | None) -> Path:
    user_dir, project_dir = TARGETS[agent]
    return (project / project_dir if project else user_dir) / SKILL_NAME


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=f"安装 {SKILL_NAME}（cos顶会skill）")
    parser.add_argument("agents", nargs="*", help=f"{' / '.join(TARGETS)} / all")
    parser.add_argument("--project", type=Path, help="装到指定项目目录，而非用户级全局目录")
    parser.add_argument("--list", action="store_true", help="仅显示目标路径与状态")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    if not (SOURCE / "SKILL.md").exists():
        sys.exit(f"找不到 {SOURCE / 'SKILL.md'}")
    agents = list(TARGETS) if args.list or "all" in args.agents else args.agents
    unknown = [a for a in agents if a not in TARGETS]
    if unknown or not agents:
        parser.error(f"请指定 agent：{', '.join(TARGETS)} 或 all" + (f"（不认识：{unknown}）" if unknown else ""))

    for agent in agents:
        dest = destination(agent, args.project)
        state = "已安装" if (dest / "SKILL.md").exists() else "未安装"
        if args.list:
            print(f"{agent:12s} {state}  {dest}")
            continue
        print(f"{agent:12s} -> {dest}" + ("  (dry-run)" if args.dry_run else ""))
        if args.dry_run:
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(SOURCE, dest, ignore=IGNORE)


if __name__ == "__main__":
    main()
