import type { FailedCheck } from "./api/types";
import { en, languageName, type Strings } from "./i18n";

/** Shown when a post is not compliant but we cannot explain why (unknown check, legacy row). */
export const GENERIC_NON_COMPLIANCE = en.checks.generic;

// A number as the server reports it: as written (`$1,000`, `2.5`, `15%`). Same shape as the backend's pattern.
const WRITTEN_NUMBER = /^[$\u20ac\u00a3]?\d+(?:[.,]\d+)*%?$/;

function describeOne(check: FailedCheck, t: Strings): string {
  const data = check.data ?? {};
  if (check.check === "number_coverage" && Array.isArray(data.numbers)) {
    const numbers = data.numbers.filter((n): n is string => typeof n === "string" && WRITTEN_NUMBER.test(n));
    if (numbers.length > 0) {
      const base = t.checks.numbersNoSource(numbers.join(", "));
      const unverified = Array.isArray(data.unverified_numbers)
        ? data.unverified_numbers.filter((n): n is string => typeof n === "string" && WRITTEN_NUMBER.test(n))
        : [];
      return unverified.length > 0
        ? `${base} ${t.checks.numbersUnverified(unverified.join(", "))}`
        : base;
    }
  }
  if (check.check === "length_limit") {
    const { length, max_length: max, network } = data;
    if (typeof length === "number" && typeof max === "number" && length > max) {
      const where = typeof network === "string" && network.length <= 40 ? network : t.checks.thisNetwork;
      return t.checks.tooLong(length, where, max, length - max);
    }
  }
  if (check.check === "required_lines") {
    if (typeof data.rule_data_error === "string" && data.rule_data_error.length <= 60) {
      return t.checks.ruleDataError(data.rule_data_error);
    }
    const missing = Array.isArray(data.missing) ? data.missing : [];
    const messages = missing.flatMap((entry: unknown) => {
      const { language, line } = (entry ?? {}) as { language?: unknown; line?: unknown };
      return typeof language === "string" && typeof line === "string" && line.length <= 200
        ? [t.checks.requiredLineMissing(languageName(t, language), line)]
        : [];
    });
    if (messages.length > 0) return messages.join(" ");
  }
  if (check.check === "own_voice") {
    const claims = Array.isArray(data.claims) ? data.claims : [];
    const sentences = claims.flatMap((entry: unknown) => {
      const { text } = (entry ?? {}) as { text?: unknown };
      return typeof text === "string" && text.length > 0 && text.length <= 500 ? [`“${text.trim()}”`] : [];
    });
    if (sentences.length > 0) return t.checks.ownVoice(sentences.join(" "));
  }
  return t.checks.generic;
}

/**
 * Plain-language messages for a post's failed checks, one per check (duplicates removed).
 * Never contains a check slug or an id: unknown checks get a generic sentence.
 * A non-compliant post with no structured checks still gets one message.
 */
export function describeFailedChecks(checks: FailedCheck[], t: Strings = en): string[] {
  const messages = [...new Set(checks.map((check) => describeOne(check, t)))];
  return messages.length > 0 ? messages : [t.checks.generic];
}
