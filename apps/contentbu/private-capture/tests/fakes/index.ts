/** Test doubles for the private-capture module. Headless browsers have no on-device model, so tests use these. */
import type {
  ClockPort, CloudSummaryPort, DeviceModelPort, RemotePort, RemoteSettings, SendPayload, SendPort, SendResult, StoragePort, SummaryMode, SummaryModelPort, UiPort,
} from "../../src/ports";
import type { DeviceState } from "../../src/types";

/** How the fake device model answers a classification. */
export type Behaviour =
  | { kind: "answer"; text: string }
  | { kind: "throw" }
  | { kind: "hang" };

export class FakeDeviceModel implements DeviceModelPort {
  /** Every call to `classify`, with the state the model reported at that moment. Never holds the text. */
  classifyCalls: { stateAtCall: DeviceState }[] = [];
  downloads = 0;

  constructor(
    public deviceState: DeviceState = "available",
    public behaviour: Behaviour = { kind: "answer", text: "business" },
    public stateThrows = false,
  ) {}

  async state(): Promise<DeviceState> {
    if (this.stateThrows) throw new Error("availability failed");
    return this.deviceState;
  }

  async classify(_userTurn: string): Promise<string> {
    this.classifyCalls.push({ stateAtCall: this.deviceState });
    if (this.behaviour.kind === "throw") throw new Error("model failed");
    if (this.behaviour.kind === "hang") return new Promise<string>(() => {});
    return this.behaviour.text;
  }

  async download(onProgress: (fraction: number) => void): Promise<void> {
    this.downloads += 1;
    onProgress(0.5);
    onProgress(1);
    this.deviceState = "available";
  }
}

/** A paste field that records whether it was cleared. */
export class FakeUi implements UiPort {
  value = "";
  clears = 0;
  clearText(): void {
    this.value = "";
    this.clears += 1;
  }
}

/** In-memory storage that records every write (key and value length only, never a value that could hold a text). */
export class MemoryStorage implements StoragePort {
  data = new Map<string, string>();
  writes: { key: string; value: string }[] = [];
  get(key: string): string | null { return this.data.get(key) ?? null; }
  set(key: string, value: string): void { this.data.set(key, value); this.writes.push({ key, value }); }
  remove(key: string): void { this.data.delete(key); }
}

export interface NetCall { kind: string; url: string; body: string; headers: string }

/**
 * Records every `fetch`, `XMLHttpRequest`, `sendBeacon` and `WebSocket` call, with URL, headers and body, and lets nothing out.
 */
export class SpyNetwork {
  calls: NetCall[] = [];
  /** What `fetch` answers. Return an Error to make the request fail like a network error. Default: 200 with `{}`. */
  respond: ((call: NetCall) => Response | Error) | null = null;
  private restore: (() => void)[] = [];

  private static str(x: unknown): string {
    if (x == null) return "";
    if (typeof x === "string") return x;
    try { return JSON.stringify(x) ?? String(x); } catch { return String(x); }
  }

  install(): void {
    const g = globalThis as Record<string, any>;
    const origFetch = g.fetch;
    g.fetch = async (input: any, init?: any) => {
      const call = { kind: "fetch", url: String(input?.url ?? input), body: SpyNetwork.str(init?.body), headers: SpyNetwork.str(init?.headers) };
      this.calls.push(call);
      const answer = this.respond?.(call) ?? new Response("{}", { status: 200 });
      if (answer instanceof Error) throw answer;
      return answer;
    };
    this.restore.push(() => { g.fetch = origFetch; });

    const proto = (g.XMLHttpRequest as any)?.prototype;
    if (proto) {
      const open = proto.open, send = proto.send;
      proto.open = function (this: any, method: string, url: string) { this.__spy = { url: String(url) }; };
      proto.send = (body?: any) => { this.calls.push({ kind: "xhr", url: "", body: SpyNetwork.str(body), headers: "" }); };
      this.restore.push(() => { proto.open = open; proto.send = send; });
    }

    const nav = g.navigator as any;
    const beacon = nav.sendBeacon;
    nav.sendBeacon = (url: string, data?: any) => { this.calls.push({ kind: "beacon", url: String(url), body: SpyNetwork.str(data), headers: "" }); return true; };
    this.restore.push(() => { nav.sendBeacon = beacon; });

    const WS = g.WebSocket;
    g.WebSocket = class { constructor(url: string) { (SpyNetwork as any).self?.calls.push({ kind: "ws", url: String(url), body: "", headers: "" }); } send() {} close() {} };
    (SpyNetwork as any).self = this;
    this.restore.push(() => { g.WebSocket = WS; (SpyNetwork as any).self = undefined; });
  }

