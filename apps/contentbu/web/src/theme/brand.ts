/**
 * A business's brand (lean-base spec, Requirement 13): the accent taken from its logo by `.kiro/scripts/brand_from_logo.mjs`
 * (`brand.json` next to the logo, in the business's `brand/` folder of the shared industries).
 *
 * The PWA applies, in order: the business's brand, then its industry's theme (`accent.ts`), then the default green. How it learns
 * which brand belongs to a business is a **build-time map**, not the database: `VITE_DEMO_BRANDS`, a JSON object
 * `{"<business id>": "<business folder name>"}` read when the app is built. A business that is not in the map has no brand. Only
 * brand folders of invented demo businesses are tracked by git (a test checks it), and a real business's id is never put in the map.
 * This file names no industry and no business (K9).
 */
export interface BusinessBrand {
  /** `#rrggbb`: it passed the theme's contrast rules when the script wrote it (a test checks every tracked brand again). */
  accent: string;
}

const HEX = /^#[0-9a-fA-F]{6}$/;
const FOLDER = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;
const BRAND_PATH = /^(?:\.\.\/)+agentbu\/industries\/[a-z0-9]+(?:-[a-z0-9]+)*\/businesses\/([a-z0-9]+(?:-[a-z0-9]+)*)\/brand\/brand\.json$/;

/** A brand.json that is version 1 with an `#rrggbb` accent; anything else is not a brand. */
export function parseBrand(content: unknown): BusinessBrand | null {
  if (typeof content !== "object" || content === null) return null;
  const { version, accent } = content as { version?: unknown; accent?: unknown };
  return version === 1 && typeof accent === "string" && HEX.test(accent) ? { accent } : null;
}

/** `../../../../../agentbu/industries/<industry>/businesses/<business>/brand/brand.json` → the business folder's brand. */
export function brandsFromFiles(files: Record<string, unknown>): Record<string, BusinessBrand> {
  const brands: Record<string, BusinessBrand> = {};
  for (const [path, content] of Object.entries(files)) {
    const folder = BRAND_PATH.exec(path)?.[1];
    const brand = parseBrand(content);
    if (folder && brand) brands[folder] = brand;
  }
  return brands;
}

/** The build-time map from a business id to its folder name. Anything that is not a JSON object of such pairs is an empty map. */
export function parseBrandIds(raw: string | undefined): Record<string, string> {
  if (!raw) return {};
  let value: unknown;
  try {
    value = JSON.parse(raw);
  } catch {
    return {};
  }
  if (typeof value !== "object" || value === null || Array.isArray(value)) return {};
  const ids: Record<string, string> = {};
  for (const [id, folder] of Object.entries(value)) {
    if (id !== "" && typeof folder === "string" && FOLDER.test(folder)) ids[id] = folder;
  }
  return ids;
}

/** The brand of a business, or null: no id, an id not in the map, or a folder with no valid brand. */
export function brandFor(
  businessId: string | null,
  ids: Record<string, string>,
  brands: Record<string, BusinessBrand>,
): BusinessBrand | null {
  if (businessId === null || !Object.hasOwn(ids, businessId)) return null;
  const folder = ids[businessId];
  return Object.hasOwn(brands, folder) ? brands[folder] : null;
}

/** The brands of the shared industries' business folders, read when the app is built. */
export const BRANDS: Record<string, BusinessBrand> = brandsFromFiles(
  import.meta.glob("../../../../../agentbu/industries/*/businesses/*/brand/brand.json", { eager: true, import: "default" }),
);

/** The map of this build (`VITE_DEMO_BRANDS`); empty when it is not set. */
export const BRAND_IDS: Record<string, string> = parseBrandIds(import.meta.env.VITE_DEMO_BRANDS);
