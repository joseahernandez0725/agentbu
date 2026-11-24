// business-data task 8 (minimal version): the send client, the consent and the screen's "Send to my business". Fakes only: no live call.
// Feature: business-data, Property B10 (the module's part)
import fc from "fast-check";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { en } from "../page/strings.tx.en";
import { es } from "../page/strings.tx.es";
import { LANG_KEY, mountTransactions } from "../page/transactions";
import { applyDecisions, columnOf, setPercent } from "../src/transactions/columns";
import { buildOutbound } from "../src/transactions/payload";
import { prepareRows } from "../src/transactions/rows";
import { RULES_KEY } from "../src/transactions/rules";
import { SEND_CONSENT_KEY, readSendConsent, writeSendConsent } from "../src/transactions/sendConsent";
import { MAX_ROWS_PER_REQUEST, TRANSACTIONS_PATH, WIRE_FIELDS, createTransactionSendClient, toWire, transactionsEndpoint } from "../src/transactions/sendClient";
import { SUMMARY_CONSENT_KEY } from "../src/transactions/summary";
import type { Decision } from "../src/transactions/router";
import type { OutboundRow, ParsedRow, Raw } from "../src/transactions/types";
import { FakeTransactionModel, FakeTransactionSend, MemoryStorage, SpyNetwork, type TxScript, type TxSendScript } from "./fakes";

const TOKEN = ["cbt", "0".repeat(31) + "1", "ab".repeat(32)].join("_"); // an invented token shape, built here so no file holds one
const row = (i: number, over: Partial<OutboundRow> = {}): OutboundRow => ({
  date: "2026-02-01", direction: "out", shareCents: -4500 - i, description: `THE HOME DEPOT #${i}`, rowKey: i.toString(16).padStart(64, "0"), ...over,
});

function client(responder: (url: string, init: RequestInit) => Response | Error, config: { backend?: string; token?: string } = {}) {
  const calls: { url: string; init: RequestInit }[] = [];
  const fetchFn = (async (url: string, init: RequestInit) => {
    calls.push({ url, init });
    const out = responder(String(url), init);
    if (out instanceof Error) throw out;
    return out;
  }) as unknown as typeof fetch;
  const port = createTransactionSendClient({ backendUrl: () => config.backend ?? "http://localhost:8101/", token: () => config.token ?? TOKEN, fetchFn });
  return { port, calls };
}
const json = (status: number, body: unknown) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

describe("the wire row", () => {
  it("has exactly the five fields of the base's row, with the share as an integer", () => {
    expect([...WIRE_FIELDS]).toEqual(["date", "direction", "share_cents", "description", "row_key"]);
    const [w] = toWire([row(1)]);
    expect(Object.keys(w)).toEqual([...WIRE_FIELDS]);
    expect(w).toEqual({ date: "2026-02-01", direction: "out", share_cents: -4501, description: "THE HOME DEPOT #1", row_key: row(1).rowKey });
    expect(Number.isInteger(w.share_cents)).toBe(true);
  });
  it("never carries a category, a percentage, an original amount, a label or a Reason, even if the row object had them", () => {
    const poisoned = { ...row(1), category: "ZZCATEGORY", percent: 7331, amount: "ZZAMOUNT", label: "ZZLABEL", reason: "ZZREASON", merchantKey: "ZZKEY|out", cents: 987654 } as unknown as OutboundRow;
    const text = JSON.stringify(toWire([poisoned]));
    expect(text).not.toMatch(/ZZ|7331|987654|category|percent|amount|label|reason/);
  });
});

