import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, type Api } from "./api/client";
import type { AppSetup, BusinessInfo, DemoBusiness } from "./api/types";
import { BusinessProvider } from "./BusinessProvider";
import { addBusiness, chooseBusiness, EMPTY_DEVICE, loadDevice, saveDevice, tokenFor, type DeviceBusiness } from "./devices";
import { LOCALE_KEY } from "./i18n";
import { Root } from "./Root";

beforeEach(() => {
  localStorage.clear();
  window.history.replaceState(null, "", "/");
});
afterEach(cleanup);

const TOKEN_A = ["cbt", "a".repeat(8), "b".repeat(12)].join("_"); // built at run time, not a real token
const TOKEN_B = ["cbt", "c".repeat(8), "d".repeat(12)].join("_");
const NAMES: Record<string, string> = { a1: "Alpha Co", b2: "Beta Co", d3: "Demo Co", def: "Default Co" };
const OWNER_LANGUAGE: Record<string, string> = { a1: "en", b2: "es", d3: "en", def: "en" };

const held = (id: string, token: string): DeviceBusiness => ({ id, name: NAMES[id], industry: "ind", token });

function setupFor(id: string): AppSetup {
  return {
    business_name: NAMES[id],
    industry: "ind",
    capture_inputs: ["text"],
    languages: ["en"],
    default_languages: ["en"],
    owner_language: OWNER_LANGUAGE[id] ?? "en",
    networks: [],
  };
}

interface Harness {
  made: string[];
  setupCalls: string[];
  checkToken: ReturnType<typeof vi.fn>;
  queryClient: QueryClient;
}

/** The real provider and tree with the network faked: one stub API per business, and the two device-level calls. */
function mount(opts: { defaultId?: string; demos?: DemoBusiness[] | "fail"; tokens?: Record<string, BusinessInfo> } = {}): Harness {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const h: Harness = {
    made: [],
    setupCalls: [],
    queryClient,
    checkToken: vi.fn(async (token: string) => {
      const info = opts.tokens?.[token];
      if (!info) throw new ApiError(401, "unauthorized");
      return info;
    }),
  };
  const deviceApi = {
    checkToken: h.checkToken as unknown as Api["checkToken"],
    listDemoBusinesses: (opts.demos === "fail"
      ? () => Promise.reject(new ApiError(0, "network"))
      : () => Promise.resolve(opts.demos ?? [])) as Api["listDemoBusinesses"],
  };
  const makeApi = (id: string) => {
    h.made.push(id);
    return {
      getAppSetup: vi.fn(async () => {
        h.setupCalls.push(id);
        return setupFor(id);
      }),
    } as unknown as Api;
  };
  render(
    <QueryClientProvider client={queryClient}>
      <BusinessProvider defaultId={opts.defaultId ?? ""} api={deviceApi}>
        <Root makeApi={makeApi} />
      </BusinessProvider>
    </QueryClientProvider>,
  );
  return h;
}

const heading = (name: string) => screen.findByRole("button", { name: new RegExp(`^${name}\\.`) });

