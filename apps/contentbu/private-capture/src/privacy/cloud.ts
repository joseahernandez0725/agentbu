/**
 * The cloud switch. Three things must all be true before any cloud call: the region parameter allows it, the owner accepted, and the
 * device cannot summarize. `cloudAllowed` is the only input to the choice between the device-only and the hybrid model.
 */
import type { StoragePort } from "../ports";
import type { DeviceState } from "../types";
/** `pc.cloud` in storage: `"on"`, `"off"` or absent (not asked yet). Kept in this browser only. */
export const CLOUD_KEY = "pc.cloud";
export type CloudConsent = "on" | "off" | "unasked";
export function readConsent(storage: StoragePort): CloudConsent {
  const v = storage.get(CLOUD_KEY);
  return v === "on" ? "on" : v === "off" ? "off" : "unasked";
}
export function writeConsent(storage: StoragePort, allow: boolean): void {
  storage.set(CLOUD_KEY, allow ? "on" : "off");
}
/** Absent or off means no cloud, and a region parameter that is not exactly `true` means no cloud. */
export function cloudAllowed(input: { regionAllowed: boolean; consent: CloudConsent }): boolean {
  return input.regionAllowed === true && input.consent === "on";
}
/** Which model writes the summary: the device when it is ready, else the cloud if allowed, else nobody (the original is the Note). */
export function chooseSummaryMode(input: { device: DeviceState; regionAllowed: boolean; consent: CloudConsent }): "device" | "cloud" | "none" {
  if (input.device === "available") return "device";
  return cloudAllowed(input) ? "cloud" : "none";
}
