// The two pages with a fake server: the states, the demo taps, the live conversation, the owner's view, and (fast-check) that any
// text from the server or the customer is shown as text, never as HTML.
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import fc from "fast-check";
import { afterEach, describe, expect, it, vi } from "vitest";
import { CustomerApp } from "./customer/App";
import { OwnerApp, TOKEN_KEY } from "./owner/App";

const ID = "2a8a8c7e-a1b2-450a-a8b6-5ad026cc0f85";
const INFO = {
  name: "Demo Business", phone: "(555) 555-0199", website: null, email: null, services: ["Gutter cleaning"], hours: ["Mon to Fri"],
  areas: ["Sunnyvale"], mode: "demo", languages: ["en", "es"], max_customer_turns: 8, max_turn_chars: 500,
};
const reply = (over: Record<string, unknown> = {}) => ({
  reply: "Hello", language: "en", mode: "demo", done: false, sent: null, turns_left: 8,
  options: [{ id: "services", label: "What do you do?" }, { id: "price", label: "How much does it cost?" }], preview: null, ...over,
});

function server(routes: { info?: unknown; infoStatus?: number; replies?: unknown[]; status?: number }) {
  const replies = [...(routes.replies ?? [reply()])];
  const calls: { url: string; init: RequestInit }[] = [];
  const fetcher = vi.fn(async (url: string, init: RequestInit) => {
    calls.push({ url, init });
    if (!url.endsWith("/conversation")) return new Response(JSON.stringify(routes.info ?? INFO), { status: routes.infoStatus ?? 200 });
    const next = replies.length > 1 ? replies.shift() : replies[0];
    return new Response(JSON.stringify(next), { status: routes.status ?? 200 });
  });
  vi.stubGlobal("fetch", fetcher);
  return calls;
}

