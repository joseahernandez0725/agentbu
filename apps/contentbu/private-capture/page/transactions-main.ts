// Entry of the transactions page (development: /page/transactions.html). The production build keeps its single entry for now; the
// build for this page is decided with the two-column screen (task 4.2).
import { browserStorage } from "../src/settings";
import { mountTransactions } from "./transactions";
import "./styles.css";

mountTransactions(document.getElementById("app")!, { storage: browserStorage() });
