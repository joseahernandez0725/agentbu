import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import fc from "fast-check";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiProvider } from "./api/ApiContext";
import { ApiError, createApi, describeError, type Api } from "./api/client";
import type { AppSetup, Capture, Idea, Network } from "./api/types";
import { StaticAppSetup } from "./AppSetup";
import { describeFailedChecks } from "./failedChecks";
import { addBusiness, EMPTY_DEVICE, saveDevice } from "./devices";
import { en, es, LocaleProvider } from "./i18n";
import { eligibleResearch, ideaPhoto, ideaResearch, isResearch, RESEARCH_LIST_MAX } from "./research";
import { IdeaBoard } from "./screens/IdeaBoard";

beforeEach(() => localStorage.clear());
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const BID = "11111111-1111-4111-8111-111111111111";
const NOW = "2026-11-10T12:00:00Z";
const SETUP: AppSetup = {
  business_name: "Test Co",
  industry: "construction",
  capture_inputs: ["photo", "text"],
  languages: ["en", "es"],
  default_languages: ["en", "es"],
  owner_language: "en",
  networks: [],
};
const NETWORKS: Network[] = [
  { slug: "instagram", display_name: "Instagram", max_length: 2200, open_url: "https://www.instagram.com/", text_param: "", post_domains: ["instagram.com"] },
];

function capture(over: Partial<Capture> & { id: string }): Capture {
  return {
    business_id: BID,
    source_type: "manual",
    content: "A research note.",
    classification: "business_relevant",
    created_at: NOW,
    media_type: "",
    verified: true,
    ...over,
  };
}
const PHOTO = capture({
  id: "photo-1",
  content: "Owner's note: heat pump",
  media_type: "photo",
  owner_note: "Installed a heat pump",
  photo_url: `/businesses/${BID}/captures/photo-1/photo`,
});
function idea(captures: Capture[] = [PHOTO], over: Partial<Idea> = {}): Idea {
  return {
    id: "idea-1",
    business_id: BID,
    status: "new",
    title: "Heat pumps",
    summary: "",
    captures,
    created_at: NOW,
    updated_at: NOW,
    ...over,
  };
}

// -- the eligibility filter ---------------------------------------------------------------------------------------
const captureArb = fc.record({
  id: fc.uuid(),
  media_type: fc.constantFrom("", "photo"),
  source_type: fc.constantFrom("manual", "mcp", "extension"),
  origin_app: fc.constantFrom("", "ChatGPT", "Google", " google ", "Chrome"),
  day: fc.integer({ min: 1, max: 28 }),
});
const toCapture = (r: { id: string; media_type: string; source_type: string; origin_app: string; day: number }): Capture =>
  capture({
    id: r.id,
    media_type: r.media_type,
    source_type: r.source_type,
    origin_app: r.origin_app,
    created_at: `2026-11-${String(r.day).padStart(2, "0")}T10:00:00Z`,
  });

describe("eligibleResearch", () => {
  it("offers only research the idea does not have, newest first, at most the limit (property)", () => {
    fc.assert(
      fc.property(
        fc.uniqueArray(captureArb, { selector: (r) => r.id, maxLength: 40 }),
        fc.array(fc.nat({ max: 39 }), { maxLength: 5 }),
        fc.integer({ min: 1, max: 25 }),
        (rows, attachedIndexes, max) => {
          const all = rows.map(toCapture);
          const attached = attachedIndexes.map((i) => all[i]).filter((c): c is Capture => c !== undefined);
          const result = eligibleResearch(all, idea([PHOTO, ...attached]), max);
          const attachedIds = new Set(attached.map((c) => c.id));
          expect(result.length).toBeLessThanOrEqual(max);
          for (const c of result) {
            expect(c.media_type ?? "").toBe("");
            expect(c.source_type === "extension" && (c.origin_app ?? "").trim().toLowerCase() === "google").toBe(false);
            expect(attachedIds.has(c.id)).toBe(false);
          }
          for (let i = 1; i < result.length; i++) {
            expect(new Date(result[i - 1].created_at).getTime()).toBeGreaterThanOrEqual(new Date(result[i].created_at).getTime());
          }
          // Nothing eligible is left out unless the list is full.
          const eligible = all.filter((c) => isResearch(c) && !attachedIds.has(c.id));
          expect(result.length).toBe(Math.min(max, eligible.length));
        },
      ),
    );
  });

  it("uses a limit of 20 by default and reads captured_at before created_at", () => {
    const many = Array.from({ length: 30 }, (_, i) => capture({ id: `c${i}`, created_at: NOW }));
    expect(eligibleResearch(many, idea())).toHaveLength(RESEARCH_LIST_MAX);
    const early = capture({ id: "early", created_at: "2026-11-20T00:00:00Z", captured_at: "2026-11-01T00:00:00Z" });
    const late = capture({ id: "late", created_at: "2026-11-02T00:00:00Z" });
    expect(eligibleResearch([early, late], idea()).map((c) => c.id)).toEqual(["late", "early"]);
  });

  it("splits an idea into its photo and the research next to it", () => {
    const note = capture({ id: "note" });
    const withNote = idea([note, PHOTO]);
    expect(ideaPhoto(withNote)?.id).toBe("photo-1");
    expect(ideaResearch(withNote, ideaPhoto(withNote)).map((c) => c.id)).toEqual(["note"]);
    expect(ideaPhoto(idea([note]))).toBeUndefined();
  });
});

