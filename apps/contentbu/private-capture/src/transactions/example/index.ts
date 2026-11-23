/**
 * The invented example for "Use the example business". Every value is invented. This three-row file is a placeholder: task 11.2
 * replaces it with the full example year. Its mapping is already confirmed (Requirement 3.7).
 */
import type { ExampleFile } from "../intake";

export const EXAMPLE: ExampleFile = {
  text: ["Date,Description,Amount", "2026-01-05,DEPOSIT FROM CLIENT INVOICE 1001,1250.00", "2026-01-06,WHOLESALE SUPPLY INVOICE 2002,-310.40", "2026-01-07,STREAMING SERVICE,-12.99"].join("\n"),
  mapping: { date: 0, description: 1, amount: { kind: "signed", col: 2 }, flipSign: false, dateFormat: "YYYY-MM-DD", delimiter: "," },
};
