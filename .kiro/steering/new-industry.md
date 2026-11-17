---
inclusion: auto
name: new-industry
description: Recipe for creating a new industry app (apps/<slug>/) from an INDUSTRY.md description. Use when the owner adds apps/<slug>/INDUSTRY.md, or asks to add, build or check an industry, style pack or demo business.
---

# New industry recipe

A new industry is **only a folder under `apps/`**. The skeleton does not change. The hook `.kiro/hooks/new-industry.json`
fires when `apps/<slug>/INDUSTRY.md` is created, and so does any chat that adds an industry: both follow this file.

## Stop conditions (do these before anything else)

- **The skeleton would have to change** (a new check, a new capability, a loader or schema change, an i18n key, a
  migration): do not build the app and do not touch the skeleton. Say what is missing and why, and stop.
- `<slug>` is not lower-case letters, digits and hyphens, or `apps/<slug>/style/` already exists: stop and ask. Never
  overwrite an existing app.
- `restaurant` is **reserved for the demo video**. Never create it from a test or on your own initiative.
- Never edit `apps/construction/` or `apps/professional-services/`.

## Input: `apps/<slug>/INDUSTRY.md`

A short plain description. It should say: who the businesses are, who their customers are, which networks, any rule
every post must follow, and the languages. It is free text; headings are optional. **It is the only source of
industry facts.**

## Output: build exactly this

```
apps/<slug>/
├── README.md                         # what goes in/out, hard rules, how to fill the profile, "Open questions"
├── style/
│   ├── pack.py                       # build_pack() -> StylePack, SLUG = "<slug>"
│   ├── README.md                     # loader convention, contents, rules (industry vs business), checks
│   └── prompts/{classification,idea,generation,review}.j2
└── businesses/<example>/profile.json # TODO(owner) markers; <example> is "example-business" unless INDUSTRY.md names one
```

`INDUSTRY.md` stays where it is. Write code, comments and docs in English. A pack's `slug` must equal the folder name.

### Base to copy

- Text-in industries (sources, links, notes): copy `apps/professional-services/` (`pack.py`, the four prompts, READMEs,
  `profile.json` layout) and replace everything specific to it.
- Photo-in industries (INDUSTRY.md says the owner photographs real work): also read `apps/construction/` and take its
  photo blocks (`capture_inputs = ("photo", "text")`, `trade_terms`, the photo parts of the prompts). Never copy its
  contractor wording.

Replace every industry-specific leftover. Search the new folder for: `tax`, `bookkeep`, `IRS`, `ContaBu`, `CSLB`,
`contractor`, `homeowner`, `license`, `Master of the Fixes`. A word may stay only if INDUSTRY.md uses it.

### Mapping from INDUSTRY.md to the pack

