import { describe, expect, it } from "vitest";
import { en } from "../i18n/en";
import { es } from "../i18n/es";
import { ApiError, describeError } from "./client";

describe("the daily Nebius limit", () => {
  const error = new ApiError(503, "daily_limit_reached");
  it("is explained in plain words in English and in Spanish, not as a generic failure", () => {
    expect(describeError(en, error)).toBe(en.errors.dailyLimitReached);
    expect(describeError(es, error)).toBe(es.errors.dailyLimitReached);
    expect(en.errors.dailyLimitReached).not.toBe(en.errors.generic);
    expect(es.errors.dailyLimitReached).not.toBe(es.errors.generic);
    expect(en.errors.dailyLimitReached).toMatch(/daily limit/i);
    expect(es.errors.dailyLimitReached).toMatch(/límite diario/i);
  });
});
