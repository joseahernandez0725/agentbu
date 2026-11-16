/** Wire types, mirroring skeleton/backend/contentbu/schemas.py (snake_case JSON). */
export type IdeaStatus = "new" | "used" | "rejected";
export type PostStatus = "draft" | "approved" | "posted";

export interface SourceLink {
  url: string;
  title: string;
}

export interface Capture {
  id: string;
  business_id: string;
  source_type: string;
  content: string;
  classification: string;
  created_at: string;
  source_url?: string;
  source_title?: string;
  origin_app?: string;
  captured_at?: string | null;
  sources?: SourceLink[];
  verified?: boolean;
  /** "" for a text capture, "photo" for a photo of the owner's job. */
  media_type?: string;
  owner_note?: string;
  photo_description?: string;
  /** Where the photo is read, relative to the API base. Present only for a photo capture. */
  photo_url?: string | null;
}

export interface Idea {
  id: string;
  business_id: string;
  status: IdeaStatus;
  title: string;
  summary: string;
  captures: Capture[];
  created_at: string;
  updated_at: string;
}

/** Either a personal-discard result or the idea created from the capture. */
export interface CaptureSubmitResult {
  discarded_count?: number;
  override_available?: boolean;
  idea?: Idea;
}

/** Origin of the capture a claim maps to (`ClaimOut.source`). */
export interface ClaimSource {
  id: string;
  source_type: string;
  source_url?: string;
  source_title?: string;
  origin_app?: string;
  captured_at?: string | null;
  sources?: SourceLink[];
  verified?: boolean;
}

export interface Claim {
  id: string;
  text: string;
  source_capture_id: string;
  source?: ClaimSource | null;
}

export interface AdvisoryFlag {
  id: string;
  rule: string;
  reason: string;
}

/** One failed deterministic check. `check` is an internal slug: never show it to the owner. */
export interface FailedCheck {
  check: string;
  reason: string;
  data: Record<string, unknown>;
}

/** A network of the business's style pack (from `GET /networks`). */
export interface Network {
  slug: string;
  display_name: string;
  max_length: number;
  /** Where the owner posts (https). Empty: no link. */
  open_url: string;
  /** The query parameter that carries prefilled text, or "" when the network documents none. */
  text_param: string;
  /** Host names a public post link may be on. */
  post_domains: string[];
}

export interface ContentPost {
  id: string;
  business_id: string;
  idea_id: string;
  post_text: string;
  /** language -> text, in the post's order; `post_text` is the first one. */
  texts?: Record<string, string>;
  /** The Caption: the texts joined the way the networks' limits count them. What copy, share and open hand out. */
  caption: string;
  network: string;
  status: PostStatus;
  deterministic_compliant: boolean;
  non_compliance_reason: string | null;
  failed_checks: FailedCheck[];
  claims: Claim[];
  advisory_flags: AdvisoryFlag[];
  /** The photo of the post (a post from a photo idea), read from `photo_url`. */
  photo_capture_id?: string | null;
  photo_url?: string | null;
  /** When the owner marked the post posted, and the public link they pasted (both absent until then). */
  posted_at?: string | null;
  posted_url?: string | null;
  created_at: string;
  updated_at: string;
}

export interface DroppedClaim {
  text: string;
  source_capture_id: string;
  reason: string;
  /** Stable reason (`unresolved_source`, `search_query`); the text shown comes from the language table. */
  code?: string;
}

export interface GeneratedPost extends ContentPost {
  dropped_claims: DroppedClaim[];
}

/** `GET /app`: how the PWA configures itself for the business's industry. No profile content. */
export interface AppSetup {
  /** The business's name (the device labels a business it only knows by id with it). */
  business_name: string;
  industry: string;
  /** Capture screens the industry offers; the first is home. */
  capture_inputs: string[];
  /** Languages the industry supports, in order. */
  languages: string[];
  /** The business's default languages for a new post (resolved: never empty). */
  default_languages: string[];
  owner_language: string;
  networks: Network[];
}

/** The business profile as `GET`/`PUT /profile` carry it (fields the PWA does not edit pass through). */
export interface Profile {
  id?: string;
  business_id?: string;
  created_at?: string;
  updated_at?: string;
  name: string;
  default_languages: string[];
  [field: string]: unknown;
}
/** `GET /me`: which business a `pwa` token belongs to. */
export interface BusinessInfo {
  id: string;
  name: string;
  industry: string;
}
/** `GET /demo-businesses`: a public demo business of the deployment. */
export interface DemoBusiness {
  id: string;
  name: string;
}
