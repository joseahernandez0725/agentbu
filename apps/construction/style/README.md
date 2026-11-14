# construction style pack

Real job photos in, bilingual (English and Spanish) posts out, for Instagram and Facebook.

## Loader convention

Every industry pack lives in `apps/<industry>/style/` and exposes `pack.py` with a `build_pack()` function that returns
an object satisfying `contentbu.style.StylePack`. The loader imports `pack.py` by file path, so the skeleton never
imports an industry by name.

## Contents

- `pack.py`: slug, networks (`instagram` 2,200 and `facebook` 63,206 characters, cited in the file), `languages`
  (`en`, `es`: the languages the pack supports; a business and a request choose a subset), `capture_inputs` (`photo`, `text`), trade terms, check slugs, advisory rules, hard rules, and the rule
  data fields (`license_line`, `license_number`, `license_state`) and `hard_rules_for(rule_data)`, which leaves out the
  license rule when the business turned the line off.
- `prompts/*.j2`: `classification`, `idea`, `generation`, `review`. Rendered with `StrictUndefined`; each file lists its
  variables in a header comment.

## What the industry defines and what the business supplies

| Industry (this pack) | Business (`profile.json`) |
|---|---|
| The license line must end every text of the post, in every language it is written in: `CSLB Lic. #<number>` for California. It is the default; the business may turn it off | `rule_data.license_number` (digits, at most eight) and `rule_data.license_state` (`CA`), required only while the line is on; `rule_data.license_line` (`on` or `off`, default on) |
| Only real projects; no invented clients, prices or numbers | The captured photos and notes |

The CSLB is a California agency, so only `CA` has a line template. Any other state fails the `required_lines` check and
names `license_state`, instead of printing a wrong line.

## Checks

- `length_limit`: the whole Caption (English text, blank line, Spanish text) must fit the network.
- `number_coverage`: every number in the Caption must be in a claim from a verified capture. The license line and an
  exact copy of a stored business fact (`business_facts`: phone, website, email) are exempt, because they are the
  business's own data.
- `required_lines`: every text of the post contains the license line exactly. With the line off, nothing is required.
