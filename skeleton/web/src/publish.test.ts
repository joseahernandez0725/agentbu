import fc from "fast-check";
import { describe, expect, it } from "vitest";
import type { ContentPost, PostStatus } from "./api/types";
import { canShareFiles, captionOf, isAllowedPostedLink, openTarget, publishOffer, shareDataFor } from "./publish";

const DOMAINS = ["x.com", "twitter.com"];

// -- P1 -----------------------------------------------------------------------------------------------------------------
// Feature: publishing, Property P1: only approved posts publish.

const STATUSES: PostStatus[] = ["draft", "approved", "posted"];
const failedChecks = fc.array(
  fc.record({ check: fc.string(), reason: fc.string(), data: fc.constant({}) }),
  { maxLength: 3 },
);

describe("P1: copy, share and open are offered only for an approved, compliant post", () => {
  it("holds for every status, compliance value and set of failed checks", () => {
    fc.assert(
      fc.property(fc.constantFrom(...STATUSES), fc.boolean(), failedChecks, fc.option(fc.string(), { nil: undefined }), (status, compliant, failed, reason) => {
        const post: Pick<ContentPost, "status" | "deterministic_compliant"> & Record<string, unknown> = {
          status,
          deterministic_compliant: compliant,
          failed_checks: compliant ? [] : failed,
          non_compliance_reason: reason ?? null,
        };
        expect(publishOffer(post as never)).toBe(status === "approved" && compliant);
      }),
      { numRuns: 200 },
    );
  });
  it("is false for each of the other five combinations", () => {
    for (const status of STATUSES) {
      for (const compliant of [true, false]) {
        expect(publishOffer({ status, deterministic_compliant: compliant })).toBe(status === "approved" && compliant);
      }
    }
  });
});

// -- P2 -----------------------------------------------------------------------------------------------------------------
// Feature: publishing, Property P2: the Caption copied is the Caption checked. The web never joins the texts again.

const text = fc.string({ minLength: 1, maxLength: 120, unit: "grapheme" });
const NASTY = fc.constantFrom("a&b=c", "100% sure #tag", "line1\nline2\r\nline3", "?x=1&text=evil", "emoji 🚀 ñ é 中文", "https://x.com/a?b=c#d", "+ plus  spaces");

describe("P2: the text handed out is the API's caption", () => {
  it("captionOf returns the caption unchanged, whatever the texts and their order", () => {
    fc.assert(
      fc.property(fc.array(text, { minLength: 1, maxLength: 2 }), fc.boolean(), (texts, reverse) => {
        const ordered = reverse ? [...texts].reverse() : texts;
        const caption = ordered.join("\n\n");
        const post = { caption, texts: Object.fromEntries(ordered.map((t, i) => [`l${i}`, t])) };
        expect(captionOf(post)).toBe(caption);
      }),
    );
  });
  it("the link of a network that takes text carries exactly the caption", () => {
    fc.assert(
      fc.property(fc.oneof(text, NASTY), fc.constantFrom("https://x.test/compose", "https://x.test/compose?lang=es"), fc.constantFrom("text", "status"), (caption, open_url, text_param) => {
        const target = openTarget({ open_url, text_param }, caption);
        expect(target?.prefilled).toBe(true);
        const url = new URL(target!.href);
        expect(url.searchParams.get(text_param)).toBe(caption);
        expect(url.searchParams.getAll(text_param)).toHaveLength(1);
        expect(url.origin).toBe("https://x.test");
        if (open_url.includes("lang=es")) expect(url.searchParams.get("lang")).toBe("es");
      }),
      { numRuns: 200 },
    );
  });
  it("the share data carries exactly the caption, with the photo when there is one", () => {
    fc.assert(
      fc.property(fc.oneof(text, NASTY), fc.boolean(), (caption, withPhoto) => {
        const photo = withPhoto ? new File(["x"], "photo.jpg", { type: "image/jpeg" }) : null;
        const data = shareDataFor(caption, photo);
        expect(data.text).toBe(caption);
        expect(data.files).toEqual(photo ? [photo] : undefined);
      }),
    );
  });
});

describe("openTarget", () => {
  it("has no link without an open_url and no text without a text_param", () => {
    expect(openTarget({ open_url: "", text_param: "" }, "hi")).toBeNull();
    expect(openTarget({ open_url: "https://n.test/feed/", text_param: "" }, "hi")).toEqual({ href: "https://n.test/feed/", prefilled: false });
  });
});

describe("canShareFiles", () => {
  it("is false where canShare or share is missing, throws, or says no", () => {
    expect(canShareFiles(undefined)).toBe(false);
    expect(canShareFiles({})).toBe(false);
    expect(canShareFiles({ canShare: () => true })).toBe(false);
    expect(canShareFiles({ share: async () => {} })).toBe(false);
    expect(canShareFiles({ canShare: () => false, share: async () => {} })).toBe(false);
    expect(canShareFiles({ canShare: () => { throw new Error("no"); }, share: async () => {} })).toBe(false);
  });
  it("is true only when canShare accepts a file", () => {
    const seen: ShareData[] = [];
    const ok = { canShare: (d?: ShareData) => (seen.push(d!), Array.isArray(d?.files) && d.files.length > 0), share: async () => {} };
    expect(canShareFiles(ok)).toBe(true);
    expect(seen[0].files?.[0]).toBeInstanceOf(File);
    expect(canShareFiles({ canShare: (d?: ShareData) => !d?.files, share: async () => {} })).toBe(false); // text only is not file sharing
  });
});

