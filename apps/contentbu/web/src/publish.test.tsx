import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import fc from "fast-check";
import type { ReactNode } from "react";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiProvider } from "./api/ApiContext";
import { ApiError, type Api } from "./api/client";
import type { ContentPost, Network, PostStatus } from "./api/types";
import { LocaleProvider } from "./i18n";
import { IdeaBoard } from "./screens/IdeaBoard";
import { PostView } from "./screens/PostView";

afterEach(() => {
  cleanup();
  for (const key of ["clipboard", "share", "canShare"]) Reflect.deleteProperty(navigator, key);
  vi.unstubAllGlobals();
});

const NOW = "2026-11-10T12:00:00Z";
const ID = "11111111-1111-4111-8111-111111111111";
const X: Network = { slug: "x", display_name: "X", max_length: 280, open_url: "https://x.test/intent/tweet", text_param: "text", post_domains: ["x.test", "twitter.test"] };
const PASTE: Network = { slug: "paste", display_name: "Paste Net", max_length: 3000, open_url: "https://paste.test/feed/", text_param: "", post_domains: ["paste.test"] };
const NO_LINK: Network = { slug: "nolink", display_name: "No Link", max_length: 3000, open_url: "", text_param: "", post_domains: [] };
const NETWORKS = [X, PASTE, NO_LINK];

