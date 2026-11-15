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
};
