// Runs the test commands of the Kiro hooks the same way on Windows, Linux and macOS.
//
// Usage (from any directory; paths are relative to the repository root):
//   node .kiro/scripts/run_hook.mjs <step> [+ <step> ...]
// A step is one of:
//   vitest <dir> [vitest args...]          runs `npx vitest` (npx.cmd on Windows) in <dir>
//   pytest <venv-dir> <dir> [pytest args]  runs `python -m pytest` with the python of <venv-dir>/.venv
//                                          (Scripts/python.exe on Windows, bin/python elsewhere) in <dir>
// Steps run in order and stop at the first failure. Node starts it on every system,
// so no python is needed on PATH and no shell syntax (cd, &&, /) is used in the hook.
import { spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..", "..");
const win = process.platform === "win32";

function run(cmd, args, cwd) {
  console.log(`> (${cwd}) ${cmd} ${args.join(" ")}`);
  // On Windows npx is npx.cmd, which needs a shell; arguments here contain no spaces.
  const r = spawnSync(cmd, args, { cwd, stdio: "inherit", shell: win && cmd.endsWith(".cmd") });
  if (r.error) {
    console.error(`could not start ${cmd}: ${r.error.message}`);
    return 1;
  }
  return r.status ?? 1;
}

function step(words) {
  const [kind, ...rest] = words;
  if (kind === "vitest") {
    const [dir, ...args] = rest;
    return run(win ? "npx.cmd" : "npx", ["vitest", ...args], resolve(root, dir));
  }
  if (kind === "pytest") {
    const [venvDir, dir, ...args] = rest;
    const py = join(resolve(root, venvDir), ".venv", win ? "Scripts" : "bin", win ? "python.exe" : "python");
    if (!existsSync(py)) {
      console.error(`python not found: ${py}\nCreate the virtualenv in ${venvDir} first.`);
      return 1;
    }
    return run(py, ["-m", "pytest", ...args], resolve(root, dir));
  }
  console.error(`unknown step: ${kind}`);
  return 2;
}

const steps = [[]];
for (const a of process.argv.slice(2)) a === "+" ? steps.push([]) : steps.at(-1).push(a);
for (const s of steps) {
  const code = step(s);
  if (code !== 0) process.exit(code);
}
