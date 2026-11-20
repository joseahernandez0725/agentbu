// The two pages keep apart: the owner's loads no Firebase and no App Check; the customer's never touches the owner's token.
// The judges' code is never stored. Read from the sources (a build adds nothing these rules allow).
import { describe, expect, it } from "vitest";
import { chooseProvider } from "./customer/appCheck";

const owner = import.meta.glob("./owner/**/*.{ts,tsx}", { query: "?raw", import: "default", eager: true }) as Record<string, string>;
const customer = import.meta.glob("./customer/**/*.{ts,tsx}", { query: "?raw", import: "default", eager: true }) as Record<string, string>;
const all = import.meta.glob("./**/*.{ts,tsx}", { query: "?raw", import: "default", eager: true }) as Record<string, string>;

const sources = (files: Record<string, string>) => Object.entries(files).filter(([path]) => !path.includes(".test."));

describe("the page boundaries", () => {
  it("the owner page imports no Firebase and no App Check", () => {
    expect(sources(owner).length).toBeGreaterThan(1);
    for (const [path, text] of sources(owner)) {
      // Imports only: a comment that says "no Firebase here" is fine.
      expect(text, path).not.toMatch(/(from|import)\s*\(?\s*["'][^"']*(firebase|appCheck|app-check)[^"']*["']/i);
    }
  });

  it("the customer page never reads the owner's token", () => {
    for (const [path, text] of sources(customer)) expect(text, path).not.toContain("supportbu.token");
  });

  it("nothing writes the judges' code to storage or the address", () => {
    for (const [path, text] of sources(all)) {
      if (path.includes("/owner/")) continue; // the owner's token, not the code, is kept in sessionStorage
      expect(text, path).not.toMatch(/localStorage|sessionStorage|history\.(push|replace)State|document\.cookie/);
    }
  });

  it("chooses the App Check provider safely", () => {
    const full = { apiKey: "k", appId: "a", projectId: "p", siteKey: "s" };
    expect(chooseProvider(full, "supportbu.web.app", true)).toBe("recaptcha-enterprise");
    expect(chooseProvider({ ...full, debug: "1" }, "localhost", false)).toBe("debug");
    expect(chooseProvider({ ...full, debug: "1" }, "localhost", true)).toBe("none"); // never debug in a production build
    expect(chooseProvider({ ...full, debug: "1" }, "supportbu.web.app", true)).toBe("recaptcha-enterprise");
    expect(chooseProvider({}, "localhost", false)).toBe("none");
  });
});
