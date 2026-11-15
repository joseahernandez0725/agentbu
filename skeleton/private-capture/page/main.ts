import { parseConfig } from "../src/config";
import { createFirebaseDevice } from "../src/firebase/device";
import { CaptureFlow } from "../src/flow";
import type { DeviceModelPort } from "../src/ports";
import { en } from "../src/strings";
import { mountApp } from "./view";
import "./styles.css";

// The owner's real Firebase configuration (git-ignored). Missing is fine: the page then runs in basic mode.
const files = import.meta.glob("../firebase-config.local.json", { eager: true, import: "default" }) as Record<string, unknown>;
const parsed = parseConfig(Object.values(files)[0]);

// Without a Firebase setup there is no way to reach the model through the SDK, so the page says "simple rules".
const withoutModel: DeviceModelPort = {
  state: async () => "unavailable",
  classify: async () => { throw new Error("No device model in this copy."); },
  download: async () => {},
};
const device = parsed.ok ? createFirebaseDevice(parsed.config) : withoutModel;

const flow = new CaptureFlow({
  device,
  ui: { clearText: () => { const t = document.getElementById("text") as HTMLTextAreaElement | null; if (t) t.value = ""; } },
});
mountApp(document.getElementById("app")!, { flow, strings: en, setupNote: parsed.ok ? null : en.noModelSetup });
