import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import fc from "fast-check";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiProvider } from "./api/ApiContext";
import { ApiError, createApi, describeError, type Api } from "./api/client";
import { en, es } from "./i18n";
import type { Capture, Claim } from "./api/types";
import { getToken, maskToken, setToken } from "./auth";
import { describeFailedChecks } from "./failedChecks";
import { dayPhrase, provenanceLine } from "./provenance";
import { safeHttpUrl } from "./safeUrl";
import { ClaimSources } from "./screens/PostView";
import { Settings } from "./screens/Settings";

afterEach(cleanup);
beforeEach(() => localStorage.clear());

const TOKEN = ["cbt", "x".repeat(8), "y".repeat(12)].join("_"); // built at run time, not a real token

function mockFetch(status: number, body: unknown) {
  const fn = vi.fn().mockImplementation(
    async () =>
      new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } }),
  );
  vi.stubGlobal("fetch", fn);
  return fn;
}

describe("API client token and plain-language errors", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("sends the bearer token on POST and PUT, and on no GET", async () => {
    setToken(TOKEN);
    const fn = mockFetch(200, []);
    const api = createApi("b1");
    await api.listIdeas();
    await api.listCaptures();
    await api.submitCapture("x");
    await api.editPost("p", "text");
    await api.approvePost("p");
    const auth = fn.mock.calls.map(([, init]) => (init.headers as Record<string, string>).Authorization);
    expect(auth.slice(0, 2)).toEqual([undefined, undefined]);
    expect(auth.slice(2)).toEqual([`Bearer ${TOKEN}`, `Bearer ${TOKEN}`, `Bearer ${TOKEN}`]);
  });

  it("sends no Authorization header when no token is saved", async () => {
    const fn = mockFetch(200, {});
    await createApi("b1").submitCapture("x");
    expect((fn.mock.calls[0][1].headers as Record<string, string>).Authorization).toBeUndefined();
  });

  it.each([
    [401, {}, "Add your access token in Settings."],
    [403, {}, "This token cannot do that."],
    [
      429,
      { detail: "x", limit: "captures", retry_after_s: 600 },
      "You reached the hourly limit for captures. Try again in 10 minutes.",
    ],
    [
      429,
      { detail: "x", limit: "generations", retry_after_s: 30 },
      "You reached the hourly limit for generations. Try again in 1 minute.",
    ],
  ])("maps %i to plain words", async (status, body, message) => {
    mockFetch(status, body);
    const error = await createApi("b1").submitCapture("x").catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(describeError(en, error)).toBe(message);
  });
  it("carries a code and params only, and the same error reads in Spanish", async () => {
    mockFetch(429, { detail: "English text", limit: "captures", retry_after_s: 600 });
    const error = await createApi("b1").submitCapture("x").catch((e: unknown) => e);
    expect(error).toMatchObject({ status: 429, code: "rate_limited", params: { limit: "captures", retry_after_s: 600 } });
    expect((error as Error).message).not.toContain("English text");
    expect(describeError(es, error)).toBe("Llegaste al límite por hora de capturas. Inténtalo de nuevo en 10 minutos.");
  });
  it("gives an unknown code the generic sentence, never the server's text", async () => {
    mockFetch(500, { detail: "Traceback...", code: "something_new" });
    const error = await createApi("b1").submitCapture("x").catch((e: unknown) => e);
    expect(describeError(en, error)).toBe(en.errors.generic);
    expect(describeError(es, error)).toBe(es.errors.generic);
  });

  it("add source posts the link to the capture", async () => {
    setToken(TOKEN);
    const fn = mockFetch(200, {});
    await createApi("b1").addSource("c1", "https://irs.gov/x");
    expect(fn.mock.calls[0][0]).toContain("/businesses/b1/captures/c1/sources");
    expect(JSON.parse(fn.mock.calls[0][1].body)).toEqual({
      sources: [{ url: "https://irs.gov/x", title: "" }],
    });
  });
});

describe("Settings screen", () => {
  it("saves the token, shows only a masked form and can remove it", () => {
    render(
      <MemoryRouter>
        <Settings />
      </MemoryRouter>,
    );
    fireEvent.change(screen.getByLabelText("Access token"), { target: { value: TOKEN } });
    fireEvent.click(screen.getByRole("button", { name: "Save token" }));
    expect(getToken()).toBe(TOKEN);
    expect(document.body.textContent).toContain(maskToken(TOKEN));
    expect(document.body.textContent).not.toContain(TOKEN);
    fireEvent.click(screen.getByRole("button", { name: "Remove token" }));
    expect(getToken()).toBe("");
  });
});

describe("failed checks with unverified numbers", () => {
  it("names the numbers that come only from a capture with no source", () => {
    const [m] = describeFailedChecks([
      { check: "number_coverage", reason: "", data: { numbers: ["40", "9"], unverified_numbers: ["9"] } },
    ]);
    expect(m).toContain("40, 9");
    expect(m).toContain("capture with no source: 9");
  });
});

// ---- Property C5: provenance honesty ---------------------------------------------------------

