#!/usr/bin/env python3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def lint() -> list[str]:
    problems = []
    from common import agents as cli_agents

    commands = cli_agents.pane_commands_for("claude")
    if "claude.exe" not in commands:
        problems.append(
            f"claude pane_commands 不认 .exe 前台形态: {commands!r}——"
            "实测 2026-11-29 mac 侧 CC 前台进程名 claude.exe(用户安装形态), "
            "hub cwd 重锚/身份校验拒绝匹配 → 死锚不修 → 档恒判 offline → "
            "投递静默停滞+滞留回弹误报; pane_commands 必须同时接受 claude 与 claude.exe"
        )
    if "claude" not in commands or "node" not in commands:
        problems.append(f"claude pane_commands 回归: {commands!r}——claude/node 原有形态不得丢失")
    return problems


if __name__ == "__main__":
    found = lint()
    for item in found:
        print(item)
    sys.exit(1 if found else 0)
