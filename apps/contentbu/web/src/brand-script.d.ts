// Types of `.kiro/scripts/brand_core.mjs`, the pure module of the brand script, which src/brandScript.test.ts imports.
declare module "*/brand_core.mjs" {
  export interface MainColour {
    hex: string;
    weight: number;
  }
  export interface AccentChoice {
    accent: string;
    adjusted: boolean;
    original?: string;
  }
  export interface BrandFile {
    version: 1;
    colors: string[];
    accent: string;
    adjusted: boolean;
    original?: string;
    source: string;
  }
  export const MIN_CONTRAST: number;
  export function parseLogoPath(path: string): { industry: string; business: string; extension: "svg" | "png" } | null;
  export function isDemoBusiness(business: string, allowlist: unknown): boolean;
  export function toHex(r: number, g: number, b: number): string;
  export function fromHex(hex: string): number[];
  export function toHsl(hex: string): [number, number, number];
  export function fromHsl(h: number, s: number, l: number): string;
  export function extractColors(rgba: ArrayLike<number>, maxColors?: number): MainColour[];
  export function chooseAccent(colors: MainColour[], bg: string, surface: string): AccentChoice;
  export function buildBrand(colors: MainColour[], bg: string, surface: string, source: string): BrandFile;
}
