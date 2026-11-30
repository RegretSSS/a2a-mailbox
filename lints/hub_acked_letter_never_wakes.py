#!/usr/bin/env python3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HUB = (ROOT / "hub" / "hub.py").read_text(encoding="utf-8")


def lint() -> list[str]:
    problems = []
    gate = "acked-skip"
    if f'log.write(f"{gate} ' not in HUB:
        problems.append(
            "hub/hub.py: 缺 acked-skip 闸——收件方已 ack 的信重现队列(联邦镜像回流/竞态副本/"
            "读信先于唤醒)时仍会走全链唤醒, pi 窗被已处理过的信全文反复打扰"
            "(用户实测报告「有邮件提示重复, 没检测 ACK 状态」)"
        )
    loop_body = HUB.split("for agent_id in scan_targets:", 1)[-1].split("for agent_id in probe_targets:", 1)[0]
    ack_gate_at = loop_body.find("acked-skip")
    scope_at = loop_body.find("scope-reject")
    build_at = loop_body.find("build_delivery(")
    if ack_gate_at < 0:
        problems.append("hub/hub.py: acked-skip 闸必须在投递主循环 envelope 段内")
    elif scope_at >= 0 and ack_gate_at > scope_at:
        problems.append("hub/hub.py: acked-skip 闸必须先于 scope-reject——已 ack 的信连回弹都不该做")
    elif build_at >= 0 and ack_gate_at > build_at:
        problems.append("hub/hub.py: acked-skip 闸必须先于 build_delivery——唤醒路径开工前就该拦下")
    gate_block = loop_body[max(0, ack_gate_at - 500) : ack_gate_at + 300]
    if "storage.ack_exists" not in gate_block or "storage.archive_msg" not in gate_block:
        problems.append("hub/hub.py: acked-skip 闸必须是 ack_exists 判定+archive_msg 归档——丢弃(discard)会破坏对账")
    return problems


if __name__ == "__main__":
    found = lint()
    for item in found:
        print(item)
    sys.exit(1 if found else 0)
