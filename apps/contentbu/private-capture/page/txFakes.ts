// Test builds only (`vite --mode fakes`): `?fakes=<scenario>` gives the transactions page a fake on-device model. Never in a production
// build. Headless Chrome has no on-device model, so this is how the model states are tried on screen.
import type { TransactionModelPort } from "../src/ports";
import type { DeviceState } from "../src/types";

/** A fake that answers by a word in the turn (never stored): hardware or paint is business, groceries and streaming are personal, the rest unsure. */
function answerFor(turn: string): string {
  const description = turn.split("\n").slice(-2, -1)[0] ?? "";
  if (/hardware|depot|paint|supply|invoice/i.test(description)) return "business";
  if (/netflix|safeway|grocery|spotify/i.test(description)) return "personal";
  if (/verizon|shell/i.test(description)) return "mixed";
  return "unsure";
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
