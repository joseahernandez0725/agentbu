import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import fc from "fast-check";
import type { ReactNode } from "react";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiProvider } from "./api/ApiContext";
import { createApi, type Api } from "./api/client";
import type { AppSetup, Capture, ContentPost, Idea, Network } from "./api/types";
import { App } from "./App";
import { StaticAppSetup, TEXT_ONLY_SETUP } from "./AppSetup";
import { describeFailedChecks } from "./failedChecks";
import { initialLanguages, languageOptions } from "./components/LanguageChoice";
import { en } from "./i18n";
import { fitWithin, MAX_EDGE } from "./image";
import { digitRuns, numbersDiffer } from "./numbers";
import { provenanceLine } from "./provenance";
import { IdeaBoard } from "./screens/IdeaBoard";
import { PhotoCapture as PhotoScreen } from "./screens/PhotoCapture";
import { PostView } from "./screens/PostView";
import { Settings } from "./screens/Settings";

// The browser's JPEG re-encoding needs a real canvas; the screens are tested with it replaced.
vi.mock("./image", async (importOriginal) => ({
  ...(await importOriginal<typeof import("./image")>()),
  downscaleToJpeg: vi.fn(async () => new Blob(["jpeg-bytes"], { type: "image/jpeg" })),
}));

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});
beforeEach(() => {
  localStorage.clear();
  URL.createObjectURL = vi.fn(() => "blob:preview");
  URL.revokeObjectURL = vi.fn();
});

const NOW = "2026-11-10T12:00:00Z";
const UUID = "11111111-1111-4111-8111-111111111111";

const PHOTO_SETUP: AppSetup = {
  business_name: "Test Co",
  industry: "construction",
  capture_inputs: ["photo", "text"],
  languages: ["en", "es"],
  default_languages: ["en", "es"],
  owner_language: "es",
  networks: [],
};
const NETWORKS: Network[] = [
  { slug: "instagram", display_name: "Instagram", max_length: 2200, open_url: "https://www.instagram.com/", text_param: "", post_domains: ["instagram.com"] },
  { slug: "facebook", display_name: "Facebook", max_length: 63206, open_url: "https://www.facebook.com/", text_param: "", post_domains: ["facebook.com"] },
];

function renderWith(api: Partial<Api>, ui: ReactNode, path = "/", setup: AppSetup = TEXT_ONLY_SETUP) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <ApiProvider api={api as Api}>
        <StaticAppSetup value={setup}>
          <MemoryRouter initialEntries={[path]}>{ui}</MemoryRouter>
        </StaticAppSetup>
      </ApiProvider>
    </QueryClientProvider>,
  );
}

function fetchStub(status: number, body: unknown) {
  const fn = vi.fn().mockImplementation(
    async () => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } }),
  );
  vi.stubGlobal("fetch", fn);
  return fn;
}

function idea(over: Partial<Idea> = {}): Idea {
  return {
    id: "33333333-3333-4333-8333-333333333333",
    business_id: UUID,
    status: "new",
    title: "Why a shut-off valve matters",
    summary: "",
    captures: [],
    created_at: NOW,
    updated_at: NOW,
    ...over,
  };
}

