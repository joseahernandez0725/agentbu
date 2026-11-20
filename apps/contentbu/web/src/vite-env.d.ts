/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_API_BASE_URL?: string;
  readonly VITE_BUSINESS_ID?: string;
  /** JSON `{"<demo business id>": "<business folder name>"}`: which demo business takes which brand (read at build time). */
  readonly VITE_DEMO_BRANDS?: string;
}
