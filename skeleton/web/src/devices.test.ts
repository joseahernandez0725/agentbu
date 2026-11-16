import fc from "fast-check";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createApi } from "./api/client";
import {
  addBusiness,
  chooseBusiness,
  EMPTY_DEVICE,
  isKnown,
  listForSwitcher,
  loadDevice,
  noteName,
  removeBusiness,
  resolveCurrent,
  saveDevice,
  setDemos,
  tokenFor,
  type DeviceBusiness,
  type DeviceState,
} from "./devices";

beforeEach(() => localStorage.clear());
afterEach(() => vi.unstubAllGlobals());

const biz = (id: string, token = `cbt_${id}_t`): DeviceBusiness => ({ id, name: `Name ${id}`, industry: "ind", token });

describe("device store functions", () => {
  it("adds a business, and a second add of the same id replaces the token and keeps the place", () => {
    let s = addBusiness(EMPTY_DEVICE, biz("a"));
    s = addBusiness(s, biz("b"));
    s = addBusiness(s, biz("a", "cbt_a_new"));
    expect(s.businesses.map((b) => b.id)).toEqual(["a", "b"]);
    expect(tokenFor(s, "a")).toBe("cbt_a_new");
    expect(tokenFor(s, "b")).toBe("cbt_b_t");
    expect(tokenFor(s, "zzz")).toBe("");
  });

  it("trims a pasted token", () => {
    expect(tokenFor(addBusiness(EMPTY_DEVICE, biz("a", "  tok \n")), "a")).toBe("tok");
  });

  it("removes a business with its token, and clears the choice when it was that business", () => {
    let s = addBusiness(addBusiness(EMPTY_DEVICE, biz("a")), biz("b"));
    s = chooseBusiness(s, "a", "");
    s = removeBusiness(s, "a");
    expect(s.businesses.map((b) => b.id)).toEqual(["b"]);
    expect(tokenFor(s, "a")).toBe("");
    expect(s.current).toBeNull();
    expect(removeBusiness(s, "b").current).toBeNull();
  });

  it("chooses only a business that is on the device, a listed demo or the default", () => {
    let s = addBusiness(EMPTY_DEVICE, biz("a"));
    s = setDemos(s, [{ id: "d", name: "Demo" }]);
    expect(chooseBusiness(s, "a", "").current).toBe("a");
    expect(chooseBusiness(s, "d", "").current).toBe("d");
    expect(chooseBusiness(s, "def", "def").current).toBe("def");
    expect(chooseBusiness(s, "stranger", "def")).toBe(s);
    expect(chooseBusiness(s, "", "")).toBe(s);
  });

  it("shows the stored choice while it is known, else the default, else nothing", () => {
    let s = chooseBusiness(addBusiness(EMPTY_DEVICE, biz("a")), "a", "def");
    expect(resolveCurrent(s, "def")).toBe("a");
    s = removeBusiness(s, "a");
    expect(resolveCurrent(s, "def")).toBe("def");
    expect(resolveCurrent(s, "")).toBeNull();
    // A choice that is no longer known (a demo the server stopped listing) is ignored.
    const stale: DeviceState = { ...EMPTY_DEVICE, current: "gone" };
    expect(resolveCurrent(stale, "def")).toBe("def");
    expect(isKnown(stale, "gone", "def")).toBe(false);
  });

  it("lists the device's businesses, then demos it does not hold, then the default, flagging view only", () => {
    let s = addBusiness(EMPTY_DEVICE, biz("a"));
    s = setDemos(s, [
      { id: "a", name: "Held and a demo" },
      { id: "d", name: "Demo" },
    ]);
    s = noteName(s, "def", "Default Co");
    const list = listForSwitcher(s, "def", "a");
    expect(list.map((i) => [i.id, i.viewOnly, i.demo, i.current])).toEqual([
      ["a", false, false, true],
      ["d", true, true, false],
      ["def", true, false, false],
    ]);
    expect(list[2].name).toBe("Default Co");
    // With the default already on the device it is not listed twice.
    expect(listForSwitcher(addBusiness(s, biz("def")), "def", null).filter((i) => i.id === "def")).toHaveLength(1);
  });

  it("keeps a demo list and a name without changing the state when nothing changed", () => {
    const s = noteName(setDemos(EMPTY_DEVICE, [{ id: "d", name: "D" }]), "d", "D");
    expect(setDemos(s, [{ id: "d", name: "D" }])).toBe(s);
    expect(noteName(s, "d", "D")).toBe(s);
    expect(noteName(s, "d", "")).toBe(s);
  });

  it("noteName fills the name of a held business", () => {
    const s = noteName(addBusiness(EMPTY_DEVICE, { ...biz("a"), name: "" }), "a", "Real Name");
    expect(s.businesses[0].name).toBe("Real Name");
  });
});

