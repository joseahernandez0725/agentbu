// @vitest-environment jsdom
// The real App Check SDK in debug mode must not load the reCAPTCHA script (found in the owner's Network panel at the task 5 checkpoint).
import { initializeApp } from "firebase/app";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { activateAppCheck } from "../src/firebase/appCheck";
import { SpyNetwork } from "./fakes";
const net = new SpyNetwork();
beforeEach(() => net.install());
afterEach(() => net.uninstall());
const pending = () => new Promise<void>((r) => setTimeout(r, 50));
describe("App Check in debug mode", () => {
  it("loads no reCAPTCHA script, iframe or request", async () => {
    const app = initializeApp({ apiKey: "k", projectId: "p", appId: "1:1:web:1" }, "debug-test");
    const added: string[] = [];
    const observer = new MutationObserver((records) => {
      for (const r of records) for (const n of r.addedNodes) if (n instanceof Element) added.push(n.outerHTML.slice(0, 120));
    });
    observer.observe(document, { childList: true, subtree: true });
    await activateAppCheck(app, { provider: "debug", siteKey: "" }, "localhost");
    await pending();
    observer.disconnect();
    expect(added.filter((h) => /script|iframe|recaptcha/i.test(h))).toEqual([]);
    expect(document.querySelector('script[src*="google.com"], iframe[src*="recaptcha"]')).toBeNull();
    expect(net.calls.filter((c) => /recaptcha|google\.com\/recaptcha/i.test(c.url))).toEqual([]);
  });
  it("the production provider runs on a hosting host with a site key, and sets no debug token", async () => {
    delete (globalThis as { FIREBASE_APPCHECK_DEBUG_TOKEN?: unknown }).FIREBASE_APPCHECK_DEBUG_TOKEN;
    const app = initializeApp({ apiKey: "k", projectId: "p", appId: "1:1:web:3" }, "recaptcha-test");
    await expect(activateAppCheck(app, { provider: "recaptcha-enterprise", siteKey: "test-site-key" }, "contentbu.web.app")).resolves.toBeTypeOf("function");
    expect((globalThis as { FIREBASE_APPCHECK_DEBUG_TOKEN?: unknown }).FIREBASE_APPCHECK_DEBUG_TOKEN).toBeUndefined();
  });
  it("the production provider without a site key is refused before anything is loaded", async () => {
    const app = initializeApp({ apiKey: "k", projectId: "p", appId: "1:1:web:4" }, "recaptcha-test-2");
    await expect(activateAppCheck(app, { provider: "recaptcha-enterprise", siteKey: "  " }, "contentbu.web.app")).rejects.toThrow(/site key/);
  });
  it("is refused off localhost before anything is loaded", async () => {
    const app = initializeApp({ apiKey: "k", projectId: "p", appId: "1:1:web:2" }, "debug-test-2");
    await expect(activateAppCheck(app, { provider: "debug", siteKey: "" }, "contentbu-73210.web.app")).rejects.toThrow();
  });
});
