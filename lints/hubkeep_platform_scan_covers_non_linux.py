#!/usr/bin/env python3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HUBKEEP = (ROOT / "common" / "hubkeep.py").read_text(encoding="utf-8")


def lint() -> list[str]:
    problems = []
    head = HUBKEEP.split("def hub_pids")[1].split("\ndef ")[0]
    if 'Path("/proc").iterdir()' in head and 'sys.platform != "linux"' not in head:
        problems.append(
            "common/hubkeep.py: hub_pids 无平台分支裸枚举 /proc——mac 无 /proc, "
            "mailbox_mcp 挂载链 spawn hubkeep 单飞检查时 FileNotFoundError 启动即炸"
            "(mac 部署实案: FileNotFoundError: [Errno 2] No such file or directory: /proc); "
            "非 Linux 必须走 pgrep -f 回退"
        )
    if 'pgrep", "-f", "hub/hub.py' not in HUBKEEP:
        problems.append(
            "common/hubkeep.py: 缺 pgrep -f hub/hub.py 回退——非 Linux 单飞检查无进程枚举手段"
        )
    return problems


if __name__ == "__main__":
    found = lint()
    for item in found:
        print(item)
    sys.exit(1 if found else 0)