function post(over: Partial<ContentPost> = {}): ContentPost {
  return {
    id: ID,
    business_id: "22222222-2222-4222-8222-222222222222",
    idea_id: "33333333-3333-4333-8333-333333333333",
    post_text: "Hello world.",
    texts: { en: "Hello world." },
    caption: "Hello world.",
    network: "x",
    status: "approved",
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

function renderPost(p: ContentPost, api: Partial<Api> = {}, language?: string) {
  const full: Partial<Api> = {
    getPost: vi.fn().mockResolvedValue(p),
    listCaptures: vi.fn().mockResolvedValue([]),
    listNetworks: vi.fn().mockResolvedValue(NETWORKS),
    ...api,
  };
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const ui: ReactNode = (
    <QueryClientProvider client={client}>
      <ApiProvider api={full as Api}>
        <MemoryRouter initialEntries={[`/posts/${p.id}`]}>
          <Routes>
            <Route path="/posts/:postId" element={<PostView />} />
          </Routes>
        </MemoryRouter>
      </ApiProvider>
    </QueryClientProvider>
  );
  return render(language ? <LocaleProvider defaultLanguage={language}>{ui}</LocaleProvider> : ui);
}

function stubClipboard(writeText: (text: string) => Promise<void>) {
  Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
}
function stubShare(share: (data: ShareData) => Promise<void>, canShare = (d?: ShareData) => Array.isArray(d?.files) || d?.text !== undefined) {
  Object.defineProperty(navigator, "share", { value: share, configurable: true });
  Object.defineProperty(navigator, "canShare", { value: canShare, configurable: true });
}
const copyButton = () => screen.findByRole("button", { name: "Copy caption" });

// -- P1 on the rendered screen --------------------------------------------------------------------------------------------
// Feature: publishing, Property P1: only approved posts publish.

describe("P1: the publish actions are on screen only for an approved, compliant post", () => {
  const cases: [PostStatus, boolean][] = [
    ["draft", true], ["draft", false], ["approved", true], ["approved", false], ["posted", true], ["posted", false],
  ];
  it.each(cases)("%s, compliant=%s", async (status, compliant) => {
    stubClipboard(async () => {});
    stubShare(async () => {});
    const failed = compliant ? [] : [{ check: "length_limit", reason: "Too long.", data: {} }];
    renderPost(post({ status, deterministic_compliant: compliant, failed_checks: failed, posted_at: status === "posted" ? NOW : null }));
    await screen.findByText(status);
    const offered = status === "approved" && compliant;
    if (offered) await screen.findByRole("link", { name: "Open X" }); // the networks arrive after the post
    expect(screen.queryByRole("button", { name: "Copy caption" }) !== null).toBe(offered);
    expect(screen.queryByRole("button", { name: "Share" }) !== null).toBe(offered);
    expect(screen.queryByRole("link", { name: "Open X" }) !== null).toBe(offered);
    expect(screen.queryByRole("button", { name: "Mark as posted" }) !== null).toBe(offered);
    // An approved post that fails a check says why it cannot be published.
    expect(screen.queryByText(/doesn't pass a rule check/) !== null).toBe(status === "approved" && !compliant);
  });
});

// -- copy -----------------------------------------------------------------------------------------------------------------

describe("Copy caption", () => {
  it("writes the API's caption to the clipboard and confirms", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    stubClipboard(writeText);
    renderPost(post({ texts: { es: "Hola.", en: "Hello." }, caption: "Hola.\n\nHello." }));
    fireEvent.click(await copyButton());
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Caption copied."));
    expect(writeText).toHaveBeenCalledExactlyOnceWith("Hola.\n\nHello.");
  });

  it("shows the Caption selected when the browser refuses", async () => {
    stubClipboard(() => Promise.reject(new DOMException("no", "NotAllowedError")));
    renderPost(post({ caption: "Copy me by hand." }));
    fireEvent.click(await copyButton());
    const box = (await screen.findByLabelText("Caption")) as HTMLTextAreaElement;
    expect(box.value).toBe("Copy me by hand.");
    expect(box.readOnly).toBe(true);
    expect([box.selectionStart, box.selectionEnd]).toEqual([0, "Copy me by hand.".length]);
    expect(screen.getByText(/didn't let ContentBu copy/)).toBeInTheDocument();
    expect(screen.queryByText("Caption copied.")).toBeNull();
  });

  it("shows the Caption selected when there is no clipboard at all", async () => {
    renderPost(post({ caption: "No clipboard here." }));
    fireEvent.click(await copyButton());
    expect(((await screen.findByLabelText("Caption")) as HTMLTextAreaElement).value).toBe("No clipboard here.");
  });
});

// -- share ----------------------------------------------------------------------------------------------------------------

describe("Share", () => {
  it("is not drawn where the browser cannot share files", async () => {
    renderPost(post());
    await copyButton();
    expect(screen.queryByRole("button", { name: "Share" })).toBeNull();
    expect(screen.queryByText(/Some apps ignore the text/)).toBeNull();
  });

  it("is not drawn where canShare refuses files", async () => {
    stubShare(async () => {}, (d) => !d?.files);
    renderPost(post());
    await copyButton();
    expect(screen.queryByRole("button", { name: "Share" })).toBeNull();
  });

  it("shares the photo and the caption, calling share straight from the tap, once the photo is ready", async () => {
    const share = vi.fn().mockResolvedValue(undefined);
    stubShare(share);
    let release!: (file: File) => void;
    const getPhotoFile = vi.fn().mockReturnValue(new Promise<File>((resolve) => (release = resolve)));
    renderPost(post({ photo_url: "/businesses/b/captures/c/photo", caption: "Photo caption." }), { getPhotoFile });
    const waiting = await screen.findByRole("button", { name: "Preparing the photo…" });
    expect(waiting).toBeDisabled();
    expect(getPhotoFile).toHaveBeenCalledWith("/businesses/b/captures/c/photo");
    const file = new File(["jpeg"], "photo.jpg", { type: "image/jpeg" });
    await act(async () => release(file));
    const button = await screen.findByRole("button", { name: "Share" });
    expect(button).toBeEnabled();
    fireEvent.click(button);
    expect(share).toHaveBeenCalledTimes(1); // synchronously: no await between the tap and navigator.share
    expect(share).toHaveBeenCalledWith({ files: [file], text: "Photo caption." });
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("shares the caption alone for a post without a photo, and never asks for a photo", async () => {
    const share = vi.fn().mockResolvedValue(undefined);
    stubShare(share);
    const getPhotoFile = vi.fn();
    renderPost(post({ caption: "Text only." }), { getPhotoFile });
    fireEvent.click(await screen.findByRole("button", { name: "Share" }));
    expect(share).toHaveBeenCalledWith({ text: "Text only." });
    expect(getPhotoFile).not.toHaveBeenCalled();
  });

  it("says nothing when the owner closes the share sheet, and a plain sentence when sharing fails", async () => {
    const share = vi.fn().mockRejectedValueOnce(new DOMException("cancelled", "AbortError")).mockRejectedValueOnce(new DOMException("x", "DataError"));
    stubShare(share);
    renderPost(post());
    const button = await screen.findByRole("button", { name: "Share" });
    fireEvent.click(button);
    await waitFor(() => expect(share).toHaveBeenCalledTimes(1));
    await act(async () => {});
    expect(screen.queryByRole("alert")).toBeNull();
    fireEvent.click(button);
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't share. Use Copy caption instead.");
    expect(screen.getByRole("button", { name: "Copy caption" })).toBeInTheDocument();
  });

  it("shows the error with Try again, and no Share button, when the photo cannot be loaded", async () => {
    stubShare(async () => {});
    const getPhotoFile = vi.fn().mockRejectedValueOnce(new ApiError(0, "network")).mockResolvedValueOnce(new File(["x"], "photo.jpg"));
    renderPost(post({ photo_url: "/p" }), { getPhotoFile });
    expect(await screen.findByRole("alert")).toHaveTextContent("Can't reach the server");
    expect(screen.queryByRole("button", { name: "Share" })).toBeNull();
    expect(screen.getByRole("button", { name: "Copy caption" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("button", { name: "Share" })).toBeEnabled();
  });

  it("tells the owner that some apps ignore the text", async () => {
    stubShare(async () => {});
    renderPost(post());
    expect(await screen.findByText(/Some apps ignore the text when you share a photo/)).toBeInTheDocument();
  });
});

// -- open the network -------------------------------------------------------------------------------------------------------

describe("Open the network", () => {
  it("puts the caption in the link of a network that takes text, in a new tab", async () => {
    renderPost(post({ caption: "Tips & tricks #1\n\nSegundo?" }));
    const link = await screen.findByRole("link", { name: "Open X" });
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
    const url = new URL(link.getAttribute("href")!);
    expect(`${url.origin}${url.pathname}`).toBe("https://x.test/intent/tweet");
    expect(url.searchParams.get("text")).toBe("Tips & tricks #1\n\nSegundo?");
    expect(screen.getByText("The caption is already in the window. Check it, then post.")).toBeInTheDocument();
  });

  it("copies the caption when the owner opens a network that takes no text, and says to paste it", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    stubClipboard(writeText);
    renderPost(post({ network: "paste", caption: "Paste me." }));
    const link = await screen.findByRole("link", { name: "Open Paste Net" });
    expect(link).toHaveAttribute("href", "https://paste.test/feed/");
    expect(screen.queryByText(/already in the window/)).toBeNull();
    fireEvent.click(link);
    expect(writeText).toHaveBeenCalledExactlyOnceWith("Paste me.");
    expect(await screen.findByText("Caption copied: paste it there.")).toBeInTheDocument();
  });

  it("shows the caption to copy by hand when the paste network is opened and copying is refused", async () => {
    stubClipboard(() => Promise.reject(new Error("no")));
    renderPost(post({ network: "paste", caption: "By hand." }));
    fireEvent.click(await screen.findByRole("link", { name: "Open Paste Net" }));
    expect(((await screen.findByLabelText("Caption")) as HTMLTextAreaElement).value).toBe("By hand.");
  });

  it("draws no link for a network the pack gives no address", async () => {
    renderPost(post({ network: "nolink" }));
    await copyButton();
    expect(screen.queryByRole("link", { name: /^Open/ })).toBeNull();
  });
});

// -- P2 on the rendered screen --------------------------------------------------------------------------------------------
// Feature: publishing, Property P2: the Caption copied is the Caption checked.

describe("P2: copy, share and open hand out the same caption the API sent", () => {
  it("holds for any caption", async () => {
    await fc.assert(
      fc.asyncProperty(fc.oneof(fc.string({ minLength: 1, maxLength: 80, unit: "grapheme" }), fc.constantFrom("a&b=c #x", "l1\nl2", "100% 🚀 ñ")), async (caption) => {
        const writeText = vi.fn().mockResolvedValue(undefined);
        const share = vi.fn().mockResolvedValue(undefined);
        stubClipboard(writeText);
        stubShare(share);
        const { unmount } = renderPost(post({ caption }));
        fireEvent.click(await copyButton());
        fireEvent.click(await screen.findByRole("button", { name: "Share" }));
        const href = (await screen.findByRole("link", { name: "Open X" })).getAttribute("href")!;
        expect(writeText.mock.calls.map((c) => c[0])).toEqual([caption]);
        expect(share.mock.calls.map((c) => c[0].text)).toEqual([caption]);
        expect(new URL(href).searchParams.get("text")).toBe(caption);
        unmount();
        cleanup();
      }),
      { numRuns: 25 },
    );
  });
});

// -- mark as posted ---------------------------------------------------------------------------------------------------------

describe("Mark as posted", () => {
  it("refuses a link that is not on the network's domains before sending anything, and names the domains", async () => {
    const markPosted = vi.fn();
    renderPost(post(), { markPosted });
    fireEvent.click(await screen.findByRole("button", { name: "Mark as posted" }));
    fireEvent.change(screen.getByLabelText("Link to your post (optional)"), { target: { value: "https://evil.example/x.test" } });
    fireEvent.click(screen.getByRole("button", { name: "Confirm: it is posted" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("on x.test or twitter.test");
    expect(markPosted).not.toHaveBeenCalled();
    fireEvent.change(screen.getByLabelText("Link to your post (optional)"), { target: { value: "http://x.test/a" } });
    fireEvent.click(screen.getByRole("button", { name: "Confirm: it is posted" }));
    expect(markPosted).not.toHaveBeenCalled();
  });

  it("sends a valid link, and then shows Posted with the date and the link", async () => {
    const link = "https://x.test/someone/status/1";
    const markPosted = vi.fn().mockResolvedValue(post({ status: "posted", posted_at: "2026-11-12T09:00:00Z", posted_url: link }));
    renderPost(post(), { markPosted });
    fireEvent.click(await screen.findByRole("button", { name: "Mark as posted" }));
    expect(screen.getByText("A link that starts with https:// and is on x.test or twitter.test.")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Link to your post (optional)"), { target: { value: `  ${link} ` } });
    fireEvent.click(screen.getByRole("button", { name: "Confirm: it is posted" }));
    await waitFor(() => expect(markPosted).toHaveBeenCalledExactlyOnceWith(ID, link));
    expect(await screen.findByText("Posted on November 12, 2026")).toBeInTheDocument();
    const seen = screen.getByRole("link", { name: "See the post" });
    expect(seen).toHaveAttribute("href", link);
    expect(seen).toHaveAttribute("rel", "noopener noreferrer");
    expect(screen.queryByRole("button", { name: "Copy caption" })).toBeNull(); // a posted post is no longer offered
  });

  it("marks posted with no link when the field is empty, and Cancel closes the form", async () => {
    const markPosted = vi.fn().mockResolvedValue(post({ status: "posted", posted_at: NOW, posted_url: null }));
    renderPost(post(), { markPosted });
    fireEvent.click(await screen.findByRole("button", { name: "Mark as posted" }));
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.queryByLabelText("Link to your post (optional)")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Mark as posted" }));
    fireEvent.click(screen.getByRole("button", { name: "Confirm: it is posted" }));
    await waitFor(() => expect(markPosted).toHaveBeenCalledExactlyOnceWith(ID, undefined));
    expect(await screen.findByText("Posted on November 10, 2026")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "See the post" })).toBeNull();
  });

  it("shows the server's refusal and keeps the form", async () => {
    const markPosted = vi.fn().mockRejectedValue(new ApiError(422, "validation"));
    renderPost(post(), { markPosted });
    fireEvent.click(await screen.findByRole("button", { name: "Mark as posted" }));
    fireEvent.change(screen.getByLabelText("Link to your post (optional)"), { target: { value: "https://x.test/a" } });
    fireEvent.click(screen.getByRole("button", { name: "Confirm: it is posted" }));
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(screen.getByLabelText("Link to your post (optional)")).toHaveValue("https://x.test/a");
  });

  it("never draws a link that is not https, even if the server returned one", async () => {
    renderPost(post({ status: "posted", posted_at: NOW, posted_url: "javascript:alert(1)" }));
    expect(await screen.findByText("Posted on November 10, 2026")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "See the post" })).toBeNull();
  });
});

describe("in Spanish", () => {
  it("reads the panel in Spanish", async () => {
    stubShare(async () => {});
    renderPost(post(), {}, "es");
    expect(await screen.findByRole("button", { name: "Copiar texto" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Compartir" })).toBeInTheDocument();
    expect(await screen.findByRole("link", { name: "Abrir X" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Marcar como publicada" })).toBeInTheDocument();
  });
});

// -- Idea Board -------------------------------------------------------------------------------------------------------------

/** `listPosts` that answers by status, as the server does: the Drafts and Posted sections each ask for their own. */
const byStatus = (lists: { draft?: ContentPost[]; posted?: ContentPost[] }) =>
  vi.fn(async (status?: string) => (status === "draft" ? lists.draft ?? [] : lists.posted ?? []));

describe("Idea Board: Posted", () => {
  function renderBoard(api: Partial<Api>) {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    return render(
      <QueryClientProvider client={client}>
        <ApiProvider api={{ listIdeas: vi.fn().mockResolvedValue([]), listNetworks: vi.fn().mockResolvedValue(NETWORKS), ...api } as Api}>
          <MemoryRouter>
            <IdeaBoard />
          </MemoryRouter>
        </ApiProvider>
      </QueryClientProvider>,
    );
  }

  it("lists the latest posted posts, newest first, with network, caption, date and link", async () => {
    const older = post({ id: "a", status: "posted", caption: "Older one", posted_at: "2026-11-01T10:00:00Z", posted_url: null });
    const newer = post({ id: "b", status: "posted", caption: "Newer one", posted_at: "2026-11-12T10:00:00Z", posted_url: "https://x.test/s/1" });
    renderBoard({ listPosts: byStatus({ posted: [older, newer] }) });
    expect(await screen.findByRole("heading", { name: "Posted" })).toBeInTheDocument();
    const items = screen.getAllByRole("listitem");
    expect(items[0]).toHaveTextContent("Newer one");
    expect(items[0]).toHaveTextContent("Posted on November 12, 2026");
    expect(items[0].querySelector('a[href="https://x.test/s/1"]')).not.toBeNull();
    expect(items[1]).toHaveTextContent("Older one");
    expect(items[1].querySelector('a[href^="https"]')).toBeNull();
    expect(items[0].querySelector('a[href="/posts/b"]')).not.toBeNull();
  });

  it("shows only the latest ten", async () => {
    const many = Array.from({ length: 12 }, (_, i) => post({ id: `p${i}`, status: "posted", caption: `Post ${i}`, posted_at: `2026-11-${String(i + 1).padStart(2, "0")}T10:00:00Z` }));
    renderBoard({ listPosts: byStatus({ posted: many }) });
    await screen.findByRole("heading", { name: "Posted" });
    expect(screen.getAllByText(/^Post \d+$/)).toHaveLength(10);
    expect(screen.queryByText("Post 0")).toBeNull();
  });

  it("draws no section when nothing is posted, and an error with Try again when it cannot be loaded", async () => {
    // Posted is asked once empty, then once failing; the Drafts list (a separate request) is always empty.
    const posted = vi.fn().mockResolvedValueOnce([]).mockRejectedValueOnce(new ApiError(0, "network")).mockResolvedValue([]);
    const listPosts = vi.fn(async (status?: string) => (status === "draft" ? [] : posted()));
    const first = renderBoard({ listPosts });
    await waitFor(() => expect(posted).toHaveBeenCalled());
    await act(async () => {});
    expect(screen.queryByRole("heading", { name: "Posted" })).toBeNull();
    first.unmount();
    cleanup();
    renderBoard({ listPosts });
    expect(await screen.findByRole("alert")).toHaveTextContent("Can't reach the server");
  });
});
