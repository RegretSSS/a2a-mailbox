import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import * as fs from "node:fs";
import * as os from "node:os";
import * as path from "node:path";

const HEARTBEAT_MS = 20000;
const RESOLVE_MS = 5000;
const RCPT_RECHECK_MS = 60000;

function mailboxRoot(): string {
  return process.env.A2A_MAILBOX_ROOT || path.join(os.homedir(), ".agents-mailbox");
}

function readJson(file: string): Record<string, unknown> | null {
  try {
    const parsed = JSON.parse(fs.readFileSync(file, "utf8"));
    return parsed && typeof parsed === "object" ? (parsed as Record<string, unknown>) : null;
  } catch {
    return null;
  }
}

function paneOf(rec: Record<string, unknown>): string {
  return typeof rec.pane_id === "string" ? rec.pane_id : "";
}

function instancePanes(rec: Record<string, unknown>): string[] {
  const instances = rec.instances;
  if (!instances || typeof instances !== "object") {
    return [];
  }
  return Object.values(instances as Record<string, Record<string, unknown>>)
    .map((entry) => (typeof entry.pane_id === "string" ? entry.pane_id : ""))
    .filter(Boolean);
}

function resolveAgentId(root: string): string | null {
  const registry = readJson(path.join(root, "registry.json"));
  const agents = (registry?.agents ?? {}) as Record<string, Record<string, unknown>>;
  const pane = process.env.TMUX_PANE || "";
  if (pane) {
    for (const [id, rec] of Object.entries(agents)) {
      if (rec.cli !== "pi") {
        continue;
      }
      const paneHit = paneOf(rec) === pane || instancePanes(rec).includes(pane);
      if (!paneHit) {
        continue;
      }
      if (rec.cwd && rec.cwd !== process.cwd()) {
        continue;
      }
      return id;
    }
  }
  let hit: string | null = null;
  for (const [id, rec] of Object.entries(agents)) {
    if (rec.cli !== "pi" || rec.cwd !== process.cwd()) {
      continue;
    }
    if (hit !== null) {
      return null;
    }
    hit = id;
  }
  return hit;
}

function targetedAtOtherInstance(envelope: Record<string, unknown>, pane: string): boolean {
  const target = envelope.to_instance;
  if (typeof target !== "string" || !target) {
    return false;
  }
  return pane !== "" && target !== pane;
}

const holderByAgent: Record<string, "alive" | "dead"> = {};

const CHILD_SESSION_PROBE = Symbol.for("pi-subagents.in-child-session");
const LEGACY_SUBAGENT_TAIL = /#[0-9a-f]{8}$/;

export function childSessionRole(): boolean | undefined {
  const probe = (globalThis as Record<symbol, unknown>)[CHILD_SESSION_PROBE];
  if (typeof probe !== "function") {
    return undefined;
  }
  return Boolean((probe as () => unknown)());
}

export function isSubagentSessionName(name: string | undefined): boolean {
  return LEGACY_SUBAGENT_TAIL.test(name ?? "");
}

