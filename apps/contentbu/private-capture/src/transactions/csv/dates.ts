/** Bank dates to `YYYY-MM-DD`, with the calendar checked (month lengths, leap years). */
export type DateFormat = "YYYY-MM-DD" | "MM/DD/YYYY" | "DD/MM/YYYY";
export const DATE_FORMATS: readonly DateFormat[] = ["YYYY-MM-DD", "MM/DD/YYYY", "DD/MM/YYYY"];

const MIN_YEAR = 2000;
const MAX_YEAR = 2099;

function isLeap(y: number): boolean {
  return (y % 4 === 0 && y % 100 !== 0) || y % 400 === 0;
}
export function daysInMonth(year: number, month: number): number {
  return month === 2 ? (isLeap(year) ? 29 : 28) : [4, 6, 9, 11].includes(month) ? 30 : 31;
}
const two = (n: number) => (n < 10 ? `0${n}` : `${n}`);

function build(year: number, month: number, day: number): string | null {
  if (year < MIN_YEAR || year > MAX_YEAR || month < 1 || month > 12 || day < 1 || day > daysInMonth(year, month)) return null;
  return `${year}-${two(month)}-${two(day)}`;
}
const toInt = (s: string) => {
  let n = 0;
  for (let i = 0; i < s.length; i += 1) n = n * 10 + (s.charCodeAt(i) - 48);
  return n;
};

/** The first part of the date as written, for guessing the format from sample rows. */
export function parseDate(text: string, format: DateFormat): string | null {
  const s = text.trim();
  if (format === "YYYY-MM-DD") {
    const m = /^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})$/.exec(s);
    return m ? build(toInt(m[1]), toInt(m[2]), toInt(m[3])) : null;
  }
  const m = /^(\d{1,2})[-/.](\d{1,2})[-/.](\d{4}|\d{2})$/.exec(s);
  if (!m) return null;
  const year = m[3].length === 2 ? 2000 + toInt(m[3]) : toInt(m[3]);
  return format === "MM/DD/YYYY" ? build(year, toInt(m[1]), toInt(m[2])) : build(year, toInt(m[2]), toInt(m[1]));
}

/** A guess from the sample cells: ISO when they start with a four-digit year, else the order a part above 12 shows. US order is the default. */
export function guessDateFormat(samples: string[]): DateFormat {
  const cells = samples.map((c) => c.trim()).filter((c) => c !== "");
  // ISO when most of the samples start with a four-digit year (one bad row must not change the guess).
  if (cells.length > 0 && cells.filter((c) => /^\d{4}[-/.]/.test(c)).length * 2 >= cells.length) return "YYYY-MM-DD";
  let dayFirst = false;
  for (const c of cells) {
    const m = /^(\d{1,2})[-/.](\d{1,2})[-/.]\d{2,4}$/.exec(c);
    if (!m) continue;
    if (toInt(m[1]) > 12) dayFirst = true;
    if (toInt(m[2]) > 12) return "MM/DD/YYYY";
  }
  return dayFirst ? "DD/MM/YYYY" : "MM/DD/YYYY";
}
