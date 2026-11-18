// Feature: skeleton-theme, Requirement 3.2 and 3.3 (one primary button per state)
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiProvider } from "./api/ApiContext";
import type { Api } from "./api/client";
import type { ContentPost, PostStatus } from "./api/types";
import { StaticAppSetup, TEXT_ONLY_SETUP } from "./AppSetup";
import { en, LocaleProvider } from "./i18n";
import { NoBusiness } from "./screens/NoBusiness";
import { PostView } from "./screens/PostView";
import { Settings } from "./screens/Settings";
import { SubmitCapture } from "./screens/SubmitCapture";

afterEach(() => {
  cleanup();
  Reflect.deleteProperty(navigator, "clipboard");
});

const NOW = "2026-11-10T12:00:00Z";
const post = (status: PostStatus): ContentPost => ({
  id: "p1", business_id: "b1", idea_id: "i1", post_text: "Hello.", texts: { en: "Hello." }, caption: "Hello.", network: "x", status,
  deterministic_compliant: true, non_compliance_reason: null, failed_checks: [], claims: [], advisory_flags: [],
  posted_at: status === "posted" ? NOW : null, created_at: NOW, updated_at: NOW,
});
const NETWORKS = [{ slug: "x", display_name: "X", max_length: 280, open_url: "https://x.test/intent/tweet", text_param: "text", post_domains: ["x.test"] }];

function wrap(ui: ReactNode, api: Partial<Api> = {}, path = "/") {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <ApiProvider api={api as Api}>
        <StaticAppSetup value={{ ...TEXT_ONLY_SETUP, networks: [] }}>
          <LocaleProvider defaultLanguage="en">
            <MemoryRouter initialEntries={[path]}>{ui}</MemoryRouter>
          </LocaleProvider>
        </StaticAppSetup>
      </ApiProvider>
    </QueryClientProvider>,
  );
}
const primaries = () => [...document.querySelectorAll(".primary")].map((b) => b.textContent);

function renderPost(status: PostStatus) {
  Object.defineProperty(navigator, "clipboard", { value: { writeText: vi.fn().mockResolvedValue(undefined) }, configurable: true });
  return wrap(
    <Routes>
      <Route path="/posts/:postId" element={<PostView />} />
    </Routes>,
    { getPost: vi.fn().mockResolvedValue(post(status)), listCaptures: vi.fn().mockResolvedValue([]), listNetworks: vi.fn().mockResolvedValue(NETWORKS) },
    "/posts/p1",
  );
}

describe("one primary per state", () => {
  it("draft: Approve", async () => {
    renderPost("draft");
    await screen.findByRole("button", { name: en.post.approve });
    expect(primaries()).toEqual([en.post.approve]);
  });

  it("draft while a text is edited: Save, and Approve steps back", async () => {
    renderPost("draft");
    fireEvent.click(await screen.findByRole("button", { name: en.post.edit }));
    expect(primaries()).toEqual([en.post.saveEdit]);
  });

  it("approved: Copy caption", async () => {
    renderPost("approved");
    await screen.findByRole("link", { name: "Open X" });
    expect(primaries()).toEqual([en.publish.copy]);
  });

  it("approved, marking as posted: Confirm, and Copy caption steps back", async () => {
    renderPost("approved");
    fireEvent.click(await screen.findByRole("button", { name: en.post.markPosted }));
    expect(primaries()).toEqual([en.publish.confirmPosted]);
  });

  it("posted: none", async () => {
    renderPost("posted");
    await screen.findByText(en.post.status.posted);
    expect(primaries()).toEqual([]);
  });

  it("Settings: Add business", () => {
    wrap(<Settings />);
    expect(primaries()).toEqual([en.businesses.add]);
  });

  it("no business: Add business", () => {
    wrap(<NoBusiness />);
    expect(primaries()).toEqual([en.businesses.add]);
  });

  it("text capture: Submit", async () => {
    wrap(<SubmitCapture />, { getProfile: vi.fn().mockResolvedValue({ name: "x", default_languages: ["en"] }) });
    await waitFor(() => expect(primaries()).toHaveLength(1));
  });
});