// -- the API call and the business's own token --------------------------------------------------------------------
describe("api.attachResearch", () => {
  const TOKEN_A = ["cbt", "a".repeat(8), "b".repeat(12)].join("_"); // built at run time, not a real token
  const TOKEN_B = ["cbt", "c".repeat(8), "d".repeat(12)].join("_");
  function stub(status = 200, body: unknown = idea()) {
    const fn = vi.fn().mockImplementation(
      async () => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } }),
    );
    vi.stubGlobal("fetch", fn);
    return fn;
  }

  it("posts the capture id to the idea's route, with the token of that business only", async () => {
    saveDevice(addBusiness(addBusiness(EMPTY_DEVICE, { id: "a1", name: "A", industry: "x", token: TOKEN_A }), { id: "b2", name: "B", industry: "x", token: TOKEN_B }));
    const fn = stub();
    await createApi("a1").attachResearch("idea-1", "cap-9");
    await createApi("b2").attachResearch("idea-2", "cap-8");
    await createApi("view-only").attachResearch("idea-3", "cap-7"); // no token for this business on the device
    const calls = fn.mock.calls.map(([url, init]) => ({
      url: String(url),
      method: init.method,
      body: JSON.parse(init.body as string),
      auth: (init.headers as Record<string, string>).Authorization,
    }));
    expect(calls.map((c) => [c.url.replace(/^.*\/api/, ""), c.method, c.body, c.auth])).toEqual([
      ["/businesses/a1/ideas/idea-1/captures", "POST", { capture_id: "cap-9" }, `Bearer ${TOKEN_A}`],
      ["/businesses/b2/ideas/idea-2/captures", "POST", { capture_id: "cap-8" }, `Bearer ${TOKEN_B}`],
      ["/businesses/view-only/ideas/idea-3/captures", "POST", { capture_id: "cap-7" }, undefined],
    ]);
  });

  it("keeps the reason of a refusal and says it in plain words in both languages", async () => {
    for (const [reason, enKey, esKey] of [
      ["photo", en.errors.researchPhoto, es.errors.researchPhoto],
      ["search_query", en.errors.researchSearchQuery, es.errors.researchSearchQuery],
      ["not_business", en.errors.researchNotBusiness, es.errors.researchNotBusiness],
      ["already_attached", en.errors.researchAlreadyAttached, es.errors.researchAlreadyAttached],
      ["something_new", en.errors.researchNotEligible, es.errors.researchNotEligible],
    ] as const) {
      stub(422, { detail: "x", code: "research_not_eligible", reason });
      const error = await createApi("b1").attachResearch("i", "c").catch((e: unknown) => e);
      expect(error).toBeInstanceOf(ApiError);
      expect(describeError(en, error)).toBe(enKey);
      expect(describeError(es, error)).toBe(esKey);
      expect(describeError(en, error)).not.toContain("research_not_eligible");
    }
  });
});