// -- P4 (web twin) ------------------------------------------------------------------------------------------------------
// Feature: publishing, Property P4: a posted link is accepted only if it is https and on a domain the pack declares.

describe("P4: posted links", () => {
  it.each([
    ["https://x.com/someone/status/1", true],
    ["https://twitter.com/a", true],
    ["https://www.x.com/a?b=c#d", true],
    ["https://mobile.twitter.com/a", true],
    ["HTTPS://X.COM/a", true],
    ["https://x.com:443/a", true],
    ["http://x.com/a", false],
    ["https://evilx.com/a", false],
    ["https://x.com.evil.com/a", false],
    ["https://evil.com/x.com", false],
    ["https://x.com@evil.com/a", false],
    ["https://user:pw@x.com/a", false],
    ["https://@x.com/a", false],
    ["https:@x.com/a", false],
    ["https:///x.com/a", false],
    ["https:////x.com/a", false],
    ["https://x.com:/a", true],
    ["https:x.com/a", false],
    ["https://evil.com\\@x.com/a", false],
    ["https://evil.com#@x.com", false],
    ["https://x.com:8443/a", false],
    ["https://x.com./a", false],
    ["https://x.com%2eevil.com/a", false],
    ["https://evil.com%2f.x.com/a", false],
    ["https://%2etwitter.com", false],
    ["https://.twitter.com/a", false],
    ["https://a..x.com/a", false],
    ["https://-x.com/a", false],
    ["https://x.com /a", false],
    ["https://x.com/\n", false],
    ["https://x.com/ñ", false],
    ["https://х.com/a", false],
    ["javascript:alert(1)", false],
    ["//x.com/a", false],
    ["", false],
    [`https://x.com/${"a".repeat(2048)}`, false],
  ])("%s -> %s", (value, expected) => {
    expect(isAllowedPostedLink(value, DOMAINS)).toBe(expected);
  });

  it("accepts nothing when the pack declares no domain", () => {
    expect(isAllowedPostedLink("https://x.com/a", [])).toBe(false);
  });

  // Built from parts whose validity is known, so the oracle does not share code with the function under test.
  const scheme = fc.constantFrom("https", "http", "HTTPS", "ftp", "javascript");
  const sub = fc.constantFrom("", "www.", "m.", "a.b.", "evil.");
  const domain = fc.constantFrom("x.com", "twitter.com", "evilx.com", "x.com.evil.com", "x.co", "y.com", "X.COM");
  const userinfo = fc.constantFrom("", "u@", "u:p@", "@");
  const port = fc.constantFrom("", ":443", ":80", ":8443");
  const path = fc.constantFrom("", "/", "/a/b", "?q=1", "#f", "/a%20b", "/a b", "/ñ", "/\\x", "/\n");

  it("accepts exactly the links built from https, no credentials, port 443 or none, a declared host and a clean path", () => {
    fc.assert(
      fc.property(scheme, userinfo, sub, domain, port, path, (sc, ui, sb, d, po, pa) => {
        const host = `${sb}${d}`.toLowerCase();
        const onDomain = DOMAINS.some((x) => host === x || host.endsWith(`.${x}`));
        const cleanPath = !/[^\x21-\x7e]|\\/.test(pa);
        const expected = sc.toLowerCase() === "https" && ui === "" && ["", ":443"].includes(po) && onDomain && cleanPath;
        expect(isAllowedPostedLink(`${sc}://${ui}${sb}${d}${po}${pa}`, DOMAINS)).toBe(expected);
      }),
      { numRuns: 500 },
    );
  });

  it("never accepts an arbitrary string that is not https or not on a declared host (soundness)", () => {
    const pieces = fc.constantFrom("https://", "http://", "x.com", "twitter.com", "evil.com", "www.", ".", "@", "\\", ":", ":443", "/", "?", "#", "%2e", "%2f", " ", "ñ", "a", "1", "-");
    fc.assert(
      fc.property(fc.oneof(fc.string({ maxLength: 40 }), fc.array(pieces, { maxLength: 10 }).map((p) => p.join(""))), (value) => {
        if (!isAllowedPostedLink(value, DOMAINS)) return;
        // Whatever is accepted starts with https://, has no @ or backslash or non-ASCII character, and its host is declared.
        expect(value.toLowerCase().startsWith("https://")).toBe(true);
        expect(/[@\\\s]|[^\x21-\x7e]/.test(value.slice(8).split(/[/?#]/, 1)[0])).toBe(false);
        const host = value.slice(8).split(/[/?#]/, 1)[0].replace(/:(443)?$/, "").toLowerCase();
        expect(DOMAINS.some((x) => host === x || host.endsWith(`.${x}`))).toBe(true);
        expect(/[\\\s]|[^\x21-\x7e]/.test(value)).toBe(false);
      }),
      { numRuns: 2000 },
    );
  });
});
