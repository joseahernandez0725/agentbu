# Privacy & trust

## Personal vs. business

Every capture is classified on arrival: **business-relevant → memory; personal → discarded.** Only business information
ever reaches the idea board. The browser extension filters out personal browsing **before anything leaves the browser**,
and capture through the MCP connector and the extension is opt-in.

## Memory is per-business, not model training

Memory is scoped to a single business and holds: profile, audience, topics, trusted sources, voice samples, hard rules,
captures, ideas used and rejected, and the owner's edits. **"Learning" means this memory shapes the next generation, not
that any model is trained on it.** Learning must be demonstrable: the owner edits a post, and the next post reflects it.

## Honesty rules (no invention)

- Every claim in a post links back to its source.
- No invented projects, clients or numbers.
- Visuals (cards, carousels, photo posts) are composed from templates and the owner's real photos, never AI-generated
  images or video (v1 non-goal).
- ContentBu does not publish for the owner. "Copy & open" hands the post to the owner, who publishes it.

## Hard rules: industry and business

Rules live at both levels and are enforced by the rule-check step of the pipeline.

- **Industry** (`agentbu/industries/<industry>/industry.py`, and ContentBu's pack in
  `apps/contentbu/industries/<industry>/`) defines the rule.
- **Business** (`agentbu/industries/<industry>/businesses/<business>/profile.json`) supplies the data the rule needs.

Examples:

- **construction:** license number on every promotional post, only real projects. Master of the Fixes supplies its CSLB
  number and state (California law).
- **professional-services:** no personalized tax advice; every number cites its source. Applies to ContaBu.

## Data isolation

ContentBu is built from scratch and shares **no code or data** with ContaBu's product. ContaBu is only a demo business.
