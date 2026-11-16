import type { SendFailure } from "./ports";
import type { DraftProblem } from "./send/payload";
import type { OriginalReason } from "./summary/summarize";
/**
 * Every owner-facing string of the module, in English. The PWA supplies its own tables (English and Spanish) that satisfy the
 * same `Strings` type, so the module has no Spanish of its own. Plain words; no internal ids or status codes.
 */
export interface Strings {
  title: string;
  tagline: string;
  pasteLabel: string;
  pastePlaceholder: string;
  linkLabel: string;
  check: string;
  checking: string;
  /** What this computer will do, before a check. */
  deviceAvailable: string;
  deviceDownloadable: string;
  deviceDownloading: string;
  deviceUnavailable: string;
  noModelSetup: string;
  downloadButton: string;
  downloadProgress: (percent: number) => string;
  /** The line that says what ran. */
  modeDevice: string;
  modeRules: string;
  modeOwner: string;
  modeFellBack: string;
  tryModelAgain: string;
  personalTitle: string;
  personalHelp: string;
  forMyBusiness: string;
  startOver: string;
  askTitle: string;
  askHelp: string;
  askYes: string;
  askNo: string;
  readyTitle: string;
  readyBody: string;
  readyBasic: string;
  noteLabel: string;
  copyNote: string;
  copied: string;
  copyFailed: string;
  ledgerTitle: string;
  ledgerEmpty: string;
  ledgerDiscarded: string;
  ledgerSummarizedDevice: string;
  ledgerSummarizedCloud: string;
  ledgerSent: string;
  about: string;
  failed: string;
  // -- summary (task 6)
  summarizingDevice: string;
  summarizingCloud: string;
  summarizingWaiting: string;
  summaryElapsed: (seconds: number) => string;
  cancelSummary: string;
  consentTitle: string;
  consentWhat: string;
  consentTo: string;
  consentTerms: string;
  consentRegion: string;
  consentChange: string;
  consentAllow: string;
  consentDecline: string;
  // -- review and send (tasks 6 and 7)
  reviewTitle: string;
  reviewHelp: string;
  originalLabel: string;
  summarizedDevice: string;
  summarizedCloud: string;
  noteIsOriginal: (reason: OriginalReason) => string;
  send: string;
  sending: string;
  sentTitle: (ideaTitle: string) => string;
  sentDiscarded: string;
  sendError: (reason: SendFailure | DraftProblem) => string;
  // -- settings
  settingsTitle: string;
  cloudSwitch: string;
  cloudSwitchHelp: string;
  cloudUnavailable: string;
  backendLabel: string;
  tokenLabel: string;
  tokenNote: string;
  tokenSaved: string;
  settingsSave: string;
  settingsClear: string;
  settingsSaved: string;
  settingsCleared: string;
  backendInvalid: string;
}

