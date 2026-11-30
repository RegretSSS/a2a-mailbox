#!/usr/bin/env python3
import importlib.util
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

AGENT = "claude-host-b-pi-agent-kit"


def load_mcp():
    spec = importlib.util.spec_from_file_location("mailbox_mcp_borrowguard", ROOT / "mcp" / "mailbox_mcp.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def lint() -> list[str]:
    problems = []
    workspace = Path(tempfile.mkdtemp(prefix="a2a-lint-borrow-"))
    os.environ["A2A_MAILBOX_ROOT"] = str(workspace)
    os.environ["A2A_AGENT_ID"] = AGENT
    os.environ.pop("A2A_CLI", None)
    os.environ.pop("TMUX_PANE", None)
    module = load_mcp()
    module.paths.mailbox_root = lambda: workspace
    module.boot_hub_if_absent = lambda root: None
    module.detect.detect_cli = lambda: "pi"
    try:
        module.register_record("")
        problems.append(
            "显式身份借用未拦截: agent_id 首段 claude 与探测 cli=pi 矛盾应拒写——"
            "2026-11-30 kit 档实案: pi 进程带 kit 的 A2A_AGENT_ID 注册把 claude 档 cli 覆写成 pi, "
            "CC 的信被错投 pi-native 通道(入队即标送达, 无扩展消费, 不唤醒), kit 收不到 mail "
            "直到人工 poll; 矛盾=借用实锤, 必须拒写+明示, 不得静默覆写"
        )
    except RuntimeError:
        pass
    finally:
        os.environ.pop("A2A_AGENT_ID", None)
    return problems


if __name__ == "__main__":
    found = lint()
    for item in found:
        print(item)
    sys.exit(1 if found else 0)
