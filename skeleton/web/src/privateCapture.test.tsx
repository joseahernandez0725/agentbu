import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import type { DeviceModelPort, DeviceState, StoragePort, SummaryModelPort } from "private-capture";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiProvider } from "./api/ApiContext";
import { ApiError, type Api } from "./api/client";
import { en, es, LocaleProvider, tableFor, type Locale } from "./i18n";
import { PrivateCaptureProvider } from "./privateCapture/setup";
import { PrivateCapture } from "./screens/PrivateCapture";
import { SubmitCapture } from "./screens/SubmitCapture";

afterEach(cleanup);
beforeEach(() => localStorage.clear());
const CONFIG = {
  firebase: { apiKey: "k", authDomain: "a", projectId: "p", storageBucket: "b", messagingSenderId: "m", appId: "i" },
  appCheck: { provider: "debug" as const, siteKey: "" },
  backendUrl: "",
};
const TEXT = "The supplier sent the quote and the invoice for 3 rooms on 12 Mar.";
const PERSONAL = "My doctor changed my medication";
const memory = (): StoragePort => {
  const m = new Map<string, string>();
  return { get: (k) => m.get(k) ?? null, set: (k, v) => void m.set(k, v), remove: (k) => void m.delete(k) };
};
const device = (state: DeviceState, verdict = "business"): DeviceModelPort => ({
  state: async () => state,
  classify: async () => verdict,
  download: async () => {},
});
const model = (text = "Quote and invoice, 3 rooms, 12 Mar."): SummaryModelPort => ({
  summarize: async (request) => ({ text, ranOn: request.mode === "device" ? "device" : "cloud" }),
});
function mockApi(submit: ReturnType<typeof vi.fn> = vi.fn(), topics: string[] = ["tax"]) {
  return {
    api: { submitCapture: submit, getProfile: vi.fn().mockResolvedValue({ name: "Acme", default_languages: ["en"], topics }) } as unknown as Api,
    submit,
  };
}
function setup(o: { locale?: Locale; device?: DeviceModelPort; model?: SummaryModelPort; submit?: ReturnType<typeof vi.fn>; remote?: null; topics?: string[] } = {}) {
  localStorage.setItem("contentbu.language", o.locale ?? "en");
  const { api, submit } = mockApi(o.submit, o.topics);
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const storage = memory();
  const ui = render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <ApiProvider api={api}>
          <LocaleProvider>
            <PrivateCapture config={CONFIG} overrides={{ device: o.device ?? device("unavailable"), model: o.model ?? model(), remote: o.remote ?? null, storage }} />
          </LocaleProvider>
        </ApiProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return { ...ui, client, submit, storage };
}
const paste = (label: string, text: string, link = "") => {
  fireEvent.change(screen.getByLabelText(label, { selector: "textarea" }), { target: { value: text } });
};
const T = (locale: Locale) => tableFor(locale).privateCapture;

describe("when private capture is not configured", () => {
  it("shows the plain form and says private capture is off, in both languages", async () => {
    for (const locale of ["en", "es"] as Locale[]) {
      localStorage.setItem("contentbu.language", locale);
      const { api, submit } = mockApi(vi.fn().mockResolvedValue({ idea: { id: "i" } }));
      const view = render(
        <QueryClientProvider client={new QueryClient()}>
          <MemoryRouter>
            <ApiProvider api={api}>
              <LocaleProvider>
                <PrivateCaptureProvider config={null}>
                  <SubmitCapture />
                </PrivateCaptureProvider>
              </LocaleProvider>
            </ApiProvider>
          </MemoryRouter>
        </QueryClientProvider>,
      );
      const t = tableFor(locale);
      expect(screen.getByText(t.privateCapture.off)).toBeInTheDocument();
      fireEvent.change(screen.getByLabelText(t.textCapture.label), { target: { value: "a note" } });
      fireEvent.click(screen.getByRole("button", { name: t.textCapture.submit }));
      await waitFor(() => expect(submit).toHaveBeenCalledWith("a note", false));
      view.unmount();
    }
  });
});