function post(over: Partial<ContentPost> = {}): ContentPost {
  return {
    id: UUID,
    business_id: "22222222-2222-4222-8222-222222222222",
    idea_id: "33333333-3333-4333-8333-333333333333",
    post_text: "Replace it early.",
    texts: { en: "Replace it early.", es: "Cámbielo a tiempo." },
    caption: "Replace it early.\n\nCámbielo a tiempo.",
    network: "instagram",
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

function renderPost(p: ContentPost, extra: Partial<Api> = {}) {
  const api: Partial<Api> = {
    getPost: vi.fn().mockResolvedValue(p),
    listCaptures: vi.fn().mockResolvedValue([]),
    listNetworks: vi.fn().mockResolvedValue(NETWORKS),
      listPosts: vi.fn().mockResolvedValue([]),
    ...extra,
  };
  renderWith(
    api,
    <Routes>
      <Route path="/posts/:postId" element={<PostView />} />
    </Routes>,
    `/posts/${p.id}`,
    PHOTO_SETUP,
  );
  return api;
}

// -- fitWithin -----------------------------------------------------------------------------------------------------

describe("fitWithin", () => {
  // Feature: construction, photo downscale
  it("never exceeds the maximum, keeps the aspect ratio and never upscales", () => {
    fc.assert(
      fc.property(fc.integer({ min: 1, max: 20000 }), fc.integer({ min: 1, max: 20000 }), fc.integer({ min: 64, max: 4096 }), (w, h, max) => {
        const fitted = fitWithin(w, h, max);
        expect(Math.max(fitted.width, fitted.height)).toBeLessThanOrEqual(max);
        expect(Math.max(fitted.width, fitted.height)).toBeLessThanOrEqual(Math.max(w, h));
        expect(fitted.width).toBeLessThanOrEqual(w);
        expect(fitted.height).toBeLessThanOrEqual(h);
        if (Math.max(w, h) <= max) expect(fitted).toEqual({ width: w, height: h });
        // The ratio survives rounding to whole pixels (one pixel of slack on the shorter side).
        const longestIn = Math.max(w, h);
        const scale = Math.max(fitted.width, fitted.height) / longestIn;
        expect(Math.abs(fitted.width - w * scale)).toBeLessThanOrEqual(1);
        expect(Math.abs(fitted.height - h * scale)).toBeLessThanOrEqual(1);
      }),
      { numRuns: 200 },
    );
  });

  it("fits a 12-megapixel photo within 2048 on the long edge", () => {
    expect(fitWithin(4032, 3024)).toEqual({ width: MAX_EDGE, height: 1536 });
    expect(fitWithin(3024, 4032)).toEqual({ width: 1536, height: MAX_EDGE });
    expect(fitWithin(800, 600)).toEqual({ width: 800, height: 600 });
  });
});

// -- routing by capture_inputs --------------------------------------------------------------------------------------

describe("home route per capture_inputs", () => {
  const renderApp = (setup: AppSetup, path = "/") =>
    renderWith({}, <App />, path, setup);

  it("opens the photo screen first for an industry that lists photo first, with a link to text", async () => {
    renderApp(PHOTO_SETUP);
    expect(await screen.findByRole("heading", { name: en.photo.title })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: en.capture.switchText })).toHaveAttribute("href", "/capture/text");
    expect(screen.queryByRole("heading", { name: "Submit capture" })).not.toBeInTheDocument();
  });

  it("offers the photo screen from the text screen when both are listed", async () => {
    renderApp(PHOTO_SETUP, "/capture/text");
    expect(await screen.findByRole("heading", { name: "Submit capture" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: en.capture.switchPhoto })).toHaveAttribute("href", "/capture/photo");
  });

  it("opens the text screen for a text-only industry and offers no photo screen or switch", () => {
    renderApp(TEXT_ONLY_SETUP);
    expect(screen.getByRole("heading", { name: "Submit capture" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: en.capture.switchPhoto })).not.toBeInTheDocument();
    cleanup();
    renderApp(TEXT_ONLY_SETUP, "/capture/photo");
    expect(screen.getByText(en.app.pageNotFound)).toBeInTheDocument();
  });
});

// -- the photo screen --------------------------------------------------------------------------------------------------

