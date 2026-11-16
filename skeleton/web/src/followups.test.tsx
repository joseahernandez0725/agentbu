import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import fc from "fast-check";
import type { ReactNode } from "react";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiProvider } from "./api/ApiContext";
import { ApiError, type Api } from "./api/client";
import { en } from "./i18n";
import type { ContentPost, FailedCheck, Idea, Network } from "./api/types";
import { describeFailedChecks, GENERIC_NON_COMPLIANCE } from "./failedChecks";
import { IdeaBoard } from "./screens/IdeaBoard";
import { PostView } from "./screens/PostView";

afterEach(cleanup);

const UUID_RE = /[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/i;

function renderWith(api: Partial<Api>, ui: ReactNode, path = "/") {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <ApiProvider api={api as Api}>
        <MemoryRouter initialEntries={[path]}>{ui}</MemoryRouter>
      </ApiProvider>
    </QueryClientProvider>,
  );
}

const NOW = "2026-11-10T12:00:00Z";

function post(over: Partial<ContentPost> = {}): ContentPost {
  return {
    id: "11111111-1111-4111-8111-111111111111",
    business_id: "22222222-2222-4222-8222-222222222222",
    idea_id: "33333333-3333-4333-8333-333333333333",
    post_text: "Pay 40 now.",
    caption: "Pay 40 now.",
    network: "linkedin",
    status: "draft",
    deterministic_compliant: true,
    non_compliance_reason: null,
    failed_checks: [],
    claims: [],
    advisory_flags: [],
    created_at: NOW,
    updated_at: NOW,
    ...over,
  };
}

function renderPost(p: ContentPost) {
  const api: Partial<Api> = {
    getPost: vi.fn().mockResolvedValue(p),
    listCaptures: vi.fn().mockResolvedValue([]),
  };
  return renderWith(
    api,
    <Routes>
      <Route path="/posts/:postId" element={<PostView />} />
    </Routes>,
    `/posts/${p.id}`,
  );
}

describe("describeFailedChecks", () => {
  it("explains uncovered numbers in plain language", () => {
    expect(
      describeFailedChecks([{ check: "number_coverage", reason: "", data: { numbers: ["40"] } }]),
    ).toEqual(["These numbers have no source: 40. Edit the post to remove them or add the source."]);
  });

  it("lists numbers as written ($1,000, 2.5, 15%) and ignores other strings", () => {
    const [message] = describeFailedChecks([
      {
        check: "number_coverage",
        reason: "",
        data: { numbers: ["$1,000", "2.5", "15%", "abc", "1,"], unverified_numbers: ["$1,000"] },
      },
    ]);
    expect(message).toContain("These numbers have no source: $1,000, 2.5, 15%.");
    expect(message).toContain("only from a capture with no source: $1,000.");
    expect(message).not.toContain("abc");
  });

  it("explains a length overrun with the network name", () => {
    const [message] = describeFailedChecks([
      {
        check: "length_limit",
        reason: "",
        data: { length: 312, max_length: 280, network: "LinkedIn" },
      },
    ]);
    expect(message).toBe("This post is 312 characters and LinkedIn allows 280. Shorten it by 32.");
  });

  it("falls back to a generic sentence for unknown checks and for no structured checks", () => {
    expect(describeFailedChecks([{ check: "brand_new_rule", reason: "x", data: {} }])).toEqual([
      GENERIC_NON_COMPLIANCE,
    ]);
    expect(describeFailedChecks([])).toEqual([GENERIC_NON_COMPLIANCE]);
  });

  // Property 11: owner-facing messages never expose internal identifiers.
  it("names every number and never shows a slug or a UUID (property)", () => {
    const slug = fc.stringMatching(/^[a-z]+(_[a-z]+)+$/);
    const digits = fc.stringMatching(/^[0-9]{1,6}$/);
    const check: fc.Arbitrary<FailedCheck> = fc.oneof(
      fc.record({
        check: fc.constant("number_coverage"),
        reason: fc.string(),
        data: fc.record({ numbers: fc.array(digits, { minLength: 1, maxLength: 6 }) }),
      }),
      fc.record({
        check: fc.constant("length_limit"),
        reason: fc.string(),
        data: fc.record({
          length: fc.integer({ min: 281, max: 9000 }),
          max_length: fc.integer({ min: 1, max: 280 }),
          network: fc.constantFrom("X", "LinkedIn", "Instagram"),
        }),
      }),
      fc.record({
        check: slug,
        reason: fc.uuid(),
        data: fc.record({ id: fc.uuid(), note: fc.string() }),
      }),
    );
    fc.assert(
      fc.property(fc.array(check, { maxLength: 6 }), (checks) => {
        const text = describeFailedChecks(checks).join(" ");
        for (const c of checks) {
          expect(text).not.toContain(c.check);
          if (c.check === "number_coverage") {
            for (const n of c.data.numbers as string[]) expect(text).toContain(n);
          }
        }
        expect(text).not.toMatch(UUID_RE);
        expect(text.length).toBeGreaterThan(0);
      }),
      { numRuns: 200 },
    );
  });
});

