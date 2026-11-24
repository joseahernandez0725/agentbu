// English strings of the transactions screen (the Minimal_Page). The Spanish table (`strings.tx.es.ts`) has the same interface; a
// parity test fails on a missing key, an empty value or a value equal to the English one (except the allow list).
// Every owner-facing string of `transactions.ts` comes from one of the two tables.
import type { IntakeProblem, RowErrorKind } from "../src/transactions/intake";
import type { Label, LabelSource } from "../src/transactions/types";

export interface TxStrings {
  languageName: string;
  title: string;
  intro: string;
  privacyNote: string;
  chooseFile: string;
  useExample: string;
  exampleNote: string;
  backToCapture: string;
  emptyState: string;
  loading: string;
  chooseAnother: string;
  problems: Record<IntakeProblem, string>;
  mappingTitle: string;
  mappingHelp: string;
  sourceSaved: string;
  sourceGuessed: string;
  sourceExample: string;
  sourceNone: string;
  previewTitle: string;
  colDate: string;
  colDescription: string;
  amountKind: string;
  amountSigned: string;
  amountSplit: string;
  colAmount: string;
  colIn: string;
  colOut: string;
  pickColumn: string;
  flipSign: string;
  dateFormat: string;
  delimiter: string;
  delimiterNames: Record<string, string>;
  dataRows: (n: number) => string;
  continue: string;
  back: string;
  readyTitle: (n: number) => string;
  ambiguousNote: (n: number) => string;
  errorsTitle: (shown: number, total: number) => string;
  rowError: (row: number, kind: RowErrorKind) => string;
  startOver: string;
  // The check
  businessLineLabel: string;
  businessLineHelp: string;
  businessLineExample: string;
  businessLineCount: (n: number) => string;
  businessLineEmpty: string;
  stateAvailable: string;
  stateDownloadable: string;
  stateDownloading: string;
  stateUnavailable: string;
  /** Shown under `stateUnavailable`: the page still works, nothing is sent, and how to turn the model on in desktop Chrome. */
  stateUnavailableWorks: string;
  stateUnavailableHow: string;
  downloadButton: string;
  downloadProgress: (percent: number) => string;
  checkButton: string;
  checking: (done: number, total: number) => string;
  checkingNote: string;
  cancel: string;
  cancelled: string;
  // The columns
  answeredOnDevice: string;
  modeModel: string;
  modeRules: string;
  modeFailed: (n: number) => string;
  columnsTitle: string;
  staysHeading: string;
  cloudHeading: string;
  staysTab: (n: number) => string;
  cloudTab: (n: number) => string;
  countsLine: (stays: number, cloud: number, toConfirm: number) => string;
  /** The label of a row whose `business` is only a suggestion. */
  toConfirmLabel: string;
  labelsLine: (business: number, personal: number, mixed: number, unsure: number) => string;
  everythingStays: string;
  emptyColumn: string;
  labels: Record<Label, string>;
  sources: Record<LabelSource, string>;
  reasons: Record<"owner-rule" | "owner-move" | "person-to-person" | "instruction" | "own-transfer" | "model" | "none", string>;
  ruleNames: Record<string, string>;
  ruleReason: (name: string) => string;
  removedCount: (n: number) => string;
  moveToCloud: (merchant: string, n: number) => string;
  moveToStays: (merchant: string, n: number) => string;
  onlyThisRow: (merchant: string) => string;
  movedN: (n: number) => string;
  needsPercent: string;
  mixedStays: string;
  sendTitle: string;
  sendNote: string;
  sendButton: string;
  sendSending: string;
  sendNothing: string;
  sendSaved: (saved: number, already: number) => string;
  sendStays: string;
  sendConsentTitle: string;
  sendConsentWhat: string;
  sendConsentTo: string;
  sendConsentReplace: string;
  sendConsentChange: string;
  sendConsentAllow: string;
  sendConsentDecline: string;
  sendConsentToggle: string;
  sendProblems: Record<"unauthorized" | "forbidden" | "rate-limited" | "invalid" | "unreachable" | "unexpected" | "not-configured" | "too-many" | "nothing" | "declined", string>;
  summaryTitle: string;
  summaryNote: string;
  summaryButton: string;
  summaryRunning: string;
  summaryLabel: string;
  summaryLeftOut: (n: number) => string;
  summaryTotals: (income: string, expenses: string, net: string) => string;
  summaryNotStored: string;
  summaryConsentTitle: string;
  summaryConsentWhat: string;
  summaryConsentTo: string;
  summaryConsentTerms: string;
  summaryConsentRegion: string;
  summaryConsentChange: string;
  summaryConsentAllow: string;
  summaryConsentDecline: string;
  summaryConsentToggle: string;
  summaryProblems: Record<"nothing" | "declined" | "region" | "cancelled" | "timeout" | "error" | "bad-answer" | "mismatch" | "unavailable", string>;
  percentTitle: (merchant: string) => string;
  percentLabel: string;
  percentHelp: string;
  percentSave: string;
  percentSaveOne: string;
  percentCancel: string;
  percentInvalid: string;
  percentSaved: (merchant: string, percent: number, rows: number) => string;
  setPercentButton: (merchant: string) => string;
  changePercentButton: (merchant: string) => string;
  setPercentOneRow: (merchant: string) => string;
  mixedRowLine: (percent: number, share: string) => string;
  mixedTitle: string;
  mixedHelp: string;
  mixedNoPercent: string;
  mixedLine: (merchant: string, percent: number, rows: number, sent: string) => string;
  mixedRuleLabel: (label: string, percent: number) => string;
  showMore: string;
  helperTitle: string;
  confirmSuggestions: string;
  suggestedByRule: (rule: string) => string;
  confirmSuggestionsHint: string;
  suggestionsConfirmed: (merchants: number, rows: number) => string;
  helperHelp: string;
  helperChoose: (label: string, merchant: string) => string;
  helperRows: (n: number) => string;
  rulesTitle: string;
  rulesEmpty: string;
  ruleLine: (merchant: string, direction: string, label: string) => string;
  deleteRule: (merchant: string) => string;
  deleteAllRules: string;
  rulesDeleted: string;
  checkAgain: string;
  directionIn: string;
  directionOut: string;
}

