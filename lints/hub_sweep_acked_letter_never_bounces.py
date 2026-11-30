#!/usr/bin/env python3
import importlib.util
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


class SilentLog:
    def __init__(self):
        self.lines = []

    def write(self, line):
        self.lines.append(line)


def lint() -> list[str]:
    problems = []
    workspace = tempfile.mkdtemp(prefix="a2a-lint-sweepack-")
    os.environ["A2A_MAILBOX_ROOT"] = workspace
    root = Path(workspace)
    from common import paths, registry, storage
    from hub import hub

    paths.ensure_layout(root)
    sender = "pi-host-b-relay"
    recipient = "claude-liyimacair-Users-a123456"
    envelope = {
        "msg_id": "95fcda4756fe",
        "ack_id": "ack-95fcda4756fe",
        "from": sender,
        "to": recipient,
        "body": "fed-repatriate 副本重放: 已在镜像档投递并被 ack",
        "created_at": time.time() - hub.OFFLINE_STALL_SECONDS - 10.0,
    }
    storage.enqueue(root, envelope)
    registry.upsert(root, recipient, {"agent_id": recipient, "cli": "claude", "pane_id": "%0", "pane_pid": "11867", "cwd": "/Users/a123456"})
    registry.upsert(root, sender, {"agent_id": sender, "cli": "pi", "pane_id": "", "cwd": "/tmp"})
    storage.write_ack(root, envelope["ack_id"], recipient)
    log = SilentLog()
    reg = registry.load(root)
    hub.sweep_offline_stalled(root, log, reg, {recipient: False, sender: True}, time.time(), {})
    if storage.list_queue(root, sender):
        problems.append(
            "sweep ack 闸: 收件方已 ack 的滞留信仍触发 bounce 回弹——"
            "2026-11-29 实案 95fcda4756fe 在 host-b ssh 直投 delivered+ack 落盘后, "
            "fed-repatriate 副本回流 mac 本地档, 收件方 offline 判定下 1800s sweep 回弹, "
            "发送方收到「未送达」误报(kit 转办)"
        )
    if storage.history_path(root, envelope["msg_id"]).exists() is False and (root / "queue" / recipient / f"{envelope['msg_id']}.msg").exists():
        problems.append("sweep ack 闸: 已 ack 滞留信必须 archive_msg 归档——原地滞留每轮 sweep 重复判定")
    if not any("acked-skip" in line for line in log.lines):
        problems.append("sweep ack 闸: 归档必须留 acked-skip 日志——否则误报排查无凭据")

    pull_only = "pi-pullrecv-test"
    pull_envelope = dict(envelope, msg_id="4dbe5a76a262", ack_id="ack-4dbe5a76a262", to=pull_only)
    storage.enqueue(root, pull_envelope)
    registry.upsert(root, pull_only, {"agent_id": pull_only, "cli": "zcode", "pane_id": "", "cwd": "/tmp"})
    storage.write_ack(root, pull_envelope["ack_id"], pull_only)
    reg = registry.load(root)
    hub.sweep_offline_stalled(root, log, reg, {recipient: False, pull_only: False, sender: True}, time.time(), {})
    if (root / "queue" / pull_only / f"{pull_envelope['msg_id']}.msg").exists():
        problems.append("sweep ack 闸: pull_only 分支漏覆盖——已 ack 的拉取型滞留信应归档, 不留死信占队列")

    unacked = dict(envelope, msg_id="7bd31c99aa44", ack_id="ack-7bd31c99aa44")
    storage.enqueue(root, unacked)
    reg = registry.load(root)
    hub.sweep_offline_stalled(root, log, reg, {recipient: False, sender: True}, time.time(), {})
    bounced = [e for e in storage.list_queue(root, sender) if e.get("bounce") and e.get("in_reply_to") == unacked["msg_id"]]
    if not bounced:
        problems.append("sweep ack 闸越界: 未 ack 的滞留信必须维持回弹语义——ack 闸只拦已确认信, 不得吞正常超时通知")
    return problems


if __name__ == "__main__":
    found = lint()
    for item in found:
        print(item)
    sys.exit(1 if found else 0)
