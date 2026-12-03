import fc from "fast-check";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiFailure, businessFromLocation, deleteReply, draftReply } from "./api";

const BIZ = "00000000-0000-4000-8000-000000000101";
afterEach(() => vi.unstubAllGlobals());
const answer = (status: number, body: unknown = {}, headers: Record<string, string> = {}) =>
  vi.stubGlobal("fetch", vi.fn(async () => new Response(status === 204 ? null : JSON.stringify(body), { status, headers })));

describe("api", () => {
  it("reads the business only from a well-formed ?b=", () => {
    expect(businessFromLocation(`?b=${BIZ}`)).toBe(BIZ);
    for (const bad of ["", "?b=", "?b=abc", "?x=1", `?b=${BIZ}x`]) expect(businessFromLocation(bad)).toBeNull();
    fc.assert(fc.property(fc.string(), (s) => { expect(businessFromLocation(`?b=${encodeURIComponent(s)}`)).toBeNull(); }));
  });

  it.each([
    [401, "unauthorized"], [403, "unauthorized"], [404, "unauthorized"], [422, "invalid"], [502, "unavailable"], [503, "unavailable"],
  ])("maps %s to %s", async (status, kind) => {
    answer(status);
    await expect(draftReply(BIZ, "t", { review: "x" })).rejects.toMatchObject({ kind });
  });

  it("tells a 409 for the open cap from a 409 conflict, and reads Retry-After on a 429", async () => {
    answer(409, { code: "too_many_open" });
    await expect(draftReply(BIZ, "t", { review: "x" })).rejects.toMatchObject({ kind: "too_many_open" });
    answer(409, { code: "conflict" });
    await expect(draftReply(BIZ, "t", { review: "x" })).rejects.toMatchObject({ kind: "conflict" });
    answer(429, {}, { "Retry-After": "125" });
    await expect(draftReply(BIZ, "t", { review: "x" })).rejects.toMatchObject({ kind: "limit", retryAfterSeconds: 125 });
  });

  it("a network error is unavailable, and a 204 has no body", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => { throw new TypeError("offline"); }));
    await expect(draftReply(BIZ, "t", { review: "x" })).rejects.toBeInstanceOf(ApiFailure);
    answer(204);
    await expect(deleteReply(BIZ, "t", "id")).resolves.toBeUndefined();
  });
});
