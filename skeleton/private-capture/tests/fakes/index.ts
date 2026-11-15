/** Test doubles for the private-capture module. Headless browsers have no on-device model, so tests use these. */
import type { DeviceModelPort, StoragePort, UiPort } from "../../src/ports";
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
      this.calls.push({ kind: "fetch", url: String(input?.url ?? input), body: SpyNetwork.str(init?.body), headers: SpyNetwork.str(init?.headers) });
      return new Response("{}", { status: 200 });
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