describe("the send client", () => {
  it("makes ONE request to the transactions route with the token only in the Authorization header", async () => {
    const { port, calls } = client(() => json(200, { stored: 2, replaced: 0, unchanged: 0 }));
    const result = await port.send([row(1), row(2)]);
    expect(result).toEqual({ kind: "saved", stored: 2, replaced: 0, unchanged: 0 });
    expect(calls).toHaveLength(1);
    const { url, init } = calls[0];
    expect(url).toBe(`http://localhost:8101${TRANSACTIONS_PATH}`);
    expect(url).not.toContain(TOKEN);
    expect(init.method).toBe("POST");
    expect(init.credentials).toBe("omit");
    expect(init.referrerPolicy).toBe("no-referrer");
    expect((init.headers as Record<string, string>).Authorization).toBe(`Bearer ${TOKEN}`);
    expect(String(init.body)).not.toContain(TOKEN);
    const body = JSON.parse(String(init.body)) as { rows: Record<string, unknown>[] };
    expect(Object.keys(body)).toEqual(["rows"]);
    expect(body.rows).toHaveLength(2);
    for (const r of body.rows) expect(Object.keys(r)).toEqual([...WIRE_FIELDS]);
  });
  it("sends 500 rows in one request, and refuses 501 without making any request (no batches)", async () => {
    const { port, calls } = client(() => json(200, { stored: 500, replaced: 0, unchanged: 0 }));
    expect(MAX_ROWS_PER_REQUEST).toBe(500);
    expect(await port.send(Array.from({ length: 500 }, (_, i) => row(i)))).toMatchObject({ kind: "saved", stored: 500 });
    expect(calls).toHaveLength(1);
    expect(await port.send(Array.from({ length: 501 }, (_, i) => row(i)))).toEqual({ kind: "error", reason: "too-many" });
    expect(await port.send([])).toEqual({ kind: "error", reason: "nothing" });
    expect(calls).toHaveLength(1);
  });
  it("is not configured without an address or a token, and then makes no request", async () => {
    for (const config of [{ backend: "" }, { backend: "not a url" }, { backend: "ftp://x" }, { token: "" }, { token: "   " }]) {
      const { port, calls } = client(() => json(200, {}), config);
      expect(await port.send([row(1)]), JSON.stringify(config)).toEqual({ kind: "error", reason: "not-configured" });
      expect(calls).toHaveLength(0);
    }
    expect(transactionsEndpoint("https://api.example.test/")).toBe("https://api.example.test/api/transactions");
    expect(transactionsEndpoint("")).toBeNull();
  });
  it("maps every failure to a plain reason, never showing the body, and a network failure drops its cause", async () => {
    for (const [status, reason] of [[401, "unauthorized"], [403, "forbidden"], [429, "rate-limited"], [422, "invalid"], [413, "invalid"], [500, "unreachable"], [503, "unreachable"], [404, "unexpected"]] as const) {
      const { port } = client(() => json(status, { detail: "SECRET BODY TEXT 4000 1234 5678 9010", code: "x" }));
      const result = await port.send([row(1)]);
      expect(result).toEqual({ kind: "error", reason });
      expect(JSON.stringify(result)).not.toMatch(/SECRET|4000/);
    }
    const network = client(() => new Error(`failed to fetch ${TOKEN} http://localhost:8101`));
    const result = await network.port.send([row(1)]);
    expect(result).toEqual({ kind: "error", reason: "unreachable" });
    expect(JSON.stringify(result)).not.toContain(TOKEN);
  });
  it("an answer that is not the three counts is unexpected", async () => {
    for (const body of [{}, { stored: "1", replaced: 0, unchanged: 0 }, { stored: 1.5, replaced: 0, unchanged: 0 }, { stored: -1, replaced: 0, unchanged: 0 }, null, [1]]) {
      const { port } = client(() => json(200, body));
      expect(await port.send([row(1)]), JSON.stringify(body)).toEqual({ kind: "error", reason: "unexpected" });
    }
    expect(await client(() => new Response("not json", { status: 200 })).port.send([row(1)])).toEqual({ kind: "error", reason: "unexpected" });
  });
});

