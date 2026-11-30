#!/usr/bin/env python3
import argparse
import importlib.util
import json
import sys
from pathlib import Path

SERVER = Path(__file__).resolve().parent.parent / "mcp" / "mailbox_mcp.py"
SPEC = importlib.util.spec_from_file_location("mailbox_mcp", SERVER)
MAILBOX = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MAILBOX)


def main() -> None:
    parser = argparse.ArgumentParser(description="hub 侧手工投递: 不经 MCP 挂载直接 mail_send")
    parser.add_argument("from_id")
    parser.add_argument("to_id")
    parser.add_argument("body")
    parser.add_argument("--in-reply-to", default=None)
    parser.add_argument("--context", default="")
    parser.add_argument("--expect-reply", action="store_true")
    args = parser.parse_args()
    registered = True
    try:
        record = MAILBOX.self_register()
    except Exception as exc:
        record = None
    if record is None or str(record.get("cli") or "") == "unknown":
        registered = False
        reason = "推断失败" if record is None else "cli 推断为 unknown(假在网档, 已知会反复被 prune)"
        print(
            f"未注册: {reason}——发送方档不在 registry, "
            "收件方回函将找不到此身份; 设 A2A_AGENT_ID + A2A_CLI 后重试可建档",
            file=sys.stderr,
        )
    result = MAILBOX.do_send(args.from_id, args.to_id, args.body, args.in_reply_to, args.context, args.expect_reply)
    print(result)
    try:
        payload = json.loads(result)
    except ValueError:
        payload = {}
    if not payload.get("ok"):
        raise SystemExit(1)
    if not registered:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