describe("photo screen", () => {
  function renderPhoto(api: Api) {
    return renderWith(
      api,
      <Routes>
        <Route path="/capture/photo" element={<PhotoScreen />} />
        <Route path="/ideas" element={<p>ideas page</p>} />
      </Routes>,
      "/capture/photo",
      PHOTO_SETUP,
    );
  }
  const choose = (name = "job.jpg") => {
    const input = screen.getByLabelText(en.photo.choose) as HTMLInputElement;
    fireEvent.change(input, { target: { files: [new File(["x"], name, { type: "image/jpeg" })] } });
  };

  it("asks for a short note in plain words and does not require it", () => {
    renderPhoto(createApi("b1"));
    const note = screen.getByLabelText(en.photo.noteLabel) as HTMLTextAreaElement;
    expect(note).not.toBeRequired();
    expect(en.photo.noteLabel).toMatch(/what was the job/i);
    expect(en.photo.noteLabel).toMatch(/optional/i);
    expect(screen.getByRole("button", { name: en.photo.submit })).toBeDisabled(); // only until a photo is chosen
  });

  it("posts the photo as multipart with the note, and goes to the idea board", async () => {
    const fetchFn = fetchStub(201, { idea: idea() });
    renderPhoto(createApi("b1"));
    choose();
    expect(screen.getByAltText(en.photo.previewAlt)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText(en.photo.noteLabel), { target: { value: "  new faucet  " } });
    fireEvent.click(screen.getByRole("button", { name: en.photo.submit }));
    expect(await screen.findByText("ideas page")).toBeInTheDocument();
    const [url, init] = fetchFn.mock.calls[0];
    expect(url).toContain("/businesses/b1/captures/photo");
    expect(init.method).toBe("POST");
    expect(init.body).toBeInstanceOf(FormData);
    const form = init.body as FormData;
    expect((form.get("photo") as File).name).toBe("photo.jpg");
    expect(form.get("note")).toBe("new faucet");
    expect(form.get("owner_override")).toBe("false");
    // The browser sets the multipart boundary: no JSON content type may be forced.
    expect(Object.keys(init.headers as Record<string, string>).map((k) => k.toLowerCase())).not.toContain("content-type");
  });

  it("uploads with no note at all", async () => {
    const fetchFn = fetchStub(201, { idea: idea() });
    renderPhoto(createApi("b1"));
    choose();
    fireEvent.click(screen.getByRole("button", { name: en.photo.submit }));
    expect(await screen.findByText("ideas page")).toBeInTheDocument();
    expect((fetchFn.mock.calls[0][1].body as FormData).get("note")).toBe("");
  });

  it("shows the discard message and resends the same photo with the override", async () => {
    const fetchFn = fetchStub(200, { discarded_count: 3, override_available: true });
    renderPhoto(createApi("b1"));
    choose();
    fireEvent.click(screen.getByRole("button", { name: en.photo.submit }));
    expect(await screen.findByText(en.capture.discarded(3))).toBeInTheDocument();
    fetchFn.mockImplementation(
      async () => new Response(JSON.stringify({ idea: idea() }), { status: 201, headers: { "Content-Type": "application/json" } }),
    );
    fireEvent.click(screen.getByRole("button", { name: en.capture.forMyBusiness }));
    expect(await screen.findByText("ideas page")).toBeInTheDocument();
    expect((fetchFn.mock.calls[1][1].body as FormData).get("owner_override")).toBe("true");
    expect((fetchFn.mock.calls[1][1].body as FormData).get("photo")).toBeInstanceOf(File);
  });

  it("shows the message of the error code with a retry, and the error code is kept", async () => {
    const fetchFn = fetchStub(422, { detail: "English server text", code: "photo_needs_note" });
    renderPhoto(createApi("b1"));
    choose();
    fireEvent.click(screen.getByRole("button", { name: en.photo.submit }));
    expect(await screen.findByText(en.errors.photoNeedsNote)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    await waitFor(() => expect(fetchFn).toHaveBeenCalledTimes(2));
  });

  it("says so in plain words and sends nothing when the browser cannot read the photo", async () => {
    const { downscaleToJpeg } = await import("./image");
    const { PhotoReadError } = await import("./image");
    vi.mocked(downscaleToJpeg).mockRejectedValueOnce(new PhotoReadError());
    const fetchFn = fetchStub(201, {});
    renderPhoto(createApi("b1"));
    choose("heic.jpg");
    fireEvent.click(screen.getByRole("button", { name: en.photo.submit }));
    expect(await screen.findByText(en.photo.cannotRead)).toBeInTheDocument();
    expect(fetchFn).not.toHaveBeenCalled();
  });
});

// -- the language selector ------------------------------------------------------------------------------------------

describe("languages of a post", () => {
  const photoIdea = idea({
    captures: [
      {
        id: "c1",
        business_id: UUID,
        source_type: "manual",
        content: "x",
        classification: "business_relevant",
        created_at: NOW,
        media_type: "photo",
        owner_note: "new faucet",
        photo_url: `/businesses/${UUID}/captures/c1/photo`,
      } satisfies Capture,
    ],
  });
  function renderBoard(setup: AppSetup, generate = vi.fn().mockResolvedValue({ ...post(), dropped_claims: [] })) {
    const api: Partial<Api> = {
      listIdeas: vi.fn().mockResolvedValue([photoIdea]),
      listNetworks: vi.fn().mockResolvedValue(NETWORKS),
      listPosts: vi.fn().mockResolvedValue([]),
      generatePost: generate,
    };
    renderWith(
      api,
      <Routes>
        <Route path="/" element={<IdeaBoard />} />
        <Route path="/posts/:id" element={<p>post page</p>} />
      </Routes>,
      "/",
      setup,
    );
    return generate;
  }

  it("is preselected from the business default and sent as `languages`", async () => {
    const generate = renderBoard({ ...PHOTO_SETUP, default_languages: ["es"] });
    const select = (await screen.findByLabelText(en.ideas.postLanguages)) as HTMLSelectElement;
    expect(select.value).toBe("es");
    fireEvent.click(screen.getByRole("button", { name: "Generate post" }));
    await screen.findByText("post page");
    expect(generate).toHaveBeenCalledWith(photoIdea.id, "instagram", ["es"]);
  });

  it("lets the owner choose both languages, in either order", async () => {
    const generate = renderBoard(PHOTO_SETUP);
    const select = (await screen.findByLabelText(en.ideas.postLanguages)) as HTMLSelectElement;
    expect(select.value).toBe("en,es");
    expect([...select.options].map((o) => o.value)).toEqual(["en", "es", "en,es", "es,en"]);
    fireEvent.change(select, { target: { value: "es,en" } });
    fireEvent.click(screen.getByRole("button", { name: "Generate post" }));
    await screen.findByText("post page");
    expect(generate).toHaveBeenCalledWith(photoIdea.id, "instagram", ["es", "en"]);
  });

  it("is absent, and sends no languages, when the industry supports one language", async () => {
    const generate = renderBoard(TEXT_ONLY_SETUP);
    await screen.findByRole("button", { name: "Generate post" });
    expect(screen.queryByLabelText(en.ideas.postLanguages)).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Generate post" }));
    await screen.findByText("post page");
    expect(generate).toHaveBeenCalledWith(photoIdea.id, "instagram"); // exactly two arguments
  });

  it("shows the photo thumbnail and the photo provenance line on the card", async () => {
    renderBoard(PHOTO_SETUP);
    const img = (await screen.findByAltText(en.ideas.thumbnailFor("Why a shut-off valve matters"))) as HTMLImageElement;
    expect(img.src).toContain(`/businesses/${UUID}/captures/c1/photo`);
    expect(screen.getByText(/^From a photo you uploaded .* about “new faucet”$/)).toBeInTheDocument();
  });

  // Feature: construction, preselection
  it("preselects a default that is an option, else every language in order", () => {
    fc.assert(
      fc.property(fc.subarray(["en", "es"]), (defaults) => {
        const chosen = initialLanguages(["en", "es"], defaults);
        const allowed = languageOptions(["en", "es"]).map((o) => o.join(","));
        expect(allowed).toContain(chosen.join(","));
        if (defaults.length > 0) expect(chosen).toEqual(defaults);
        else expect(chosen).toEqual(["en", "es"]);
      }),
    );
  });
});

// -- Post View -----------------------------------------------------------------------------------------------------

describe("Post View for a post in two languages", () => {
  it("shows one block per language and the caption length with each share", async () => {
    renderPost(post());
    expect(await screen.findByText("Replace it early.")).toBeInTheDocument();
    expect(screen.getByText("Cámbielo a tiempo.")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "English" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Spanish" })).toBeInTheDocument();
    const length = "Replace it early.".length + 2 + "Cámbielo a tiempo.".length;
    expect(await screen.findByText(new RegExp(`Caption length: ${length.toLocaleString("en")} of 2,200 characters on Instagram\\.`))).toBeInTheDocument();
    expect(screen.getByText(/English: 17, Spanish: 18/)).toBeInTheDocument();
  });

  it("blocks Approve and names the missing line and its language when the license line is missing", async () => {
    renderPost(
      post({
        deterministic_compliant: false,
        failed_checks: [
          {
            check: "required_lines",
            reason: "Required line missing (es: CSLB Lic. #0000000)",
            data: { missing: [{ language: "es", line: "CSLB Lic. #0000000" }] },
          },
        ],
      }),
    );
    const alert = await screen.findByRole("alert");
    expect(within(alert).getByText(en.checks.requiredLineMissing("Spanish", "CSLB Lic. #0000000"))).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Approve" })).toBeDisabled();
  });

  it("enables Approve when the post passes", async () => {
    renderPost(post());
    expect(await screen.findByRole("button", { name: "Approve" })).toBeEnabled();
  });

  it("notes when the two texts contain different numbers, and only then", async () => {
    renderPost(post({ texts: { en: "Fix 3 pipes.", es: "Arregle 4 tubos." }, post_text: "Fix 3 pipes." }));
    expect(await screen.findByText(en.post.differentNumbers)).toBeInTheDocument();
    cleanup();
    renderPost(post({ texts: { en: "Fix 3 pipes.", es: "Arregle 3 tubos." }, post_text: "Fix 3 pipes." }));
    await screen.findByText("Arregle 3 tubos.");
    expect(screen.queryByText(en.post.differentNumbers)).not.toBeInTheDocument();
  });

  it("edits one language and sends only that language", async () => {
    const saved = post({ texts: { en: "Replace it early.", es: "Cámbielo pronto." } });
    const editPost = vi.fn().mockResolvedValue(saved);
    renderPost(post(), { editPost });
    fireEvent.click(await screen.findByRole("button", { name: en.post.editLanguage("Spanish") }));
    // While one language is edited the other has no Edit button.
    expect(screen.queryByRole("button", { name: en.post.editLanguage("English") })).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText(en.post.languageTextLabel("Spanish")), { target: { value: "Cámbielo pronto." } });
    fireEvent.click(screen.getByRole("button", { name: en.post.saveLanguage("Spanish") }));
    await waitFor(() => expect(editPost).toHaveBeenCalledWith(UUID, { es: "Cámbielo pronto." }));
  });

  it("shows the photo above the text with a download link", async () => {
    renderPost(post({ photo_capture_id: "c1", photo_url: `/businesses/${UUID}/captures/c1/photo` }));
    const img = (await screen.findByAltText(en.post.photoAlt)) as HTMLImageElement;
    expect(img.src).toContain(`/businesses/${UUID}/captures/c1/photo`);
    expect(screen.getByRole("link", { name: en.post.downloadPhoto })).toHaveAttribute(
      "href",
      expect.stringMatching(/\/captures\/c1\/photo\?download=1$/),
    );
  });

  it("shows a thumbnail for a claim that cites a photo", async () => {
    const photoCapture: Capture = {
      id: "c1",
      business_id: UUID,
      source_type: "manual",
      content: "Owner's note: new faucet",
      classification: "business_relevant",
      created_at: NOW,
      media_type: "photo",
      photo_url: `/businesses/${UUID}/captures/c1/photo`,
    };
    renderPost(
      post({ claims: [{ id: "k1", text: "We replaced the faucet.", source_capture_id: "c1", source: { id: "c1", source_type: "manual" } }] }),
      { listCaptures: vi.fn().mockResolvedValue([photoCapture]) },
    );
    expect(await screen.findByAltText(en.post.claimPhotoAlt)).toBeInTheDocument();
  });
});

describe("Post View for a post in one language", () => {
  it("shows one block, no language heading, no caption line, and edits with the plain request", async () => {
    const editPost = vi.fn().mockResolvedValue(post({ texts: { en: "Hi." }, post_text: "Hi." }));
    renderPost(post({ texts: { en: "Replace it early." } }), { editPost });
    expect(await screen.findByText("Replace it early.")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "English" })).not.toBeInTheDocument();
    expect(screen.queryByText(/Caption length/)).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Edit" }));
    fireEvent.change(screen.getByLabelText(en.post.textLabel), { target: { value: "Hi." } });
    fireEvent.click(screen.getByRole("button", { name: "Save edit" }));
    await waitFor(() => expect(editPost).toHaveBeenCalledWith(UUID, "Hi."));
  });

  it("treats a post with no `texts` as one English text", async () => {
    renderPost({ ...post(), texts: undefined });
    expect(await screen.findByText("Replace it early.")).toBeInTheDocument();
    expect(screen.queryByText("Cámbielo a tiempo.")).not.toBeInTheDocument();
  });
});