// -- the Idea Board ------------------------------------------------------------------------------------------------
const RESEARCH = capture({
  id: "res-1",
  source_type: "mcp",
  origin_app: "ChatGPT",
  content: "The state rebate for a heat pump is up to $1,500.",
  source_url: "https://www.energy.example.gov/rebates",
  source_title: "Heat pump rebates",
  created_at: "2026-11-09T10:00:00Z",
});
const OTHER_PHOTO = capture({ id: "photo-2", media_type: "photo", owner_note: "Other job", photo_url: "/x" });
const QUERY = capture({ id: "q-1", source_type: "extension", origin_app: "Google", content: "heat pump rebate", verified: false });
const NO_SOURCE = capture({ id: "ns-1", source_type: "extension", origin_app: "Chrome", content: "A page with no source.", verified: false });

function renderBoard(api: Partial<Api>, language: "en" | "es" = "en") {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <ApiProvider api={{ listNetworks: vi.fn().mockResolvedValue(NETWORKS), listPosts: vi.fn().mockResolvedValue([]), ...api } as Api}>
        <StaticAppSetup value={SETUP}>
          <LocaleProvider defaultLanguage={language}>
            <MemoryRouter>
              <IdeaBoard />
            </MemoryRouter>
          </LocaleProvider>
        </StaticAppSetup>
      </ApiProvider>
    </QueryClientProvider>,
  );
}

