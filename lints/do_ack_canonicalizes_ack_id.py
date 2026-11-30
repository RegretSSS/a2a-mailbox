#!/usr/bin/env python3
import importlib.util
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

SELF = "claude-host-a-testws"
SENDER = "claude-host-b-sender"
MSG_ID = "ab12cd34ef56"


def load_mcp():
    spec = importlib.util.spec_from_file_location("mailbox_mcp_ackcanon", ROOT / "mcp" / "mailbox_mcp.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def lint() -> list[str]:
    problems = []
    module = load_mcp()
    workspace = Path(tempfile.mkdtemp(prefix="a2a-lint-ackcanon-"))
    os.environ["A2A_MAILBOX_ROOT"] = str(workspace)
    module.paths.mailbox_root = lambda: workspace
    module.registry.upsert(
        workspace,
        SELF,
        {"agent_id": SELF, "cli": "claude", "host": "host-a", "cwd": "/tmp"},
    )
    queue_dir = workspace / "queue" / SELF
    queue_dir.mkdir(parents=True)
    envelope = {
        "msg_id": MSG_ID,
        "ack_id": f"ack-{MSG_ID}",
        "from": SENDER,
        "to": SELF,
        "body": "x",
    }
    (queue_dir / f"{MSG_ID}.msg").write_text(json.dumps(envelope), encoding="utf-8")
    result = json.loads(module.do_ack(SELF, MSG_ID))
    acks = workspace / "acks"
    canonical = acks / f"ack-{MSG_ID}"
    bare = acks / MSG_ID
    if not canonical.is_file():
        problems.append(
            f"do_ack 裸 msg_id({MSG_ID}) 未落 canonical ack 文件——"
            "实测 2026-11-29 host-b acks/ 有 138 个裸 id 杂散文件(pi 侧用 mail_poll 的 msg_id 调 mail_ack), "
            "而扩展/hub 的 ack 检测读 ack-<id>; 裸文件永远不被认, 已 ack 的信仍可能被重复唤醒"
        )
    if bare.is_file():
        problems.append("do_ack 不得再写裸 msg_id 的 ack 文件——杂散双族落盘")
    if result.get("ack_id") != f"ack-{MSG_ID}":
        problems.append(f"do_ack 返回未规范化 ack_id: {result.get('ack_id')!r}")
    again = json.loads(module.do_ack(SELF, f"ack-{MSG_ID}"))
    if not again.get("already_acked"):
        problems.append("do_ack canonical 幂等失效——二次 ack 应命中 already_acked")
    return problems


if __name__ == "__main__":
    found = lint()
    for item in found:
        print(item)
    sys.exit(1 if found else 0)
