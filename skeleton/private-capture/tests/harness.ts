/** A mounted page with fakes, for the tests that drive the screen. */
import { CaptureFlow } from "../src/flow";
import type { SendResult } from "../src/ports";
import { createSendClient } from "../src/send/client";
import { en } from "../src/strings";
import { mountApp } from "../page/view";
import { FakeDeviceModel, FakeRemote, FakeSummaryModel, MemoryStorage, type SummaryScript } from "./fakes";

export const tick = () => new Promise<void>((r) => setTimeout(r, 0));
export async function settle(flow?: CaptureFlow) {
  for (let i = 0; i < 4; i++) { await tick(); if (flow) await flow.settled(); }
}
export interface HarnessOptions {
  device?: FakeDeviceModel;
  script?: SummaryScript[];
  consent?: "on" | "off";
  remote?: FakeRemote | null;
  storage?: MemoryStorage;
  /** Use the real send client over the global `fetch` (which a SpyNetwork replaces). */
  realClient?: boolean;
  send?: { send: (payload: any) => Promise<SendResult> };
  defaultBackend?: string;
}
export function harness(o: HarnessOptions = {}) {
  document.body.innerHTML = '<main id="app"></main>';
  const root = document.getElementById("app")!;
  const storage = o.storage ?? new MemoryStorage();
  if (o.consent) storage.set("pc.cloud", o.consent);
  const model = new FakeSummaryModel(o.script);
  const remote = o.remote === undefined ? new FakeRemote() : o.remote;
  const send =
    o.send ??
    (o.realClient
      ? createSendClient({ backendUrl: () => storage.get("pc.backend") || o.defaultBackend || "", token: () => storage.get("pc.token") ?? "" })
      : undefined);
  const flow = new CaptureFlow({
    device: o.device ?? new FakeDeviceModel("available"),
    ui: { clearText: () => { ($("#text") as HTMLTextAreaElement).value = ""; } },
    summary: { model, remote, storage },
    send,
    classifyTimeoutMs: 50,
  });
  const $ = (sel: string) => root.querySelector(sel) as HTMLElement;
  mountApp(root, { flow, strings: en, setupNote: null, copy: async () => {}, storage, defaultBackend: o.defaultBackend });
  const byText = (text: string) => [...root.querySelectorAll("button")].find((b) => b.textContent === text) as HTMLButtonElement;
  const type = (el: HTMLElement, value: string) => {
    (el as HTMLInputElement | HTMLTextAreaElement).value = value;
    el.dispatchEvent(new Event("input", { bubbles: true }));
  };
  /** Submit the form. With `wait: false` it does not wait for the summary to finish (for a model that hangs). */
  async function check(text: string, link = "", wait = true) {
    type($("#text"), text);
    type($("#link"), link);
    ($("form") as HTMLFormElement).requestSubmit();
    if (wait) await settle(flow);
    else for (let i = 0; i < 4; i++) await tick();
  }
  return { root, flow, storage, model, remote, $, byText, type, check };
}
