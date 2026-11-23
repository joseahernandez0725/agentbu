/** `npm run eval`: see `eval/cli.ts`. This file is the entry that vitest runs; it fails when an invariant of the report is broken. */
import process from "node:process";
import { describe, expect, it } from "vitest";
import { parseKind, runCli } from "./cli";

describe("npm run eval", () => {
  it("runs the evaluation with a fake model and writes the report", async () => {
    const result = await runCli(parseKind(process.env.EVAL_FAKE));
    // process.stdout, not console.log: the reporter hides the console output of a passing test.
    process.stdout.write(`\n${result.console}\n\nReport: ${result.files.join(", ")}\n\n`);
    expect(result.report.failures).toEqual([]);
    expect(result.report.invariantsOk).toBe(true);
  });
});
