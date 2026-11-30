#!/usr/bin/env python3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NOTIFIER = (ROOT / "common" / "queuenotify.py").read_text(encoding="utf-8")
HUB = (ROOT / "hub" / "hub.py").read_text(encoding="utf-8")


def lint() -> list[str]:
    problems = []
    if 'os.name == "nt"' in NOTIFIER:
        problems.append(
            "common/queuenotify.py: inotify 平台闸只排 Windows——macOS(darwin)放行后 "
            "ctypes dlsym(inotify_init1) 抛 AttributeError 而非 OSError, hub 降级闸漏接 "
            "hub 启动即炸(mac 部署实案: dlsym(RTLD_DEFAULT, inotify_init1): symbol not found); "
            "平台闸必须 sys.platform != \"linux\" 全降级"
        )
    if 'sys.platform != "linux"' not in NOTIFIER:
        problems.append(
            "common/queuenotify.py: 缺 sys.platform != \"linux\" 平台闸——"
            "非 Linux 节点必须在进 ctypes 之前 raise OSError 走轮询降级"
        )
    if "except (OSError, AttributeError)" not in HUB:
        problems.append(
            "hub/hub.py: inotify 降级闸只捕 OSError——ctypes 符号查找失败抛 AttributeError,"
            " 双保险必须两型都接"
        )
    return problems


if __name__ == "__main__":
    found = lint()
    for item in found:
        print(item)
    sys.exit(1 if found else 0)
