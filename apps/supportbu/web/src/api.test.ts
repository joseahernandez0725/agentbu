import { describe, expect, it, vi } from "vitest";
import { ApiFailure, businessFromLocation, converse, demoBusinessFromEnv, getInfo, publicHeaders } from "./api";

const ID = "2a8a8c7e-a1b2-450a-a8b6-5ad026cc0f85";

describe("the API client", () => {
  it("sends the judges' code only when one was entered, and the App Check token when there is one", () => {
    expect(publicHeaders({})).toEqual({ "Content-Type": "application/json" });
    expect(publicHeaders({ judgesCode: "   " })).not.toHaveProperty("X-Judges-Code");
    expect(publicHeaders({ judgesCode: " c0de ", appCheckToken: "tok" })).toEqual({
      "Content-Type": "application/json", "X-Judges-Code": "c0de", "X-Firebase-AppCheck": "tok",
    });
  });

  it("talks to its own origin, never another host", async () => {
    const fetcher = vi.fn(async () => new Response(JSON.stringify({ name: "x" }), { status: 200 }));
    await getInfo(ID, "en", {}, fetcher as unknown as typeof fetch);
    await converse(ID, { language: "en", turns: [], choices: [] }, {}, fetcher as unknown as typeof fetch).catch(() => undefined);
    for (const [url] of fetcher.mock.calls as unknown as [string][]) expect(url.startsWith("/api/")).toBe(true);
  });

  it("asks for the facts in the page's language", async () => {
    const fetcher = vi.fn(async () => new Response(JSON.stringify({ name: "x" }), { status: 200 }));
    await getInfo(ID, "es", {}, fetcher as unknown as typeof fetch);
    expect((fetcher.mock.calls as unknown as [string][])[0][0]).toBe(`/api/public/businesses/${ID}/supportbu?language=es`);
  });

  it.each([
    [404, "not_found"], [429, "rate_limited"], [413, "too_long"], [422, "too_long"], [401, "unauthorized"], [503, "unavailable"], [502, "unavailable"],
  ])("maps %s to %s", async (status, kind) => {
    const fetcher = vi.fn(async () => new Response(JSON.stringify({ code: "x" }), { status, headers: { "Retry-After": "120" } }));
    const error = await getInfo(ID, "en", {}, fetcher as unknown as typeof fetch).catch((e) => e);
    expect(error).toBeInstanceOf(ApiFailure);
    expect((error as ApiFailure).error.kind).toBe(kind);
    if (kind === "rate_limited") expect((error as ApiFailure).error).toMatchObject({ retryAfterS: 120 });
  });

  it("a network failure is an unavailable error", async () => {
    const fetcher = vi.fn(async () => { throw new TypeError("offline"); });
    const error = await getInfo(ID, "en", {}, fetcher as unknown as typeof fetch).catch((e) => e);
    expect((error as ApiFailure).error).toEqual({ kind: "unavailable", code: "network" });
  });

  it("reads the business from ?b= and refuses anything else", () => {
    expect(businessFromLocation(`?b=${ID}`)).toBe(ID);
    expect(businessFromLocation("?b=../../admin")).toBeNull();
    expect(businessFromLocation("")).toBeNull();
  });

  it("takes the build's demo business id only when it is an id", () => {
    expect(demoBusinessFromEnv(ID)).toBe(ID);
    expect(demoBusinessFromEnv(` ${ID}\n`)).toBe(ID);
    for (const bad of [undefined, "", "   ", "not-an-id", "../../admin", `${ID},${ID}`]) expect(demoBusinessFromEnv(bad)).toBeNull();
  });
});
