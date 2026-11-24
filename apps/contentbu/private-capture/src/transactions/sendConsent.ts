/**
 * The consent to send the rows of "Goes to the cloud" to the owner's business (business-data, task 8). Off until accepted, asked once,
 * stored on this device under its own key, separate from the consent of the cloud summary (`pc.tx.cloudSummary`) and of the note summary
 * (`pc.cloud`). Changing it is always possible.
 */
import type { StoragePort } from "../ports";

/** `pc.tx.send` in storage: `"on"`, `"off"` or absent (not asked yet). */
export const SEND_CONSENT_KEY = "pc.tx.send";
export type SendConsent = "on" | "off" | "unasked";

export function readSendConsent(storage: StoragePort): SendConsent {
  const v = storage.get(SEND_CONSENT_KEY);
  return v === "on" ? "on" : v === "off" ? "off" : "unasked";
}
export function writeSendConsent(storage: StoragePort, allow: boolean): void {
  storage.set(SEND_CONSENT_KEY, allow ? "on" : "off");
}
