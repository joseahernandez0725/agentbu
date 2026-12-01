# AgentBu, ContentBu and SupportBu

**AgentBu** is a base for agents that know one small business and never invent or leak anything. Two apps sit on it.

| | What it does | Where |
|---|---|---|
| **AgentBu** (the base) | Memory per business, tokens and rate limits, honesty checks, industries, one FastAPI server that apps register on | [`agentbu/`](agentbu/) |
| **ContentBu** (exists) | Turns what the owner researches and photographs into educational posts for the public, every claim linked to its source | [`apps/contentbu/`](apps/contentbu/) |
| **SupportBu** (exists) | Talks to one prospective customer, gathers what the owner needs to prepare a quote, hands it to the owner. It never gives prices. | [`apps/supportbu/`](apps/supportbu/) |

Industries (construction, professional services) are shared: each has a half in `agentbu/industries/<industry>/` (rule
data, languages, example business) and, for ContentBu, a half in `apps/contentbu/industries/<industry>/` (prompts,
networks, rules).

## Online

| Site | Address |
|---|---|
| ContentBu (the PWA, `/private-capture/`, the API and the MCP connector) | https://contentbu.web.app |
| AgentBu | https://agentbu.web.app |
| SupportBu (the customer page, `/owner/` for the owner, and its API) | https://supportbu.web.app |

The backend runs on Cloud Run (`us-west1`) with Neon PostgreSQL; how it is built, released and rolled back is in [`deploy/README.md`](deploy/README.md).

## Map

```
agentbu/        the base: backend/ (Python package agentbu) and industries/
apps/
  contentbu/    backend/, web/ (PWA), private-capture/, industries/, scripts/
  supportbu/    backend/, web/ (customer and owner pages)
.kiro/          specs, steering, hooks, agents (the build is documented here)
docs/           briefs and the build log
```

Start with [`apps/contentbu/README.md`](apps/contentbu/README.md) to run the product, or
[`agentbu/README.md`](agentbu/README.md) for the base.

**Private capture** ([`apps/contentbu/private-capture/`](apps/contentbu/private-capture/README.md)) is the step that keeps personal
text on the owner's computer: an on-device model (Firebase AI Logic hybrid inference, Gemini Nano in Chrome) drops it before
anything is sent. It is a self-contained folder with its own license, usable outside this repository.

**Transactions** (a bank CSV sorted on the owner's computer into "stays here" and "goes to the cloud", with what each place gets and what
the base cannot know): the section
[Transactions: the problem, what runs where, and the limits](apps/contentbu/private-capture/README.md#transactions-the-problem-what-runs-where-and-the-limits),
the [manual check](apps/contentbu/private-capture/docs/manual-check-transactions.md) and the
[hand-over for production](docs/transactions-handover.md) (migration `0009` and the demo year; not applied yet).

## Honesty rules

Every post is built from material the owner captured and every claim links to its source. No invented projects, clients or
numbers. No AI-generated images. The owner publishes; the apps never do.

## License

See [`LICENSE`](LICENSE).
