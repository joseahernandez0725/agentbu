import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { App, LANG_KEY, TOKEN_KEY } from "./App";
import type { Lang } from "./strings";

const BIZ = "00000000-0000-4000-8000-000000000101";
const reply = (id: string, status: "open" | "done" = "open") => ({
  id, status, summary: "5 stars: Great job", created_at: "2026-12-03T00:00:00Z", language: "en", rating: 5, review: "Great job",
  own: false, demo: false, draft: status === "open" ? "Thank you for the kind review." : null,
});

type Handler = (url: string, init: RequestInit) => { status?: number; body?: unknown; headers?: Record<string, string> };
let calls: { url: string; init: RequestInit }[];
function serve(handler: Handler) {
  calls = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string, init: RequestInit = {}) => {
    calls.push({ url, init });
    const { status = 200, body = [], headers = {} } = handler(url, init);
    return new Response(status === 204 ? null : JSON.stringify(body), { status, headers });
  }));
}
const bodyOf = (init: RequestInit) => JSON.parse(String(init.body));

function mount(opts: { token?: string | null; lang?: Lang; business?: string | null } = {}) {
  const tokenStorage = window.sessionStorage;
  const langStorage = window.localStorage;
  if (opts.token) tokenStorage.setItem(TOKEN_KEY, opts.token);
  return render(<App businessId={opts.business === undefined ? BIZ : opts.business} initialLang={opts.lang ?? "en"} tokenStorage={tokenStorage} langStorage={langStorage} />);
}
const type = (label: RegExp | string, value: string) => fireEvent.change(screen.getByLabelText(label), { target: { value } });

