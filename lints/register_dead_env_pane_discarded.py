#!/usr/bin/env python3
import importlib.util
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

GHOST_AGENT = "claude-liyimacair-a123456"
LIVE_PANE = "%1"
LIVE_PID = "20331"
DEAD_PANE = "%0"


def load_mcp():
    spec = importlib.util.spec_from_file_location("mailbox_mcp_dead_env_pane", ROOT / "mcp" / "mailbox_mcp.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def seed(module, workspace: Path, held_pane: str) -> None:
    os.environ["A2A_MAILBOX_ROOT"] = str(workspace)
    os.environ["A2A_AGENT_ID"] = GHOST_AGENT
    os.environ.pop("A2A_CLI", None)
    os.environ["TMUX_PANE"] = DEAD_PANE
    os.environ.pop("CLAUDE_CODE_SESSION_ID", None)
    module.paths.mailbox_root = lambda: workspace
    module.boot_hub_if_absent = lambda root: None
    module.detect.detect_cli = lambda: "claude"
    module.detect.current_pane_id = lambda: DEAD_PANE
    module.tmuxio.pane_pid = lambda pane: LIVE_PID if pane == LIVE_PANE else ""
    module.tmuxio.pane_slot = lambda pane: "cc:claude.exe" if pane == LIVE_PANE else ""
    module.tmuxio.pane_window_name = lambda pane: "cc" if pane == LIVE_PANE else ""
    module.tmuxio.pane_pid_matches = lambda pane, pid, ssh=None: pane == LIVE_PANE and pid == LIVE_PID
    if held_pane:
        module.registry.upsert(
            workspace,
            GHOST_AGENT,
            {
                "agent_id": GHOST_AGENT,
                "cli": "claude",
                "host": "liyimacair",
                "cwd": "/Users/a123456",
                "pane_id": held_pane,
                "pane_pid": LIVE_PID,
                "slot": "cc:claude.exe",
                "display_name": "cc",
            },
        )


def lint() -> list[str]:
    problems = []
    module = load_mcp()
    workspace = Path(tempfile.mkdtemp(prefix="a2a-lint-deadenv-"))
    seed(module, workspace, LIVE_PANE)
    record = module.register_record("")
    if record.get("pane_id") != LIVE_PANE:
        problems.append(
            f"env 死 pane 直写档: pane_id={record.get('pane_id')!r}, 期望弃死后继承活锚 {LIVE_PANE!r}——"
            "实测 2026-11-29 mac 侧旧窗幽灵 MCP(bg-spare/残留进程)env 带 TMUX_PANE=%0(已关窗), "
            "register_record 盲信 env 把死锚反复重印进档, 新窗会话锚被死锚顶住, "
            "hub 探测判 offline → 投递静默停滞 → sweep 回弹误报; "
            "env 采集 pane 必须经 pane_pid 活性校验, 查不到 pid 视为死 pane 弃用"
        )

    workspace2 = Path(tempfile.mkdtemp(prefix="a2a-lint-deadenv-"))
    seed(module, workspace2, "")
    record2 = module.register_record("")
    if record2.get("pane_id") != "":
        problems.append(
            f"无 held 锚时死 env pane 仍落档: pane_id={record2.get('pane_id')!r}——"
            "held 无锚无活可继, 死 pane 也必须弃成空锚交给 hub cwd 重锚, 不得写死锚"
        )
    return problems


if __name__ == "__main__":
    found = lint()
    for item in found:
        print(item)
    sys.exit(1 if found else 0)
