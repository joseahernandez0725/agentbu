// The Drafts section of the Idea board (a generated post leaves the board's ideas and starts as a draft), and a draft read-only
// in view-only mode.
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiProvider } from "./api/ApiContext";
import type { Api } from "./api/client";
import type { AppSetup, ContentPost, Network } from "./api/types";
import { App } from "./App";
import { StaticAppSetup } from "./AppSetup";
import { BusinessProvider } from "./BusinessProvider";
import { addBusiness, chooseBusiness, EMPTY_DEVICE, saveDevice } from "./devices";
import { en, es, LocaleProvider } from "./i18n";

beforeEach(() => localStorage.clear());
afterEach(cleanup);

const TOKEN = ["cbt", "a".repeat(8), "b".repeat(12)].join("_"); // built at run time, not a real token
const SETUP: AppSetup = {
  business_name: "Test Co",
  industry: "",
  capture_inputs: ["text"],
  languages: ["en"],
  default_languages: ["en"],
  owner_language: "en",
  networks: [],
};
const NETWORKS: Network[] = [
  { slug: "x", display_name: "X", max_length: 280, open_url: "https://x.com/intent/tweet", text_param: "text", post_domains: ["x.com"] },
];
const post = (id: string, over: Partial<ContentPost> = {}): ContentPost => ({
  id,
  business_id: "b1",
  idea_id: `idea-${id}`,
  post_text: `Text of ${id}`,
  caption: `Caption of ${id}`,
  network: "x",
  status: "draft",
  deterministic_compliant: true,
  non_compliance_reason: null,
  failed_checks: [],
  claims: [],
  advisory_flags: [],
  created_at: "2026-11-10T12:00:00Z",
  updated_at: "2026-11-10T12:00:00Z",
  ...over,
});

function mount(opts: { held: boolean; drafts?: ContentPost[]; posted?: ContentPost[]; language?: "en" | "es"; path?: string; one?: ContentPost }) {
  if (opts.held) {
    saveDevice(chooseBusiness(addBusiness(EMPTY_DEVICE, { id: "b1", name: "Test Co", industry: "ind", token: TOKEN }), "b1", ""));
  }
  const api = {
    listIdeas: vi.fn().mockResolvedValue([]),
    listNetworks: vi.fn().mockResolvedValue(NETWORKS),
    listPosts: vi.fn(async (status?: string) => (status === "draft" ? opts.drafts ?? [] : opts.posted ?? [])),
    getPost: vi.fn().mockResolvedValue(opts.one),
    listCaptures: vi.fn().mockResolvedValue([]),
  };
  const deviceApi = { checkToken: vi.fn(), listDemoBusinesses: vi.fn().mockResolvedValue([]) };
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <BusinessProvider defaultId="b1" api={deviceApi}>
        <ApiProvider api={api as unknown as Api}>
          <StaticAppSetup value={SETUP}>
            <LocaleProvider defaultLanguage={opts.language ?? "en"}>
              <MemoryRouter initialEntries={[opts.path ?? "/ideas"]}>
                <App />
              </MemoryRouter>
            </LocaleProvider>
          </StaticAppSetup>
        </ApiProvider>
      </BusinessProvider>
    </QueryClientProvider>,
  );
  return api;
}

describe("the Drafts section", () => {
  it.each([
    ["en", en, true],
    ["en", en, false],
    ["es", es, true],
    ["es", es, false],
  ] as const)("lists the drafts (%s, token: %s) with network, snippet and a link, newest first, above Posted", async (language, strings, held) => {
    const long = "y".repeat(150);
    const drafts = [
      post("old", { updated_at: "2026-11-10T08:00:00Z" }),
      post("new", { updated_at: "2026-11-12T08:00:00Z", caption: long }),
    ];
    const posted = [post("done", { status: "posted", posted_at: "2026-11-11T08:00:00Z", posted_url: "https://x.com/a/status/1" })];
    const api = mount({ held, drafts, posted, language });
    const heading = await screen.findByRole("heading", { name: strings.publish.draftsTitle });
    expect(api.listPosts).toHaveBeenCalledWith("draft");
    const section = heading.closest("section") as HTMLElement;
    const cards = within(section).getAllByRole("listitem");
    expect(cards).toHaveLength(2);
    // Newest first.
    expect(within(cards[0]).getByRole("link", { name: strings.publish.openPost })).toHaveAttribute("href", "/posts/new");
    expect(within(cards[1]).getByRole("link", { name: strings.publish.openPost })).toHaveAttribute("href", "/posts/old");
    expect(within(cards[0]).getByText("X")).toBeInTheDocument();
    expect(within(cards[0]).getByText(`${"y".repeat(99)}…`, { exact: false })).toBeInTheDocument();
    expect(within(cards[0]).queryByText(long)).toBeNull();
    // Above the posted list.
    const posts = await screen.findByRole("heading", { name: strings.publish.boardTitle });
    expect(heading.compareDocumentPosition(posts) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    // The drafts are not in the posted list.
    expect(within(posts.closest("section") as HTMLElement).getAllByRole("listitem")).toHaveLength(1);
  });

  it("shows at most 10", async () => {
    const drafts = Array.from({ length: 13 }, (_, i) => post(`p${i}`, { updated_at: `2026-11-${String(10 + i).padStart(2, "0")}T08:00:00Z` }));
    mount({ held: true, drafts });
    const section = (await screen.findByRole("heading", { name: en.publish.draftsTitle })).closest("section") as HTMLElement;
    expect(within(section).getAllByRole("listitem")).toHaveLength(10);
    // The newest ten: p3 to p12 (p0 to p2 are the oldest).
    const hrefs = within(section).getAllByRole("link", { name: en.publish.openPost }).map((a) => a.getAttribute("href"));
    expect(hrefs[0]).toBe("/posts/p12");
    expect(hrefs).not.toContain("/posts/p2");
  });

  it("is hidden when there are none, with a token and in view-only mode", async () => {
    for (const held of [true, false]) {
      cleanup();
      localStorage.clear();
      const api = mount({ held, drafts: [] });
      await screen.findByRole("heading", { name: en.ideas.title });
      await vi.waitFor(() => expect(api.listPosts).toHaveBeenCalledWith("draft"));
      expect(screen.queryByRole("heading", { name: en.publish.draftsTitle })).toBeNull();
    }
  });
});

describe("a draft in view-only mode is read-only", () => {
  it("shows the text but disables Edit and Approve, and does not offer to publish an approved post", async () => {
    mount({ held: false, path: "/posts/p1", one: post("p1") });
    expect(await screen.findByText("Text of p1")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: en.post.edit })).toBeDisabled();
    expect(screen.getByRole("button", { name: en.post.approve })).toBeDisabled();
    expect(screen.getByText(/^View only\./)).toBeInTheDocument(); // the existing line says why
    cleanup();
    localStorage.clear();
    mount({ held: false, path: "/posts/p2", one: post("p2", { status: "approved" }) });
    expect(await screen.findByText("Text of p2")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: en.post.edit })).not.toBeNull();
    expect(screen.getByRole("button", { name: en.post.edit })).toBeDisabled();
    expect(screen.queryByText(en.publish.confirmPosted)).toBeNull();
    expect(screen.queryByRole("button", { name: en.publish.confirmPosted })).toBeNull();
  });

  it("with a token the same draft can be edited and approved", async () => {
    mount({ held: true, path: "/posts/p1", one: post("p1") });
    expect(await screen.findByText("Text of p1")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: en.post.edit })).toBeEnabled();
    expect(screen.getByRole("button", { name: en.post.approve })).toBeEnabled();
  });
});