beforeEach(() => { sessionStorage.clear(); localStorage.clear(); });
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe("the owner page", () => {
  it("asks for the token in a password field, keeps it in this tab only and sends it as a bearer token", async () => {
    serve(() => ({ body: [] }));
    mount();
    const field = screen.getByLabelText("Your owner token");
    expect(field).toHaveAttribute("type", "password");
    fireEvent.change(field, { target: { value: "cbt_secret" } });
    fireEvent.click(screen.getByRole("button", { name: "Continue" }));
    await waitFor(() => expect(calls.length).toBe(1));
    expect(sessionStorage.getItem(TOKEN_KEY)).toBe("cbt_secret");
    expect(localStorage.getItem(TOKEN_KEY)).toBeNull();
    expect((calls[0].init.headers as Record<string, string>).Authorization).toBe("Bearer cbt_secret");
    expect(calls[0].url).toBe(`/api/reviewbu/businesses/${BIZ}/replies`);
  });

  it("says what to do when the address has no business, and a rejected token asks again", async () => {
    serve(() => ({ status: 401, body: {} }));
    mount({ business: null });
    expect(screen.getByRole("alert")).toHaveTextContent("?b=");
    cleanup();
    mount({ token: "cbt_old" });
    expect(await screen.findByText(/was not accepted for this business/)).toBeInTheDocument();
    expect(screen.getByLabelText("Your owner token")).toBeInTheDocument();
  });

  it("drafts, lets the owner edit, approves the text as it is now and offers Copy with the not-posted line", async () => {
    serve((url, init) => {
      if (init.method === "POST" && url.endsWith("/replies")) return { body: { outcome: "drafted", language: "en", rules: [], reply: reply("a1") } };
      if (init.method === "POST") return { body: { outcome: "approved", language: "en", text: bodyOf(init).text, rules: [] } };
      return { body: [] };
    });
    mount({ token: "cbt_t" });
    type("The review", "Great job on our sink!");
    fireEvent.change(screen.getByLabelText("Stars (optional)"), { target: { value: "5" } });
    fireEvent.click(screen.getByRole("button", { name: "Draft a reply" }));
    const draft = (await screen.findByLabelText("Reply to review")) as HTMLTextAreaElement;
    expect(draft.value).toBe("Thank you for the kind review.");
    expect(bodyOf(calls.find((c) => c.init.method === "POST")!.init)).toEqual({ review: "Great job on our sink!", rating: 5 });
    expect((screen.getByLabelText("The review") as HTMLTextAreaElement).value).toBe(""); // cleared once a draft is stored
    fireEvent.change(draft, { target: { value: "Thank you, Ana, for the 5 stars!" } });
    fireEvent.click(screen.getByRole("button", { name: "Approve" }));
    expect(await screen.findByText("Thank you, Ana, for the 5 stars!", { selector: "p" })).toBeInTheDocument();
    const approve = calls.find((c) => c.url.endsWith("/approve"))!;
    expect(bodyOf(approve.init)).toEqual({ text: "Thank you, Ana, for the 5 stars!" });
    expect(screen.getByText(/Nothing was posted/)).toBeInTheDocument();
    const writeText = vi.fn(async () => undefined);
    Object.assign(navigator, { clipboard: { writeText } });
    fireEvent.click(screen.getByRole("button", { name: "Copy" }));
    await waitFor(() => expect(writeText).toHaveBeenCalledWith("Thank you, Ana, for the 5 stars!"));
    expect(await screen.findByRole("button", { name: "Copied" })).toBeInTheDocument();
  });

  it("shows a refusal as rule sentences in the page's language, never the refused text, and keeps the form", async () => {
    serve((_, init) => init.method === "POST"
      ? { body: { outcome: "refused", language: "es", rules: ["offer:discount", "price:currency_sign", "weird:rule"], reply: null } }
      : { body: [] });
    mount({ token: "cbt_t", lang: "es" });
    type("La reseña", "Muy buen trabajo, gracias");
    fireEvent.click(screen.getByRole("button", { name: "Escribir un borrador" }));
    expect(await screen.findByText("Esa respuesta no fue aceptada")).toBeInTheDocument();
    expect(screen.getByText(/hace una oferta, un descuento/)).toBeInTheDocument();
    expect(screen.getByText(/dice o sugiere un precio/)).toBeInTheDocument();
    expect(screen.getByText(/No se cumplió una regla/)).toBeInTheDocument();
    expect(screen.getByText("offer:discount")).toBeInTheDocument();
    expect((screen.getByLabelText("La reseña") as HTMLTextAreaElement).value).toBe("Muy buen trabajo, gracias");
    expect(screen.getByRole("button", { name: "Probar otra vez" })).toBeInTheDocument();
  });

  it("at the limit says how many minutes to wait and keeps the review in the form", async () => {
    serve((_, init) => init.method === "POST" ? { status: 429, body: { code: "rate_limited" }, headers: { "Retry-After": "600" } } : { body: [] });
    mount({ token: "cbt_t" });
    type("The review", "Nice work");
    fireEvent.click(screen.getByRole("button", { name: "Draft a reply" }));
    expect(await screen.findByText(/Try again in 10 minutes/)).toBeInTheDocument();
    expect((screen.getByLabelText("The review") as HTMLTextAreaElement).value).toBe("Nice work");
  });

  it("writes the owner's own text with own_text and lists waiting and approved replies with Delete", async () => {
    serve((url, init) => {
      if (init.method === "POST") return { body: { outcome: "drafted", language: "en", rules: [], reply: { ...reply("o1"), own: true, draft: "My own words." } } };
      if (init.method === "DELETE") return { status: 204 };
      return { body: [reply("w1"), reply("d1", "done")] };
    });
    mount({ token: "cbt_t" });
    expect(await screen.findByText("Drafts waiting")).toBeInTheDocument();
    expect(screen.getAllByText("5 stars: Great job")).toHaveLength(2);
    fireEvent.click(screen.getByLabelText(/Write my own reply instead/));
    type("The review", "A review");
    type("Your reply", "My own words.");
    fireEvent.click(screen.getByRole("button", { name: "Check my reply" }));
    await screen.findByLabelText("Reply to review");
    expect(bodyOf(calls.find((c) => c.init.method === "POST")!.init)).toEqual({ review: "A review", own_text: "My own words." });
    fireEvent.click(screen.getAllByRole("button", { name: "Delete" })[0]);
    await waitFor(() => expect(calls.some((c) => c.init.method === "DELETE")).toBe(true));
  });

  it("holds the review in memory only: nothing of it reaches a storage or the address, and only the language is kept", async () => {
    serve((_, init) => init.method === "POST" ? { body: { outcome: "refused", language: "en", rules: ["price:x"], reply: null } } : { body: [] });
    mount({ token: "cbt_t" });
    type("The review", "zqreviewmarker call me");
    fireEvent.change(screen.getByLabelText(/Name of the reviewer/), { target: { value: "zqnamemarker Ruiz" } });
    fireEvent.click(screen.getByRole("button", { name: "Draft a reply" }));
    await screen.findByText("That reply was not accepted");
    fireEvent.click(screen.getByRole("button", { name: "Español" }));
    const stored = JSON.stringify({ ...sessionStorage }) + JSON.stringify({ ...localStorage });
    expect(stored).not.toMatch(/zqreviewmarker|zqnamemarker/);
    expect(localStorage.getItem(LANG_KEY)).toBe("es");
    expect(location.href).not.toMatch(/zq/);
  });

  it("signing out forgets the token and the drafts on screen", async () => {
    serve(() => ({ body: [reply("w1")] }));
    mount({ token: "cbt_t" });
    await screen.findByText("Drafts waiting");
    fireEvent.click(screen.getByRole("button", { name: "Sign out" }));
    expect(sessionStorage.getItem(TOKEN_KEY)).toBeNull();
    expect(screen.queryByText("Drafts waiting")).not.toBeInTheDocument();
    expect(screen.getByLabelText("Your owner token")).toBeInTheDocument();
  });
});