// -- Settings: default languages ------------------------------------------------------------------------------------

describe("Settings default languages", () => {
  it("saves the choice through the profile, keeping the other profile fields", async () => {
    const profile = { id: "p", business_id: UUID, name: "Test Contractor", default_languages: [], rule_data: { license_number: "0000000" } };
    const api: Partial<Api> = {
      getProfile: vi.fn().mockResolvedValue(profile),
      updateProfile: vi.fn().mockResolvedValue(profile),
    };
    renderWith(api, <Settings />, "/", PHOTO_SETUP);
    fireEvent.change(screen.getByLabelText(en.settings.languagesSelect), { target: { value: "es" } });
    fireEvent.click(screen.getByRole("button", { name: en.settings.saveLanguages }));
    expect(await screen.findByText(en.settings.languagesSaved)).toBeInTheDocument();
    expect(api.updateProfile).toHaveBeenCalledWith({ ...profile, default_languages: ["es"] });
  });

  it("is absent for an industry with one language", () => {
    renderWith({}, <Settings />, "/", TEXT_ONLY_SETUP);
    expect(screen.queryByText(en.settings.languagesTitle)).not.toBeInTheDocument();
  });
});

// -- pure helpers ---------------------------------------------------------------------------------------------------

describe("numbers helpers", () => {
  // Feature: construction, divergent numbers note
  it("numbersDiffer is false for texts with the same digit runs in any order and true otherwise", () => {
    fc.assert(
      fc.property(fc.array(fc.integer({ min: 0, max: 99999 }), { maxLength: 6 }), (numbers) => {
        const en_ = numbers.map((n) => `item ${n}`).join(", ");
        const es_ = [...numbers].reverse().map((n) => `artículo ${n}`).join(", ");
        expect(numbersDiffer({ en: en_, es: es_ })).toBe(false);
        expect(numbersDiffer({ en: en_, es: `${es_} 123456789` })).toBe(!numbers.includes(123456789));
      }),
    );
  });

  it("reads 1,200 and 1.200 as the same digit runs", () => {
    expect(digitRuns("$1,200 and 15%")).toEqual(["1", "200", "15"]);
    expect(numbersDiffer({ en: "1,200", es: "1.200" })).toBe(false);
    expect(numbersDiffer({ en: "Only one text 5" })).toBe(false);
  });
});

