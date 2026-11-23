/**
 * The owner's Merchant_Rules: a label (and, later, a percentage) saved on this device for one Merchant_Key. They never leave the
 * device: not in a request, a Firebase call, a log line or an Outbound_Row. Stored only under one key of this module, validated on
 * read (a damaged value is dropped, never trusted), and holding Merchant_Keys, labels, percentages and a date, nothing else.
 */
import type { StoragePort } from "../ports";
import type { MerchantRule } from "./types";

export const RULES_KEY = "pc.tx.rules";
const LABELS = ["business", "personal", "mixed"] as const;

function validRule(value: unknown): MerchantRule | null {
  if (!value || typeof value !== "object") return null;
  const v = value as Record<string, unknown>;
  if (!(LABELS as readonly unknown[]).includes(v.label)) return null;
  if (typeof v.at !== "string" || v.at.length > 40) return null;
  if (v.percent !== undefined && !(Number.isInteger(v.percent) && (v.percent as number) >= 1 && (v.percent as number) <= 99)) return null;
  if (v.label !== "mixed" && v.percent !== undefined) return null;
  return { label: v.label as MerchantRule["label"], ...(v.percent !== undefined ? { percent: v.percent as number } : {}), at: v.at };
}

export function loadRules(storage: StoragePort): Record<string, MerchantRule> {
  const raw = storage.get(RULES_KEY);
  if (raw === null) return {};
  let parsed: unknown;
  try { parsed = JSON.parse(raw); } catch { return {}; }
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) return {};
  const out: Record<string, MerchantRule> = {};
  for (const [key, value] of Object.entries(parsed as Record<string, unknown>)) {
    if (key === "" || key.length > 200 || !/\|(?:in|out)$/.test(key)) continue;
    const rule = validRule(value);
    if (rule) out[key] = rule;
  }
  return out;
}

export function saveRules(storage: StoragePort, rules: Readonly<Record<string, MerchantRule>>): void {
  if (Object.keys(rules).length === 0) storage.remove(RULES_KEY);
  else storage.set(RULES_KEY, JSON.stringify(rules));
}

export function setRule(storage: StoragePort, key: string, rule: MerchantRule): Record<string, MerchantRule> {
  const rules = { ...loadRules(storage), [key]: rule };
  saveRules(storage, rules);
  return rules;
}

export function deleteRule(storage: StoragePort, key: string): Record<string, MerchantRule> {
  const rules = { ...loadRules(storage) };
  delete rules[key];
  saveRules(storage, rules);
  return rules;
}

export function clearRules(storage: StoragePort): void {
  storage.remove(RULES_KEY);
}
