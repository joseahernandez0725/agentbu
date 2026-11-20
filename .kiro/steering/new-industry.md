---
inclusion: auto
name: new-industry
description: Recipe for creating a new industry (agentbu/industries/<slug>/ and apps/contentbu/industries/<slug>/) from an INDUSTRY.md description. Use when the owner adds agentbu/industries/<slug>/INDUSTRY.md, or asks to add, build or check an industry, style pack or demo business.
---

# New industry recipe

A new industry is **only folders**: one under `agentbu/industries/` (what the business has, shared by every app) and one
under `apps/contentbu/industries/` (ContentBu's prompts and pack). **No code changes** in `agentbu/backend` or
`apps/contentbu/backend`. The hook `.kiro/hooks/new-industry.json` fires when `agentbu/industries/<slug>/INDUSTRY.md` is
created **by the agent**, and so does any chat that adds an industry: both follow this file.

**How to start: ask Kiro in the chat.** Kiro's file triggers respond only to changes made by the agent; a file the owner creates or
pastes in the editor never fires them (https://kiro.dev/docs/hooks/types/). So say in the chat: "create
`agentbu/industries/<slug>/INDUSTRY.md` with this text: ..." and Kiro creates the file, which fires the hook. If you created it by
hand, ask Kiro in the chat to build the industry from it, following this file.

## Stop conditions (do these before anything else)

- **The base or the app code would have to change** (a new check, a new capability, a loader or schema change, an i18n
  key, a migration): do not build the industry and do not touch that code. Say what is missing and why, and stop.
- `<slug>` is not lower-case letters, digits and hyphens, or `agentbu/industries/<slug>/industry.py` or
  `apps/contentbu/industries/<slug>/` already exists: stop and ask. Never overwrite an existing industry.
- `restaurant` is **reserved for the demo video**. Never create it from a test or on your own initiative.
- Never edit `construction` or `professional-services` (either half).

## Input: `agentbu/industries/<slug>/INDUSTRY.md`

A short plain description. It should say: who the businesses are, who their customers are, which networks, any rule
every post must follow, and the languages. It is free text; headings are optional. **It is the only source of
industry facts.**

## Output: build exactly this

```
agentbu/industries/<slug>/                  # the industry half (shared by every app)
├── industry.py                             # build_industry() -> Industry, SLUG = "<slug>"; languages, rule data fields, required lines, trade terms
├── README.md                               # what goes in/out, hard rules, how to fill the profile, "Open questions"
└── businesses/<example>/profile.json       # TODO(owner) markers; <example> is "example-business" unless INDUSTRY.md names one
apps/contentbu/industries/<slug>/           # ContentBu's half
├── pack.py                                 # build_pack(industry) -> StylePack, SLUG = "<slug>"; networks, rules, check slugs
├── README.md                               # loader convention, contents, rules (industry vs business), checks
└── prompts/{classification,idea,generation,review}.j2
```

`INDUSTRY.md` stays where it is. Write code, comments and docs in English. A pack's `slug` and an industry's `slug` must
equal the folder name.

### What goes in which half

| Industry half (`industry.py`) | ContentBu half (`pack.py`, prompts) |
|---|---|
| `languages` (and `default_languages`) | networks |
| rule data fields and their validators | hard rules, advisory rules |
| `required_lines(rule_data)` | `check_slugs`, `first_person_words`, `capture_inputs` |
| `trade_terms` | the four prompts |

The pack takes the industry's `languages`, `rule_data_fields`, `required_lines` and `trade_terms` from the `industry`
object that `build_pack(industry)` receives, and exposes them under the same attribute names.

### Base to copy

- Text-in industries (sources, links, notes): copy `professional-services` (both halves: `industry.py`, `pack.py`, the
  four prompts, READMEs, `profile.json` layout) and replace everything specific to it.
- Photo-in industries (INDUSTRY.md says the owner photographs real work): also read `construction` and take its photo
  blocks (`capture_inputs = ("photo", "text")`, `trade_terms`, the photo parts of the prompts). Never copy its
  contractor wording.

Replace every industry-specific leftover. Search both new folders for: `tax`, `bookkeep`, `IRS`, `ContaBu`, `CSLB`,
`contractor`, `homeowner`, `license`, `Master of the Fixes`. A word may stay only if INDUSTRY.md uses it.

### Mapping from INDUSTRY.md to the two halves

| INDUSTRY.md says | Goes to |
|---|---|
| Who the businesses are | `prompts` wording (one neutral phrase), the READMEs; `profile.json` `description` is a TODO |
| Their customers | `profile.json` `audience` (the customers named, nothing more); prompt "Audience" blocks |
| Networks | `NETWORKS` in `pack.py` (see below) |
| A rule every post must follow | an entry in `HARD_RULES`, an `AdvisoryRule` (`slug`, `description`, `prompt_instruction` that says what to flag), both in `pack.py`, and the same sentence in the profile's `hard_rules`. Use `required_lines` only under "Required line" below |
| Languages | `LANGUAGES` (and `DEFAULT_LANGUAGES` if it names a default order) in `industry.py`; `owner_language` in the profile |
| Photos in | `CAPTURE_INPUTS = ("photo", "text")` in `pack.py` plus the photo blocks |

Languages are `en` and `es` only (the app's UI and `owner_language` support just those). A third language is not built:
list it as an open question.

### Networks

`Network(slug, max_length, display_name, open_url, text_param, post_domains)`. Limits already verified in this repo
(15 Nov 2026), copy their comments and sources from the existing packs:

| Network | slug | max_length | open_url | text_param | post_domains |
|---|---|---|---|---|---|
| X | `x` | 280 | `https://x.com/intent/tweet` | `text` | `x.com`, `twitter.com` |
| LinkedIn | `linkedin` | 3000 | `https://www.linkedin.com/feed/` | none | `linkedin.com`, `lnkd.in` |
| Instagram | `instagram` | 2200 | `https://www.instagram.com/` | none | `instagram.com`, `instagr.am` |
| Facebook | `facebook` | 63206 | `https://www.facebook.com/` | none | `facebook.com`, `fb.com`, `fb.watch` |

For any other network, find the official character limit and compose URL with a web search, cite the source URL in a
comment next to the entry, and write the date checked. If you cannot verify the limit, leave the network out and list
it as an open question. Never guess a limit. If INDUSTRY.md names no network, use none and ask; do not default one in.

### Rules: what INDUSTRY.md says, and nothing else

- **Baseline honesty rules (always, every industry, from `privacy.md`):** every claim links to a captured source; no
  invented projects, clients, prices or numbers; no AI-generated images. They go in `HARD_RULES` and the generation
  prompt. They are product rules, not industry facts.
- **Anything else is only what INDUSTRY.md states.** Do not add legal, licensing, medical, tax, advertising or
  disclaimer rules from your own knowledge, even when the industry usually has them. Where INDUSTRY.md is silent, leave
  the rule out and write it as a question in the industry's `README.md` under `## Open questions` (for example "Does your
  industry require a license number or disclaimer on promotional posts?"). With nothing to ask, write
  `## Open questions` followed by `None.`.
- A rule INDUSTRY.md gives in words becomes the hard rule in those words, not stronger and not more specific.

### Required line

Only when INDUSTRY.md says every post must contain a line **and gives its exact form**: in `industry.py` add a
`RuleDataField` per value the business supplies (validate only "not empty"; do not invent formats) and derive
`required_lines(rule_data)` (raise `RuleDataError(field)` when it cannot be built); in `pack.py` add `"required_lines"`
to `CHECK_SLUGS` and delegate `required_lines` and `rule_data_fields` to the industry; put `TODO(owner)` markers in
`rule_data`. Model it on `agentbu/industries/construction/industry.py` and `apps/contentbu/industries/construction/pack.py`.
If the exact form is not given, do **not** invent it: make the rule a hard rule and an advisory rule, and ask for the
form under Open questions.

### Profile (`businesses/<example>/profile.json`)

`{"style_pack": "<slug>", "profile": {...}}`. Invent no business data:

- `name`, `description`, `topics`, `trusted_sources`, `voice_samples`: one `TODO(owner): <what to write>` string each (a
  list holds one such string). Same for every `rule_data` value.
- `audience`: only from INDUSTRY.md. `hard_rules`: the baseline sentence plus INDUSTRY.md's rule, if any.
- `owner_language`: `en` or `es` as INDUSTRY.md says; `en` if silent. `default_languages` only if INDUSTRY.md names an
  order. Leave `timezone` out (the default applies).
- The seed refuses a profile with a TODO marker, by design. Do not seed the example.

### Prompts

Keep each template's header comment and the variable names the app passes (`StrictUndefined`: a missing variable
raises; extras are ignored). The four templates and their variables are in the professional-services and
construction prompts: copy the headers exactly. Keep these lines in every `generation.j2`: plain text only, bullets not
numbered lists, real line breaks written as `\n`, "no number not present in a claim", `[no source]` and
`[search query]` capture handling, "never write a capture id inside a text", and the JSON contract with `claims` first
and `texts` per language. Add wording for Spanish only as in the existing prompts (Latin American Spanish as used in the
US, *usted*).

## Checks available in the base

Declared by slug in `CHECK_SLUGS`, resolved through `agentbu.checks.get_check`. Never add a check for a new industry.

| Slug | What it does | When to declare |
|---|---|---|
| `length_limit` | whole Caption fits the network's `max_length` | always |
| `number_coverage` | every number in the Caption is in a claim from a verified capture | always |
| `required_lines` | every text contains the pack's required lines | only with a Required line |
| `own_voice` | first-person sentences must cite the owner's own capture; needs `first_person_words` per language | only when INDUSTRY.md says posts must never present research as the owner's work, and you can list the words from the existing pack |

Optional capabilities (read through `agentbu.style.capabilities`, all have defaults): `languages`,
`default_languages`, `trade_terms`, `rule_data_fields` and `required_lines` come from the industry half; `hard_rules_for(rule_data)`,
`capture_inputs` and `first_person_words` from the pack. Anything else means the base would change: stop.

## Honesty rules (same as `privacy.md`)

Every claim cites its source; invent no projects, clients, prices, numbers or rules; visuals are composed, never
AI-generated; ContentBu does not publish. Generated sample content must come from INDUSTRY.md or be a TODO marker.
Never put a secret or a real person's data in an industry folder.

## After building: verify, then report

From `apps/contentbu/backend`, using its virtualenv:

```
.venv/bin/python ../../../.kiro/scripts/verify_industry.py <slug>
.venv/bin/python -m pytest tests/test_agnostic_app.py tests/test_photo_privacy_property.py -k k9 -q
.venv/bin/python -m pytest ../../../agentbu/backend/tests/test_agnostic_base.py tests/test_style_loader.py -q
```

**`verify_industry.py` is for new industries only.** On `construction` and `professional-services` it reports leftovers
by design (no `INDUSTRY.md`, real business data instead of TODO markers, wording the scan looks for). Never "fix" those
two industries to make it pass.

`verify_industry.py` loads the industry and the pack through the real loaders, renders the four prompts with the
variables the app passes (and checks that a missing variable raises), resolves the checks, checks a text over the limit
fails `length_limit`, checks the example profile is refused for its TODO markers and valid once they are filled, and
scans for leftovers from other industries. The K9 tests prove the base and the app code still name no industry. Report
each command's result (pass/fail, counts). A failure is reported with its message, not hidden or skipped. Then list the
Open questions.