const NOW = new Date(2026, 10, 13, 12, 0, 0); // local noon, Fri Nov 13 2026
const APPS = ["ChatGPT", "Claude", "Google", "Bing", "Zorblax"];
const word = fc.stringMatching(/^[a-z]{3,8}$/);
const captureArb: fc.Arbitrary<Capture> = fc.record({
  id: fc.uuid(),
  business_id: fc.uuid(),
  source_type: fc.constantFrom("manual", "mcp", "extension"),
  content: fc.array(word, { minLength: 1, maxLength: 8 }).map((w) => w.join(" ")),
  classification: fc.constant("business"),
  created_at: fc.constant(NOW.toISOString()),
  source_title: fc.option(fc.array(word, { maxLength: 4 }).map((w) => w.join(" ")), { nil: undefined }),
  origin_app: fc.option(fc.constantFrom(...APPS), { nil: undefined }),
  captured_at: fc
    .integer({ min: 0, max: 40 })
    .map((d) => new Date(2026, 10, 13 - d, 9, 0, 0).toISOString()),
});

describe("Property C5: provenance honesty", () => {
  // Feature: capture, Property C5
  it("names an app only if stored, and uses only template words, stored fields and capture text", () => {
    fc.assert(
      fc.property(captureArb, (c) => {
        const line = provenanceLine([c], NOW);
        for (const app of APPS) {
          if (line.includes(app)) expect(c.origin_app).toBe(app);
        }
        // Apps matter only for the channel that shows them.
        if (c.source_type === "manual") expect(line).not.toMatch(/asked|searched on|page you saved/);
        const allowed = new Set(
          [
            "from what you asked searched on a page saved captured about today",
            "sunday monday tuesday wednesday thursday friday saturday",
            "jan feb mar apr may jun jul aug sep oct nov dec",
            c.content,
            c.source_title ?? "",
            c.origin_app ?? "",
          ]
            .join(" ")
            .toLowerCase()
            .split(/[^a-z0-9]+/)
            .filter(Boolean),
        );
        for (const w of line.toLowerCase().split(/[^a-z0-9]+/).filter(Boolean)) {
          if (/^\d{1,2}$/.test(w)) continue; // day of month
          expect(allowed.has(w)).toBe(true);
        }
      }),
      { numRuns: 300 },
    );
  });

  it("uses today for the same day, a weekday for 1 to 6 days and a date when older", () => {
    fc.assert(
      fc.property(fc.integer({ min: 0, max: 60 }), (d) => {
        const at = new Date(2026, 10, 13 - d, 9, 0, 0);
        const p = dayPhrase(at, NOW);
        if (d === 0) expect(p).toBe("today");
        else if (d <= 6) expect(p).toMatch(/^on (Sunday|Monday|Tuesday|Wednesday|Thursday|Friday|Saturday)$/);
        else expect(p).toMatch(/^on [A-Z][a-z]{2} \d{1,2}$/);
      }),
    );
  });

  it("reads the documented lines", () => {
    const base: Capture = {
      id: "1", business_id: "b", source_type: "mcp", content: "quarterly taxes", classification: "business",
      created_at: NOW.toISOString(), origin_app: "ChatGPT",
      captured_at: new Date(2026, 10, 10, 9).toISOString(),
    };
    expect(provenanceLine([base], NOW)).toBe("From what you asked ChatGPT on Tuesday about “quarterly taxes”");
    expect(provenanceLine([{ ...base, source_type: "extension", origin_app: "Google" }], NOW)).toBe(
      "From what you searched on Google on Tuesday about “quarterly taxes”",
    );
    expect(provenanceLine([{ ...base, source_type: "extension", origin_app: "Acme" }], NOW)).toBe(
      "From a page you saved on Tuesday about “quarterly taxes”",
    );
    expect(provenanceLine([{ ...base, source_type: "manual", origin_app: undefined }, base], NOW)).toBe(
      "From what you captured on Tuesday about “quarterly taxes” (+1 more)",
    );
  });
});

// ---- Property C7: safe source links ----------------------------------------------------------

function renderClaim(claim: Claim) {
  return render(
    <QueryClientProvider client={new QueryClient()}>
      <ApiProvider api={{} as Api}>
        <MemoryRouter>
          <ClaimSources claim={claim} captures={[]} />
        </MemoryRouter>
      </ApiProvider>
    </QueryClientProvider>,
  );
}

describe("Property C7: safe source links", () => {
  // Feature: capture, Property C7
  const url = fc.oneof(
    fc.webUrl(),
    fc.constantFrom("javascript:alert(1)", "data:text/html,x", "file:///etc/passwd", "ftp://a.b/c", "", "not a url"),
    fc.string(),
  );
  it("links only http/https and always with noopener noreferrer", () => {
    fc.assert(
      fc.property(url, fc.array(fc.record({ url, title: fc.string() }), { maxLength: 3 }), (main, extra) => {
        cleanup();
        renderClaim({
          id: "c", text: "t", source_capture_id: "cap",
          source: { id: "cap", source_type: "mcp", source_url: main, sources: extra },
        });
        for (const a of Array.from(document.querySelectorAll("a"))) {
          const href = a.getAttribute("href") ?? "";
          expect(href).toMatch(/^https?:\/\//i);
          expect(safeHttpUrl(href)).not.toBeNull();
          expect(a.getAttribute("rel")).toContain("noopener");
          expect(a.getAttribute("rel")).toContain("noreferrer");
          expect(a.getAttribute("target")).toBe("_blank");
        }
      }),
      { numRuns: 100 },
    );
  });
  it("uses the title as link text, else the host", () => {
    renderClaim({
      id: "c", text: "t", source_capture_id: "cap",
      source: { id: "cap", source_type: "mcp", source_url: "https://irs.gov/a", source_title: "", sources: [] },
    });
    expect(screen.getByRole("link", { name: "irs.gov" })).toBeInTheDocument();
  });
});