  uninstall(): void {
    for (const r of this.restore.reverse()) r();
    this.restore = [];
  }

  /** True when any call carries `needle` in its URL, headers or body. */
  carries(needle: string): boolean {
    return this.calls.some((c) => c.url.includes(needle) || c.body.includes(needle) || c.headers.includes(needle));
  }
}

/** Records every console line of every level. */
export class ConsoleSpy {
  lines: string[] = [];
  private original: Record<string, any> = {};
  install(): void {
    for (const level of ["log", "info", "warn", "error", "debug"] as const) {
      this.original[level] = console[level];
      console[level] = (...args: unknown[]) => { this.lines.push(args.map((a) => { try { return typeof a === "string" ? a : JSON.stringify(a); } catch { return String(a); } }).join(" ")); };
    }
  }
  uninstall(): void {
    for (const level of Object.keys(this.original)) (console as any)[level] = this.original[level];
  }
  carries(needle: string): boolean { return this.lines.some((l) => l.includes(needle)); }
}

/** Overlapping windows of a text, for "no part of it appears anywhere". Windows that are only whitespace are skipped. */
export function windows(text: string, size = 12, max = 25): string[] {
  const out: string[] = [];
  if (text.length <= size) return text.trim().length >= 1 ? [text] : [];
  const step = Math.max(1, Math.floor((text.length - size) / max));
  for (let i = 0; i + size <= text.length && out.length < max; i += step) {
    const w = text.slice(i, i + size);
    if (w.trim().length >= 6) out.push(w);
  }
  return out;
}

export const flush = () => new Promise<void>((resolve) => setTimeout(resolve, 0));

/** How the fake summary model answers one attempt. `ranOn` defaults to the mode that was asked for. */
export type SummaryScript =
  | { kind: "answer"; text: string; ranOn?: "device" | "cloud" }
  | { kind: "throw" }
  | { kind: "hang" };
export class FakeSummaryModel implements SummaryModelPort {
  /** Every attempt: the mode asked for and the instruction. The turn (it holds the text) is kept only as its length. */
  calls: { request: SummaryMode; instruction: string; turnLength: number }[] = [];
  /** What each attempt answered (null when it threw or hung), so a test can tell which answer became the Note. */
  answers: ({ text: string; ranOn: "device" | "cloud" } | null)[] = [];
  /** Scripts in order; the last one repeats. */
  constructor(public script: SummaryScript[] = [{ kind: "answer", text: "A short note." }]) {}
  get cloudCalls(): number { return this.calls.filter((c) => c.request.mode === "cloud").length; }
  async summarize(request: SummaryMode, turn: string, instruction: string) {
    const step = this.script[Math.min(this.calls.length, this.script.length - 1)];
    this.calls.push({ request, instruction, turnLength: turn.length });
    if (step.kind === "throw") { this.answers.push(null); throw new Error("summary failed"); }
    if (step.kind === "hang") { this.answers.push(null); return new Promise<{ text: string; ranOn: "device" | "cloud" }>(() => {}); }
    const answer = { text: step.text, ranOn: step.ranOn ?? (request.mode === "device" ? "device" : "cloud") };
    this.answers.push(answer);
    return answer;
  }
}
export class FakeRemote implements RemotePort {
  loads = 0;
  constructor(public settings: Partial<RemoteSettings> = { regionAllowed: true }) {}
  async load(): Promise<RemoteSettings> {
    this.loads += 1;
    return { modelId: "gemini-test", instructions: "Remote instructions.", regionAllowed: false, ...this.settings };
  }
}
/** A clock the test moves by hand. */
export class ManualClock implements ClockPort {
  private t = 0;
  private next = 1;
  private timers = new Map<number, { at: number; fn: () => void; every?: number }>();
  now(): number { return this.t; }
  setTimeout(fn: () => void, ms: number): number { const id = this.next++; this.timers.set(id, { at: this.t + ms, fn }); return id; }
  setInterval(fn: () => void, ms: number): number { const id = this.next++; this.timers.set(id, { at: this.t + ms, fn, every: ms }); return id; }
  clearTimeout(h: unknown): void { this.timers.delete(h as number); }
  clearInterval(h: unknown): void { this.timers.delete(h as number); }
  get pending(): number { return this.timers.size; }
  advance(ms: number): void {
    const end = this.t + ms;
    for (;;) {
      const due = [...this.timers.entries()].filter(([, v]) => v.at <= end).sort((a, b) => a[1].at - b[1].at)[0];
      if (!due) break;
      const [id, timer] = due;
      this.t = timer.at;
      if (timer.every) timer.at += timer.every; else this.timers.delete(id);
      timer.fn();
    }
    this.t = end;
  }
}
/** Records the payloads it is given and answers with a script. Never holds a token. */
export class FakeSend implements SendPort {
  payloads: SendPayload[] = [];
  constructor(public result: SendResult | (() => Promise<SendResult>) = { kind: "saved", title: "An idea" }) {}
  async send(payload: SendPayload): Promise<SendResult> {
    this.payloads.push(payload);
    return typeof this.result === "function" ? this.result() : this.result;
  }
}