describe("storage", () => {
  it("saves and loads the state", () => {
    const s = chooseBusiness(setDemos(addBusiness(EMPTY_DEVICE, biz("a")), [{ id: "d", name: "D" }]), "a", "");
    saveDevice(s);
    expect(loadDevice("")).toEqual(s);
  });

  it("ignores damaged storage", () => {
    for (const raw of ["", "not json", "null", "[]", '{"businesses":"x"}', '{"businesses":[{"id":1}],"demos":[3],"current":5,"seen":7}']) {
      localStorage.setItem("contentbu.devices", raw);
      const s = loadDevice("");
      expect(s.businesses).toEqual([]);
      expect(s.current).toBeNull();
    }
  });

  it("moves a token saved under the old single-token key to the default business, and removes the old key", () => {
    localStorage.setItem("contentbu.pwa-token", "cbt_old_token");
    const s = loadDevice("def");
    expect(tokenFor(s, "def")).toBe("cbt_old_token");
    expect(localStorage.getItem("contentbu.pwa-token")).toBeNull();
    expect(tokenFor(loadDevice("def"), "def")).toBe("cbt_old_token"); // and it stays
    // The real client uses it for the default business only.
    const fetchMock = vi.fn().mockImplementation(async () => new Response("{}", { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    return createApi("def")
      .approvePost("p")
      .then(() => createApi("other").approvePost("p"))
      .then(() => {
        const auth = fetchMock.mock.calls.map(([, init]) => (init.headers as Record<string, string>).Authorization);
        expect(auth).toEqual(["Bearer cbt_old_token", undefined]);
      });
  });

  it("does not move the old token without a default business, nor over a token already held", () => {
    localStorage.setItem("contentbu.pwa-token", "cbt_old_token");
    expect(loadDevice("").businesses).toEqual([]);
    expect(localStorage.getItem("contentbu.pwa-token")).toBe("cbt_old_token");
    saveDevice(addBusiness(EMPTY_DEVICE, biz("def", "cbt_new")));
    expect(tokenFor(loadDevice("def"), "def")).toBe("cbt_new");
    expect(localStorage.getItem("contentbu.pwa-token")).toBeNull();
  });
});

// -- P3 -----------------------------------------------------------------------------------------------------------------
// Feature: publishing, Property P3: tokens stay with their business. The real client, a fake fetch and the real store.

const IDS = ["b1", "b2", "b3", "b4"] as const;
type Op =
  | { kind: "add"; id: string; n: number }
  | { kind: "remove"; id: string }
  | { kind: "choose"; id: string }
  | { kind: "demos"; ids: string[] }
  | { kind: "request"; id: string; call: number };

const op: fc.Arbitrary<Op> = fc.oneof(
  fc.record({ kind: fc.constant("add" as const), id: fc.constantFrom(...IDS), n: fc.nat(9) }),
  fc.record({ kind: fc.constant("remove" as const), id: fc.constantFrom(...IDS) }),
  fc.record({ kind: fc.constant("choose" as const), id: fc.constantFrom(...IDS) }),
  fc.record({ kind: fc.constant("demos" as const), ids: fc.subarray([...IDS]) }),
  fc.record({ kind: fc.constant("request" as const), id: fc.constantFrom(...IDS), call: fc.nat(6) }),
);

describe("P3: every authenticated request carries the token of the business it targets, or none", () => {
  it("holds for any list of businesses and any sequence of adds, removals, switches and requests", async () => {
    await fc.assert(
      fc.asyncProperty(fc.array(op, { maxLength: 40 }), async (ops) => {
        localStorage.clear();
        const fetchMock = vi.fn().mockImplementation(async () => new Response("{}", { status: 200 }));
        vi.stubGlobal("fetch", fetchMock);
        // What the owner has done, as a model: the token each business holds right now.
        const model = new Map<string, string>();
        const everIssued = new Map<string, string>(); // token -> the business it was issued for
        let state = loadDevice("b1");
        for (const o of ops) {
          if (o.kind === "add") {
            const token = `cbt_${o.id}_${o.n}`;
            state = addBusiness(state, { id: o.id, name: o.id, industry: "x", token });
            model.set(o.id, token);
            everIssued.set(token, o.id);
          } else if (o.kind === "remove") {
            state = removeBusiness(state, o.id);
            model.delete(o.id);
          } else if (o.kind === "choose") {
            state = chooseBusiness(state, o.id, "b1");
          } else if (o.kind === "demos") {
            state = setDemos(state, o.ids.map((id) => ({ id, name: id })));
          } else {
            saveDevice(state);
            fetchMock.mockClear();
            const api = createApi(o.id);
            const calls = [
              () => api.getPost("p"),
              () => api.listIdeas(),
              () => api.submitCapture("x"),
              () => api.editPost("p", "t"),
              () => api.approvePost("p"),
              () => api.markPosted("p", "https://x.com/a"),
              () => api.generatePost("i", "n"),
            ];
            await calls[o.call]();
            const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
            const auth = (init.headers as Record<string, string>).Authorization;
            const isRead = (init.method ?? "GET").toUpperCase() === "GET";
            expect(url).toContain(`/businesses/${o.id}/`); // the request is for the business the client was built for
            if (isRead || !model.has(o.id)) expect(auth).toBeUndefined();
            else expect(auth).toBe(`Bearer ${model.get(o.id)}`);
            // And a token never reaches another business's route.
            if (auth) expect(everIssued.get(auth.slice("Bearer ".length))).toBe(o.id);
          }
          saveDevice(state);
        }
      }),
      { numRuns: 100 },
    );
  });

  it("GET /me carries only the candidate token, and nothing else carries a token to /me or the demo list", async () => {
    saveDevice(addBusiness(EMPTY_DEVICE, biz("b1")));
    const fetchMock = vi.fn().mockImplementation(async () => new Response("[]", { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    const api = createApi("b1");
    await api.checkToken("  cbt_candidate_x ");
    await api.listDemoBusinesses();
    const [me, demos] = fetchMock.mock.calls as [string, RequestInit][];
    expect(me[0]).toBe("/api/me");
    expect((me[1].headers as Record<string, string>).Authorization).toBe("Bearer cbt_candidate_x");
    expect(demos[0]).toBe("/api/demo-businesses");
    expect((demos[1]?.headers as Record<string, string> | undefined)?.Authorization).toBeUndefined();
  });

  it("a plain mark-as-posted sends no body, and a link goes in the body", async () => {
    const fetchMock = vi.fn().mockImplementation(async () => new Response("{}", { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    await createApi("b1").markPosted("p");
    await createApi("b1").markPosted("p", "https://x.com/a");
    expect(fetchMock.mock.calls[0][1].body).toBeUndefined();
    expect(JSON.parse(fetchMock.mock.calls[1][1].body)).toEqual({ url: "https://x.com/a" });
  });
});
