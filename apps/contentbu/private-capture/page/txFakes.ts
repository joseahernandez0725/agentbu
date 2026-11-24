// Test builds only (`vite --mode fakes`): `?fakes=<scenario>` gives the transactions page a fake on-device model. Never in a production
// build. Headless Chrome has no on-device model, so this is how the model states are tried on screen.
import type { CloudSummaryPort, RemotePort, TransactionModelPort } from "../src/ports";
import type { TransactionSendPort } from "../src/transactions/sendClient";
import type { DeviceState } from "../src/types";

/** A fake that answers by a word in the turn (never stored): hardware or paint is business, groceries and streaming are personal, the rest unsure. */
function answerFor(turn: string): string {
  const description = turn.split("\n").slice(-2, -1)[0] ?? "";
  if (/hardware|depot|paint|supply|invoice/i.test(description)) return "business";
  if (/netflix|safeway|grocery|spotify/i.test(description)) return "personal";
  if (/verizon|shell/i.test(description)) return "mixed";
  return "unsure";
}

/**
 * A fake cloud for the summary and a fake region parameter (allowed). It answers with fixed sentences that hold no number, so the number
 * check passes; `?fakes=cloud-bad` answers text that is not the expected structure. No network, no Firebase.
 */
export function fakeCloudSummary(scenario: string | null): { cloud: CloudSummaryPort; remote: RemotePort } {
  return {
    remote: { load: async () => ({ modelId: "gemini-fake", instructions: "", regionAllowed: scenario !== "region" }) },
    cloud: {
      summarize: async () => {
        await new Promise((r) => setTimeout(r, 300));
        if (scenario === "cloud-bad") return { text: "Here are your sentences." };
        return { text: JSON.stringify({ sentences: ["Most of the business spending is on materials and tools.", "Insurance and utilities repeat every month.", "Income arrives in a few larger payments."] }) };
      },
    },
  };
}

/** A fake send for `?fakes=`: it counts the rows it is given and keeps nothing else. No network. */
export function fakeTransactionSend(scenario: string | null): TransactionSendPort {
  const saved = new Set<string>();
  return {
    send: async (rows) => {
      await new Promise((r) => setTimeout(r, 200));
      if (scenario === "send-fails") return { kind: "error", reason: "unreachable" };
      let stored = 0;
      let unchanged = 0;
      for (const r of rows) { if (saved.has(r.rowKey)) unchanged += 1; else { saved.add(r.rowKey); stored += 1; } }
      return { kind: "saved", stored, replaced: 0, unchanged };
    },
  };
}

export function fakeTransactionModel(scenario: string | null): TransactionModelPort | null {
  if (scenario === "none") return null;
  let state: DeviceState = scenario === "downloadable" ? "downloadable" : scenario === "unavailable" ? "unavailable" : "available";
  return {
    state: async () => state,
    classify: async (turn) => {
      await new Promise((r) => setTimeout(r, scenario === "slow" ? 400 : 20));
      if (scenario === "failing") throw new Error("fake failure");
      return answerFor(turn);
    },
    download: async (onProgress) => {
      for (const f of [0.3, 0.7, 1]) { await new Promise((r) => setTimeout(r, 150)); onProgress(f); }
      state = "available";
    },
  };
}
