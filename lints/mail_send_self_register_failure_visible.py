#!/usr/bin/env python3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = (ROOT / "scripts" / "mail-send.py").read_text(encoding="utf-8")


def lint() -> list[str]:
    problems = []
    if "except Exception:\n        pass" in SOURCE:
        problems.append(
            "scripts/mail-send.py: self_register 异常被 except pass 静默吞——"
            "实测 2026-11-30 zcode 重启后档被 prune, 裸跑 mail-send 回函 ok 但档没建"
            "(无报错无注册), 用户以为在网实际收不到任何回函; "
            "注册失败必须 stderr 明示原因并以 exit 2 报部分成功"
        )
    if "file=sys.stderr" not in SOURCE:
        problems.append("scripts/mail-send.py: 注册失败必须 stderr 明示——stdout 的投递回执不能掩盖注册缺档")
    if "SystemExit(2)" not in SOURCE:
        problems.append("scripts/mail-send.py: 注册失败发送成功必须 exit 2——管道与守护据此分辨「已建档送达」与「代投但裸奔」")
    if '== "unknown"' not in SOURCE:
        problems.append(
            "scripts/mail-send.py: self_register 返回 cli=unknown 档必须按未注册处理——"
            "实测 2026-11-30 裸跑 probe 在 registry 建出 unknown-host-a-a2a-mailbox 垃圾档"
            "(回函 ok 但身份无人认, history/registry-pruned.jsonl 里 unknown-* 反复被 prune 证明系统性假在网)"
        )
    if 'not payload.get("ok")' not in SOURCE:
        problems.append("scripts/mail-send.py: do_send 返回 ok=false 必须 exit 1——裸跑实测发送失败脚本仍 exit 0")
    if "registered = True" not in SOURCE:
        problems.append("scripts/mail-send.py: 注册态哨兵缺失——do_send 显式 from_id 代投仍需继续, 只报状态不中断")
    return problems


if __name__ == "__main__":
    found = lint()
    for item in found:
        print(item)
    sys.exit(1 if found else 0)
