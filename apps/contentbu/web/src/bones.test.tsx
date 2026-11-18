// Feature: skeleton-theme, Requirement 5 (bones are sources in the post view)
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, within } from "@testing-library/react";
import fc from "fast-check";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiProvider } from "./api/ApiContext";
import type { Api } from "./api/client";
import type { Capture, Claim, ContentPost } from "./api/types";
import { boneOf } from "./bones";
import { en } from "./i18n";
import { PostView } from "./screens/PostView";

afterEach(cleanup);

const NOW = "2026-11-10T12:00:00Z";

describe("boneOf", () => {
  it("is broken exactly when the claim's capture has no source (property)", () => {
    const source = fc.option(
      fc.record(
        {
          id: fc.string(),
          source_type: fc.constantFrom("manual", "mcp", "extension"),
          source_url: fc.option(fc.constantFrom("https://example.test/a", "javascript:alert(1)", "", "ftp://x"), { nil: undefined }),
          verified: fc.option(fc.boolean(), { nil: undefined }),
        },
        { requiredKeys: ["id", "source_type"] },
      ),
      { nil: null },
    );
    fc.assert(
      fc.property(fc.oneof(source, fc.constant(undefined)), (src) => {
        const claim = { source: src } as Pick<Claim, "source">;
        return boneOf(claim) === (src?.verified === false ? "broken" : "bone");
      }),
      { numRuns: 300 },
    );
  });
});

const capture = (over: Partial<Capture> & { id: string }): Capture => ({
  business_id: "b1",
  source_type: "mcp",
  content: "A research note about taxes",
  classification: "business_relevant",
  created_at: NOW,
  ...over,
});
const claim = (id: string, text: string, src: Claim["source"]): Claim => ({ id, text, source_capture_id: src?.id ?? "c-none", source: src });

const CLAIMS: Claim[] = [
  claim("k1", "Estimated taxes are paid four times a year.", {
    id: "c1", source_type: "mcp", source_url: "https://www.irs.gov/estimated", source_title: "IRS: Estimated taxes", verified: true,
  }),
  claim("k2", "Keep records for three years.", { id: "c2", source_type: "manual", verified: true }),
  claim("k3", "Most owners save 20%.", { id: "c3", source_type: "manual", verified: false }),
];
const POST: ContentPost = {
  id: "p1", business_id: "b1", idea_id: "i1", post_text: "Text.", texts: { en: "Text." }, caption: "Text.", network: "x", status: "draft",
  deterministic_compliant: true, non_compliance_reason: null, failed_checks: [], claims: CLAIMS, advisory_flags: [], created_at: NOW, updated_at: NOW,
};

function renderPost(dropped: unknown[] = []) {
  const api = {
    getPost: vi.fn().mockResolvedValue(POST),
    listCaptures: vi.fn().mockResolvedValue([capture({ id: "c1" }), capture({ id: "c2" }), capture({ id: "c3", verified: false })]),
    listNetworks: vi.fn().mockResolvedValue([]),
  } as unknown as Api;
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <ApiProvider api={api}>
        <MemoryRouter initialEntries={[{ pathname: "/posts/p1", state: { droppedClaims: dropped } }]}>
          <Routes>
            <Route path="/posts/:postId" element={<PostView />} />
          </Routes>
        </MemoryRouter>
      </ApiProvider>
    </QueryClientProvider>,
  );
}

const item = async (text: string) => (await screen.findByText(text)).closest("li") as HTMLElement;

describe("the claims and their sources", () => {
  it("put a whole bone inside the existing source link, with one link per source", async () => {
    renderPost();
    const li = await item(CLAIMS[0].text);
    const links = within(li).getAllByRole("link");
    expect(links).toHaveLength(1);
    expect(links[0]).toHaveAttribute("href", "https://www.irs.gov/estimated");
    expect(links[0]).toHaveAccessibleName("IRS: Estimated taxes");
    const bone = links[0].querySelector("svg.bone-mark");
    expect(bone).not.toBeNull();
    expect(bone).not.toHaveClass("broken");
    expect(bone).toHaveAttribute("aria-hidden", "true");
  });

  it("put a whole bone, not a link, before a capture with no link", async () => {
    renderPost();
    const li = await item(CLAIMS[1].text);
    expect(within(li).queryByRole("link")).toBeNull();
    expect(li.querySelectorAll("svg.bone-mark:not(.broken)")).toHaveLength(1);
  });

  it("show a broken bone, with the existing note, for a capture with no source", async () => {
    renderPost();
    const li = await item(CLAIMS[2].text);
    expect(li.querySelectorAll("svg.bone-mark.broken")).toHaveLength(1);
    expect(li.querySelectorAll("svg.bone-mark:not(.broken)")).toHaveLength(0);
    expect(within(li).getByText(en.post.unverifiedNote)).toBeInTheDocument();
  });

  it("show a broken bone before the reason of each dropped claim", async () => {
    renderPost([
      { text: "Invented fact.", source_capture_id: "zz", reason: "x", code: "unresolved_source" },
      { text: "A search.", source_capture_id: "yy", reason: "x", code: "search_query" },
    ]);
    for (const [text, reason] of [["Invented fact.", en.post.droppedUnresolved], ["A search.", en.post.droppedSearchQuery]]) {
      const li = await item(text);
      const line = within(li).getByText(reason);
      expect(line.querySelector("svg.bone-mark.broken")).not.toBeNull();
    }
  });
});
