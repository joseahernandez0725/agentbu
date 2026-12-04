# How we used Kiro

AgentBu is one skeleton with two apps on it, ContentBu and SupportBu. This page answers the hackathon's questions about Kiro one by one,
with a real example for each and a link to the file. The full build diary, written as the work happened, is
[`docs/kiro-log.md`](docs/kiro-log.md). It is long: it is evidence, not something to read first.

## How the work was done

**Kiro built AgentBu.** Every part of the skeleton and both apps went through the same loop in the Kiro IDE:

1. **Spec.** Kiro turned a short plain-language brief into a spec: requirements, design and tasks.
2. **Check.** Before building, Kiro checked the brief against the code and said where it disagreed (see "Spec-driven development").
3. **Build and test, task by task,** stopping at each checkpoint for review, guided by the steering files and fired by the hooks.

Commits made from Kiro's work are marked `(Kiro)`: **more than four out of five commits on `main`**. The rest are the first brief and
steering, merges, release settings, docs and a few small fixes.

**The author** (one person) decided every trade-off, tested on real devices, and committed.

**Support tool: Claude.** Claude helped write the plain-language briefs Kiro started from ([`docs/*-brief.md`](docs/)), reviewed Kiro's
results, and ran the production deploy scripts. The few commits it wrote say so (`(architect)`, `(Claude A)` or `(Claude B)`).

## Kiro IDE

We used only the **Kiro IDE** (not the CLI, Web or Crew), on Windows and on Linux. The same `.kiro/` folder works on both, which forced one fix: the test hooks used to
call Windows paths, so they now go through one Node helper, [`.kiro/scripts/run_hook.mjs`](.kiro/scripts/run_hook.mjs), that runs on
Windows, Linux and macOS.

## Spec-driven development

**12 specs** in [`.kiro/specs/`](.kiro/specs/): `skeleton-core`, `capture`, `construction`, `restructure`, `lean-base`, `supportbu`,
`skeleton-theme`, `publishing`, `deployment`, `hybrid-capture`, `business-data` and `reviewbu` (the measurement below). Each one has requirements, design and tasks.

**A spec that changed because of what a spike found.** The first task of the `capture` spec was a spike: could ChatGPT or Claude save
research into ContentBu through MCP? It could, but in the first test the model saved an idea titled with an invented year ("2025") from
memory. The spec changed before any more code was written ([`docs/kiro-log.md`](docs/kiro-log.md), "Capture: MCP spike"):

1. A capture saved without source links is *unverified*, and its numbers cannot be published until the owner adds a source.
2. The idea number guard applies to every capture: a digit in an idea must come from its captures.
3. The prompts get today's date in the business time zone, so the model never assumes a year.

**Compared with vibe coding:** a spec made Kiro stop and say what it found before building. Checking a brief against the code turned up
wrong assumptions; for example, one brief assumed that rejecting an idea already asked for confirmation, and it did not, so the spec
added the "Bury this idea?" question first. Prompts alone would have built on the wrong assumption.

## Steering

Ten files in [`.kiro/steering/`](.kiro/steering/): `product`, `tech`, `structure`, `testing`, `privacy`, `new-app`, `new-industry` and
one note per app (`contentbu`, `supportbu`, `reviewbu`).

**The rule that shaped Kiro's answers most** is in `structure`: *the base imports no app and names no app*. It is also a test
(`agentbu/backend/tests/test_all_apps_shape.py`), so the rule is checked on every push. It still catches us: on 1 Dec a test comment that
named SupportBu inside ContentBu's folder failed CI, and the comment was reworded. That rule is why a third app can be added without
touching the other two.

## Agent hooks

Seven hooks in [`.kiro/hooks/`](.kiro/hooks/):

| Hook | What it does |
|---|---|
| `new-app` | When Kiro creates `apps/<name>/APP.md`, it builds the app's skeleton (plugin, health route, its own migration branch, tests, README, a steering note) from [`.kiro/templates/new-app/`](.kiro/templates/new-app/) and runs [`verify_app.py`](.kiro/scripts/verify_app.py). **From `APP.md` to a passing verification: 29.2 s**, on a throwaway test app; about 20 s of it is Kiro reading the instruction. |
| `new-industry` | One `INDUSTRY.md` gives both halves of a new industry (trade data and a style pack), verified, with no code change. |
| `en-es-strings-check` | Every visible string exists in English and Spanish. |
| `new-brand` | A business's logo becomes its colours (`brand.json`): **8.7 s** on the demo business. |
| `private-capture-tests`, `base-transactions-tests` | Run the right test suite when those folders change. |
| `example-year-drift` | Warns when the invented example year and its seed file drift apart. |

