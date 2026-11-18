// Feature: skeleton-theme, Requirement 6 ("Bury" replaces "Reject", with the owner's guard) and Requirement 3.2 (one primary per card)
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiProvider } from "./api/ApiContext";
import type { Api } from "./api/client";
import type { AppSetup, Idea, Network } from "./api/types";
import { StaticAppSetup } from "./AppSetup";
import { en, es, LocaleProvider } from "./i18n";
import { IdeaBoard } from "./screens/IdeaBoard";

beforeEach(() => localStorage.clear());
afterEach(cleanup);

const NOW = "2026-11-10T12:00:00Z";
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
const idea = (id: string, title: string): Idea => ({
  id,
  business_id: "b1",
  status: "new",
  title,
  summary: "A summary.",
  captures: [],
  created_at: NOW,
  updated_at: NOW,
});
const IDEAS = [idea("idea-1", "Quarterly taxes"), idea("idea-2", "Receipts")];

function renderBoard(language: "en" | "es" = "en") {
  const rejectIdea = vi.fn().mockResolvedValue({ ...IDEAS[0], status: "rejected" });
  const api = {
    listIdeas: vi.fn().mockResolvedValue(IDEAS),
    listNetworks: vi.fn().mockResolvedValue(NETWORKS),
    listPosts: vi.fn().mockResolvedValue([]),
    rejectIdea,
  } as unknown as Api;
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <ApiProvider api={api}>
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
  return { rejectIdea };
}

const firstCard = async () => (await screen.findByText("Quarterly taxes")).closest("li") as HTMLElement;

describe("burying an idea", () => {
  it.each([
    ["en", en],
    ["es", es],
  ] as const)("is called Bury in %s and asks first", async (language, t) => {
    expect(t.ideas.bury).toBe(language === "en" ? "Bury" : "Enterrar");
    const { rejectIdea } = renderBoard(language);
    const card = await firstCard();
    fireEvent.click(within(card).getByRole("button", { name: t.ideas.bury }));
    expect(rejectIdea).not.toHaveBeenCalled();
    const group = within(card).getByRole("group", { name: t.ideas.buryQuestion });
    expect(within(group).getByRole("button", { name: t.ideas.keep })).toHaveFocus();
  });

  it("keeps the idea on Keep and on Escape, with nothing sent", async () => {
    const { rejectIdea } = renderBoard();
    const card = await firstCard();
    const bury = () => within(card).getByRole("button", { name: en.ideas.bury });
    fireEvent.click(bury());
    fireEvent.click(within(card).getByRole("button", { name: en.ideas.keep }));
    expect(within(card).queryByRole("group")).toBeNull();
    await waitFor(() => expect(bury()).toHaveFocus());
    fireEvent.click(bury());
    fireEvent.keyDown(within(card).getByRole("group"), { key: "Escape" });
    expect(within(card).queryByRole("group")).toBeNull();
    expect(rejectIdea).not.toHaveBeenCalled();
  });

  it("calls the existing reject route once on the second Bury", async () => {
    const { rejectIdea } = renderBoard();
    const card = await firstCard();
    fireEvent.click(within(card).getByRole("button", { name: en.ideas.bury }));
    fireEvent.click(within(within(card).getByRole("group")).getByRole("button", { name: en.ideas.bury }));
    await waitFor(() => expect(rejectIdea).toHaveBeenCalledTimes(1));
    expect(rejectIdea).toHaveBeenCalledWith("idea-1");
  });

  it("leaves no owner-facing Reject or Rechazar in the tables", () => {
    const values = (table: object): string[] =>
      Object.values(table).flatMap((v) => (typeof v === "object" && v !== null ? values(v) : typeof v === "string" ? [v] : []));
    for (const value of [...values(en), ...values(es)]) expect(value).not.toMatch(/reject|rechaz/i);
  });
});

describe("each idea card", () => {
  it("has exactly one primary button, and none while it asks", async () => {
    renderBoard();
    const card = await firstCard();
    await waitFor(() => expect(within(card).getByRole("button", { name: en.ideas.generate })).toBeEnabled());
    for (const li of screen.getAllByRole("listitem")) expect(li.querySelectorAll(".primary")).toHaveLength(1);
    expect(within(card).getByRole("button", { name: en.ideas.generate })).toHaveClass("primary");
    fireEvent.click(within(card).getByRole("button", { name: en.ideas.bury }));
    expect(card.querySelectorAll(".primary")).toHaveLength(0);
  });
});
