// @vitest-environment jsdom
// Feature: hybrid-capture, Property H6: What is sent is what was seen
// Driven through the screen with the real send client over a spy `fetch`: what leaves is the Note field and the link field at the click.
import fc from "fast-check";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { draftProblem } from "../src/send/payload";
import { en } from "../src/strings";
import { SpyNetwork, windows } from "./fakes";
import { harness, settle } from "./harness";

const net = new SpyNetwork();
beforeEach(() => { net.install(); net.calls.length = 0; net.respond = null; });
afterEach(() => { net.uninstall(); document.body.innerHTML = ""; });
const ORIGINAL = "The supplier sent the quote and the invoice for 3 rooms on 12 Mar. Unique sentence about scaffolding permits.";
const field = (el: HTMLElement) => el as HTMLTextAreaElement & HTMLInputElement;

const linkArb = fc.oneof(
  fc.webUrl(),
  fc.constant(""),
  fc.webUrl().map((u) => `  ${u} \n`),
  fc.constantFrom("javascript:alert(1)", "ftp://example.com", "not a link", "https://exa mple.com", "https://user:pw@example.com"),
  fc.string({ maxLength: 30 }),
);
const noteArb = fc.oneof(fc.string({ maxLength: 120 }), fc.constantFrom("", "   ", "\n\n"), fc.string({ unit: "grapheme", maxLength: 60 }));
const editArb = fc.record({ which: fc.constantFrom("note", "link"), value: fc.oneof(noteArb, linkArb) });

describe("H6: what is sent is what was seen", () => {
  it("the body is exactly the Note field and the link field at the click, and one click is one request", async () => {
    await fc.assert(
      fc.asyncProperty(fc.array(editArb, { maxLength: 6 }), fc.boolean(), async (edits, doubleClick) => {
        net.calls.length = 0;
        const h = harness({
          realClient: true,
          defaultBackend: "https://api.example.com",
          storage: undefined,
          device: undefined,
          script: [{ kind: "answer", text: "Quote and invoice for 3 rooms on 12 Mar." }],
        });
        h.storage.set("pc.token", "tkn-" + "x".repeat(20));
        net.respond = () => new Response(JSON.stringify({ idea: { title: "An idea" } }), { status: 201 });
        await h.check(ORIGINAL, "https://example.com/start");
        expect(h.flow.state.kind).toBe("review");
        const note = field(h.$("#note"));
        const link = field(h.$("#review-link"));
        for (const e of edits) h.type(e.which === "note" ? note : link, e.value);
        const noteAtClick = note.value;
        const linkAtClick = link.value.trim(); // the screen trims the link field itself, so the field shows what is sent
        const button = h.byText(en.send);
        button.click();
        if (doubleClick) button.click();
        await settle(h.flow);
        const problem = draftProblem(noteAtClick, linkAtClick);
        if (problem) {
          expect(net.calls).toHaveLength(0);
          expect(h.flow.state).toMatchObject({ kind: "review", sendError: problem });
          return;
        }
        expect(net.calls).toHaveLength(1); // one click, one request, even for a second click while sending
        const body = JSON.parse(net.calls[0].body);
        expect(body).toEqual({ content: noteAtClick, source_url: linkAtClick, source_title: "" });
        expect(Object.keys(body).sort()).toEqual(["content", "source_title", "source_url"]);
        // Nothing of the original text that is not in the Note went along.
        for (const w of windows(ORIGINAL)) if (!noteAtClick.includes(w)) expect(net.calls[0].body.includes(w)).toBe(false);
      }),
      { numRuns: 120 },
    );
  });
  it("after an error the retry sends what the fields hold now, not what they held before", async () => {
    const h = harness({ realClient: true, defaultBackend: "https://api.example.com" });
    h.storage.set("pc.token", "tkn-" + "y".repeat(20));
    let status = 500;
    net.respond = () => new Response(JSON.stringify({ idea: { title: "T" } }), { status });
    await h.check(ORIGINAL);
    h.type(h.$("#note"), "first draft");
    h.byText(en.send).click();
    await settle(h.flow);
    expect(h.$(".problem").textContent).toBe(en.sendError("unreachable"));
    expect(field(h.$("#note")).value).toBe("first draft");
    h.type(h.$("#note"), "second draft");
    status = 201;
    h.byText(en.send).click();
    await settle(h.flow);
    expect(net.calls.map((c) => JSON.parse(c.body).content)).toEqual(["first draft", "second draft"]);
  });
});
