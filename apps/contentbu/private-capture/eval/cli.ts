/**
 * `npm run eval`: runs the evaluation over the invented set with a FAKE model, prints the numbers and writes the report. It proves the
 * plumbing and the invariants; it says "plumbing run, no accuracy claim" and claims nothing about a real model. The real model runs in the
 * owner's Chrome (task 7.3).
 *
 * The module has no TypeScript runner and its imports have no file extensions, so `eval/cli.eval.ts` (a vitest file, see
 * `vitest.eval.config.ts`) calls `runCli`. Choose the fake with `EVAL_FAKE=perfect|all-business|failing|none` (default `perfect`).
 */
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { FAKE_KINDS, fakeModel, type FakeKind } from "./fakes";
import { renderConsole, renderMarkdown } from "./report";
import { runEval, systemClock, type EvalReport, type EvalSet, type LabelsFile, type PlantedFile } from "./run";

const here = dirname(fileURLToPath(import.meta.url));
/** The module's root: `eval/` sits directly under it. */
export const MODULE_ROOT = join(here, "..");

export function loadSet(dir = here): EvalSet {
  return {
    csvText: readFileSync(join(dir, "set.csv"), "utf8"),
    labels: JSON.parse(readFileSync(join(dir, "set.labels.json"), "utf8")) as LabelsFile,
    planted: JSON.parse(readFileSync(join(dir, "set.planted.json"), "utf8")) as PlantedFile,
  };
}

export function parseKind(value: string | undefined): FakeKind {
  const kind = (value ?? "perfect") as FakeKind;
  if (!FAKE_KINDS.includes(kind)) throw new Error(`EVAL_FAKE must be one of ${FAKE_KINDS.join(", ")}.`);
  return kind;
}

export interface CliResult { report: EvalReport; console: string; markdown: string; files: string[] }

/** Runs one fake over the set and writes the report: `docs/` for the default fake, `.local/` (git-ignored) for the others. */
export async function runCli(kind: FakeKind = "perfect", options: { write?: boolean } = {}): Promise<CliResult> {
  const set = loadSet();
  const report = await runEval(set, { model: fakeModel(kind, set), clock: systemClock, includeText: true });
  const markdown = renderMarkdown(report);
  const text = renderConsole(report);
  const files: string[] = [];
  if (options.write !== false) {
    const dir = kind === "perfect" ? join(MODULE_ROOT, "docs") : join(MODULE_ROOT, ".local");
    const stem = kind === "perfect" ? "eval-transactions" : `eval-transactions-${kind}`;
    mkdirSync(dir, { recursive: true });
    writeFileSync(join(dir, `${stem}.json`), `${JSON.stringify(report, null, 1)}\n`, "utf8");
    writeFileSync(join(dir, `${stem}.md`), markdown, "utf8");
    files.push(join(dir, `${stem}.json`), join(dir, `${stem}.md`));
  }
  return { report, console: text, markdown, files };
}
