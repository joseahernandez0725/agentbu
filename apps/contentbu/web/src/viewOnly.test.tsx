// Design fixes before the submission: a view-only visitor lands on the Idea board and sees Generate post and Bury disabled.
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, within } from "@testing-library/react";
import { MemoryRouter, useLocation } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiProvider } from "./api/ApiContext";
import type { Api } from "./api/client";
import type { AppSetup, Idea, Network } from "./api/types";
import { App } from "./App";
import { StaticAppSetup } from "./AppSetup";
import { BusinessProvider } from "./BusinessProvider";
import { addBusiness, chooseBusiness, EMPTY_DEVICE, saveDevice } from "./devices";
import { en, es, LocaleProvider } from "./i18n";

beforeEach(() => {
  localStorage.clear();
});
afterEach(cleanup);

const TOKEN = ["cbt", "a".repeat(8), "b".repeat(12)].join("_"); // built at run time, not a real token
const NOW = "2026-11-10T12:00:00Z";
const SETUP: AppSetup = {
  business_name: "Test Co",
  industry: "",
  capture_inputs: ["photo"],
  languages: ["en"],
  default_languages: ["en"],
  owner_language: "en",
  networks: [],
};
const NETWORKS: Network[] = [
  { slug: "x", display_name: "X", max_length: 280, open_url: "https://x.com/intent/tweet", text_param: "text", post_domains: ["x.com"] },
];
const IDEA: Idea = {
  id: "idea-1",
  business_id: "b1",
  status: "new",
  title: "Quarterly taxes",
  summary: "A summary.",
  captures: [],
  created_at: NOW,
  updated_at: NOW,
};

/** The device holds a token for "held" (or for nothing); the current business is "held" or the default one without a token. */
function mount(opts: { held: boolean; ideas: Idea[]; language?: "en" | "es"; path?: string }) {
  if (opts.held) {
    saveDevice(chooseBusiness(addBusiness(EMPTY_DEVICE, { id: "b1", name: "Test Co", industry: "ind", token: TOKEN }), "b1", ""));
  }
  const api = {
    listIdeas: vi.fn().mockResolvedValue(opts.ideas),
    listNetworks: vi.fn().mockResolvedValue(NETWORKS),
    listPosts: vi.fn().mockResolvedValue([]),
    generatePost: vi.fn(),
    rejectIdea: vi.fn(),
  };
  const deviceApi = { checkToken: vi.fn(), listDemoBusinesses: vi.fn().mockResolvedValue([]) };
  let pathname = "";
  function Probe() {
    pathname = useLocation().pathname;
    return null;
  }
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <BusinessProvider defaultId="b1" api={deviceApi}>
        <ApiProvider api={api as unknown as Api}>
          <StaticAppSetup value={SETUP}>
            <LocaleProvider defaultLanguage={opts.language ?? "en"}>
              <MemoryRouter initialEntries={[opts.path ?? "/"]}>
                <App />
                <Probe />
              </MemoryRouter>
            </LocaleProvider>
          </StaticAppSetup>
        </ApiProvider>
      </BusinessProvider>
    </QueryClientProvider>,
  );
  return { api, path: () => pathname };
}

describe("the landing of a view-only visitor", () => {
  it("goes to the Idea board, not the photo upload", async () => {
    const h = mount({ held: false, ideas: [IDEA] });
    expect(await screen.findByRole("heading", { name: en.ideas.title })).toBeInTheDocument();
    expect(h.path()).toBe("/ideas");
  });

  it("with a token still opens the first capture screen of the industry", async () => {
    const h = mount({ held: true, ideas: [IDEA] });
    await screen.findByRole("heading", { name: /photo/i });
    expect(h.path()).toBe("/capture/photo");
  });
});

describe("the Idea board in view-only mode", () => {
  it.each([
    ["en", en],
    ["es", es],
  ] as const)("shows %s Generate post and Bury disabled, with one line saying why", async (language, strings) => {
    mount({ held: false, ideas: [IDEA], path: "/ideas", language });
    const card = (await screen.findByText("Quarterly taxes")).closest("li") as HTMLElement;
    const generate = within(card).getByRole("button", { name: strings.ideas.generate });
    const bury = within(card).getByRole("button", { name: strings.ideas.bury });
    expect(generate).toBeDisabled();
    expect(bury).toBeDisabled();
    const note = screen.getAllByText(strings.ideas.viewOnlyActions);
    expect(note).toHaveLength(1);
    expect(generate).toHaveAccessibleDescription(strings.ideas.viewOnlyActions);
    expect(bury).toHaveAccessibleDescription(strings.ideas.viewOnlyActions);
  });

  it("never calls the server when the disabled button is clicked", async () => {
    const h = mount({ held: false, ideas: [IDEA], path: "/ideas" });
    const generate = await screen.findByRole("button", { name: en.ideas.generate });
    generate.click();
    expect(h.api.generatePost).not.toHaveBeenCalled();
  });

  it.each([
    ["en", en],
    ["es", es],
  ] as const)("says %s there are no ideas to show, and does not ask for a capture", async (language, strings) => {
    mount({ held: false, ideas: [], path: "/ideas", language });
    expect(await screen.findByText(strings.ideas.emptyViewOnly)).toBeInTheDocument();
    expect(screen.queryByText(new RegExp(strings.ideas.emptyLink))).toBeNull();
    expect(screen.queryByRole("link", { name: strings.ideas.emptyLink })).toBeNull();
  });

  it("with a token nothing changes: actions are active, no view-only line, the empty board invites a capture", async () => {
    mount({ held: true, ideas: [IDEA], path: "/ideas" });
    const generate = await screen.findByRole("button", { name: en.ideas.generate });
    await screen.findByRole("option", { name: "X" });
    expect(generate).toBeEnabled();
    expect(screen.getByRole("button", { name: en.ideas.bury })).toBeEnabled();
    expect(screen.queryByText(en.ideas.viewOnlyActions)).toBeNull();
    cleanup();
    localStorage.clear();
    mount({ held: true, ideas: [], path: "/ideas" });
    expect(await screen.findByRole("link", { name: en.ideas.emptyLink })).toBeInTheDocument();
    expect(screen.queryByText(en.ideas.emptyViewOnly)).toBeNull();
  });
});