describe("add a business with its token (Settings)", () => {
  it("asks the server which business the token belongs to, lists it, never shows the token again, and clears the field", async () => {
    saveDevice(chooseBusiness(addBusiness(EMPTY_DEVICE, held("a1", TOKEN_A)), "a1", ""));
    const h = mount({ tokens: { [TOKEN_B]: { id: "b2", name: "Beta Co", industry: "ind" } } });
    await heading("Alpha Co");
    fireEvent.click(screen.getByRole("link", { name: "Settings" }));
    const field = await screen.findByLabelText("Access token");
    fireEvent.change(field, { target: { value: TOKEN_B } });
    fireEvent.click(screen.getByRole("button", { name: "Add business" }));
    expect(await screen.findByText("Beta Co added.")).toBeInTheDocument();
    expect(h.checkToken).toHaveBeenCalledWith(TOKEN_B);
    expect((field as HTMLInputElement).value).toBe("");
    const list = screen.getByRole("list");
    expect(within(list).getByText("Beta Co")).toBeInTheDocument();
    expect(within(list).getAllByText("Token saved on this device")).toHaveLength(2);
    // The token is on the device for that business, and appears nowhere on screen.
    expect(tokenFor(loadDevice(""), "b2")).toBe(TOKEN_B);
    expect(document.body.textContent).not.toContain(TOKEN_B);
    expect(document.body.textContent).not.toContain(TOKEN_A);
    expect(document.body.textContent).not.toContain("cbt_");
    // The current business did not change.
    expect(screen.getByRole("button", { name: /^Alpha Co\./ })).toBeInTheDocument();
  });

  it("a refused token adds nothing, says so in plain words, and clears the field", async () => {
    saveDevice(chooseBusiness(addBusiness(EMPTY_DEVICE, held("a1", TOKEN_A)), "a1", ""));
    mount();
    await heading("Alpha Co");
    fireEvent.click(screen.getByRole("link", { name: "Settings" }));
    const field = await screen.findByLabelText("Access token");
    fireEvent.change(field, { target: { value: TOKEN_B } });
    fireEvent.click(screen.getByRole("button", { name: "Add business" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("That token wasn't accepted.");
    expect((field as HTMLInputElement).value).toBe("");
    expect(loadDevice("").businesses.map((b) => b.id)).toEqual(["a1"]);
    expect(document.body.textContent).not.toContain(TOKEN_B);
  });

  it("a token for a business already on the device replaces that business's token", async () => {
    saveDevice(chooseBusiness(addBusiness(EMPTY_DEVICE, held("a1", TOKEN_A)), "a1", ""));
    mount({ tokens: { [TOKEN_B]: { id: "a1", name: "Alpha Co", industry: "ind" } } });
    await heading("Alpha Co");
    fireEvent.click(screen.getByRole("link", { name: "Settings" }));
    fireEvent.change(await screen.findByLabelText("Access token"), { target: { value: TOKEN_B } });
    fireEvent.click(screen.getByRole("button", { name: "Add business" }));
    await screen.findByText("Alpha Co added.");
    expect(loadDevice("").businesses).toHaveLength(1);
    expect(tokenFor(loadDevice(""), "a1")).toBe(TOKEN_B);
  });
});

describe("the switcher", () => {
  it("lists the device's businesses and the demos, marks the current one, and switches", async () => {
    saveDevice(chooseBusiness(addBusiness(addBusiness(EMPTY_DEVICE, held("a1", TOKEN_A)), held("b2", TOKEN_B)), "a1", ""));
    const h = mount({ demos: [{ id: "d3", name: "Demo Co" }] });
    const button = await heading("Alpha Co");
    expect(button).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(button);
    const list = await screen.findByRole("list", { name: "Your businesses" });
    const items = within(list).getAllByRole("button");
    expect(items.map((i) => i.textContent)).toEqual(["Alpha Co", "Beta Co", "Demo CoDemoView only"]);
    expect(items[0]).toHaveAttribute("aria-current", "true");
    expect(items[1]).not.toHaveAttribute("aria-current");
    expect(within(list).getByRole("link", { name: "Add a business" })).toHaveAttribute("href", "/settings");
    expect(h.setupCalls).toEqual(["a1"]);

    fireEvent.click(items[1]);
    // The screens restart for the new business: a new API client, a fresh GET /app, the new name in the header.
    await heading("Beta Co");
    expect(h.made).toEqual(["a1", "b2"]);
    expect(h.setupCalls).toEqual(["a1", "b2"]);
    expect(screen.queryByRole("list", { name: "Your businesses" })).toBeNull();
    // The choice is kept on the device.
    expect(loadDevice("").current).toBe("b2");
  });

  it("clears the cache and goes to the home screen on a switch, so nothing of the old business shows under the new name", async () => {
    saveDevice(chooseBusiness(addBusiness(addBusiness(EMPTY_DEVICE, held("a1", TOKEN_A)), held("b2", TOKEN_B)), "a1", ""));
    const h = mount();
    await heading("Alpha Co");
    h.queryClient.setQueryData(["ideas", "new"], [{ title: "Alpha's secret idea" }]);
    window.history.replaceState(null, "", "/settings");
    fireEvent.click(screen.getByRole("button", { name: /^Alpha Co\./ }));
    fireEvent.click(within(await screen.findByRole("list", { name: "Your businesses" })).getByRole("button", { name: "Beta Co" }));
    await heading("Beta Co");
    expect(h.queryClient.getQueryData(["ideas", "new"])).toBeUndefined();
    expect(window.location.pathname).toBe("/");
  });

  it("closes on Escape and on a tap outside, and choosing the current business changes nothing", async () => {
    saveDevice(chooseBusiness(addBusiness(EMPTY_DEVICE, held("a1", TOKEN_A)), "a1", ""));
    const h = mount();
    const button = await heading("Alpha Co");
    fireEvent.click(button);
    await screen.findByRole("list", { name: "Your businesses" });
    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.queryByRole("list", { name: "Your businesses" })).toBeNull();
    fireEvent.click(button);
    fireEvent.pointerDown(document.body);
    expect(screen.queryByRole("list", { name: "Your businesses" })).toBeNull();
    fireEvent.click(button);
    fireEvent.click(within(screen.getByRole("list", { name: "Your businesses" })).getByRole("button", { name: "Alpha Co" }));
    expect(h.made).toEqual(["a1"]);
  });

  it("keeps working when the demo list cannot be loaded", async () => {
    saveDevice(chooseBusiness(addBusiness(EMPTY_DEVICE, held("a1", TOKEN_A)), "a1", ""));
    mount({ demos: "fail" });
    fireEvent.click(await heading("Alpha Co"));
    const list = await screen.findByRole("list", { name: "Your businesses" });
    expect(within(list).getAllByRole("button").map((b) => b.textContent)).toEqual(["Alpha Co"]);
  });

  it("lists nothing extra when the deployment declares no demo", async () => {
    saveDevice(chooseBusiness(addBusiness(EMPTY_DEVICE, held("a1", TOKEN_A)), "a1", ""));
    mount({ demos: [] });
    fireEvent.click(await heading("Alpha Co"));
    const list = await screen.findByRole("list", { name: "Your businesses" });
    expect(within(list).queryByText("Demo")).toBeNull();
  });
});

describe("view only", () => {
  it("shows the notice and the mark for a business with no token, and neither for one with a token", async () => {
    saveDevice(chooseBusiness(addBusiness(EMPTY_DEVICE, held("a1", TOKEN_A)), "a1", ""));
    mount({ demos: [{ id: "d3", name: "Demo Co" }] });
    await heading("Alpha Co");
    expect(screen.queryByText(/^View only\./)).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: /^Alpha Co\./ }));
    fireEvent.click(within(await screen.findByRole("list", { name: "Your businesses" })).getByRole("button", { name: /Demo Co/ }));
    await heading("Demo Co");
    expect(screen.getByText(/^View only\. Add this business's token in Settings/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^Demo Co\./ })).toHaveTextContent("View only");
  });
});

describe("remove a business", () => {
  beforeEach(() => localStorage.setItem(LOCALE_KEY, "en")); // the device's own choice, so Beta Co (Spanish) reads in English too
  it("deletes its token from the browser, falls back to the default, and touches no server", async () => {
    saveDevice(chooseBusiness(addBusiness(addBusiness(EMPTY_DEVICE, held("a1", TOKEN_A)), held("b2", TOKEN_B)), "b2", "def"));
    const h = mount({ defaultId: "def" });
    await heading("Beta Co");
    fireEvent.click(screen.getByRole("link", { name: "Settings" }));
    fireEvent.click(await screen.findByRole("button", { name: "Remove Beta Co" }));
    // The default business is shown again (view only), and the token is gone.
    await heading("Default Co");
    expect(tokenFor(loadDevice("def"), "b2")).toBe("");
    expect(tokenFor(loadDevice("def"), "a1")).toBe(TOKEN_A);
    expect(h.checkToken).not.toHaveBeenCalled();
    expect(JSON.stringify(localStorage)).not.toContain(TOKEN_B);
  });

  it("without a default, shows the next business, and the add screen when none is left", async () => {
    saveDevice(chooseBusiness(addBusiness(addBusiness(EMPTY_DEVICE, held("a1", TOKEN_A)), held("b2", TOKEN_B)), "a1", ""));
    mount();
    await heading("Alpha Co");
    fireEvent.click(screen.getByRole("link", { name: "Settings" }));
    fireEvent.click(await screen.findByRole("button", { name: "Remove Alpha Co" }));
    await heading("Beta Co");
    fireEvent.click(screen.getByRole("link", { name: "Settings" }));
    fireEvent.click(await screen.findByRole("button", { name: "Remove Beta Co" }));
    expect(await screen.findByRole("heading", { name: "Add your business" })).toBeInTheDocument();
    expect(loadDevice("").businesses).toEqual([]);
  });
});

describe("the default business and the first start", () => {
  it("shows the default business when none is chosen, and a token saved under the old key becomes its token", async () => {
    localStorage.setItem("contentbu.pwa-token", TOKEN_A);
    const h = mount({ defaultId: "def" });
    await heading("Default Co");
    expect(h.made).toEqual(["def"]);
    expect(tokenFor(loadDevice("def"), "def")).toBe(TOKEN_A);
    expect(localStorage.getItem("contentbu.pwa-token")).toBeNull();
    // It holds a token, so it is not view only; and its name is filled in from GET /app.
    expect(screen.queryByText(/^View only\./)).toBeNull();
    await waitFor(() => expect(loadDevice("def").businesses[0].name).toBe("Default Co"));
  });

  it("ignores a stored choice the device no longer knows", async () => {
    saveDevice({ ...EMPTY_DEVICE, current: "gone" });
    const h = mount({ defaultId: "def" });
    await heading("Default Co");
    expect(h.made).toEqual(["def"]);
  });

  it("with no business at all shows the add screen, not an error, and shows the added business", async () => {
    const h = mount({ tokens: { [TOKEN_A]: { id: "a1", name: "Alpha Co", industry: "ind" } }, demos: [{ id: "d3", name: "Demo Co" }] });
    expect(await screen.findByRole("heading", { name: "Add your business" })).toBeInTheDocument();
    expect(screen.queryByRole("alert")).toBeNull();
    fireEvent.change(screen.getByLabelText("Access token"), { target: { value: TOKEN_A } });
    fireEvent.click(screen.getByRole("button", { name: "Add business" }));
    await heading("Alpha Co");
    expect(h.made).toEqual(["a1"]);
  });

  it("offers the demos on the add screen, read only", async () => {
    const h = mount({ demos: [{ id: "d3", name: "Demo Co" }] });
    fireEvent.click(await screen.findByRole("button", { name: "Demo Co" }));
    await heading("Demo Co");
    expect(h.made).toEqual(["d3"]);
    expect(screen.getByText(/^View only\./)).toBeInTheDocument();
  });
});

describe("the language after a switch", () => {
  it("is resolved again for the new business: the business's own language unless the device chose one", async () => {
    saveDevice(chooseBusiness(addBusiness(addBusiness(EMPTY_DEVICE, held("a1", TOKEN_A)), held("b2", TOKEN_B)), "a1", ""));
    mount();
    await heading("Alpha Co");
    expect(screen.getByRole("link", { name: "Settings" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /^Alpha Co\./ }));
    fireEvent.click(within(await screen.findByRole("list", { name: "Your businesses" })).getByRole("button", { name: "Beta Co" }));
    // Beta Co's owner language is Spanish and the device made no choice.
    expect(await screen.findByRole("link", { name: "Ajustes" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^Beta Co\. Cambiar de negocio/ })).toBeInTheDocument();
  });

  it("keeps the device's own choice of language across businesses", async () => {
    localStorage.setItem(LOCALE_KEY, "en");
    saveDevice(chooseBusiness(addBusiness(addBusiness(EMPTY_DEVICE, held("a1", TOKEN_A)), held("b2", TOKEN_B)), "b2", ""));
    mount();
    expect(await screen.findByRole("link", { name: "Settings" })).toBeInTheDocument();
  });
});