const noToken = async () => null;
const ENTRY_EN = "SupportBu answers one customer's questions with public information, collects what the owner needs for a quote, and never gives prices.";
const ENTRY_ES = "SupportBu responde a un cliente con información pública, reúne lo que el dueño necesita para cotizar y nunca da precios.";
const DEMO_NOTICE_EN = "This is a demo: nothing you tap is saved and no AI is used. Use made-up contact details if you try it live.";
const DEMO_NOTICE_ES = "Esto es una demostración: nada de lo que toques se guarda y no se usa IA. Usa datos de contacto inventados si lo pruebas en vivo.";
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe("the customer page", () => {
  it.each([["en", DEMO_NOTICE_EN, "Demo: nothing you tap"], ["es", DEMO_NOTICE_ES, "Demostración: nada de lo que toques"]])(
    "says the demo notice once (%s): the full text, in the banner's place, and not again in the card",
    async (lang, full, oldBanner) => {
      server({});
      render(<CustomerApp businessId={ID} initialLang={lang as "en" | "es"} tokenSource={noToken} />);
      await screen.findByRole("heading", { name: "Demo Business" });
      expect(screen.getByRole("note")).toHaveTextContent(full);
      expect(screen.getAllByText(full)).toHaveLength(1);
      expect(document.body.textContent).not.toContain(oldBanner);
    },
  );

  it("shows the public facts and the demo banner, and a tap sends only the choice id", async () => {
    const calls = server({ replies: [reply(), reply({ reply: "Services: Gutter cleaning" })] });
    render(<CustomerApp businessId={ID} initialLang="en" tokenSource={noToken} />);
    expect(await screen.findByRole("heading", { name: "Demo Business" })).toBeInTheDocument();
    expect(screen.getByRole("note")).toHaveTextContent(DEMO_NOTICE_EN);
    fireEvent.click(screen.getByRole("button", { name: "What do you do?" }));
    expect(await screen.findByText("Services: Gutter cleaning")).toBeInTheDocument();
    const last = JSON.parse(String(calls.at(-1)!.init.body));
    expect(last).toEqual({ language: "en", turns: [], choices: ["services"] });
    expect(screen.queryByRole("textbox", { name: /message/i })).toBeNull(); // no free text in the demo
  });

  it("asks for the facts in the page's language, and again after a switch in the middle of a conversation", async () => {
    const calls: string[] = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string, init: RequestInit) => {
      calls.push(url);
      if (url.endsWith("/conversation")) {
        const tapped = (JSON.parse(String(init.body)) as { choices: string[] }).choices.length > 0;
        return new Response(JSON.stringify(reply(tapped ? { reply: "Services: Gutter cleaning" } : {})), { status: 200 });
      }
      const es = url.endsWith("?language=es");
      return new Response(JSON.stringify({ ...INFO, services: [es ? "Limpieza de canaletas" : "Gutter cleaning"] }), { status: 200 });
    }));
    render(<CustomerApp businessId={ID} initialLang="en" tokenSource={noToken} />);
    expect(await screen.findByText("Gutter cleaning")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "What do you do?" }));
    expect(await screen.findByText("Services: Gutter cleaning")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Español" }));
    expect(await screen.findByText("Limpieza de canaletas")).toBeInTheDocument();
    expect(screen.getByText("Services: Gutter cleaning")).toBeInTheDocument(); // the conversation is kept
    expect(calls.filter((u) => !u.endsWith("/conversation"))).toEqual([
      `/api/public/businesses/${ID}/supportbu?language=en`, `/api/public/businesses/${ID}/supportbu?language=es`,
    ]);
  });

  it("a business that is not public is the not-available page", async () => {
    server({ infoStatus: 404 });
    render(<CustomerApp businessId={ID} initialLang="es" tokenSource={noToken} />);
    expect(await screen.findByText("Esta página no está disponible.")).toBeInTheDocument();
  });

  it("no business in the link shows what SupportBu does and, with a demo id, a button to the demo; no request is made", () => {
    const calls = server({});
    render(<CustomerApp businessId={null} initialLang="en" tokenSource={noToken} demoBusinessId={ID} />);
    expect(screen.getByText(ENTRY_EN)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Try the demo (Demo Home Repairs)" })).toHaveAttribute("href", `/?b=${ID}`);
    // A second, secondary link reaches the read-only owner view of the same demo business.
    const owner = screen.getByRole("link", { name: "See it as the owner (demo)" });
    expect(owner).toHaveAttribute("href", `/owner/?b=${ID}`);
    expect(owner).not.toHaveClass("primary");
    expect(screen.queryByText("This page is not available.")).toBeNull(); // there is no link to be wrong
    expect(calls).toHaveLength(0);
  });

  it("without a demo id the entry has its line and no button", () => {
    const calls = server({});
    render(<CustomerApp businessId={null} initialLang="en" tokenSource={noToken} />);
    expect(screen.getByText(ENTRY_EN)).toBeInTheDocument();
    expect(screen.queryByRole("link")).toBeNull(); // neither the demo link nor the owner link
    expect(screen.queryByRole("button", { name: /demo/i })).toBeNull();
    expect(calls).toHaveLength(0);
  });

  it("the entry follows the language switch", () => {
    server({});
    render(<CustomerApp businessId={null} initialLang="es" tokenSource={noToken} demoBusinessId={ID} />);
    expect(screen.getByText(ENTRY_ES)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Probar la demo (Demo Home Repairs)" })).toHaveAttribute("href", `/?b=${ID}`);
    expect(screen.getByRole("link", { name: "Ver como el dueño (demo)" })).toHaveAttribute("href", `/owner/?b=${ID}`);
    fireEvent.click(screen.getByRole("button", { name: "English" }));
    expect(screen.getByText(ENTRY_EN)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Try the demo (Demo Home Repairs)" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "See it as the owner (demo)" })).toBeInTheDocument();
  });

  it("a link with a business that is not public keeps the not-available page and no demo button", async () => {
    server({ infoStatus: 404 });
    render(<CustomerApp businessId={ID} initialLang="en" tokenSource={noToken} demoBusinessId={ID} />);
    expect(await screen.findByText("This page is not available.")).toBeInTheDocument();
    expect(screen.queryByRole("link")).toBeNull();
  });

  it("an outage after the facts loaded shows the business's contact; before, a plain retry", async () => {
    server({ status: 503 });
    render(<CustomerApp businessId={ID} initialLang="en" tokenSource={noToken} />);
    expect(await screen.findByText("You can contact the business directly: (555) 555-0199")).toBeInTheDocument();
    cleanup();
    server({ infoStatus: 503 });
    render(<CustomerApp businessId={ID} initialLang="en" tokenSource={noToken} />);
    expect(await screen.findByText("Please try again later.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
  });

  it("live mode sends the typed turns, and the code goes in a header only after it was entered", async () => {
    const calls = server({ info: { ...INFO, mode: "live" }, replies: [reply({ mode: "live", options: [] }), reply({ mode: "live", reply: "What is the job?", turns_left: 7, options: [] })] });
    render(<CustomerApp businessId={ID} initialLang="en" tokenSource={noToken} />);
    const box = await screen.findByRole("textbox", { name: "Your message" });
    expect(calls.every((c) => !("X-Judges-Code" in (c.init.headers as Record<string, string>)))).toBe(true);
    fireEvent.change(box, { target: { value: "I need a quote" } });
    fireEvent.click(screen.getByRole("button", { name: "Send" }));
    expect(await screen.findByText("What is the job?")).toBeInTheDocument();
    const body = JSON.parse(String(calls.at(-1)!.init.body));
    expect(body.turns.at(-1)).toEqual({ role: "customer", text: "I need a quote" });
  });

  it("a slow first start in English does not put its greeting over the Spanish one after a switch", async () => {
    let releaseEnglish: () => void = () => {};
    const englishFacts = new Promise<void>((resolve) => { releaseEnglish = resolve; });
    vi.stubGlobal("fetch", vi.fn(async (url: string, init: RequestInit) => {
      if (url.endsWith("/conversation")) {
        const language = (JSON.parse(String(init.body)) as { language: string }).language;
        return new Response(JSON.stringify(reply({ language, mode: "live", options: [], reply: language === "es" ? "Hola, soy el asistente" : "Hi, I'm the assistant" })), { status: 200 });
      }
      if (url.endsWith("?language=en")) await englishFacts; // the English start is still waiting (for example for the App Check token)
      return new Response(JSON.stringify({ ...INFO, mode: "live" }), { status: 200 });
    }));
    render(<CustomerApp businessId={ID} initialLang="en" tokenSource={noToken} />);
    fireEvent.click(screen.getByRole("button", { name: "Español" }));
    expect(await screen.findByText("Hola, soy el asistente")).toBeInTheDocument();
    releaseEnglish();
    await new Promise((resolve) => setTimeout(resolve, 20));
    expect(screen.getByText("Hola, soy el asistente")).toBeInTheDocument();
    expect(screen.queryByText("Hi, I'm the assistant")).toBeNull();
  });

  it("a rate limit says how long to wait", async () => {
    server({ info: { ...INFO, mode: "live" }, replies: [reply({ mode: "live", options: [] })] });
    render(<CustomerApp businessId={ID} initialLang="en" tokenSource={noToken} />);
    const box = await screen.findByRole("textbox", { name: "Your message" });
    vi.stubGlobal("fetch", vi.fn(async () => new Response("{}", { status: 429, headers: { "Retry-After": "120" } })));
    fireEvent.change(box, { target: { value: "hi" } });
    fireEvent.click(screen.getByRole("button", { name: "Send" }));
    expect(await screen.findByText(/wait 2 minute/)).toBeInTheDocument();
  });

  it("shows the owner's card preview at the end of the demo", async () => {
    const preview = { summary: "A door, Oak Park, Next week", job: "A door", area: "Oak Park", when: "Next week", name: "Alex", contact: "alex@example.com", language: "en", demo: true };
    server({ replies: [reply({ options: [{ id: "contact:1", label: "alex at example" }] }), reply({ done: true, sent: false, options: [], preview })] });
    render(<CustomerApp businessId={ID} initialLang="en" tokenSource={noToken} />);
    fireEvent.click(await screen.findByRole("button", { name: "alex at example" }));
    expect(await screen.findByText("What the owner would see")).toBeInTheDocument();
    expect(screen.getByText("alex@example.com")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Start again" })).toBeInTheDocument();
  });

  it("(property) any reply text is shown as text, never as HTML", async () => {
    await fc.assert(
      fc.asyncProperty(fc.oneof(fc.string(), fc.constantFrom('<img src=x onerror="alert(1)">', "<script>alert(1)</script>", "<b>bold</b>")), async (text) => {
        server({ replies: [reply({ reply: text })] });
        const { container, unmount } = render(<CustomerApp businessId={ID} initialLang="en" tokenSource={noToken} />);
        await screen.findByRole("heading", { name: "Demo Business" });
        const log = container.querySelector(".log")!;
        expect(log.querySelectorAll("script, b, img").length).toBe(0);
        expect(log.textContent).toContain(text);
        unmount();
        vi.unstubAllGlobals();
      }),
      { numRuns: 25 },
    );
  });
});

function memoryStorage(initial: Record<string, string> = {}) {
  const data = new Map(Object.entries(initial));
  return { getItem: (k: string) => data.get(k) ?? null, setItem: (k: string, v: string) => void data.set(k, v), removeItem: (k: string) => void data.delete(k), data };
}

const REQUEST = {
  id: "11111111-1111-1111-1111-111111111111", status: "open", summary: "Fix a door, Sunnyvale, Monday", created_at: "2026-11-19T10:00:00Z",
  job: "Fix a door", area: "Sunnyvale", when: "Monday", name: "<b>Ana</b>", phone: null, email: "ana@example.com", language: "es", demo: true, incomplete: false,
};

describe("the owner page", () => {
  it("keeps the token in this tab's storage, lists, opens and marks a request", async () => {
    const storage = memoryStorage();
    const fetcher = vi.fn(async (url: string, init: RequestInit) => {
      expect((init.headers as Record<string, string>).Authorization).toBe("Bearer pwa-token");
      if (url.endsWith("/seen")) return new Response(JSON.stringify({ ...REQUEST, status: "seen" }), { status: 200 });
      return new Response(JSON.stringify([REQUEST]), { status: 200 });
    });
    vi.stubGlobal("fetch", fetcher);
    render(<OwnerApp businessId={ID} initialLang="en" storage={storage} />);
    fireEvent.change(screen.getByLabelText("Owner token"), { target: { value: "pwa-token" } });
    fireEvent.click(screen.getByRole("button", { name: "Open requests" }));
    expect(storage.data.get(TOKEN_KEY)).toBe("pwa-token");
    fireEvent.click(await screen.findByText("Fix a door, Sunnyvale, Monday"));
    expect(screen.getByText("<b>Ana</b>")).toBeInTheDocument(); // customer text shown as text
    expect(screen.getByText("Demo request")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Mark as seen" }));
    await waitFor(() => expect(screen.queryByRole("button", { name: "Mark as seen" })).toBeNull());
  });

  it("a token that does not open the business is said plainly, and signing out clears it", async () => {
    const storage = memoryStorage({ [TOKEN_KEY]: "wrong" });
    vi.stubGlobal("fetch", vi.fn(async () => new Response("{}", { status: 401 })));
    render(<OwnerApp businessId={ID} initialLang="es" storage={storage} />);
    expect(await screen.findByText("Ese token no abre las solicitudes de este negocio.")).toBeInTheDocument();
    fireEvent.click(screen.getAllByRole("button", { name: "Salir" })[0]);
    expect(storage.data.has(TOKEN_KEY)).toBe(false);
  });

  it("without a business in the link, it says how to open it", () => {
    render(<OwnerApp businessId={null} initialLang="en" storage={memoryStorage()} />);
    expect(screen.getByRole("alert")).toHaveTextContent("?b=");
  });

  it("without a business in the link, the entry has its line and, with a demo id, a button to the owner demo", () => {
    const fetcher = vi.fn();
    vi.stubGlobal("fetch", fetcher);
    render(<OwnerApp businessId={null} initialLang="en" storage={memoryStorage()} demoBusinessId={ID} />);
    expect(screen.getByText(ENTRY_EN)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Try the demo (Demo Home Repairs)" })).toHaveAttribute("href", `/owner/?b=${ID}`);
    expect(fetcher).not.toHaveBeenCalled();
  });

  it("without a business and without a demo id, the entry has its line and no button", () => {
    render(<OwnerApp businessId={null} initialLang="es" storage={memoryStorage()} />);
    expect(screen.getByText(ENTRY_ES)).toBeInTheDocument();
    expect(screen.queryByRole("link")).toBeNull();
    expect(screen.getByRole("alert")).toHaveTextContent("?b="); // the old hint stays
  });

  it("the owner entry follows the language switch", () => {
    render(<OwnerApp businessId={null} initialLang="es" storage={memoryStorage()} demoBusinessId={ID} />);
    expect(screen.getByRole("link", { name: "Probar la demo (Demo Home Repairs)" })).toHaveAttribute("href", `/owner/?b=${ID}`);
    fireEvent.click(screen.getByRole("button", { name: "English" }));
    expect(screen.getByRole("link", { name: "Try the demo (Demo Home Repairs)" })).toBeInTheDocument();
  });

  it("with a business in the link the entry is not shown", () => {
    render(<OwnerApp businessId={ID} initialLang="en" storage={memoryStorage()} demoBusinessId={ID} />);
    expect(screen.queryByText(ENTRY_EN)).toBeNull();
    expect(screen.queryByRole("link")).toBeNull();
  });
});

const DEMO_ES = { ...REQUEST, id: "d0d0d0d0-0000-4000-8000-000000000003", summary: "Arreglar una puerta, Valle Verde, El lunes", name: "Marisol Quintero", language: "es", email: null, phone: "(555) 555-0177" };
const DEMO_EN = { ...REQUEST, id: "d0d0d0d0-0000-4000-8000-000000000001", summary: "Replace a faucet, Maple Grove, Saturday", name: "Dana Brightwater", language: "en", status: "seen" };

describe("the owner page, demo view (no token)", () => {
  it("opens the invented requests read-only, with no token, no filters and no mark buttons", async () => {
    const storage = memoryStorage();
    const calls: { url: string; init: RequestInit }[] = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string, init: RequestInit) => {
      calls.push({ url, init });
      return new Response(JSON.stringify([DEMO_ES, DEMO_EN]), { status: 200 });
    }));
    render(<OwnerApp businessId={ID} initialLang="en" storage={storage} />);
    fireEvent.click(screen.getByRole("button", { name: "See it as the owner (demo)" }));
    expect(await screen.findByText("Replace a faucet, Maple Grove, Saturday")).toBeInTheDocument();
    expect(screen.getByRole("note")).toHaveTextContent("Demo: invented requests");
    expect(calls.map((c) => c.url)).toEqual([`/api/supportbu/businesses/${ID}/demo-requests`]);
    expect(calls.every((c) => !("headers" in c.init) || !("Authorization" in (c.init.headers as Record<string, string>)))).toBe(true);
    expect(calls.every((c) => c.init.method === "GET")).toBe(true);
    expect(screen.queryByRole("button", { name: "Open" })).toBeNull(); // no status filters
    fireEvent.click(screen.getByText("Arreglar una puerta, Valle Verde, El lunes"));
    expect(screen.getByText("Marisol Quintero")).toBeInTheDocument();
    expect(screen.getAllByText("Español")).toHaveLength(2); // the language switch and the request's own language field
    expect(screen.queryByRole("button", { name: /Mark as/ })).toBeNull();
    expect(storage.data.size).toBe(0); // no token read or written
    fireEvent.click(screen.getByRole("button", { name: "Back to sign in" }));
    expect(screen.getByLabelText("Owner token")).toBeInTheDocument();
  });

  it("the label and the button follow the language switch", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify([DEMO_EN]), { status: 200 })));
    render(<OwnerApp businessId={ID} initialLang="es" storage={memoryStorage()} />);
    fireEvent.click(screen.getByRole("button", { name: "Verlo como el dueño (demo)" }));
    expect(await screen.findByRole("note")).toHaveTextContent("Demo: solicitudes inventadas");
    fireEvent.click(screen.getByRole("button", { name: "English" }));
    expect(screen.getByRole("note")).toHaveTextContent("Demo: invented requests");
  });

  it("a business that is not public gets the same message as a wrong token", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response("{}", { status: 404 })));
    render(<OwnerApp businessId={ID} initialLang="en" storage={memoryStorage()} />);
    fireEvent.click(screen.getByRole("button", { name: "See it as the owner (demo)" }));
    expect(await screen.findByText("That token does not open this business's requests.")).toBeInTheDocument();
  });

  it("no demo button without a business in the link, and the token flow is unchanged", () => {
    render(<OwnerApp businessId={null} initialLang="en" storage={memoryStorage()} />);
    expect(screen.queryByRole("button", { name: "See it as the owner (demo)" })).toBeNull();
  });
});
