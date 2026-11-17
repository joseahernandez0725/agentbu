// @vitest-environment node
import { describe, expect, it } from "vitest";
import { buildPayload, CAPTURE_MAX_CHARS, draftProblem, isValidLink } from "../src/send/payload";
import { createSendClient, endpoint, failureForStatus } from "../src/send/client";
import { isValidBackend } from "../src/settings";

const TOKEN = "cbt_" + "ab".repeat(16) + "_" + "cd".repeat(32);
function client(respond: (url: string, init: RequestInit) => Response | Promise<Response>, over: { backend?: string; token?: string } = {}) {
  const calls: { url: string; init: RequestInit }[] = [];
  const fetchFn = (async (url: string, init: RequestInit) => {
    calls.push({ url: String(url), init });
    return respond(String(url), init);
  }) as unknown as typeof fetch;
  const port = createSendClient({ backendUrl: () => over.backend ?? "https://api.example.com/", token: () => over.token ?? TOKEN, fetchFn });
  return { port, calls };
}
const json = (status: number, body: unknown) => new Response(JSON.stringify(body), { status });
const PAYLOAD = buildPayload("A note", "https://example.com/a");

describe("payload", () => {
  it("is exactly the two fields and an empty title", () => {
    expect(buildPayload("note", "https://x.example/a")).toEqual({ content: "note", source_url: "https://x.example/a", source_title: "" });
    expect(Object.keys(buildPayload("a", "")).sort()).toEqual(["content", "source_title", "source_url"]);
  });
  it.each(["", "http://example.com", "https://example.com/a?b=c#d", "https://localhost:8101/x"])("accepts the link %j", (l) => expect(isValidLink(l)).toBe(true));
  it.each([" https://example.com", "https://example.com ", "javascript:alert(1)", "ftp://example.com", "example.com", "https://", "https://user:pw@example.com", "https://a.com/\nb", "data:text/html,x", `https://example.com/${"a".repeat(2100)}`])(
    "refuses the link %j", (l) => expect(isValidLink(l)).toBe(false));
  it("draftProblem names what is wrong, in a fixed order", () => {
    expect(draftProblem("", "x")).toBe("empty-note");
    expect(draftProblem("a".repeat(CAPTURE_MAX_CHARS + 1), "")).toBe("note-too-long");
    expect(draftProblem("a", "nope")).toBe("bad-link");
    expect(draftProblem("a", "")).toBeNull();
    expect(draftProblem("a".repeat(CAPTURE_MAX_CHARS), "https://example.com")).toBeNull();
  });
});

describe("the send client", () => {
  it("posts the payload to the extension route with the token in the Authorization header only", async () => {
    const { port, calls } = client(() => json(201, { idea: { title: "Quarterly taxes" } }));
    expect(await port.send(PAYLOAD)).toEqual({ kind: "saved", title: "Quarterly taxes" });
    expect(calls).toHaveLength(1);
    expect(calls[0].url).toBe("https://api.example.com/api/extension/captures");
    expect(calls[0].init.method).toBe("POST");
    expect(calls[0].init.headers).toEqual({ Authorization: `Bearer ${TOKEN}`, "Content-Type": "application/json" });
    expect(JSON.parse(calls[0].init.body as string)).toEqual(PAYLOAD);
    expect(calls[0].init.credentials).toBe("omit");
    expect(calls[0].url).not.toContain(TOKEN);
    expect(calls[0].init.body).not.toContain(TOKEN);
  });
  it("a 200 with a discard is a discard, not a save", async () => {
    expect(await client(() => json(200, { discarded_count: 4, override_available: false })).port.send(PAYLOAD)).toEqual({ kind: "discarded", overrideAvailable: false });
  });
  it.each([
    [401, "unauthorized"], [403, "forbidden"], [429, "rate-limited"], [422, "invalid"], [413, "invalid"],
    [500, "unreachable"], [502, "unreachable"], [503, "unreachable"], [404, "unexpected"], [400, "unexpected"],
  ])("status %i is %s and the body is never shown", async (status, reason) => {
    const secret = "SERVER SAID: " + TOKEN;
    const { port } = client(() => json(status, { detail: secret }));
    const result = await port.send(PAYLOAD);
    expect(result).toEqual({ kind: "error", reason });
    expect(JSON.stringify(result)).not.toContain("SERVER SAID");
    expect(failureForStatus(status)).toBe(reason);
  });
  it("a network failure is 'unreachable' and drops the cause", async () => {
    const { port } = client(() => { throw new TypeError(`Failed to fetch https://api.example.com with ${TOKEN}`); });
    const result = await port.send(PAYLOAD);
    expect(result).toEqual({ kind: "error", reason: "unreachable" });
    expect(JSON.stringify(result)).not.toContain(TOKEN);
  });
  it("an answer that is neither an idea nor a discard is unexpected", async () => {
    for (const body of [{}, { idea: {} }, { idea: { title: 5 } }, "text", null]) {
      expect(await client(() => json(200, body)).port.send(PAYLOAD)).toEqual({ kind: "error", reason: "unexpected" });
    }
    expect(await client(() => new Response("not json", { status: 201 })).port.send(PAYLOAD)).toEqual({ kind: "error", reason: "unexpected" });
  });
  it("without an address or a token it says so and makes no request", async () => {
    for (const over of [{ backend: "" }, { token: "" }, { token: "   " }, { backend: "ftp://x" }, { backend: "api.example.com" }]) {
      const { port, calls } = client(() => json(201, { idea: { title: "x" } }), over);
      expect(await port.send(PAYLOAD)).toEqual({ kind: "error", reason: "not-configured" });
      expect(calls).toHaveLength(0);
    }
  });
  it("the address may have a path and trailing slashes", () => {
    expect(endpoint("https://api.example.com///")).toBe("https://api.example.com/api/extension/captures");
    expect(endpoint("http://localhost:8101")).toBe("http://localhost:8101/api/extension/captures");
    expect(endpoint("")).toBeNull();
    expect(isValidBackend("https://a.example")).toBe(true);
    expect(isValidBackend("a.example")).toBe(false);
    expect(isValidBackend("https://a b")).toBe(false);
  });
});
