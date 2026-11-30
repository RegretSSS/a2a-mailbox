#!/usr/bin/env python3
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXT = ROOT / "pi" / "a2a-inbox.ts"

DRIVER = r"""
import { pathToFileURL } from "node:url";
import * as fs from "node:fs";
import * as path from "node:path";

const [extSub, extParent, extCrashed, extLegacy, root, cwd] = process.argv.slice(2);
const agent = "pi-host-b-aicontest-clinical-note";
process.env.TMUX_PANE = "%1";

function fail(reason) {
  console.error("SUBAGENT_GATE_FAIL: " + reason);
  process.exit(1);
}

const CHILD_PROBE = Symbol.for("pi-subagents.in-child-session");

function freshRoot(idx) {
  const dir = path.join(root, `scenario-${idx}`);
  fs.mkdirSync(path.join(dir, "queue", agent), { recursive: true });
  fs.writeFileSync(
    path.join(dir, "registry.json"),
    JSON.stringify({ agents: { [agent]: { agent_id: agent, cli: "pi", cwd, pane_id: "%1" } } }),
  );
  process.env.A2A_MAILBOX_ROOT = dir;
  return dir;
}

function dropLetter(dir, msgId, wakeText) {
  fs.writeFileSync(
    path.join(dir, "queue", agent, `${msgId}.msg`),
    JSON.stringify({ msg_id: msgId, wake_text: wakeText, from: "claude-host-a-a2a-mailbox", to: agent }),
  );
}

function fakePi() {
  const handlers = {};
  const calls = [];
  return {
    calls,
    on: (ev, fn) => { handlers[ev] = fn; },
    fire: (ev, ...args) => { handlers[ev]?.(...args); },
    sendUserMessage: (text) => { calls.push(text); },
  };
}

async function loadInstance(file, pi) {
  const mod = await import(pathToFileURL(file).href);
  mod.default(pi);
}

const sub = fakePi();
const rootSub = freshRoot(1);
globalThis[CHILD_PROBE] = () => true;
await loadInstance(extSub, sub);
delete globalThis[CHILD_PROBE];
sub.fire("session_start", undefined, { sessionManager: { getSessionName: () => "晨报巡查 · agent · 父:01a1a774 · general-purpose#ab12cd34" } });
dropLetter(rootSub, "judge-contamination-1127", "WAKE-judge-letter");
await new Promise((resolve) => setTimeout(resolve, 400));
if (sub.calls.length > 0) {
  fail(`子代理会话注入了来函: ${JSON.stringify(sub.calls)}`);
}

const crashed = fakePi();
const rootCrashed = freshRoot(2);
globalThis[CHILD_PROBE] = () => false;
await loadInstance(extCrashed, crashed);
delete globalThis[CHILD_PROBE];
crashed.fire("session_start", undefined, { sessionManager: { getSessionName: () => "general-purpose#5fc99cfb" } });
dropLetter(rootCrashed, "crash-regression-1130", "WAKE-crash-regression");
await new Promise((resolve) => setTimeout(resolve, 400));
if (!crashed.calls.some((c) => c === "WAKE-crash-regression")) {
  fail("11-30 实案回归: 被提干主会话(信号 false, 名字带旧尾巴)被误杀未收信");
}

const legacy = fakePi();
const rootLegacy = freshRoot(3);
await loadInstance(extLegacy, legacy);
legacy.fire("session_start", undefined, { sessionManager: { getSessionName: () => "general-purpose#c34e0ad8" } });
dropLetter(rootLegacy, "legacy-subagent-guard", "WAKE-legacy-subagent");
await new Promise((resolve) => setTimeout(resolve, 400));
if (legacy.calls.length > 0) {
  fail(`旧版兜底失效: pi-subagents 未加载(信号 undefined)且名字带旧尾巴的子会话收到了信: ${JSON.stringify(legacy.calls)}`);
}

const parent = fakePi();
const rootParent = freshRoot(4);
await loadInstance(extParent, parent);
parent.fire("session_start", undefined, { sessionManager: { getSessionName: () => "pi" } });
dropLetter(rootParent, "parent-letter-1130", "WAKE-parent-letter");
let delivered = false;
for (let i = 0; i < 40 && !delivered; i++) {
  await new Promise((resolve) => setTimeout(resolve, 100));
  delivered = parent.calls.length === 1 && parent.calls[0] === "WAKE-parent-letter";
}
if (!delivered) {
  fail(`原版主会话未收到唯一一封来函: ${JSON.stringify(parent.calls)}`);
}
if (!fs.existsSync(path.join(rootParent, "native-inbox", agent, `rcpt-parent-letter-1130`))) {
  fail("rcpt 认领文件缺失——注入链不完整");
}
console.log("SUBAGENT_GATE_OK");
process.exit(0);
"""


def node_strips_types() -> bool:
    probe = Path(tempfile.mkdtemp(prefix="a2a-lint-tsprobe-"))
    try:
        script = probe / "probe.ts"
        script.write_text('const x: number = 1; console.log("TSOK", x);', encoding="utf-8")
        finished = subprocess.run(
            ["node", "--no-warnings", "--experimental-strip-types", str(script)],
            capture_output=True,
            text=True,
            timeout=30,
        )
        return "TSOK 1" in finished.stdout
    except (OSError, subprocess.TimeoutExpired):
        return False
    finally:
        shutil.rmtree(probe, ignore_errors=True)