describe("Post View approve gate", () => {
  it("disables Approve and explains why when the post is not compliant", async () => {
    renderPost(
      post({
        deterministic_compliant: false,
        non_compliance_reason: "number_coverage: Numbers not covered by a claim: 40",
        failed_checks: [
          { check: "number_coverage", reason: "Numbers not covered by a claim: 40", data: { numbers: ["40"] } },
        ],
      }),
    );
    const approve = await screen.findByRole("button", { name: "Approve" });
    expect(approve).toBeDisabled();
    const message = screen.getByText(
      "These numbers have no source: 40. Edit the post to remove them or add the source.",
    );
    expect(message).toBeInTheDocument();
    expect(approve).toHaveAccessibleDescription(/These numbers have no source: 40/);
    expect(document.body.textContent).not.toContain("number_coverage");
    expect(document.body.textContent).not.toMatch(UUID_RE);
  });

  it("keeps Approve enabled for a compliant post", async () => {
    renderPost(post());
    expect(await screen.findByRole("button", { name: "Approve" })).toBeEnabled();
  });

  it("disables Approve for any non-compliant post and shows no slug or id (property)", async () => {
    const slug = fc.stringMatching(/^[a-z]+(_[a-z]+)+$/);
    await fc.assert(
      fc.asyncProperty(
        fc.array(
          fc.record({ check: slug, reason: fc.string(), data: fc.constant({}) }),
          { maxLength: 3 },
        ),
        async (failed_checks) => {
          cleanup();
          renderPost(post({ deterministic_compliant: false, failed_checks }));
          const approve = await screen.findByRole("button", { name: "Approve" });
          expect(approve).toBeDisabled();
          for (const c of failed_checks) expect(document.body.textContent).not.toContain(c.check);
          expect(document.body.textContent).not.toMatch(UUID_RE);
        },
      ),
      { numRuns: 15 },
    );
  });
});

function idea(over: Partial<Idea> = {}): Idea {
  return {
    id: "44444444-4444-4444-8444-444444444444",
    business_id: "22222222-2222-4222-8222-222222222222",
    status: "new",
    title: "Quarterly taxes explained",
    summary: "Why the June date matters for freelancers.",
    captures: [],
    created_at: NOW,
    updated_at: NOW,
    ...over,
  };
}

const NETWORKS: Network[] = [
  { slug: "mastodon", display_name: "Mastodon", max_length: 500, open_url: "", text_param: "", post_domains: [] },
  { slug: "bluesky", display_name: "Bluesky", max_length: 300, open_url: "", text_param: "", post_domains: [] },
];

function renderBoard(api: Partial<Api>) {
  return renderWith(api, <IdeaBoard />);
}

describe("Idea Board", () => {
  it("shows title as heading, summary, and takes networks from the API", async () => {
    const api: Partial<Api> = {
      listIdeas: vi.fn().mockResolvedValue([idea()]),
      listNetworks: vi.fn().mockResolvedValue(NETWORKS),
      listPosts: vi.fn().mockResolvedValue([]),
    };
    renderBoard(api);
    expect(
      await screen.findByRole("heading", { level: 3, name: "Quarterly taxes explained" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Why the June date matters for freelancers.")).toBeInTheDocument();
    const options = await screen.findAllByRole("option");
    expect(options.map((o) => o.textContent)).toEqual(["Mastodon", "Bluesky"]);
    expect(api.listNetworks).toHaveBeenCalledTimes(1);
  });

  it("generates with the network the owner picked", async () => {
    const generatePost = vi.fn().mockResolvedValue(post({ network: "bluesky" }));
    const api: Partial<Api> = {
      listIdeas: vi.fn().mockResolvedValue([idea()]),
      listNetworks: vi.fn().mockResolvedValue(NETWORKS),
      listPosts: vi.fn().mockResolvedValue([]),
      getPost: vi.fn().mockResolvedValue(post()),
      generatePost,
    };
    renderBoard(api);
    const select = await screen.findByRole("combobox");
    await waitFor(() => expect(screen.getByRole("button", { name: "Generate post" })).toBeEnabled());
    fireEvent.change(select, { target: { value: "bluesky" } });
    fireEvent.click(screen.getByRole("button", { name: "Generate post" }));
    await waitFor(() => expect(generatePost).toHaveBeenCalledWith(idea().id, "bluesky"));
  });

  it("defaults to the first network of the style pack", async () => {
    const generatePost = vi.fn().mockResolvedValue(post());
    const api: Partial<Api> = {
      listIdeas: vi.fn().mockResolvedValue([idea()]),
      listNetworks: vi.fn().mockResolvedValue(NETWORKS),
      listPosts: vi.fn().mockResolvedValue([]),
      getPost: vi.fn().mockResolvedValue(post()),
      generatePost,
    };
    renderBoard(api);
    await waitFor(() => expect(screen.getByRole("button", { name: "Generate post" })).toBeEnabled());
    fireEvent.click(screen.getByRole("button", { name: "Generate post" }));
    await waitFor(() => expect(generatePost).toHaveBeenCalledWith(idea().id, "mastodon"));
  });

  it("disables Generate and offers a retry when the networks fail to load", async () => {
    const listNetworks = vi
      .fn()
      .mockRejectedValueOnce(new ApiError(0, "network"))
      .mockResolvedValue(NETWORKS);
    const api: Partial<Api> = {
      listIdeas: vi.fn().mockResolvedValue([idea()]),
      listNetworks,
      listPosts: vi.fn().mockResolvedValue([]),
    };
    renderBoard(api);
    expect(await screen.findByText(en.errors.network)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Generate post" })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "Generate post" })).toBeEnabled());
  });

  it("omits the summary paragraph when the summary is empty", async () => {
    const api: Partial<Api> = {
      listIdeas: vi.fn().mockResolvedValue([idea({ summary: "" })]),
      listNetworks: vi.fn().mockResolvedValue(NETWORKS),
      listPosts: vi.fn().mockResolvedValue([]),
    };
    renderBoard(api);
    await screen.findByRole("heading", { level: 3 });
    expect(document.querySelector(".idea-summary")).toBeNull();
  });
});
