/** Runtime configuration, read from Vite env vars (see `.env.example`). */
export const API_BASE_URL: string = import.meta.env.VITE_API_BASE_URL ?? "/api";

/** The business the app is scoped to. This milestone has a single business, loaded by the seed CLI. */
export const BUSINESS_ID: string = import.meta.env.VITE_BUSINESS_ID ?? "";

/** Networks of the professional-services style pack (the only pack in this milestone). */
export const NETWORKS: { slug: string; label: string }[] = [
  { slug: "linkedin", label: "LinkedIn" },
  { slug: "x", label: "X" },
];