describe("failed checks for required lines", () => {
  it("names each missing line and its language, never the check slug", () => {
    const messages = describeFailedChecks([
      {
        check: "required_lines",
        reason: "",
        data: {
          missing: [
            { language: "en", line: "CSLB Lic. #0000000" },
            { language: "es", line: "CSLB Lic. #0000000" },
          ],
        },
      },
    ]);
    expect(messages).toHaveLength(1);
    expect(messages[0]).toContain("The English text is missing this line");
    expect(messages[0]).toContain("The Spanish text is missing this line");
    expect(messages[0]).not.toContain("required_lines");
  });

  it("says which business data to fix when the line cannot be built", () => {
    const [message] = describeFailedChecks([
      { check: "required_lines", reason: "", data: { rule_data_error: "license_number", missing: [] } },
    ]);
    expect(message).toContain("license_number");
  });
});

describe("photo provenance line", () => {
  const photo = (over: Partial<Capture>): Capture => ({
    id: "c1",
    business_id: UUID,
    source_type: "manual",
    content: "Owner's note: x",
    classification: "business_relevant",
    created_at: NOW,
    media_type: "photo",
    ...over,
  });
  const now = new Date("2026-11-10T15:00:00Z");

  it("uses the owner's note, else the first words of the description", () => {
    expect(provenanceLine([photo({ owner_note: "new faucet" })], now)).toBe("From a photo you uploaded today about “new faucet”");
    expect(provenanceLine([photo({ owner_note: "", photo_description: "A copper pipe under a sink." })], now)).toBe(
      "From a photo you uploaded today about “A copper pipe under a sink.”",
    );
  });
});