export default function (pi: ExtensionAPI) {
  const childRole = childSessionRole();
  const root = mailboxRoot();
  let agentId: string | null = null;
  let iHold = false;
  let watcher: fs.FSWatcher | null = null;
  let heartbeat: ReturnType<typeof setInterval> | null = null;
  let resolver: ReturnType<typeof setInterval> | null = null;
  let rescuer: ReturnType<typeof setInterval> | null = null;
  const injected = new Set<string>();
  const inflight = new Set<string>();
  const rcptRecheck: Record<string, { ackId: string; due: number; retried: boolean }> = {};
  let compacting = false;

  function agentDir(): string {
    return path.join(root, "native-inbox", agentId as string);
  }

  function beat(): void {
    try {
      fs.mkdirSync(agentDir(), { recursive: true });
      const file = path.join(agentDir(), "alive.json");
      const tmp = `${file}.tmp`;
      fs.writeFileSync(tmp, JSON.stringify({ pid: process.pid, ts: Date.now() / 1000 }));
      fs.renameSync(tmp, file);
    } catch {}
  }

  function takeMsg(file: string): void {
    if (!agentId || compacting) {
      return;
    }
    const envelope = readJson(file);
    if (!envelope || typeof envelope.msg_id !== "string") {
      return;
    }
    const msgId = envelope.msg_id;
    const wakeText = envelope.wake_text;
    if (typeof wakeText !== "string" || !wakeText) {
      return;
    }
    if (targetedAtOtherInstance(envelope, process.env.TMUX_PANE || "")) {
      return;
    }
    if (injected.has(msgId) || inflight.has(msgId)) {
      return;
    }
    const ackId = envelope.ack_id;
    if (typeof ackId === "string" && fs.existsSync(path.join(root, "acks", ackId))) {
      return;
    }
    const rcpt = path.join(agentDir(), `rcpt-${msgId}`);
    if (fs.existsSync(rcpt)) {
      injected.add(msgId);
      return;
    }
    inflight.add(msgId);
    try {
      const handle = fs.openSync(rcpt, "wx");
      fs.writeSync(handle, JSON.stringify({ pid: process.pid, ts: Date.now() / 1000 }));
      fs.closeSync(handle);
    } catch {
      injected.add(msgId);
      inflight.delete(msgId);
      return;
    }
    try {
      pi.sendUserMessage(wakeText, { deliverAs: "steer" });
      injected.add(msgId);
    } catch {
      rcptRecheck[msgId] = {
        ackId: typeof ackId === "string" ? ackId : "",
        due: Date.now() + RCPT_RECHECK_MS,
        retried: Boolean(rcptRecheck[msgId]?.retried),
      };
      inflight.delete(msgId);
      return;
    }
    inflight.delete(msgId);
  }

  function runDueRcptRechecks(): void {
    const now = Date.now();
    for (const msgId of Object.keys(rcptRecheck)) {
      if (now < rcptRecheck[msgId].due) {
        continue;
      }
      const entry = rcptRecheck[msgId];
      delete rcptRecheck[msgId];
      if (entry.ackId && fs.existsSync(path.join(root, "acks", entry.ackId))) {
        injected.add(msgId);
        continue;
      }
      if (entry.retried) {
        continue;
      }
      try {
        fs.unlinkSync(path.join(agentDir(), `rcpt-${msgId}`));
      } catch {}
      rcptRecheck[msgId] = { ackId: entry.ackId, due: now + RCPT_RECHECK_MS, retried: true };
    }
  }

  function scanQueue(): void {
    if (!agentId) {
      return;
    }
    runDueRcptRechecks();
    const dir = path.join(root, "queue", agentId);
    let names: string[] = [];
    try {
      names = fs.readdirSync(dir);
    } catch {
      return;
    }
    for (const name of names) {
      if (name.endsWith(".msg")) {
        takeMsg(path.join(dir, name));
      }
    }
  }

  function startWatching(): void {
    const dir = path.join(root, "queue", agentId);
    try {
      fs.mkdirSync(dir, { recursive: true });
    } catch {}
    watcher = fs.watch(dir, () => scanQueue());
    beat();
    heartbeat = setInterval(beat, HEARTBEAT_MS);
    heartbeat.unref?.();
    rescuer = setInterval(scanQueue, RESOLVE_MS);
    rescuer.unref?.();
    scanQueue();
  }

  function tryResolve(): void {
    if (agentId) {
      return;
    }
    agentId = resolveAgentId(root);
    if (!agentId) {
      return;
    }
    if (resolver) {
      clearInterval(resolver);
      resolver = null;
    }
    if (holderByAgent[agentId] === "alive") {
      return;
    }
    holderByAgent[agentId] = "alive";
    iHold = true;
    startWatching();
  }

  function beginSessionRole(name: string | undefined): void {
    if (agentId || resolver) {
      return;
    }
    if (childRole === true) {
      return;
    }
    if (childRole === undefined && isSubagentSessionName(name)) {
      return;
    }
    resolver = setInterval(tryResolve, RESOLVE_MS);
    resolver.unref?.();
    tryResolve();
  }

  pi.on("session_start", (_event, ctx) => {
    beginSessionRole(ctx?.sessionManager?.getSessionName?.());
  });

  pi.on("session_before_compact", () => {
    compacting = true;
  });

  pi.on("session_compact", () => {
    compacting = false;
    scanQueue();
  });

  pi.on("session_compact_failed", () => {
    compacting = false;
    scanQueue();
  });

  pi.on("session_shutdown", () => {
    if (iHold && agentId) {
      holderByAgent[agentId] = "dead";
    }
    if (watcher) {
      watcher.close();
    }
    if (heartbeat) {
      clearInterval(heartbeat);
    }
    if (resolver) {
      clearInterval(resolver);
    }
    if (rescuer) {
      clearInterval(rescuer);
    }
  });
}
