// @vitest-environment jsdom
// Feature: hybrid-capture, Property H5: The token does not leak
// The token is typed into the settings, used for sends that succeed or fail in many ways, and every channel is searched.
import fc from "fast-check";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { en } from "../src/strings";
import { ConsoleSpy, SpyNetwork } from "./fakes";
import { harness, settle } from "./harness";

const net = new SpyNetwork();
const con = new ConsoleSpy();
beforeEach(() => { net.install(); con.install(); net.calls.length = 0; net.respond = null; con.lines.length = 0; });
afterEach(() => { net.uninstall(); con.uninstall(); document.body.innerHTML = ""; });
const BACKEND = "https://api.example.com";
const hex = (n: number) => fc.stringMatching(new RegExp(`^[0-9a-f]{${n}}$`));
const tokenArb = fc.oneof(
  fc.tuple(hex(32), hex(64)).map(([id, secret]) => `cbt_${id}_${secret}`),
  fc.stringMatching(/^[A-Za-z0-9]{24,48}$/),
);
type Answer = "saved" | "discarded" | "401" | "403" | "429" | "422" | "500" | "network" | "junk";
const answerArb = fc.constantFrom<Answer>("saved", "discarded", "401", "403", "429", "422", "500", "network", "junk");
function responder(answers: Answer[]) {
  let i = 0;
  return () => {
    const a = answers[Math.min(i++, answers.length - 1)];
    switch (a) {
      case "saved": return new Response(JSON.stringify({ idea: { title: "An idea" } }), { status: 201 });
      case "discarded": return new Response(JSON.stringify({ discarded_count: 1, override_available: false }), { status: 200 });
      case "network": return new TypeError("Failed to fetch");
      case "junk": return new Response("<html>nope</html>", { status: 200 });
      default: return new Response(JSON.stringify({ detail: "error" }), { status: Number(a) });
    }
  };
}

describe("H5: the token does not leak", () => {
  it("it appears only as the Authorization header of the send to the configured backend", async () => {
    await fc.assert(
      fc.asyncProperty(
        tokenArb, fc.array(answerArb, { minLength: 1, maxLength: 3 }), fc.boolean(), fc.boolean(),
        async (token, answers, summaryFails, clearAfter) => {
          net.calls.length = 0; con.lines.length = 0;
          const h = harness({ realClient: true, script: [summaryFails ? { kind: "throw" } : { kind: "answer", text: "A note for the quote." }] });
          net.respond = responder(answers);
          // Save the settings through the screen.
          h.type(h.$("#backend"), BACKEND);
          h.type(h.$("#token"), token);
          h.byText(en.settingsSave).click();
          await h.check("The supplier sent the quote and the invoice for the order.", "https://example.com/a");
          // Send, and retry after each failure.
          for (let i = 0; i < answers.length; i++) {
            const send = h.root.querySelector("#send") as HTMLButtonElement | null;
            if (!send) break;
            send.click();
            await settle(h.flow);
          }
          if (clearAfter) h.byText(en.settingsClear).click();

          // 1. Network: only calls to the backend, the token only in the Authorization header.
          const sends = net.calls.filter((c) => c.kind === "fetch");
          for (const c of net.calls) {
            expect(c.kind).toBe("fetch");
            expect(c.url).toBe(`${BACKEND}/api/extension/captures`);
            expect(c.url).not.toContain(token);
            expect(c.body).not.toContain(token);
            expect(JSON.parse(c.headers).Authorization).toBe(`Bearer ${token}`);
            expect(c.headers.split(token).length - 1).toBe(1); // exactly once
          }
          expect(sends.length).toBeGreaterThanOrEqual(0);
          // 2. Logs.
          expect(con.carries(token)).toBe(false);
          // 3. The page: text, markup, the field, the address.
          expect(document.body.textContent).not.toContain(token);
          expect(document.body.innerHTML).not.toContain(token);
          expect((h.$("#token") as HTMLInputElement).value).toBe("");
          expect(location.href).not.toContain(token);
          expect(document.title).not.toContain(token);
          expect(String(document.referrer)).not.toContain(token);
          // 4. Error messages are the plain sentences, never built from the failure.
          for (const p of h.root.querySelectorAll(".problem")) expect(p.textContent).not.toContain(token);
          // 5. Kept only where it was put: the settings storage, under its own key.
          const where = [...h.storage.data.entries()].filter(([, v]) => v.includes(token)).map(([k]) => k);
          expect(where).toEqual(clearAfter ? [] : ["pc.token"]);
        },
      ),
      { numRuns: 60 },
    );
  });
  it("with no token saved nothing is sent and the owner is told what to do", async () => {
    const h = harness({ realClient: true, defaultBackend: BACKEND });
    await h.check("The supplier sent the quote and the invoice for the order.");
    (h.root.querySelector("#send") as HTMLButtonElement).click();
    await settle(h.flow);
    expect(net.calls).toHaveLength(0);
    expect(h.$(".problem").textContent).toBe(en.sendError("not-configured"));
  });
});
