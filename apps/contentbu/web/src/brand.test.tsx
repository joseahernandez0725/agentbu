// Feature: lean-base, Requirement 13 (the PWA uses the brand, then the industry's theme, then the default green)
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render } from "@testing-library/react";
import fc from "fast-check";
import { MemoryRouter } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiProvider } from "./api/ApiContext";
import type { Api } from "./api/client";
import type { AppSetup } from "./api/types";
import { App } from "./App";
import { StaticAppSetup } from "./AppSetup";
import { BusinessProvider } from "./BusinessProvider";
import { LocaleProvider } from "./i18n";
import { BRAND_IDS, BRANDS, brandFor, brandsFromFiles, parseBrand, parseBrandIds } from "./theme/brand";

afterEach(() => {
  cleanup();
  localStorage.clear();
});

const ID = "11111111-2222-3333-4444-555555555555";
const OTHER = "99999999-2222-3333-4444-555555555555";
const brands = { "a-shop": { accent: "#3984da" } };
const ids = { [ID]: "a-shop" };

const setup = (industry: string): AppSetup => ({
  business_name: "Test Co",
  industry,
  capture_inputs: ["text"],
  languages: ["en"],
  default_languages: ["en"],
  owner_language: "en",
  networks: [],
});

/** Renders the app as business `id` (the device's default business). */
function renderAs(id: string, industry: string, props: Parameters<typeof App>[0] = { brands, brandIds: ids }) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const api = {
    listIdeas: vi.fn(() => new Promise(() => {})),
    listNetworks: vi.fn(() => new Promise(() => {})),
    listDemoBusinesses: vi.fn(() => new Promise(() => {})),
  } as unknown as Api;
  const { container } = render(
    <QueryClientProvider client={client}>
      <BusinessProvider defaultId={id} api={api}>
        <ApiProvider api={api}>
          <StaticAppSetup value={setup(industry)}>
            <LocaleProvider defaultLanguage="en">
              <MemoryRouter initialEntries={["/ideas"]}>
                <App {...props} />
              </MemoryRouter>
            </LocaleProvider>
          </StaticAppSetup>
        </ApiProvider>
      </BusinessProvider>
    </QueryClientProvider>,
  );
  return container.querySelector(".app") as HTMLElement;
}

describe("the order: brand, then the industry's theme, then green", () => {
  it("applies the brand of a business that is in the build-time map", () => {
    const root = renderAs(ID, "a-trade-with-no-theme");
    expect(root).toHaveAttribute("data-accent", "brand");
    expect(root.style.getPropertyValue("--accent")).toBe("#3984da");
  });

  it("beats the industry's own theme", () => {
    const root = renderAs(ID, "construction");
    expect(root.style.getPropertyValue("--accent")).toBe("#3984da");
    expect(root).toHaveAttribute("data-accent", "brand");
  });

  it("leaves a business that is not in the map to the industry's theme", () => {
    const root = renderAs(OTHER, "construction");
    expect(root).toHaveAttribute("data-accent", "orange");
    expect(root.style.getPropertyValue("--accent")).toBe("");
  });

  it("leaves a business with no theme and no brand on the default green", () => {
    const root = renderAs(OTHER, "an-industry-with-no-theme");
    expect(root).toHaveAttribute("data-accent", "green");
    expect(root.style.getPropertyValue("--accent")).toBe("");
  });

  it("falls back to the theme when the map names a folder that has no brand", () => {
    const root = renderAs(ID, "construction", { brands: {}, brandIds: ids });
    expect(root).toHaveAttribute("data-accent", "orange");
  });

  it("changes nothing in this build: no brand is applied without VITE_DEMO_BRANDS", () => {
    expect(BRAND_IDS).toEqual({});
    expect(Object.keys(BRANDS).length).toBeGreaterThan(0);
    const root = renderAs(ID, "construction", {});
    expect(root).toHaveAttribute("data-accent", "orange");
  });
});

describe("reading the brand files and the map", () => {
  it("keeps only brand.json files of a business's brand folder with a valid accent", () => {
    const brands = brandsFromFiles({
      "../../../../../agentbu/industries/a-trade/businesses/a-shop/brand/brand.json": { version: 1, accent: "#3984da" },
      "../../../../../agentbu/industries/a-trade/businesses/bad-accent/brand/brand.json": { version: 1, accent: "blue" },
      "../../../../../agentbu/industries/a-trade/businesses/old/brand/brand.json": { version: 2, accent: "#3984da" },
      "../../../../../agentbu/industries/a-trade/businesses/a-shop/brand/other.json": { version: 1, accent: "#3984da" },
      "./brand.json": { version: 1, accent: "#3984da" },
    });
    expect(brands).toEqual({ "a-shop": { accent: "#3984da" } });
  });

  it("takes an accent only as #rrggbb (property)", () => {
    fc.assert(
      fc.property(fc.anything(), (value) => {
        const out = parseBrand({ version: 1, accent: value });
        return out === null || (typeof value === "string" && /^#[0-9a-fA-F]{6}$/.test(value));
      }),
    );
    expect(parseBrand(null)).toBeNull();
    expect(parseBrand("#3984da")).toBeNull();
  });

  it("reads the map as a JSON object of id to folder name, and nothing else (property)", () => {
    expect(parseBrandIds(JSON.stringify({ [ID]: "a-shop" }))).toEqual({ [ID]: "a-shop" });
    expect(parseBrandIds(undefined)).toEqual({});
    expect(parseBrandIds("")).toEqual({});
    expect(parseBrandIds("not json")).toEqual({});
    expect(parseBrandIds("[1,2]")).toEqual({});
    expect(parseBrandIds(JSON.stringify({ [ID]: "../escape", x: 5, "": "a-shop" }))).toEqual({});
    fc.assert(
      fc.property(fc.string(), (raw) => {
        const map = parseBrandIds(raw);
        return Object.values(map).every((v) => /^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(v));
      }),
    );
  });

  it("gives no brand to a missing id, an id not in the map, or a name like Object.prototype's (property)", () => {
    expect(brandFor(null, ids, brands)).toBeNull();
    expect(brandFor(OTHER, ids, brands)).toBeNull();
    expect(brandFor("__proto__", ids, brands)).toBeNull();
    expect(brandFor("constructor", ids, brands)).toBeNull();
    expect(brandFor(ID, ids, brands)).toEqual({ accent: "#3984da" });
    fc.assert(fc.property(fc.string(), (id) => { fc.pre(id !== ID); return brandFor(id, ids, brands) === null; }));
  });
});