describe("the consent: off until accepted, its own key", () => {
  it("is unasked by default, has a key of its own, and touches no other consent", () => {
    const s = new MemoryStorage();
    expect(SEND_CONSENT_KEY).toBe("pc.tx.send");
    expect([SUMMARY_CONSENT_KEY, "pc.cloud"]).not.toContain(SEND_CONSENT_KEY);
    expect(readSendConsent(s)).toBe("unasked");
    writeSendConsent(s, true);
    expect(readSendConsent(s)).toBe("on");
    expect(s.get(SUMMARY_CONSENT_KEY)).toBeNull();
    expect(s.get("pc.cloud")).toBeNull();
    writeSendConsent(s, false);
    expect(readSendConsent(s)).toBe("off");
    s.set(SEND_CONSENT_KEY, "maybe");
    expect(readSendConsent(s)).toBe("unasked");
  });
});

// ---- the screen ----

const CSV = [
  "Date,Description,Amount",
  "2026-03-01,MONTHLY RENT STUDIO LEASE PAYMENT,-1800.00",
  "2026-03-02,GENERAL LIABILITY INSURANCE PREMIUM,-90.00",
  "2026-03-03,VERIZON WIRELESS PAYMENT,-120.00",
  "2026-03-04,NETFLIX.COM,-15.49",
  "2026-03-05,Zelle payment from Pat Lee fence memo,500.00",
  "2026-03-06,PAYMENT 4000 1234 5678 9010 COFFEE SHOP,-4.50",
].join("\n");
const personal: TxScript = { kind: "by-turn", answer: () => "personal" };
let root: HTMLElement;
let store: MemoryStorage;
let net: SpyNetwork;
beforeEach(() => { document.body.innerHTML = '<main id="app"></main>'; root = document.getElementById("app")!; store = new MemoryStorage(); net = new SpyNetwork(); net.install(); });
afterEach(() => { net.uninstall(); vi.restoreAllMocks(); });
const click = (sel: string) => (root.querySelector(sel) as HTMLElement).click();
const text = () => root.textContent ?? "";
async function screen(send: FakeTransactionSend | null | undefined, over: { csv?: string } = {}) {
  const app = mountTransactions(root, { storage: store, model: new FakeTransactionModel("available", personal), readFile: async () => over.csv ?? CSV, ...(send !== undefined ? { send } : {}) });
  await app.chooseFile(new File(["x"], "a.csv"));
  click("#tx-continue");
  await vi.waitFor(() => expect(root.querySelector("#tx-model-state")?.textContent).not.toBe(""));
  click("#tx-check");
  await vi.waitFor(() => expect(root.querySelector("#tx-counts")).not.toBeNull());
  return app;
}
const confirm = () => click("#tx-confirm-suggestions"); // the rent and the insurance are suggestions: the owner confirms them
const answered = () => vi.waitFor(() => expect(root.querySelector("#tx-send-result, #tx-send-problem")).not.toBeNull());