describe("Add research on the Idea Board", () => {
  it("is offered on an idea with a photo and not on one without", async () => {
    const textIdea = idea([RESEARCH], { id: "idea-2", title: "A text idea" });
    renderBoard({ listIdeas: vi.fn().mockResolvedValue([idea(), textIdea]) });
    await screen.findByText("A text idea");
    expect(screen.getAllByRole("button", { name: en.ideas.addResearch })).toHaveLength(1);
  });

  it("lists only eligible captures, attaches one, and shows it with its provenance line", async () => {
    const before = idea();
    const after = idea([PHOTO, RESEARCH]);
    const listIdeas = vi.fn().mockResolvedValueOnce([before]).mockResolvedValue([after]);
    const attachResearch = vi.fn().mockResolvedValue(after);
    const listCaptures = vi.fn().mockResolvedValue([PHOTO, OTHER_PHOTO, QUERY, NO_SOURCE, RESEARCH]);
    renderBoard({ listIdeas, attachResearch, listCaptures });
    fireEvent.click(await screen.findByRole("button", { name: en.ideas.addResearch }));
    const panel = await screen.findByRole("group", { name: en.ideas.researchTitle });
    // The photo, the other photo and the search query are not offered; the page with no source is, with its warning.
    await within(panel).findAllByText(/A page with no source/);
    expect(within(panel).getAllByRole("button")).toHaveLength(2);
    expect(within(panel).queryByText(/heat pump rebate/)).not.toBeInTheDocument();
    expect(within(panel).getByText(en.ideas.researchNoSource)).toBeInTheDocument();
    fireEvent.click(within(panel).getByRole("button", { name: en.ideas.researchAddFor("Heat pump rebates") }));
    await waitFor(() => expect(attachResearch).toHaveBeenCalledWith("idea-1", "res-1"));
    // The panel closes and the card shows what the server holds: the photo line, then the research line.
    expect(await screen.findByText(en.ideas.researchAdded)).toBeInTheDocument();
    expect(screen.getByText(/From a photo you uploaded .* about “Installed a heat pump”/)).toBeInTheDocument();
    expect(screen.getByText(/From what you asked ChatGPT .* about “Heat pump rebates”/)).toBeInTheDocument();
    expect(screen.queryByRole("group", { name: en.ideas.researchTitle })).not.toBeInTheDocument();
    expect(listIdeas.mock.calls.length).toBeGreaterThanOrEqual(2);
  });

  it("says plainly when the server refuses, keeps the list open and refreshes the ideas", async () => {
    const listIdeas = vi.fn().mockResolvedValue([idea()]);
    const attachResearch = vi.fn().mockRejectedValue(new ApiError(422, "research_not_eligible", { reason: "already_attached" }));
    renderBoard({ listIdeas, attachResearch, listCaptures: vi.fn().mockResolvedValue([RESEARCH]) });
    fireEvent.click(await screen.findByRole("button", { name: en.ideas.addResearch }));
    fireEvent.click(await screen.findByRole("button", { name: en.ideas.researchAddFor("Heat pump rebates") }));
    expect(await screen.findByRole("alert")).toHaveTextContent(en.errors.researchAlreadyAttached);
    expect(screen.getByRole("group", { name: en.ideas.researchTitle })).toBeInTheDocument();
    await waitFor(() => expect(listIdeas.mock.calls.length).toBeGreaterThanOrEqual(2));
  });

  it("says a changed idea (409) and a missing token (401) in plain words", async () => {
    for (const [error, text] of [
      [new ApiError(409, "conflict", {}, "used"), en.errors.conflict],
      [new ApiError(401, "unauthorized"), en.errors.unauthorized],
    ] as const) {
      cleanup();
      renderBoard({
        listIdeas: vi.fn().mockResolvedValue([idea()]),
        attachResearch: vi.fn().mockRejectedValue(error),
        listCaptures: vi.fn().mockResolvedValue([RESEARCH]),
      });
      fireEvent.click(await screen.findByRole("button", { name: en.ideas.addResearch }));
      fireEvent.click(await screen.findByRole("button", { name: en.ideas.researchAddFor("Heat pump rebates") }));
      expect(await screen.findByRole("alert")).toHaveTextContent(text);
    }
  });

  it("has an empty state and a retry when the list cannot load", async () => {
    const listCaptures = vi.fn().mockResolvedValueOnce([PHOTO, QUERY]).mockRejectedValueOnce(new ApiError(0, "network")).mockResolvedValue([RESEARCH]);
    renderBoard({ listIdeas: vi.fn().mockResolvedValue([idea()]), listCaptures });
    fireEvent.click(await screen.findByRole("button", { name: en.ideas.addResearch }));
    expect(await screen.findByText(en.ideas.researchEmpty)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: en.ideas.researchClose }));
    expect(screen.queryByText(en.ideas.researchEmpty)).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: en.ideas.addResearch }));
    expect(await screen.findByRole("alert")).toHaveTextContent(en.errors.network);
    fireEvent.click(screen.getByRole("button", { name: en.states.tryAgain }));
    expect(await screen.findByRole("button", { name: en.ideas.researchAddFor("Heat pump rebates") })).toBeInTheDocument();
  });

  it("speaks Spanish when the app does", async () => {
    renderBoard(
      {
        listIdeas: vi.fn().mockResolvedValue([idea([PHOTO, RESEARCH])]),
        listCaptures: vi.fn().mockResolvedValue([capture({ id: "r2", content: "Otra nota.", created_at: "2026-11-08T10:00:00Z" })]),
      },
      "es",
    );
    expect(await screen.findByText(es.ideas.researchAdded)).toBeInTheDocument();
    expect(screen.getByText(/De una foto que subiste .* sobre «Installed a heat pump»/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: es.ideas.addResearch }));
    expect(await screen.findByRole("group", { name: es.ideas.researchTitle })).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: es.ideas.researchAddFor("Otra nota.") })).toBeInTheDocument();
    expect(screen.queryByText(en.ideas.researchHelp)).not.toBeInTheDocument();
  });

  it("does not change the card of an idea with a photo and no research", async () => {
    renderBoard({ listIdeas: vi.fn().mockResolvedValue([idea()]) });
    expect(await screen.findByText(/From a photo you uploaded .* about “Installed a heat pump”/)).toBeInTheDocument();
    expect(screen.queryByText(en.ideas.researchAdded)).not.toBeInTheDocument();
  });
});

describe("the own-voice failure in plain words", () => {
  const sentence = "We used a gravel backfill and a drain pipe.";
  const check = { check: "own_voice", reason: "x", data: { claims: [{ text: sentence, source_capture_id: "c" }] } };
  it("names the sentence in both languages and never shows the check slug", () => {
    const [english] = describeFailedChecks([check], en);
    const [spanish] = describeFailedChecks([check], es);
    expect(english).toBe(en.checks.ownVoice(`\u201c${sentence}\u201d`));
    expect(spanish).toBe(es.checks.ownVoice(`\u201c${sentence}\u201d`));
    expect(english + spanish).not.toContain("own_voice");
  });
  it("falls back to the generic sentence when the data has no sentence", () => {
    expect(describeFailedChecks([{ check: "own_voice", reason: "x", data: {} }], en)).toEqual([en.checks.generic]);
  });
});
