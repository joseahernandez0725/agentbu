// English strings of the transactions screen (the Minimal_Page). Spanish arrives in task 4.4 with the same interface, a language
// switch and a parity test. Every owner-facing string of `transactions.ts` comes from here.
import type { IntakeProblem, RowErrorKind } from "../src/transactions/intake";

export interface TxStrings {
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
  readyNext: string;
  ambiguousNote: (n: number) => string;
  errorsTitle: (shown: number, total: number) => string;
  rowError: (row: number, kind: RowErrorKind) => string;
  startOver: string;
}

export const en: TxStrings = {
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
  readyNext: "Next step: the check that decides what stays on this computer (coming soon).",
  ambiguousNote: (n) => `${n} ${n === 1 ? "amount was" : "amounts were"} like "1,234". We read them as thousands. Check them if your bank writes decimals that way.`,
  errorsTitle: (shown, total) => (total > shown ? `Rows that could not be read (first ${shown} of ${total})` : `Rows that could not be read (${total})`),
  rowError: (row, kind) =>
    `Row ${row}: ${kind === "date" ? "the date could not be read" : kind === "amount" ? "the amount could not be read" : kind === "description" ? "there is no description" : "the row is too short"}.`,
  startOver: "Start over",
};
