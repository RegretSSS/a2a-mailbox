#!/usr/bin/env python3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
UNIT = ROOT / "deploy" / "a2a-hub.service"


def lint() -> list[str]:
    problems = []
    if not UNIT.exists():
        return ["deploy/a2a-hub.service: 单元模板缺失——hub systemd 部署无真相源"]
    source = UNIT.read_text(encoding="utf-8")
    if "Restart=always" in source:
        problems.append(
            "deploy/a2a-hub.service: Restart=always 会把「抢锁退出(码0)」无限重拉——"
            "手工/双路径启动与单元并存时每 RestartSec 一条 hub-lock 日志+单元 flap"
            "(2026-11-29 实案: 手工拉起后单元 4h 刷 1865 条, 两机 NRestarts 均破千); "
            "hub 单飞退出码 0, 必须 on-failure 只拉真崩溃"
        )
    if "Restart=on-failure" not in source:
        problems.append("deploy/a2a-hub.service: 必须 Restart=on-failure")
    return problems


if __name__ == "__main__":
    found = lint()
    for item in found:
        print(item)
    sys.exit(1 if found else 0)
