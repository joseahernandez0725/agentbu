import { parseConfig } from "../src/config";
import { createFirebaseDevice } from "../src/firebase/device";
import { createFirebaseRemote } from "../src/firebase/remoteConfig";
import { createFirebaseSummarizer } from "../src/firebase/summarizer";
import { CaptureFlow } from "../src/flow";
import type { DeviceModelPort, SummaryModelPort } from "../src/ports";
import type { Fakes } from "./testFakes";
import { createSendClient } from "../src/send/client";
import { BACKEND_KEY, browserStorage, TOKEN_KEY } from "../src/settings";
import { en } from "../src/strings";
import { mountApp } from "./view";
import "./styles.css";
// The owner's real Firebase configuration (git-ignored). Missing is fine: the page then runs in basic mode.
const files = import.meta.glob("../firebase-config.local.json", { eager: true, import: "default" }) as Record<string, unknown>;
const parsed = parseConfig(Object.values(files)[0]);
const storage = browserStorage();
const defaultBackend = parsed.ok ? parsed.config.backendUrl : "";
// Without a Firebase setup there is no way to reach the model through the SDK, so the page says "simple rules".
const withoutModel: DeviceModelPort = {
  state: async () => "unavailable",
  classify: async () => { throw new Error("No device model in this copy."); },
  download: async () => {},
};
const withoutSummary: SummaryModelPort = { summarize: async () => { throw new Error("No summary model in this copy."); } };
// Test builds only (`vite --mode fakes`): `?fakes=<scenario>` swaps the models and the send for fakes. Never in a production build.
async function start(): Promise<void> {
  const fakes: Fakes | null =
    import.meta.env.MODE === "fakes" && new URLSearchParams(location.search).has("fakes")
      ? (await import("./testFakes")).fakesFor(new URLSearchParams(location.search).get("fakes"))
      : null;
  const device = fakes ? fakes.device : parsed.ok ? createFirebaseDevice(parsed.config) : withoutModel;
  const flow = new CaptureFlow({
    device,
    ui: { clearText: () => { const t = document.getElementById("text") as HTMLTextAreaElement | null; if (t) t.value = ""; } },
    summary: {
      model: fakes ? fakes.model : parsed.ok ? createFirebaseSummarizer(parsed.config) : withoutSummary,
      remote: fakes ? fakes.remote : parsed.ok ? createFirebaseRemote(parsed.config) : null,
      storage,
    },
    send: fakes
      ? fakes.send
      : createSendClient({
          backendUrl: () => storage.get(BACKEND_KEY) || defaultBackend,
          token: () => storage.get(TOKEN_KEY) ?? "",
        }),
  });
  mountApp(document.getElementById("app")!, {
    flow, strings: en, setupNote: parsed.ok || fakes ? null : en.noModelSetup, storage, defaultBackend,
  });
}
void start();
