/**
 * Test-only fakes for the Minimal_Page. Loaded only by a build made with `--mode fakes` (`import.meta.env.MODE === "fakes"`), chosen by
 * `?fakes=<scenario>`. A production build never contains this file (a test checks `main.ts`). Nothing here reaches the network.
 */
import type { DeviceModelPort, RemotePort, SendPort, SendResult, SummaryModelPort } from "../src/ports";
import type { DeviceState } from "../src/types";
export interface Fakes {
  device: DeviceModelPort;
  model: SummaryModelPort;
  /** Null: a copy with no Firebase setup (the basic scenario). */
  remote: RemotePort | null;
  send: SendPort;
}
const wait = (ms: number) => new Promise<void>((r) => setTimeout(r, ms));
export function fakesFor(scenario: string | null): Fakes {
  const state: DeviceState = scenario === "basic" || scenario === "consent" || scenario === "cloud" ? "unavailable" : "available";
  const device: DeviceModelPort = {
    state: async () => state,
    classify: async () => "business",
    download: async (cb) => { cb(1); },
  };
  const model: SummaryModelPort = {
    async summarize(request) {
      if (scenario === "hang") return new Promise(() => {});
      if (scenario === "slow") await wait(4000);
      if (scenario === "error") throw new Error("fake failure");
      if (scenario === "invented") return { text: "A quote for 4 rooms on 12 Mar.", ranOn: "device" };
      return { text: "Quote and invoice for 3 rooms on 12 Mar.", ranOn: request.mode === "device" ? "device" : "cloud" };
    },
  };
  const remote: RemotePort = {
    load: async () => ({ modelId: "gemini-3.5-flash-lite", instructions: "Summarize literally.", regionAllowed: scenario !== "region" }),
  };
  const results: Record<string, SendResult> = {
    saved: { kind: "saved", title: "Quarterly estimated taxes" },
    discarded: { kind: "discarded" },
    unauthorized: { kind: "error", reason: "unauthorized" },
    rate: { kind: "error", reason: "rate-limited" },
    unreachable: { kind: "error", reason: "unreachable" },
  };
  const send: SendPort = {
    async send() {
      await wait(400);
      const key = new URLSearchParams(location.search).get("send") ?? "saved";
      return results[key] ?? results.saved;
    },
  };
  return { device, model, remote: scenario === "basic" ? null : remote, send };
}