export const en: TxStrings = {
  languageName: "English",
  title: "Your bank statement",
  intro: "Choose your bank's CSV file. It is read on this computer. Nothing is uploaded.",
  privacyNote: "The file stays in this page's memory. It is not saved, and it is gone when you close the page.",
  chooseFile: "Choose a CSV file",
  useExample: "Use the example business",
  exampleNote: "No file at hand? The example is one invented year of a fictional home-repair business. Nothing is uploaded.",
  backToCapture: "Back to the note capture page",
  emptyState: "Choose a file, or try the example.",
  loading: "Reading the file...",
  chooseAnother: "Choose another file",
  problems: {
    "too-large": "That file is larger than 2 MB. Export a shorter period and try again.",
    "too-many-rows": "That file has more than 10,000 rows. Export a shorter period and try again.",
    empty: "That file is empty.",
    "unclosed-quote": "That file has a quotation mark that is never closed, so it cannot be read as a CSV.",
    "not-csv": "That does not look like a CSV file. It needs a header row with at least two columns.",
    "no-rows": "That file has a header but no transactions.",
    "mapping-incomplete": "Choose the date, description and amount columns first.",
    "mapping-invalid": "Those column choices do not fit this file. Check them and try again.",
    "no-readable-rows": "No row could be read with these choices. Check the columns and the date format.",
  },
  mappingTitle: "Which column is which?",
  mappingHelp: "We guessed from the first row. Check the first five rows below, then continue.",
  sourceSaved: "Saved from the last file with this header.",
  sourceGuessed: "Guessed from the column names. Please check it.",
  sourceExample: "Already set for the example.",
  sourceNone: "We could not guess these. Please choose them.",
  previewTitle: "The first five rows",
  colDate: "Date column",
  colDescription: "Description column",
  amountKind: "How are amounts written?",
  amountSigned: "One column, money out is negative",
  amountSplit: "Two columns, money in and money out",
  colAmount: "Amount column",
  colIn: "Money in column",
  colOut: "Money out column",
  pickColumn: "Choose a column",
  flipSign: "Expenses are written as positive numbers (flip the sign)",
  dateFormat: "Date format",
  delimiter: "Separator",
  delimiterNames: { ",": "Comma", ";": "Semicolon", "\t": "Tab" },
  dataRows: (n) => `${n} ${n === 1 ? "row" : "rows"} in the file`,
  continue: "Continue",
  back: "Back",
  readyTitle: (n) => `${n} ${n === 1 ? "transaction" : "transactions"} read`,
  ambiguousNote: (n) => `${n} ${n === 1 ? "amount was" : "amounts were"} like "1,234". We read them as thousands. Check them if your bank writes decimals that way.`,
  errorsTitle: (shown, total) => (total > shown ? `Rows that could not be read (first ${shown} of ${total})` : `Rows that could not be read (${total})`),
  rowError: (row, kind) =>
    `Row ${row}: ${kind === "date" ? "the date could not be read" : kind === "amount" ? "the amount could not be read" : kind === "description" ? "there is no description" : "the row is too short"}.`,
  startOver: "Start over",
  businessLineLabel: "What does your business do and buy?",
  businessLineHelp: "One short line, up to 200 characters. It helps the check tell business from personal. It stays on this computer.",
  businessLineExample: "For example: I repair and remodel homes. I buy lumber, paint, tools and plumbing parts.",
  businessLineCount: (n) => `${n} of 200`,
  businessLineEmpty: "Add a line about your business for better answers.",
  stateAvailable: "The model on this computer is ready. It will suggest where each merchant goes.",
  stateDownloadable: "The model on this computer is not downloaded yet. Download it, or check with simple rules.",
  stateDownloading: "The model on this computer is still downloading. You can check with simple rules now.",
  stateUnavailable: "The model on this computer is not available here. Simple rules will check what they can, and you decide the rest.",
  stateUnavailableWorks: "This page still works. Simple rules on this computer check the obvious rows and you decide the rest. Nothing is sent anywhere while you check, and later nothing is sent unless you click Send to my business or Summarize and accept.",
  stateUnavailableHow: "To use the Gemini Nano model, open this page in desktop Chrome (Windows, macOS, Linux or a Chromebook Plus; not a phone or another browser). In Chrome, open chrome://settings/ai and turn on On-device AI, keep about 22 GB of free disk space, then restart Chrome and reload this page. chrome://on-device-internals shows the state of the model.",
  downloadButton: "Download the model",
  downloadProgress: (p) => `Downloading the model: ${p}%`,
  checkButton: "Check what stays on this computer",
  checking: (done, total) => `Checking merchants: ${done} of ${total}`,
  checkingNote: "The first answer can take a while. Nothing leaves this computer.",
  cancel: "Cancel",
  cancelled: "Stopped. What is done is kept, and the simple rules decided the rest.",
  answeredOnDevice: "Answered on this device",
  modeModel: "Checked by the model on this computer",
  modeRules: "Checked by simple rules on this computer",
  modeFailed: (n) => `The model could not answer for ${n} ${n === 1 ? "merchant" : "merchants"}; the simple rules or you decide ${n === 1 ? "it" : "them"}.`,
  columnsTitle: "What stays and what goes",
  staysHeading: "Stays on this device",
  cloudHeading: "Goes to the cloud",
  staysTab: (n) => `Stays (${n})`,
  cloudTab: (n) => `Goes (${n})`,
  countsLine: (stays, cloud, toConfirm) => `${stays} stay on this device. ${cloud} go to the cloud. ${toConfirm} ${toConfirm === 1 ? "merchant" : "merchants"} to confirm.`,
  toConfirmLabel: "To confirm",
  labelsLine: (b, p, m, u) => `Business ${b}, personal ${p}, mixed ${m}, not sure ${u}.`,
  everythingStays: "Everything stays on this device.",
  emptyColumn: "Nothing here.",
  labels: { business: "Business", personal: "Personal", mixed: "Mixed", unsure: "Not sure" },
  sources: { "device-model": "model on this computer", "basic-rules": "simple rules", "merchant-rule": "your rule", owner: "you" },
  reasons: {
    "owner-rule": "Your rule for this merchant.",
    "owner-move": "You moved it.",
    "person-to-person": "Money to or from a person. It stays here until you decide.",
    instruction: "This description looks like an instruction, so it was not shown to the model. It stays here until you decide.",
    "own-transfer": "A transfer between your accounts. It stays here until you decide.",
    model: "Suggested by the model on this device.",
    none: "Nothing was sure about this one.",
  },
  ruleNames: {
    rent: "rent", utilities: "utilities", insurance: "insurance", "bank fees": "bank fees", payroll: "payroll", "tax agency": "tax agency",
    health: "health care", "home loan": "home loan", salary: "salary or direct deposit", "tax refund": "tax refund", groceries: "groceries", streaming: "streaming", "food delivery": "food delivery", phone: "phone", fuel: "fuel", invoice: "invoice", "card processor": "card payout",
  },
  ruleReason: (name) => `Rule: ${name}.`,
  removedCount: (n) => `${n} ${n === 1 ? "number" : "numbers"} removed`,
  moveToCloud: (m, n) => `Move all ${n} ${n === 1 ? "row" : "rows"} of ${m} to "Goes to the cloud"`,
  moveToStays: (m, n) => `Move all ${n} ${n === 1 ? "row" : "rows"} of ${m} to "Stays on this device"`,
  onlyThisRow: (m) => `Only this row of ${m}`,
  movedN: (n) => `${n} ${n === 1 ? "row" : "rows"} moved.`,
  needsPercent: "This is a mixed bill. Set a business percentage first; it stays on this device until you do.",
  mixedStays: "Mixed: it stays here until you set a percentage.",
  sendTitle: "Send to my business",
  sendNote: "Optional. It sends only the rows now in \"Goes to the cloud\" to your business's account, and only when you click. The rows in \"Stays on this device\" are never sent.",
  sendButton: "Send to my business",
  sendSending: "Sending...",
  sendNothing: "Nothing to send yet: no row is in \"Goes to the cloud\".",
  sendSaved: (saved, already) => `${saved} ${saved === 1 ? "row" : "rows"} saved.${already > 0 ? ` ${already} ${already === 1 ? "was" : "were"} already there.` : ""}`,
  sendStays: "Sending the same rows again does not add them twice: it replaces them. Rows already saved stay saved; a way to remove them is not built yet.",
  sendConsentTitle: "Send these rows to your business?",
  sendConsentWhat: "Only the rows now in \"Goes to the cloud\" would be sent, as they are listed on this screen: the date, whether the money came in or went out, the amount that counts (a mixed bill sends only its share), the cleaned description, and a code that identifies the bank row. Never a row from \"Stays on this device\", never the original amount, the percentage, a category or the text of your file.",
  sendConsentTo: "They go to your business's account on the server set in the settings of the capture page, with your token. Nothing goes to a model.",
  sendConsentReplace: "Sending the same rows again does not add them twice. A new percentage replaces the share saved before.",
  sendConsentChange: "You can change this answer here at any time. It is separate from the other cloud answers.",
  sendConsentAllow: "Allow and send",
  sendConsentDecline: "Not now",
  sendConsentToggle: "Allow sending my business rows",
  sendProblems: {
    unauthorized: "The token was not accepted. Check it in the settings of the capture page. Nothing was saved.",
    forbidden: "This token is not allowed to send rows. Use the browser extension token of your business. Nothing was saved.",
    "rate-limited": "Too many sends this hour. Try again later. Nothing was saved.",
    invalid: "The server did not accept these rows, so nothing was saved. Check that no row holds a private number.",
    unreachable: "Could not reach the server. Nothing was saved. Try again.",
    unexpected: "The server answered something this page does not understand. Try again.",
    "not-configured": "Set the server address and your token in the settings of the capture page first.",
    "too-many": "More than 500 rows are in \"Goes to the cloud\". Send them in smaller files; nothing was sent.",
    nothing: "There is nothing to send.",
    declined: "Sending is off. Turn it on below if you want it.",
  },
  summaryTitle: "Summary of your business column",
  summaryNote: "Optional. It uses only the rows in \"Goes to the cloud\", and only when you ask. The rows in \"Stays on this device\" are never used.",
  summaryButton: "Summarize my business column",
  summaryRunning: "Asking the cloud...",
  summaryLabel: "Answered in the cloud",
  summaryLeftOut: (n) => `${n} older ${n === 1 ? "row was" : "rows were"} left out: only the 400 most recent rows are used.`,
  summaryTotals: (income, expenses, net) => `Totals of the rows used: income ${income}, expenses ${expenses}, net ${net}.`,
  summaryNotStored: "This text is not saved and is not sent anywhere. Change a row and it goes away.",
  summaryConsentTitle: "Summarize in the cloud?",
  summaryConsentWhat: "Only the rows now in \"Goes to the cloud\" would be sent, as they are listed on this screen: the date, the cleaned description, the amount that counts (in cents) and the category. Never a row from \"Stays on this device\", never the original text, never a person's name, and never your rules, percentages or business line.",
  summaryConsentTo: "It goes to Google Gemini.",
  summaryConsentTerms: "On the free plan Google may use it to improve its products, and people at Google may read it.",
  summaryConsentRegion: "People in the EEA, Switzerland and the United Kingdom are not covered by that plan, so the cloud summary stays off there.",
  summaryConsentChange: "You can change this answer here at any time. It is separate from the cloud summary of notes.",
  summaryConsentAllow: "Allow and summarize",
  summaryConsentDecline: "Not now",
  summaryConsentToggle: "Allow the cloud summary of my business column",
  summaryProblems: {
    nothing: "Nothing goes to the cloud, so there is nothing to summarize.",
    declined: "The cloud summary is off. Turn it on below if you want it.",
    region: "The cloud summary is not available here (or it could not be checked). Nothing was sent.",
    cancelled: "Stopped. Nothing was kept.",
    timeout: "The cloud took too long. Try again.",
    error: "The cloud summary could not be made. Nothing is shown. Try again.",
    "bad-answer": "The answer was not in the expected form, so nothing is shown. Try again.",
    mismatch: "The summary did not match your numbers. Try again.",
    unavailable: "The cloud summary needs the Firebase setup, which this copy does not have.",
  },
  percentTitle: (m) => `Business share of ${m}`,
  percentLabel: "Business percentage (a whole number from 1 to 99)",
  percentHelp: "Only this share of each row counts for the business, and only that share can be sent. The percentage itself stays on this computer. For all business use Business, for none use Personal.",
  percentSave: "Save for all rows of this merchant",
  percentSaveOne: "Save for this row only",
  percentCancel: "Cancel",
  percentInvalid: "Enter a whole number from 1 to 99.",
  percentSaved: (m, p, n) => `${m}: ${p}% for the business, ${n} ${n === 1 ? "row" : "rows"} updated.`,
  setPercentButton: (m) => `Set the business percentage of ${m}`,
  changePercentButton: (m) => `Change the business percentage of ${m}`,
  setPercentOneRow: (m) => `Set the percentage of only this row of ${m}`,
  mixedRowLine: (p, share) => `${p}% for the business: ${share} counts and can be sent.`,
  mixedTitle: "Mixed bills",
  mixedHelp: "A mixed bill is partly business. Set the share once: it applies to every row of the merchant and to your next files.",
  mixedNoPercent: "No percentage yet. It stays on this device.",
  mixedLine: (m, p, n, sent) => `${m}: ${p}% for the business, ${n} ${n === 1 ? "row" : "rows"}, ${sent} counts.`,
  mixedRuleLabel: (label, p) => `${label} ${p}%`,
  showMore: "Show more rows",
  helperTitle: "To confirm",
  confirmSuggestions: "Confirm suggestions",
  suggestedByRule: (rule) => `Suggested by the rule: ${rule}. It stays here until you confirm it.`,
  confirmSuggestionsHint: "Look at the list first. You can change any merchant before confirming.",
  suggestionsConfirmed: (m, r) => `${m} ${m === 1 ? "merchant" : "merchants"} confirmed as business: ${r} ${r === 1 ? "row" : "rows"} moved. Your rules were saved.`,
  helperHelp: "Nothing goes to the cloud until you confirm it. Merchants the model or a rule suggests as business come first, with Business selected: one click confirms. Choose once for a merchant. It applies to all its rows and to your next files.",
  helperChoose: (label, m) => `${label}: ${m}`,
  helperRows: (n) => `${n} ${n === 1 ? "row" : "rows"}`,
  rulesTitle: "Your rules",
  rulesEmpty: "You have no saved rules yet.",
  ruleLine: (m, d, l) => `${m} (${d}): ${l}`,
  deleteRule: (m) => `Delete the rule for ${m}`,
  deleteAllRules: "Delete my rules and my business line",
  rulesDeleted: "Your rules and your business line were deleted from this computer.",
  checkAgain: "Change the business line and check again",
  directionIn: "money in",
  directionOut: "money out",
};
