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
  reasons: Record<"owner-rule" | "owner-move" | "person-to-person" | "model" | "none", string>;
  ruleNames: Record<string, string>;
  ruleReason: (name: string) => string;
  removedCount: (n: number) => string;
  moveToCloud: (merchant: string, n: number) => string;
  moveToStays: (merchant: string, n: number) => string;
  onlyThisRow: (merchant: string) => string;
  movedN: (n: number) => string;
  needsPercent: string;
  mixedStays: string;
  showMore: string;
  helperTitle: string;
  confirmSuggestions: string;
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
    model: "Suggested by the model on this device.",
    none: "Nothing was sure about this one.",
  },
  ruleNames: {
    rent: "rent", utilities: "utilities", insurance: "insurance", "bank fees": "bank fees", payroll: "payroll", "tax agency": "tax agency",
    health: "health care", groceries: "groceries", streaming: "streaming", "food delivery": "food delivery", phone: "phone", fuel: "fuel", invoice: "invoice", "card processor": "card payout",
  },
  ruleReason: (name) => `Rule: ${name}.`,
  removedCount: (n) => `${n} ${n === 1 ? "number" : "numbers"} removed`,
  moveToCloud: (m, n) => `Move all ${n} ${n === 1 ? "row" : "rows"} of ${m} to "Goes to the cloud"`,
  moveToStays: (m, n) => `Move all ${n} ${n === 1 ? "row" : "rows"} of ${m} to "Stays on this device"`,
  onlyThisRow: (m) => `Only this row of ${m}`,
  movedN: (n) => `${n} ${n === 1 ? "row" : "rows"} moved.`,
  needsPercent: "This is a mixed bill. Setting a business percentage is not ready yet, so it stays on this device.",
  mixedStays: "Mixed: it stays here until you set a percentage.",
  showMore: "Show more rows",
  helperTitle: "To confirm",
  confirmSuggestions: "Confirm suggestions",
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