describe("Send to my business, on the screen", () => {
  it("is under 'Goes to the cloud' and disabled until there is something to send", async () => {
    const send = new FakeTransactionSend();
    await screen(send);
    const button = root.querySelector("#tx-send-button") as HTMLButtonElement;
    expect(root.querySelector("#tx-col-cloud")!.contains(button)).toBe(true);
    expect(button.textContent).toBe("Send to my business");
    expect(button.disabled).toBe(true); // nothing is in the cloud column yet: the rules only suggest
    expect(root.querySelector("#tx-send-nothing")!.textContent).toBe(en.sendNothing);
    button.click();
    expect(send.calls).toHaveLength(0);
    confirm();
    expect((root.querySelector("#tx-send-button") as HTMLButtonElement).disabled).toBe(false);
    expect(root.querySelector("#tx-send-nothing")).toBeNull();
  });
  it("asks for its own consent first (off by default): no request before the owner says yes, and no other consent is touched", async () => {
    const send = new FakeTransactionSend();
    await screen(send);
    confirm();
    expect(store.get(SEND_CONSENT_KEY)).toBeNull();
    click("#tx-send-button");
    const panel = root.querySelector("#tx-send-consent-panel")!;
    for (const part of [en.sendConsentWhat, en.sendConsentTo, en.sendConsentReplace, en.sendConsentChange]) expect(panel.textContent).toContain(part);
    expect(send.calls).toHaveLength(0);
    expect(net.calls).toEqual([]);
    click("#tx-send-decline");
    expect(store.get(SEND_CONSENT_KEY)).toBe("off");
    expect(root.querySelector("#tx-send-problem")!.textContent).toBe(en.sendProblems.declined);
    click("#tx-send-button");
    expect(root.querySelector("#tx-send-problem")!.textContent).toBe(en.sendProblems.declined);
    expect(send.calls).toHaveLength(0);
    expect(store.get(SUMMARY_CONSENT_KEY)).toBeNull();
    expect(store.get("pc.cloud")).toBeNull();
    // The choice can be changed from the checkbox.
    const toggle = root.querySelector("#tx-send-consent") as HTMLInputElement;
    expect(toggle.checked).toBe(false);
    toggle.checked = true;
    toggle.dispatchEvent(new Event("change"));
    expect(store.get(SEND_CONSENT_KEY)).toBe("on");
  });
  it("sends ONLY the rows of the one payload function: five fields, the cloud column rows, the share of a mixed bill, nothing of the rest", async () => {
    const send = new FakeTransactionSend();
    await screen(send);
    confirm();
    // The phone bill: the owner sets 60%. Only its share can leave.
    const verizon = [...root.querySelectorAll("li.tx-row")].find((x) => x.textContent!.includes("VERIZON"))!;
    ([...verizon.querySelectorAll(".tx-row-decide")].find((b) => b.textContent === en.labels.mixed) as HTMLButtonElement).click();
    (root.querySelector("#tx-percent-input") as HTMLInputElement).value = "60";
    click("#tx-percent-save");
    click("#tx-send-button");
    click("#tx-send-allow");
    await answered();
    expect(send.calls).toHaveLength(1);
    const sent = send.calls[0];
    expect(sent.map((r) => [r.direction, r.shareCents, r.description]).sort()).toEqual([
      ["out", -180000, "MONTHLY RENT STUDIO LEASE PAYMENT"], ["out", -7200, "VERIZON WIRELESS PAYMENT"], ["out", -9000, "GENERAL LIABILITY INSURANCE PREMIUM"],
    ].sort());
    for (const r of sent) expect(Object.keys(r).sort()).toEqual(["date", "description", "direction", "rowKey", "shareCents"]);
    const everything = JSON.stringify(sent);
    expect(everything).not.toMatch(/NETFLIX|Pat Lee|fence memo|customer payment|COFFEE|percent|category|amount/);
    expect(sent.map((r) => r.shareCents)).not.toContain(-12000); // the original amount of the phone bill never leaves
    expect(everything).not.toMatch(/"shareCents":-?(12000|450|1549|50000)\b/);
    expect(sent.map((r) => r.rowKey).every((k) => /^[0-9a-f]{64}$/.test(k))).toBe(true);
    // It is exactly what the payload function builds from the rows on screen.
    expect(sent).toEqual(buildOutbound(app_rows(sent)));
    expect(root.querySelector("#tx-send-result")!.textContent).toBe(en.sendSaved(3, 0));
    expect(store.get(SEND_CONSENT_KEY)).toBe("on");
    expect(net.calls).toEqual([]); // the fake port makes no request
  });
  it("says how many rows were saved, and sending the same rows again saves none twice; a new percentage replaces", async () => {
    const send = new FakeTransactionSend();
    store.set(SEND_CONSENT_KEY, "on");
    await screen(send);
    confirm();
    click("#tx-send-button");
    await answered();
    expect(root.querySelector("#tx-send-result")!.textContent).toBe(en.sendSaved(2, 0));
    expect(root.querySelector("#tx-col-cloud")!.textContent).toContain(en.sendStays);
    click("#tx-send-button");
    await vi.waitFor(() => expect(root.querySelector("#tx-send-result")!.textContent).toBe(en.sendSaved(0, 2)));
    expect(send.saved.size).toBe(2); // the same two bank rows, not four
    // The owner changes a mixed bill's percentage: the rows are replaced, never added.
    const verizon = [...root.querySelectorAll("li.tx-row")].find((x) => x.textContent!.includes("VERIZON"))!;
    (verizon.querySelector(".tx-set-percent-one") as HTMLButtonElement).click();
    (root.querySelector("#tx-percent-input") as HTMLInputElement).value = "50";
    click("#tx-percent-save");
    click("#tx-send-button");
    await vi.waitFor(() => expect(root.querySelector("#tx-send-result")!.textContent).toBe(en.sendSaved(1, 2)));
    const mixedRow = [...root.querySelectorAll("#tx-list-cloud li.tx-row")].find((x) => x.textContent!.includes("VERIZON"))!;
    (mixedRow.querySelector(".tx-set-percent-one") as HTMLButtonElement).click();
    (root.querySelector("#tx-percent-input") as HTMLInputElement).value = "25";
    click("#tx-percent-save");
    click("#tx-send-button");
    await vi.waitFor(() => expect(root.querySelector("#tx-send-result")!.textContent).toBe(en.sendSaved(1, 2)));
    expect(send.saved.size).toBe(3);
    expect([...send.saved.values()].find((r) => r.description.includes("VERIZON"))!.shareCents).toBe(-3000); // 25% of 120.00: the last share wins
  });
  it("every failure is a plain message and nothing else is shown; the rows stay on screen; the button works again", async () => {
    for (const reason of ["unauthorized", "forbidden", "rate-limited", "invalid", "unreachable", "unexpected", "not-configured"] as const) {
      document.body.innerHTML = '<main id="app"></main>'; root = document.getElementById("app")!; store = new MemoryStorage();
      const send = new FakeTransactionSend({ kind: "error", reason } satisfies TxSendScript);
      store.set(SEND_CONSENT_KEY, "on");
      await screen(send);
      confirm();
      click("#tx-send-button");
      await answered();
      expect(root.querySelector("#tx-send-problem")!.textContent, reason).toBe(en.sendProblems[reason]);
      expect(root.querySelector("#tx-send-result")).toBeNull();
      expect(root.querySelector("#tx-list-cloud")!.querySelectorAll("li.tx-row").length).toBe(2);
      expect((root.querySelector("#tx-send-button") as HTMLButtonElement).disabled).toBe(false);
    }
    // No port at all (a copy without a backend): the button explains.
    document.body.innerHTML = '<main id="app"></main>'; root = document.getElementById("app")!; store = new MemoryStorage();
    store.set(SEND_CONSENT_KEY, "on");
    await screen(null);
    confirm();
    click("#tx-send-button");
    expect(root.querySelector("#tx-send-problem")!.textContent).toBe(en.sendProblems["not-configured"]);
  });
  it("one click is one request: the button is disabled while sending, and a change of rows drops the answer", async () => {
    const send = new FakeTransactionSend({ kind: "hang" });
    store.set(SEND_CONSENT_KEY, "on");
    await screen(send);
    confirm();
    click("#tx-send-button");
    const sending = root.querySelector("#tx-send-button") as HTMLButtonElement;
    expect(sending.disabled).toBe(true);
    expect(sending.textContent).toBe(en.sendSending);
    sending.click();
    expect(send.calls).toHaveLength(1);
    // The owner moves a row while it is sending: the late answer is about other rows and is not shown.
    send.script = { kind: "store" };
    (root.querySelector("#tx-list-cloud .tx-move-one") as HTMLButtonElement).click();
    expect(root.querySelector("#tx-send-result")).toBeNull();
  });
  it("Spanish: the button, the consent and the answer are in Spanish", async () => {
    store.set(LANG_KEY, "es");
    const send = new FakeTransactionSend();
    await screen(send);
    confirm();
    expect(root.querySelector("#tx-send-button")!.textContent).toBe(es.sendButton);
    click("#tx-send-button");
    expect(root.querySelector("#tx-send-consent-panel")!.textContent).toContain(es.sendConsentWhat);
    click("#tx-send-allow");
    await answered();
    expect(root.querySelector("#tx-send-result")!.textContent).toBe(es.sendSaved(2, 0));
  });
  it("nothing in the sent rows or in the page's storage keeps the sentences, the rows' text or the token", async () => {
    const send = new FakeTransactionSend();
    store.set(SEND_CONSENT_KEY, "on");
    await screen(send);
    confirm();
    click("#tx-send-button");
    await answered();
    for (const k of new Set(store.writes.map((w) => w.key))) expect(k.startsWith("pc.tx.") || k === LANG_KEY, k).toBe(true);
    expect(JSON.stringify(store.writes)).not.toMatch(/Pat Lee|NETFLIX|4000 1234|LUMBER/);
    expect(text()).not.toContain(TOKEN);
    expect(store.get(RULES_KEY)).not.toMatch(/share|cents/i);
  });
});