export const en: Strings = {
  title: "Private capture",
  tagline: "Personal things never leave your computer. Only what is about your business becomes content.",
  pasteLabel: "Paste what you researched",
  pastePlaceholder: "A text you read or asked an AI about",
  linkLabel: "Link it came from (optional)",
  check: "Check",
  checking: "Checking on this computer…",
  deviceAvailable: "A model on this computer will check your text. It does not go online.",
  deviceDownloadable: "A model can be downloaded to check your text on this computer. Until then, simple rules do it.",
  deviceDownloading: "The model is still downloading. Simple rules check your text meanwhile.",
  deviceUnavailable: "Simple rules on this computer will check your text. Nothing leaves it before you decide.",
  noModelSetup: "This copy has no setup for the on-device model, so simple rules check your text.",
  downloadButton: "Download the on-device model",
  downloadProgress: (p) => `Downloading the model… ${p}%`,
  modeDevice: "Checked by the model on this computer",
  modeRules: "Checked by simple rules on this computer",
  modeOwner: "You decided",
  modeFellBack: "The model could not check this text, so simple rules were used.",
  tryModelAgain: "Try the model again",
  personalTitle: "Kept on this computer and dropped. Nothing was sent.",
  personalHelp: "If this is about your business after all, you can keep it.",
  forMyBusiness: "It's for my business",
  startOver: "Start over",
  askTitle: "Is this about your business?",
  askHelp: "The simple rules could not tell. You decide. Nothing has left this computer.",
  askYes: "Yes, it's about my business",
  askNo: "No, it's personal",
  readyTitle: "Ready",
  readyBody: "Your text passed the check. It has not been sent anywhere.",
  readyBasic: "Without the on-device model, the note is your original text. Shorten it by hand if you like.",
  noteLabel: "Note (you can edit it)",
  copyNote: "Copy note",
  copied: "Copied.",
  copyFailed: "Could not copy. Select the note and copy it by hand.",
  ledgerTitle: "This session",
  ledgerEmpty: "Nothing yet this session",
  ledgerDiscarded: "Discarded on this computer",
  ledgerSummarizedDevice: "Summarized on this computer",
  ledgerSummarizedCloud: "Summarized in the cloud",
  ledgerSent: "Sent to ContentBu",
  about:
    "Desktop Chrome with the on-device model checks your text with an AI model that stays on your computer. Everywhere else, simple rules and your own answer do the same job.",
  failed: "Something went wrong while checking. Nothing was sent.",
  summarizingDevice: "Summarizing on this computer…",
  summarizingCloud: "Summarizing in the cloud (Google Gemini)…",
  summarizingWaiting: "Getting ready…",
  summaryElapsed: (s) => `${s} s`,
  cancelSummary: "Cancel and keep my original text",
  consentTitle: "Summarize in the cloud?",
  consentWhat: "This computer cannot summarize your text. The cloud can. Only the business text you pasted would be sent, after the check. Your link and your token are never sent.",
  consentTo: "It goes to Google Gemini.",
  consentTerms: "On the free plan Google may use it to improve its products, and people at Google may read it.",
  consentRegion: "People in the EEA, Switzerland and the United Kingdom are not covered by that plan, so the cloud summary stays off there.",
  consentChange: "You can change this answer in Settings.",
  consentAllow: "Allow cloud summary",
  consentDecline: "Not now",
  reviewTitle: "Review the note",
  reviewHelp: "Check the note against your original text, fix anything, and send it. Nothing leaves this computer until you click Send.",
  originalLabel: "Your original text (read only)",
  summarizedDevice: "Summarized on this computer",
  summarizedCloud: "Summarized in the cloud (Google Gemini)",
  noteIsOriginal: (reason) => {
    switch (reason) {
      case "no-model":
        return "The summary is the original text because this computer cannot run the on-device model. Shorten it by hand if you like.";
      case "model-not-ready":
        return "The summary is the original text because the on-device model is not ready yet. Shorten it by hand if you like.";
      case "region":
        return "The summary is the original text because the cloud summary is not available where you are, or right now.";
      case "cancelled":
        return "The summary is the original text because you cancelled.";
      case "timeout":
        return "The summary is the original text because the summary took too long.";
      case "empty":
        return "The summary is the original text because the model gave no answer.";
      case "not-honest":
        return "The summary is the original text because the model's summary had a number that your text does not have.";
      default:
        return "The summary is the original text because the model could not summarize it.";
    }
  },
  send: "Send to ContentBu",
  sending: "Sending…",
  sentTitle: (title) => `Saved. It became an idea: ${title}`,
  sentDiscarded: "ContentBu also judged it personal, so it was not saved.",
  sendError: (reason) => {
    switch (reason) {
      case "unauthorized":
        return "The token is wrong or was revoked. Check it in Settings. Your note is still here.";
      case "forbidden":
        return "This token cannot be used here. Check it in Settings. Your note is still here.";
      case "rate-limited":
        return "Too many captures for now. Try again later. Your note is still here.";
      case "invalid":
        return "The text is too long or the link is not valid. Your note is still here.";
      case "not-configured":
        return "Add the ContentBu address and your token in Settings first. Your note is still here.";
      case "empty-note":
        return "The note is empty. Write something or start over.";
      case "note-too-long":
        return "The note is too long to save. Shorten it. Your note is still here.";
      case "bad-link":
        return "The link must start with http:// or https://. Your note is still here.";
      default:
        return "Could not reach ContentBu. Nothing was lost. Try again.";
    }
  },
  settingsTitle: "Settings",
  cloudSwitch: "Allow cloud summary",
  cloudSwitchHelp: "Off by default. When on, a text this computer cannot summarize goes to Google Gemini. Only the business text, after the check.",
  cloudUnavailable: "The cloud summary is not available where you are, or right now.",
  backendLabel: "ContentBu address",
  tokenLabel: "Token",
  tokenNote: "Saved in this browser only. It is never shown again.",
  tokenSaved: "A token is saved in this browser.",
  settingsSave: "Save",
  settingsClear: "Clear",
  settingsSaved: "Saved.",
  settingsCleared: "Cleared.",
  backendInvalid: "The address must start with http:// or https://.",
};