def pattern_problems(source: str) -> list[str]:
    problems = []
    if "const CHILD_SESSION_PROBE = Symbol.for(\"pi-subagents.in-child-session\");" not in source:
        problems.append(
            "pi/a2a-inbox.ts: 缺 kit 契约信号 pi-subagents.in-child-session——"
            "现职只有活进程知道, 文件里读不出来(名字尾巴=曾被 spawn, parentSession=分叉血缘, "
            "均非现职标记); 11-30 实案: π-aicontest 主会话是被提干的子会话(11-06 spawn 后长期 "
            "resume 当主窗用), 名字 general-purpose#5fc99cfb 命中旧正则被误杀; kit 承诺符号名"
            "+布尔语义稳定, 未装 pi-subagents 时 undefined=非子会话(没有 pi-subagents 就没有子会话)"
        )
    if "function isSubagentSessionName(name: string | undefined): boolean" not in source:
        problems.append("pi/a2a-inbox.ts: 缺 isSubagentSessionName 判别函数")
    gate = re.search(r"function beginSessionRole\(name: string \| undefined\): void \{\s*if \(agentId \|\| resolver\) \{\s*return;\s*\}\s*if \(childRole === true\) \{\s*return;\s*\}\s*if \(childRole === undefined && isSubagentSessionName\(name\)\) \{\s*return;\s*\}", source)
    if gate is None:
        problems.append(
            "pi/a2a-inbox.ts: beginSessionRole 必须先幂等闸再按 isSubagentSessionName 直接 return——"
            "子代理会话不允许走到 setInterval(tryResolve)"
        )
    starts = re.findall(r"setInterval\(tryResolve, RESOLVE_MS\)", source)
    if len(starts) != 1 or "resolver = setInterval(tryResolve, RESOLVE_MS);" not in source:
        problems.append("pi/a2a-inbox.ts: tryResolve 轮询只允许在 beginSessionRole 内启动一处")
    if re.search(r"^(\s*)resolver = setInterval", source, re.M) and "tryResolve();\n  }\n\n  pi.on(\"session_start\"" not in source:
        problems.append("pi/a2a-inbox.ts: resolver 启动必须收口在 session_start 判色之后——模块加载即启动会让子代理会话也开收")
    hook = re.search(r'pi\.on\("session_start", \(_event, ctx\) => \{\s*beginSessionRole\(ctx\?\.sessionManager\?\.getSessionName\?\.\(\)\);\s*\}\);', source)
    if hook is None:
        problems.append(
            "pi/a2a-inbox.ts: 缺 session_start 钩子取 ctx.sessionManager.getSessionName() 判色——"
            "不经会话名判色的任何启动路径都会让子代理实例照旧收信"
        )
    return problems


def behavioral_problems() -> list[str]:
    workspace = Path(tempfile.mkdtemp(prefix="a2a-lint-subgate-"))
    cwd = Path(tempfile.mkdtemp(prefix="a2a-lint-subgate-cwd-"))
    try:
        ext_sub = workspace / "ext-sub.ts"
        ext_parent = workspace / "ext-parent.ts"
        ext_crashed = workspace / "ext-crashed.ts"
        ext_legacy = workspace / "ext-legacy.ts"
        shutil.copy(EXT, ext_sub)
        shutil.copy(EXT, ext_parent)
        shutil.copy(EXT, ext_crashed)
        shutil.copy(EXT, ext_legacy)
        driver = workspace / "driver.mjs"
        driver.write_text(DRIVER, encoding="utf-8")
        try:
            finished = subprocess.run(
                [
                    "node",
                    "--no-warnings",
                    "--experimental-strip-types",
                    str(driver),
                    str(ext_sub),
                    str(ext_parent),
                    str(ext_crashed),
                    str(ext_legacy),
                    str(workspace),
                    str(cwd),
                ],
                capture_output=True,
                text=True,
                timeout=90,
                cwd=str(cwd),
            )
        except subprocess.TimeoutExpired:
            return [
                "pi/a2a-inbox.ts: 子代理门禁 behavioral driver 超时(90s)——watcher 未随断言收尾退出, "
                "driver 末尾必须 process.exit, 或扩展进入了无限轮询"
            ]
        if finished.returncode != 0 or "SUBAGENT_GATE_OK" not in finished.stdout:
            detail = (finished.stdout + finished.stderr).strip().splitlines()
            return [
                "pi/a2a-inbox.ts: 子代理会话收信门禁 behavioral 重放失败——"
                "pi-subagents 子会话与父会话同 cwd 同 pane 解析同档, 模块级 holderByAgent 每实例一份形同虚设, "
                "rcpt(wx) 谁抢到来函就进谁会话(11-27 判官串扰实案: 77 判官会话至少 16 个被带偏); "
                "重放(子会话先活跃+来函落地, 父会话后开)期望: 子会话零注入、父会话唯一收到、rcpt 落盘。"
                f" 实测 node 退出={finished.returncode}, 输出={detail[-3:] if detail else '空'}"
            ]
        return []
    finally:
        shutil.rmtree(workspace, ignore_errors=True)
        shutil.rmtree(cwd, ignore_errors=True)


def lint() -> list[str]:
    if not EXT.exists():
        return ["pi/a2a-inbox.ts: pi 扩展缺失"]
    source = EXT.read_text(encoding="utf-8")
    problems = pattern_problems(source)
    if node_strips_types():
        problems.extend(behavioral_problems())
    else:
        print("pi_inbox_subagent_sessions_never_inject: 本机 node 无 strip-types, behavioral 降级 pattern(CI/host-b 走 behavioral)")
    return problems


if __name__ == "__main__":
    found = lint()
    for item in found:
        print(item)
    sys.exit(1 if found else 0)
