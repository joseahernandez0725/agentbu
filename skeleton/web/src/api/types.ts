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
}

export interface ContentPost {
  id: string;
  business_id: string;
  idea_id: string;
  post_text: string;
  network: string;
  status: PostStatus;
  deterministic_compliant: boolean;
  non_compliance_reason: string | null;
  failed_checks: FailedCheck[];
  claims: Claim[];
  advisory_flags: AdvisoryFlag[];
  created_at: string;
  updated_at: string;
}

export interface DroppedClaim {
  text: string;
  source_capture_id: string;
  reason: string;
}

export interface GeneratedPost extends ContentPost {
  dropped_claims: DroppedClaim[];
}
