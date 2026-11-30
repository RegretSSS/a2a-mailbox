#!/usr/bin/env python3
import importlib.util
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

MOUNTED_AGENT = "claude-liyimacair-a123456"
LIVE_PANE = "%9"
LIVE_PID = "1487"


def load_mcp():
    spec = importlib.util.spec_from_file_location("mailbox_mcp_pane_carryover", ROOT / "mcp" / "mailbox_mcp.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def seed(module, workspace: Path, pane_pid: str) -> None:
    os.environ["A2A_MAILBOX_ROOT"] = str(workspace)
    os.environ["A2A_AGENT_ID"] = MOUNTED_AGENT
    os.environ.pop("A2A_CLI", None)
    os.environ.pop("TMUX_PANE", None)
    os.environ.pop("CLAUDE_CODE_SESSION_ID", None)
    module.paths.mailbox_root = lambda: workspace
    module.boot_hub_if_absent = lambda root: None
    module.detect.current_pane_id = lambda: ""
    module.tmuxio.pane_pid_matches = lambda pane, pid, ssh=None: pane == LIVE_PANE and pid == LIVE_PID
    module.registry.upsert(
        workspace,
        MOUNTED_AGENT,
        {
            "agent_id": MOUNTED_AGENT,
            "cli": "claude",
            "host": "liyimacair",
            "cwd": "/Users/a123456",
            "pane_id": LIVE_PANE,
            "pane_pid": pane_pid,
            "slot": "cc",
            "display_name": "cc",
        },
    )


def lint() -> list[str]:
    problems = []
    module = load_mcp()
    workspace = Path(tempfile.mkdtemp(prefix="a2a-lint-carryover-"))
    seed(module, workspace, LIVE_PID)
    record = module.register_record("")
    if record.get("pane_id") != LIVE_PANE:
        problems.append(
            f"同身份无 pane 实例注册抹掉 held 活锚: pane_id={record.get('pane_id')!r}, 期望继承 {LIVE_PANE!r}——"
            "实测 2026-11-21 mac 侧 tmux CC / 非 tmux CC / CC bg-spare 三来源同显式身份"
            "(claude-liyimacair-a123456)300s 心跳轮番注册, 非 tmux 来源无 TMUX_PANE env, "
            "每次注册把档 pane 抹回 '', hub 无法 tmux 投窗; "
            "stdio 注册(mounted_id='')pane 采集空时必须继承 held 活锚"
        )
    if record.get("slot") != "cc" or record.get("display_name") != "cc":
        problems.append(f"继承不完整: slot={record.get('slot')!r} display_name={record.get('display_name')!r}")

    workspace2 = Path(tempfile.mkdtemp(prefix="a2a-lint-carryover-"))
    seed(module, workspace2, "7777")
    record2 = module.register_record("")
    if record2.get("pane_id") != "":
        problems.append(
            f"死锚被继承: pane_id={record2.get('pane_id')!r}——held 锚 pane_pid_matches 校验失败必须照旧清锚, "
            "不能让死 pane 残留挡投递"
        )

    workspace3 = Path(tempfile.mkdtemp(prefix="a2a-lint-carryover-"))
    seed(module, workspace3, LIVE_PID)
    module.MOUNTED_CLI = "claude"
    record3 = module.register_record(MOUNTED_AGENT)
    if record3.get("pane_id") != "":
        problems.append(
            f"http 网关重锚被继承改写: pane_id={record3.get('pane_id')!r}——"
            "网关进程不在 tmux, 重锚 pane 强制空是 9762e1f 护栏, 不得被继承段改写"
        )
    return problems


if __name__ == "__main__":
    found = lint()
    for item in found:
        print(item)
    sys.exit(1 if found else 0)