describe.each(["en", "es"] as Locale[])("private capture in %s", (locale) => {
  const p = T(locale);
  it("basic mode: the note is the original, with the reason, and the original is shown read only", async () => {
    setup({ locale });
    await screen.findByText(p.deviceUnavailable);
    paste(p.pasteLabel, TEXT);
    fireEvent.click(screen.getByRole("button", { name: p.check }));
    expect(await screen.findByText(p.reviewTitle)).toBeInTheDocument();
    expect(screen.getByLabelText(p.noteLabel)).toHaveValue(TEXT);
    expect(screen.getByLabelText(p.originalLabel)).toHaveAttribute("readonly");
    expect(screen.getByText(p.noteIsOriginal["no-model"])).toBeInTheDocument();
    expect(screen.getByText(p.modeRules + ".")).toBeInTheDocument();
  });
  it("sends the edited note and link through the PWA's client, then shows the idea", async () => {
    const { submit } = setup({ locale, submit: vi.fn().mockResolvedValue({ idea: { id: "i1", title: "Quarterly taxes" } }) });
    await screen.findByText(p.deviceUnavailable);
    paste(p.pasteLabel, TEXT);
    fireEvent.click(screen.getByRole("button", { name: p.check }));
    await screen.findByText(p.reviewTitle);
    fireEvent.change(screen.getByLabelText(p.noteLabel), { target: { value: "My own note" } });
    fireEvent.change(screen.getByLabelText(p.linkLabel, { selector: "#pc-review-link" }), { target: { value: " https://example.com/a " } });
    fireEvent.click(screen.getByRole("button", { name: p.send }));
    expect(await screen.findByText(p.sentTitle("Quarterly taxes"))).toBeInTheDocument();
    expect(submit).toHaveBeenCalledTimes(1);
    expect(submit).toHaveBeenCalledWith("My own note", false, { source_url: "https://example.com/a", source_title: "" });
    expect(screen.getByRole("link", { name: p.seeIdeas })).toHaveAttribute("href", "/ideas");
    await waitFor(() => expect(screen.getByLabelText(p.pasteLabel, { selector: "textarea" })).toHaveValue(""));
  });
  it("a device summary says where it ran", async () => {
    setup({ locale, device: device("available"), model: model("Quote and invoice, 3 rooms, 12 Mar.") });
    await screen.findByText(p.deviceAvailable);
    paste(p.pasteLabel, TEXT);
    fireEvent.click(screen.getByRole("button", { name: p.check }));
    await screen.findByText(p.reviewTitle);
    expect(screen.getByText(`${p.modeDevice}. ${p.summarizedDevice}.`)).toBeInTheDocument();
    expect(screen.getByLabelText(p.noteLabel)).toHaveValue("Quote and invoice, 3 rooms, 12 Mar.");
  });
  it("a personal text is dropped, the field empties, and the owner can keep it", async () => {
    setup({ locale, device: device("available", "personal") });
    await screen.findByText(p.deviceAvailable);
    paste(p.pasteLabel, PERSONAL);
    fireEvent.click(screen.getByRole("button", { name: p.check }));
    expect(await screen.findByText(p.personalTitle)).toBeInTheDocument();
    expect(screen.getByLabelText(p.pasteLabel, { selector: "textarea" })).toHaveValue("");
    expect(document.body.textContent).not.toContain("medication");
    fireEvent.click(screen.getByRole("button", { name: p.forMyBusiness }));
    expect(await screen.findByText(p.reviewTitle)).toBeInTheDocument();
  });
  it("an unsure text asks, and the answer goes on", async () => {
    setup({ locale });
    await screen.findByText(p.deviceUnavailable);
    paste(p.pasteLabel, "Interesting article about birds");
    fireEvent.click(screen.getByRole("button", { name: p.check }));
    expect(await screen.findByText(p.askTitle)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: p.askYes }));
    expect(await screen.findByText(p.reviewTitle)).toBeInTheDocument();
  });
  it("asks about the cloud once, in plain words", async () => {
    setup({ locale, remote: { load: async () => ({ modelId: "gemini-x", instructions: "x", regionAllowed: true }) } as never });
    await screen.findByText(p.deviceUnavailable);
    paste(p.pasteLabel, TEXT);
    fireEvent.click(screen.getByRole("button", { name: p.check }));
    expect(await screen.findByText(p.consentTitle)).toBeInTheDocument();
    for (const line of [p.consentWhat, p.consentTo, p.consentTerms, p.consentRegion, p.consentChange]) expect(screen.getByText(line)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: p.consentDecline }));
    expect(await screen.findByText(p.reviewTitle)).toBeInTheDocument();
  });
  it("a server error keeps the note and says why in plain words", async () => {
    setup({ locale, submit: vi.fn().mockRejectedValue(new ApiError(401, "unauthorized")) });
    await screen.findByText(p.deviceUnavailable);
    paste(p.pasteLabel, TEXT);
    fireEvent.click(screen.getByRole("button", { name: p.check }));
    await screen.findByText(p.reviewTitle);
    fireEvent.click(screen.getByRole("button", { name: p.send }));
    expect(await screen.findByRole("alert")).toHaveTextContent(p.sendError.unauthorized);
    expect(screen.getByLabelText(p.noteLabel)).toHaveValue(TEXT);
  });
  it("a server discard keeps the owner-override button, which sends once more with the override", async () => {
    const submit = vi.fn().mockResolvedValueOnce({ discarded_count: 3, override_available: true }).mockResolvedValueOnce({ idea: { id: "i", title: "Kept" } });
    setup({ locale, submit });
    await screen.findByText(p.deviceUnavailable);
    paste(p.pasteLabel, TEXT);
    fireEvent.click(screen.getByRole("button", { name: p.check }));
    await screen.findByText(p.reviewTitle);
    fireEvent.click(screen.getByRole("button", { name: p.send }));
    expect(await screen.findByText(p.sentDiscarded)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: p.forMyBusiness }));
    expect(await screen.findByText(p.sentTitle("Kept"))).toBeInTheDocument();
    expect(submit.mock.calls.map((c) => c[1])).toEqual([false, true]);
    expect(submit.mock.calls[1][0]).toBe(TEXT);
  });
  it("the pasted text is in no query or mutation cache", async () => {
    const { client } = setup({ locale, submit: vi.fn().mockResolvedValue({ idea: { id: "i", title: "T" } }) });
    await screen.findByText(p.deviceUnavailable);
    paste(p.pasteLabel, TEXT);
    fireEvent.click(screen.getByRole("button", { name: p.check }));
    await screen.findByText(p.reviewTitle);
    fireEvent.click(screen.getByRole("button", { name: p.send }));
    await screen.findByText(p.sentTitle("T"));
    const cached = JSON.stringify(client.getQueryCache().getAll().map((q) => q.state.data)) + JSON.stringify(client.getMutationCache().getAll().map((m) => [m.state.variables, m.state.data]));
    expect(cached).not.toContain("supplier");
    expect(client.getMutationCache().getAll()).toHaveLength(0);
  });
});