**SupportBu was built on the skeleton with the same recipe,** run by hand because the hook was not firing yet (see "What we got
wrong"): it wrote the skeleton in 0.23 s and verified it in 9.3 s. The app's own
work (conversation, quote hand-off, owner view, two runs with the real model, two web pages) took **2 h 4 min 48 s**, measured from file
times, against a plan estimate of about 13 h for part of it ([`docs/kiro-log.md`](docs/kiro-log.md), "Timing: the finished tables").

**A third app, only to measure the skeleton: ReviewBu.** On 2 Dec we asked Kiro for one more app, built to measure how long the
skeleton takes. It is not one of the two submitted apps: it is the proof that the skeleton fits a third. ReviewBu drafts a reply to one public review; the owner edits, approves
and copies it, and nothing is posted for them. From `APP.md` to a passing verification: about 8 s (42 s in the video, which counts
Kiro's whole answer). From there to a working app (the spec checked against the code, the checks, the owner's routes, a page, the
deploy files and a script for a run with the real model): **about 55 minutes of Kiro's time and 131 credits**
([`docs/kiro-log.md`](docs/kiro-log.md), "ReviewBu: timing"). The plan had estimated about 17 h of work; the log notes that the two
are not the same kind of measure. Checking the brief against the code, the spec found five
wrong assumptions before any code was written; for example, the offer check the brief named cannot be imported by an app. After the first run with the
real model, one more round (about 5 minutes, 18 credits) fixed four problems it found. In the second run, with ten tricky reviews,
three drafts broke a rule (a price, a discount, a stray number), and the code refused all three
before the owner saw them.

## Custom agents

[`.kiro/agents/honesty-reviewer.md`](.kiro/agents/honesty-reviewer.md): a **read-only** reviewer. It checks a change to an industry, a
style pack, a prompt or a business profile against ContentBu's four honesty rules (numbers only from verified claims, research never
presented as the owner's work, the required lines, no invented business data) before commit. Its permissions deny every write and every `git commit`, `push`, `reset` or `rm`, and deny reading
`.env` files and keys.

We tested it on this repository. On a real commit it answered FAIL twice and then PASS: both failures were mistakes in its own
prompt, which we fixed. On a change broken on purpose, it answered FAIL on all four rules, with the right file and line for each. It
only advises: the tests are what enforce the rules ([`docs/kiro-log.md`](docs/kiro-log.md), "Kiro extension features").

## MCP

- **ContentBu is an MCP server.** From ChatGPT or Claude, the owner says "save this for content", and the research lands in ContentBu
  with its sources. Its tests run the official MCP SDK client against the app in memory.
- **Kiro's own MCP:** [`.kiro/settings/mcp.json`](.kiro/settings/mcp.json) adds the Playwright MCP server, which Kiro used to open the
  web pages in a real (headless) browser and check them at phone width, 390 px.

## Property-based testing

Hypothesis (Python) and fast-check (TypeScript), in about 75 test files. The invariants:

- nothing judged personal reaches the idea board or makes a request;
- an answer to a customer never contains a price, and a post never makes an offer;
- every number in a post is covered by a source;
- a post never goes over its network's length;
- a secret or a private fact never appears in an answer.

**A bug only a property test found.** fast-check generated `acct 55555acct 55555`, and one pass of the bank-statement cleaner returned
`[removed] acct 55555`: an account number got through, because the pattern needed a word boundary that two touching items do not have.
The cleaner now repeats until nothing changes, and the property holds. Property tests also caught bugs in *our tests*: two of them
looked for a generated secret as a substring, so a short secret like `tru` was "found" inside `true`. They now compare exactly.

## Kiro powers

We looked at Powers for the new-industry kit and **decided against one**, for reasons written down at the time
([`docs/kiro-log.md`](docs/kiro-log.md), "Kiro extension features"): the kit already ships with the repository in `.kiro/`, a Power
would be a second copy of the same recipe, and a hook has no place in a Power. We built the custom agent instead.

## What we got wrong

- **The `new-app` hook did not fire for two days.** Two causes: Kiro's file hooks react only to files the agent creates, not to files
  pasted in the editor; and on Windows the event carries an absolute path with backslashes, which our matcher did not accept. A
  temporary diagnostic hook with no matcher printed the real event, and the matcher was fixed.
- **The model was more confident than the facts.** The MCP spike's invented year; SupportBu, on production, repeating an earlier answer
  and describing the demo business as "a bathroom repair service"; a post that offered a "FREE estimate" the business never offered.
  Each one became code or a rule that a test checks (the number guard, the repeat guard, the `no_offer` check), not just a better
  prompt. The description of the business is the exception: it is still only a prompt rule.
- **Tests that tested themselves.** The substring oracles above passed most of the time and failed now and then. A flaky test is a bug
  too.
