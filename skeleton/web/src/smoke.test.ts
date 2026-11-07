import fc from "fast-check";
import { describe, expect, it } from "vitest";

describe("test tooling smoke", () => {
  it("runs vitest under jsdom", () => {
    expect(document.createElement("div")).toBeInstanceOf(HTMLElement);
  });

  it("runs fast-check properties", () => {
    fc.assert(fc.property(fc.array(fc.integer()), (xs) => [...xs].reverse().reverse().join() === xs.join()));
  });
});