| INDUSTRY.md says | Goes to |
|---|---|
| Who the businesses are | `prompts` wording (one neutral phrase), `README.md`, `profile.json` `description` is a TODO |
| Their customers | `profile.json` `audience` (the customers named, nothing more); prompt "Audience" blocks |
| Networks | `NETWORKS` in `pack.py` (see below) |
| A rule every post must follow | an entry in `HARD_RULES`, an `AdvisoryRule` (`slug`, `description`, `prompt_instruction` that says what to flag), and the same sentence in the profile's `hard_rules`. Use `required_lines` only under "Required line" below |
| Languages | `LANGUAGES` (and `DEFAULT_LANGUAGES` if it names a default order); `owner_language` in the profile |
| Photos in | `CAPTURE_INPUTS = ("photo", "text")` plus the photo blocks |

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
  the rule out and write it as a question in the new `README.md` under `## Open questions` (for example "Does your
  industry require a license number or disclaimer on promotional posts?"). With nothing to ask, write
  `## Open questions` followed by `None.`.
- A rule INDUSTRY.md gives in words becomes the hard rule in those words, not stronger and not more specific.

### Required line

Only when INDUSTRY.md says every post must contain a line **and gives its exact form**: add a `RuleDataField` per value
the business supplies (validate only "not empty"; do not invent formats), derive `required_lines(rule_data)` (raise
`RuleDataError(field)` when it cannot be built), add `"required_lines"` to `CHECK_SLUGS`, and put `TODO(owner)` markers in
`rule_data`. Model it on `apps/construction/style/pack.py`. If the exact form is not given, do **not** invent it: make
the rule a hard rule and an advisory rule, and ask for the form under Open questions.

### Profile (`businesses/<example>/profile.json`)

`{"style_pack": "<slug>", "profile": {...}}`. Invent no business data:

- `name`, `description`, `topics`, `trusted_sources`, `voice_samples`: one `TODO(owner): <what to write>` string each (a
  list holds one such string). Same for every `rule_data` value.
- `audience`: only from INDUSTRY.md. `hard_rules`: the baseline sentence plus INDUSTRY.md's rule, if any.
- `owner_language`: `en` or `es` as INDUSTRY.md says; `en` if silent. `default_languages` only if INDUSTRY.md names an
  order. Leave `timezone` out (the default applies).
- The seed refuses a profile with a TODO marker, by design. Do not seed the example.

### Prompts

Keep each template's header comment and the variable names the skeleton passes (`StrictUndefined`: a missing variable
raises; extras are ignored). The four templates and their variables are in the professional-services and
construction prompts: copy the headers exactly. Keep these lines in every `generation.j2`: plain text only, bullets not
numbered lists, real line breaks written as `\n`, "no number not present in a claim", `[no source]` and
`[search query]` capture handling, "never write a capture id inside a text", and the JSON contract with `claims` first
and `texts` per language. Add wording for Spanish only as in the existing prompts (Latin American Spanish as used in the
US, *usted*).

## Checks available in the skeleton

Declared by slug in `CHECK_SLUGS`, resolved through `contentbu.checks.get_check`. Never add a check for a new industry.

| Slug | What it does | When to declare |
|---|---|---|
| `length_limit` | whole Caption fits the network's `max_length` | always |
| `number_coverage` | every number in the Caption is in a claim from a verified capture | always |
| `required_lines` | every text contains the pack's required lines | only with a Required line |
| `own_voice` | first-person sentences must cite the owner's own capture; needs `first_person_words` per language | only when INDUSTRY.md says posts must never present research as the owner's work, and you can list the words from the existing pack |

Optional pack capabilities (read through `contentbu.style.capabilities`, all have defaults): `languages`,
`default_languages`, `hard_rules_for(rule_data)`, `capture_inputs`, `rule_data_fields`, `required_lines`,
`trade_terms`, `first_person_words`. Anything else means the skeleton would change: stop.

## Honesty rules (same as `privacy.md`)

Every claim cites its source; invent no projects, clients, prices, numbers or rules; visuals are composed, never
AI-generated; ContentBu does not publish. Generated sample content must come from INDUSTRY.md or be a TODO marker.
Never put a secret or a real person's data in an app folder.

## After building: verify, then report

From `skeleton/backend`, using its virtualenv:

```
.venv/bin/python ../../.kiro/scripts/verify_industry.py <slug>
.venv/bin/python -m pytest tests/test_construction_properties.py tests/test_photo_privacy_property.py -k k9 -q
.venv/bin/python -m pytest tests/test_style_loader.py tests/test_style_types.py -q
```

**`verify_industry.py` is for new apps only.** On `construction` and `professional-services` it reports leftovers by
design (no `INDUSTRY.md`, real business data instead of TODO markers, wording the scan looks for). Never "fix" those
two apps to make it pass.

`verify_industry.py` loads the pack through the real loader, renders the four prompts with the variables the skeleton
passes (and checks that a missing variable raises), resolves the checks, checks a text over the limit fails
`length_limit`, checks the example profile is refused for its TODO markers and valid once they are filled, and scans for
leftovers from other industries. The K9 tests prove the skeleton still names no industry. Report each command's result
(pass/fail, counts). A failure is reported with its message, not hidden or skipped. Then list the Open questions.
