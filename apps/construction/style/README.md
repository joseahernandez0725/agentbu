# construction style pack

Real job photos in, bilingual (English and Spanish) posts out, for Instagram and Facebook.

## Loader convention

Every industry pack lives in `apps/<industry>/style/` and exposes `pack.py` with a `build_pack()` function that returns
an object satisfying `contentbu.style.StylePack`. The loader imports `pack.py` by file path, so the skeleton never
imports an industry by name.

## Contents

- `pack.py`: slug, networks (`instagram` 2,200 and `facebook` 63,206 characters, cited in the file), `languages`
  (`en`, `es`), `capture_inputs` (`photo`, `text`), trade terms, check slugs, advisory rules, hard rules, and the rule
  data fields (`license_number`, `license_state`).
- `prompts/*.j2`: `classification`, `idea`, `generation`, `review`. Rendered with `StrictUndefined`; each file lists its
  variables in a header comment.

## What the industry defines and what the business supplies

| Industry (this pack) | Business (`profile.json`) |
|---|---|
| The license line must end every text, in both languages: `CSLB Lic. #<number>` for California | `rule_data.license_number` (digits, at most eight) and `rule_data.license_state` (`CA`) |
| Only real projects; no invented clients, prices or numbers | The captured photos and notes |

The CSLB is a California agency, so only `CA` has a line template. Any other state fails the `required_lines` check and
names `license_state`, instead of printing a wrong line.

## Checks

- `length_limit`: the whole Caption (English text, blank line, Spanish text) must fit the network.
- `number_coverage`: every number in the Caption must be in a claim from a verified capture. The license line is
  exempt, because its digits are the business's own data.
- `required_lines`: every language's text contains the license line exactly.