describe("the business's topics reach the simple rules", () => {
  const TOPIC = "Kitchen remodeling: what changes the cost and what can stay";
  const REMODEL = "Kitchen remodeling costs go up when the cabinets have to be custom built instead of stock sizes.";
  it("the real topic makes that text business, so the owner is not asked; without the topic they are", async () => {
    const p = T("en");
    const view = setup({ topics: [TOPIC] });
    await screen.findByText(p.deviceUnavailable);
    await waitFor(() => expect(screen.getByLabelText(p.pasteLabel, { selector: "textarea" })).toBeInTheDocument());
    await new Promise((r) => setTimeout(r, 50)); // the profile arrives
    paste(p.pasteLabel, REMODEL);
    fireEvent.click(screen.getByRole("button", { name: p.check }));
    expect(await screen.findByText(p.reviewTitle)).toBeInTheDocument();
    expect(screen.queryByText(p.askTitle)).toBeNull();
    view.unmount();
    setup({ topics: [] });
    await screen.findByText(p.deviceUnavailable);
    paste(p.pasteLabel, REMODEL);
    fireEvent.click(screen.getByRole("button", { name: p.check }));
    expect(await screen.findByText(p.askTitle)).toBeInTheDocument();
  });
});

describe("the strings", () => {
  it("both tables hold the module's strings plus the PWA's own", () => {
    expect(Object.keys(es.privateCapture).sort()).toEqual(Object.keys(en.privateCapture).sort());
    expect(en.privateCapture.off).not.toBe(es.privateCapture.off);
  });
});

describe("the other screens do not load the Firebase SDK", () => {
  const sources = import.meta.glob(["./**/*.{ts,tsx}", "!./**/*.test.{ts,tsx}"], { query: "?raw", import: "default", eager: true }) as Record<string, string>;
  it("no screen of the PWA imports firebase; only the module does, behind dynamic imports", () => {
    const direct = Object.entries(sources).filter(([, src]) => /from\s+["']firebase\//.test(src) || /import\(\s*["']firebase\//.test(src));
    expect(direct.map(([f]) => f)).toEqual([]);
  });
});