/** The rows the payload function was given are the rows on screen; the test rebuilds them from the same CSV. */
function app_rows(sent: readonly OutboundRow[]) {
  const parsed: ParsedRow[] = [
    ["MONTHLY RENT STUDIO LEASE PAYMENT", -180000], ["GENERAL LIABILITY INSURANCE PREMIUM", -9000], ["VERIZON WIRELESS PAYMENT", -12000],
  ].map(([d, cents], i) => ({ rowNumber: i + 2, date: `2026-03-0${i + 1}`, cents: cents as number, raw: d as Raw }));
  const rows = prepareRows(parsed);
  const decisions = new Map<string, Decision>(rows.map((r) => [r.merchantKey, r.cleaned.includes("VERIZON") ? { label: "mixed", source: "merchant-rule", reason: "owner-rule", percent: 60 } : { label: "business", source: "owner", reason: "owner-rule" }]));
  void sent;
  return applyDecisions(rows, decisions);
}

// Property B10, the module's part: the Row_Key does not depend on the percentage, and a re-send of the same rows changes nothing.
describe("Property B10 (module): the same bank rows, whatever the percentage, are the same rows to the base", () => {
  const cents = fc.integer({ min: -9_999_999, max: -100 });
  it("for any rows and percentages the Row_Keys are the same and only the share changes; no field but the five is ever in a wire row", () => {
    fc.assert(
      fc.property(fc.array(fc.tuple(fc.constantFrom("VERIZON WIRELESS", "SHELL OIL", "PHONE BILL"), cents), { minLength: 1, maxLength: 8 }), fc.integer({ min: 1, max: 99 }), fc.integer({ min: 1, max: 99 }), (items, p1, p2) => {
        const rows = prepareRows(items.map(([d, c], i) => ({ rowNumber: i + 2, date: "2026-02-01", cents: c, raw: d as Raw })));
        const mixed = applyDecisions(rows, new Map<string, Decision>(rows.map((r) => [r.merchantKey, { label: "mixed", source: "device-model", reason: "model" }])));
        const withPercent = (p: number) => {
          let current = mixed;
          for (const key of new Set(mixed.map((r) => r.merchantKey))) {
            const r = setPercent(current, { merchantKey: key }, p, "merchant", {}, "2026-02-02");
            if (!r.ok) throw new Error("setPercent failed");
            current = r.rows;
          }
          return current;
        };
        const a = buildOutbound(withPercent(p1));
        const b = buildOutbound(withPercent(p2));
        expect(a.map((r) => r.rowKey)).toEqual(b.map((r) => r.rowKey));
        expect(a.map((r) => r.rowKey)).toEqual(rows.map((r) => r.rowKey));
        for (const w of toWire(a)) expect(Object.keys(w)).toEqual([...WIRE_FIELDS]);
        expect(buildOutbound(withPercent(p1))).toEqual(a); // the same rows twice are the same request
        expect(withPercent(p1).every((r) => columnOf(r) === "cloud")).toBe(true);
      }),
      { numRuns: 100 },
    );
  });
});
