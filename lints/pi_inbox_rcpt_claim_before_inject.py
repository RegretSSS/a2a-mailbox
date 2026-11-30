#!/usr/bin/env python3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXT = ROOT / "pi" / "a2a-inbox.ts"


def lint() -> list[str]:
    problems = []
    source = EXT.read_text()
    claim = 'const handle = fs.openSync(rcpt, "wx");'
    inject = 'pi.sendUserMessage(wakeText, { deliverAs: "steer" });'
    claim_at = source.find(claim)
    inject_at = source.find(inject)
    if claim_at < 0:
        problems.append("pi/a2a-inbox.ts: 缺 rcpt wx 认领——多消费实例并发下无互斥")
    elif inject_at < 0:
        problems.append("pi/a2a-inbox.ts: 缺 steer 注入调用")
    elif claim_at > inject_at:
        problems.append(
            "pi/a2a-inbox.ts: 认领必须先于注入——rcpt 的 openSync(wx) 排在 sendUserMessage 之后时, "
            "existsSync 检查与 wx 写之间夹着整个注入调用, 同档并发实例(main+workflow subagent 同 cwd 认领同档) "
            "全部通过检查各自注入自己会话: 一封信扇出 N 份(subagent 全员收信+多份回信, 2026-11-12 jzx→pi-aicontest 案)"
        )
    rollback = "runDueRcptRechecks"
    catch_after_inject = source.find("} catch", inject_at)
    if "rcptRecheck[msgId] = {" not in source[catch_after_inject:catch_after_inject + 500]:
        problems.append(
            "pi/a2a-inbox.ts: 注入 throw 必须登记 rcptRecheck 延迟复查而非立即 unlink——"
            "pi 包装器存在「已入队仍 throw」的半成功形态(11-19 实案: c2327133822f 4.4s 间隔双注入), "
            "立即 unlink 让 5s rescuer 重注成重复唤醒; 延迟复查先看 ack(半成功若已读即终止), "
            "未 ack 才 unlink 重试且只重试一次"
        )
    takeMsg_body = source.split("function takeMsg", 1)[-1].split("\n  function ", 1)[0]
    if "fs.unlinkSync" in takeMsg_body:
        problems.append(
            "pi/a2a-inbox.ts: takeMsg 内禁止直接 unlink rcpt——回滚只允许出现在 runDueRcptRechecks 的复查分支"
        )
    recheck_body = source.split("function runDueRcptRechecks", 1)[-1].split("\n  function ", 1)[0]
    for token in ('entry.ackId && fs.existsSync', "retried", "fs.unlinkSync"):
        if token not in recheck_body:
            problems.append(f"pi/a2a-inbox.ts: runDueRcptRechecks 缺 {token}——复查必须 ack 优先+重试有界+回滚收口于此")
    if "process.pid" not in source:
        problems.append("pi/a2a-inbox.ts: rcpt 应记 pid——认领者取证(极端 crash 残留认领时定位归属)")
    return problems


if __name__ == "__main__":
    found = lint()
    for item in found:
        print(item)
    sys.exit(1 if found else 0)
