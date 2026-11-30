#!/usr/bin/env python3
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def lint() -> list[str]:
    problems = []
    server = json.loads((ROOT / "server.json").read_text(encoding="utf-8"))
    version = str(server.get("version") or "")
    identifier = ""
    for pkg in server.get("packages") or []:
        if isinstance(pkg, dict) and pkg.get("identifier"):
            identifier = str(pkg["identifier"])
    if not version:
        problems.append("server.json: 缺 version 字段——registry 注册与资产锚核对无基准")
    if not identifier:
        problems.append("server.json: 缺 packages[].identifier——registry 用户找不到 mcpb 资产锚")
        return problems
    tag = re.search(r"/download/(v[^/]+)/", identifier)
    if not tag:
        problems.append(
            "server.json: identifier 非标准 Release download URL(缺 /download/vX/ 段)——"
            "内嵌版本无从核对"
        )
    elif tag.group(1) != f"v{version}":
        problems.append(
            f"server.json: identifier 内嵌版本({tag.group(1)})!=version({version})——"
            "照发 registry 用户会下错资产 sha 校验必炸(v0.2.1 发布实案: identifier 指 v0.2.0 "
            "Release URL, version/fileSha256 已升 0.2.1, 终检四拦一被 zcode 手术修后放行)"
        )
    return problems


if __name__ == "__main__":
    found = lint()
    for item in found:
        print(item)
    sys.exit(1 if found else 0)
