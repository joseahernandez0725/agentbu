// Entry of the transactions page (development: /page/transactions.html). The production build keeps its single entry for now; the
// build for this page is decided at the checkpoint (task 5).
import { parseConfig } from "../src/config";
import { createFirebaseTransactionDevice } from "../src/firebase/transactionDevice";
import type { TransactionModelPort } from "../src/ports";
import { browserStorage } from "../src/settings";
import { mountTransactions } from "./transactions";
import "./styles.css";

// The owner's real Firebase configuration (git-ignored). Missing is fine: the page then checks with simple rules.
const files = import.meta.glob("../firebase-config.local.json", { eager: true, import: "default" }) as Record<string, unknown>;
const parsed = parseConfig(Object.values(files)[0]);
const storage = browserStorage();

async function start(): Promise<void> {
  const params = new URLSearchParams(location.search);
  let model: TransactionModelPort | null = null;
  if (import.meta.env.MODE === "fakes" && params.has("fakes")) {
    model = (await import("./txFakes")).fakeTransactionModel(params.get("fakes"));
  } else if (parsed.ok) {
    // The store rule (check H5) is off until the owner has measured it once: `localStorage.setItem("pc.tx.storeRule", "on")` turns it on.
    model = createFirebaseTransactionDevice(parsed.config, { storeRule: storage.get("pc.tx.storeRule") === "on" });
  }
  mountTransactions(document.getElementById("app")!, { storage, model });
}
void start();
