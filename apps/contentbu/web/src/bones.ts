import type { Claim } from "./api/types";

/** A claim stands on a bone (its source) or on a broken bone (skeleton-theme spec, Requirement 5). */
export type BoneMark = "bone" | "broken";

/**
 * "broken" when the claim's capture has no source (`verified === false`, the case the number check refuses until the owner adds
 * one); otherwise "bone". A claim always points to a capture, and the screen already shows that capture when it has no link.
 */
export function boneOf(claim: Pick<Claim, "source">): BoneMark {
  return claim.source?.verified === false ? "broken" : "bone";
}
