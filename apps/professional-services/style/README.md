# professional-services style pack

Sources in, text and data posts out, for LinkedIn and X.

## Loader convention

Every industry pack lives in `apps/<industry>/style/` and exposes `pack.py` with a `build_pack()` function that
returns an object satisfying `contentbu.style.StylePack`. The loader imports `pack.py` by file path, so the skeleton
never imports an industry by name.

## Contents

- `pack.py`: slug, networks (`x` 280, `linkedin` 3000), check slugs, advisory rules, hard rules.
- `prompts/*.j2`: `generation`, `idea`, `classification`, `review`. Rendered with `StrictUndefined`; each file lists
  its required variables in a header comment.

Deterministic checks are declared by slug (`length_limit`, `number_coverage`) and resolved lazily through
`contentbu.checks.get_check`, so the pack imports no check class.

## Hard rules

- No personalized tax advice.
- Every number cites its source.
