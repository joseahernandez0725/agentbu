# AgentBu: one skeleton, two apps

[![CI](https://github.com/joseahernandez0725/agentbu/actions/workflows/ci.yml/badge.svg)](https://github.com/joseahernandez0725/agentbu/actions/workflows/ci.yml)
[![License: MPL-2.0](https://img.shields.io/badge/License-MPL_2.0-brightgreen.svg)](LICENSE)

**Kiroween 2026 · Skeleton Crew.** One skeleton for agents that know each small business inside out, never invent, and never mix
or leak its data. On the same skeleton, Kiro built two very different apps:

| App | What it does | Try it |
|---|---|---|
| **ContentBu** | Turns what the owner already researches into educational posts for their customers, in the owner's voice, with every claim linked to its source. | https://contentbu.web.app: pick *Demo Home Repairs* to see its ideas and drafts, read-only |
| **SupportBu** | Answers a customer using only what the business made public, gathers what the owner needs to quote, and **never gives prices**. | https://supportbu.web.app: public demo, no sign-in |

The skeleton: https://agentbu.web.app · How Kiro built it: **[KIRO.md](KIRO.md)**

**Video (2:20):** https://youtu.be/g4fpoaf3LKs

## In 30 seconds

- **Try it:** in SupportBu, tap *How much does it cost?*. It does not give a price: it gathers what the owner needs to quote.
- **Extend it:** from one `APP.md`, Kiro's `new-app` hook creates and verifies a new app's skeleton in **29.2 s**. A third app, from
  `APP.md` to working, took **about 55 minutes**.
- **Trust it:** with the real model, of ten tricky reviews, three drafts broke a rule, and **the code stopped all three** before the
  owner saw them.

## The problem

Small businesses no longer ask whether they will use AI, but how to use it without it costing them. Big companies have teams that
decide what a model may say, what data it may see and who approves what goes out. A small business has only the owner. What is
missing is not more AI: it is AI the owner can put in front of a customer without fear, that knows their business, does not invent
and does not expose what is private.

The author works as a bookkeeper for small businesses and sees that need every month. Little by little, owners have started asking AI
for help with their social media, to answer their customers, to give estimates, to build the business's budget, to reply to the
reviews people leave them and to read their business's information. But the closer those tasks get to prices, numbers and customer
data, the more a mistake costs. Picture a customer writing to a contractor at 11 at night: "How much do you charge to fix a leak?". A
generic chatbot answers with a price the owner never gave, and that number can cost the owner the job. It happened to us while
building: a draft post offered a "FREE estimate" the business never offered.

So before building each app, we built the base that protects all of them.

## Try it in 3 minutes

> The first load can take about 20 seconds: the server sleeps when nobody is using it.

1. **SupportBu** (https://supportbu.web.app): click *Try the demo (Demo Home Repairs)*, then tap **How much does it cost?**. It won't
   give a price; with *I'd like a quote* it gathers what the owner needs to prepare one. Typing your own questions is the live mode
   (step 4).
2. **The owner's view** (https://supportbu.web.app/owner/): click *See it as the owner (demo)*. You will see made-up example requests,
   read-only.
3. **ContentBu** (https://contentbu.web.app): under *Or look around a demo*, pick *Demo Home Repairs*. It opens on the idea board:
   each idea says where it came from, and the drafts show their sources.
4. **The real model:** SupportBu has a live mode. The access code is in the Devpost testing instructions.

## How the skeleton works

<img src="docs/img/skeleton.gif" width="675" alt="The skeleton grows: the base, ContentBu, SupportBu, and a new app's skeleton from one APP.md">

- **The spine (the base, [`agentbu/`](agentbu/)):** each business's memory, the rules, and the tools that touch money or private data.
  The apps cannot go around it. The base imports and names no app, and a test checks that on every push.
- **The ribs (the apps, [`apps/`](apps/)):** each app is a folder. The `new-app` hook creates a new one's skeleton from an `APP.md` and
  verifies it in **29.2 s**.
- **Shared industries:** construction and professional services. Each industry has one half in the base (rules, languages, example
  business) and one half in the app. Adding an industry does not mean touching the apps.
- **The honesty rules every app inherits:**
  - everything comes from material the owner captured or made public, and every claim links to its source;
  - no invented projects, clients or numbers;
  - no AI-generated images;
  - a price or an offer never goes out without the code checking it;
  - what is private to a business stays with that business: it is never shown in public and never reaches another business;
  - the owner publishes; the apps never do.

## Build your own agent on AgentBu

The skeleton is made so that anyone can add a rib. The full recipe is in
[`agentbu/README.md`](agentbu/README.md#build-an-agent-on-agentbu); in short:

1. **Set up the base** (see [`agentbu/README.md`](agentbu/README.md), "Run the base suite") and open the repository in the **Kiro IDE**.
2. **In the chat, ask Kiro to create `apps/<your-app>/APP.md`** with a few lines: what your app does, who talks to it and which tools
   it uses. Kiro must create it: Kiro's file hooks respond only to changes the agent makes, not to a file you paste in the editor.
3. **The `new-app` hook builds the skeleton:** a plugin, a health route, an empty migration branch, tests, a README and a steering
   note. Without Kiro, `python .kiro/scripts/new_app.py <your-app>` does the same.
4. **Use the base's tools** (only the modules in `agentbu.PUBLIC_MODULES`): the business's memory, the AI client with a daily cost
   cap, the honesty checks, *never a price*, public and private facts, the hand-off to the owner, and public access with limits. Write
   only what is specific to your app: its routes and its prompts.
5. **Verify** with `python .kiro/scripts/verify_app.py <your-app>`. From `APP.md` to a passing verification: **29.2 s**, measured on
   a throwaway test app. (In the video, with ReviewBu, it is 42 s because it counts Kiro's whole answer; the hook itself took about
   8 s.)

**How long does it really take?** To measure it, Kiro built a third app, ReviewBu ([`apps/reviewbu/`](apps/reviewbu/)): the owner
pastes a review and gets a reply checked by the same base tools. Kiro took it from its `APP.md` to its last checkpoint in **about 55
minutes** (the detail is in [`docs/kiro-log.md`](docs/kiro-log.md), "ReviewBu: timing"). It runs in production next to the other
two, but only for the owner with their token. ReviewBu is not one of the two submitted apps: it is the proof that the skeleton fits
a third.

![Ten tricky reviews with the real model: three drafts stopped by the code](docs/img/stopped.gif)

*The measurement app with the real model: of ten tricky reviews, three drafts broke a rule (a price, a discount,
a stray number), and the base's checks stopped all three before the owner saw them.*

A new industry? In the chat, ask Kiro to create `industries/<slug>/INDUSTRY.md`: the `new-industry` hook builds both halves and
verifies them, with no code change. The recipe: [`.kiro/steering/new-industry.md`](.kiro/steering/new-industry.md).

## How Kiro built it

Specs (12), steering (10 files), hooks (7), a custom agent and property-based tests. The explanation, with a real example for each of
the hackathon's questions and the measured times, is in **[KIRO.md](KIRO.md)**. The full build diary is
[`docs/kiro-log.md`](docs/kiro-log.md).

**Tests:** more than 1,800 in Python (the base, ContentBu, SupportBu and ReviewBu), plus the tests of the web apps. They run on every
push (the badge at the top).

**Support tool:** Claude helped write the briefs Kiro started from and reviewed Kiro's results; the few commits it wrote say so.

## Made during the hackathon

This whole repository was made during Kiroween 2026, and the git history shows it: the first commit is from 6 Nov and every commit
keeps its real date. The ideas come from what the author learned building ContaBu; none of its code or data is here.

## The demo business

The demo uses **Demo Home Repairs**, an invented business. The construction case is inspired by **Master of the Fixes**, a real
contractor: the profile in this repository is a template the owner will fill in after the hackathon; the business's real data is not
here.

## Map

```
agentbu/        the base: backend/ (Python package agentbu), industries/, web-kit/ (shared look)
apps/
  contentbu/    backend/, web/ (PWA), private-capture/, industries/, scripts/
  supportbu/    backend/, web/ (the customer page and the owner page), scripts/
  reviewbu/     the measurement above: backend/, web/, scripts/
.kiro/          specs, steering, hooks, agents (the build is documented here)
deploy/         how it is built, released and rolled back (Cloud Run us-west1, Neon PostgreSQL, Firebase Hosting)
docs/           briefs and the build diary
```

[`apps/contentbu/private-capture/`](apps/contentbu/private-capture/) filters personal text on the device before anything is sent;
ContentBu's capture screen uses it. The working documents are listed in [`docs/README.md`](docs/README.md). To run an app, start with
its own README: [ContentBu](apps/contentbu/README.md), [SupportBu](apps/supportbu/README.md), or [the base](agentbu/README.md).

## What's next

**ContaBu** ([contabu.com](https://contabu.com), in development) is where the owner's business data lives: their books, their
transactions and their numbers every month. It puts the books in order and shows the owner what looks wrong, with the evidence in
hand: the code finds, the AI judges and the owner decides. ContaBu keeps the data; AgentBu makes sure no agent invents about it or
leaks it.

- **AgentBu's apps will become part of ContaBu.** There they will know each business from its own data, always through the base's
  tools.
- **The owner will talk to their business's data from WhatsApp** and get notified there of what comes in from their apps: a quote
  request in SupportBu, a draft ready to approve in ContentBu, a reply to a review. The WhatsApp assistant will be one more rib on the
  skeleton.
- **Any developer can add their own rib:** the kit is already in `.kiro/`.

The United States has 36.4 million businesses, and most have no accounting team of their own; 5.8 million are Hispanic-owned, which is
why everything is in English and Spanish (sources on [contabu.com](https://contabu.com): BLS QCEW 2024; U.S. Census Bureau, 2025).

## License

MPL-2.0. See [LICENSE](LICENSE).