/** What the fake transaction model does for one call. A function decides by the user turn (it must not be stored: turns hold text). */
export type TxScript =
  | { kind: "answer"; text: string }
  | { kind: "throw" }
  | { kind: "hang" }
  | { kind: "by-turn"; answer: (turn: string) => string };

/**
 * The on-device transaction model, faked. The call log keeps the turns (a test may look for text in them) but never leaves the test.
 * `failIfCalled` makes any call a test failure: it proves a row never reaches the model.
 */
export class FakeTransactionModel {
  turns: string[] = [];
  downloads = 0;
  /** Every call, including one made while `failIfCalled` is set. A test asserts it is 0 for a row that must never reach the model. */
  attempts = 0;
  failIfCalled = false;
  constructor(public deviceState: DeviceState = "available", public script: TxScript = { kind: "answer", text: "business" }, public stateThrows = false) {}
  async state(): Promise<DeviceState> {
    if (this.stateThrows) throw new Error("availability failed");
    return this.deviceState;
  }
  async classify(userTurn: string): Promise<string> {
    this.attempts += 1;
    if (this.failIfCalled) throw new Error("TEST FAILURE: the model was called");
    this.turns.push(userTurn);
    const s = this.script;
    if (s.kind === "throw") throw new Error("model failed");
    if (s.kind === "hang") return new Promise<string>(() => {});
    if (s.kind === "by-turn") return s.answer(userTurn);
    return s.text;
  }
  async download(onProgress: (fraction: number) => void): Promise<void> {
    this.downloads += 1;
    onProgress(0.5);
    onProgress(1);
    this.deviceState = "available";
  }
}

/** How the fake cloud model answers the summary of the business column. */
export type CloudSummaryScript =
  | { kind: "answer"; text: string }
  | { kind: "sentences"; sentences: string[] }
  | { kind: "throw" }
  | { kind: "hang" };
/**
 * The cloud model of the summary, faked: no network, no Firebase. It records every request (the model id, the instruction and the turn),
 * so a test can look at exactly what would go out. A test must never reach the real cloud.
 */
export class FakeCloudSummary implements CloudSummaryPort {
  calls: { modelId: string; instruction: string; turn: string }[] = [];
  constructor(public script: CloudSummaryScript = { kind: "sentences", sentences: ["One sentence.", "Two sentences.", "Three sentences."] }) {}
  async summarize(request: { modelId: string; instruction: string; turn: string }): Promise<{ text: string }> {
    this.calls.push({ ...request });
    const s = this.script;
    if (s.kind === "throw") throw new Error("cloud failed");
    if (s.kind === "hang") return new Promise<{ text: string }>(() => {});
    return { text: s.kind === "answer" ? s.text : JSON.stringify({ sentences: s.sentences }) };
  }
}

/** What the fake send port answers: the counts it saves by Row_Key (replace, not add), or an error. */
export type TxSendScript = { kind: "store" } | { kind: "error"; reason: import("../../src/transactions/sendClient").TxSendFailure } | { kind: "hang" };
/**
 * The send port of the transactions screen, faked: it keeps every request (the rows it was given) and stores by Row_Key the way the base
 * does (a new key is `stored`, the same key with the same share is `unchanged`, with another share `replaced`). No network.
 */
export class FakeTransactionSend {
  calls: import("../../src/transactions/types").OutboundRow[][] = [];
  saved = new Map<string, import("../../src/transactions/types").OutboundRow>();
  constructor(public script: TxSendScript = { kind: "store" }) {}
  async send(rows: readonly import("../../src/transactions/types").OutboundRow[]): Promise<import("../../src/transactions/sendClient").TxSendResult> {
    this.calls.push(rows.map((r) => ({ ...r })));
    const s = this.script;
    if (s.kind === "error") return { kind: "error", reason: s.reason };
    if (s.kind === "hang") return new Promise(() => {});
    let stored = 0;
    let replaced = 0;
    let unchanged = 0;
    for (const r of rows) {
      const before = this.saved.get(r.rowKey);
      if (!before) stored += 1;
      else if (before.shareCents === r.shareCents && before.date === r.date && before.direction === r.direction && before.description === r.description) unchanged += 1;
      else replaced += 1;
      this.saved.set(r.rowKey, { ...r });
    }
    return { kind: "saved", stored, replaced, unchanged };
  }
}
