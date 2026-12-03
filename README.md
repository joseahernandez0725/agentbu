# AgentBu: one skeleton, two apps

[![CI](https://github.com/joseahernandez0725/agentbu/actions/workflows/ci.yml/badge.svg)](https://github.com/joseahernandez0725/agentbu/actions/workflows/ci.yml)
[![License: MPL-2.0](https://img.shields.io/badge/License-MPL_2.0-brightgreen.svg)](LICENSE)

**Kiroween 2026 · Skeleton Crew.** One skeleton, two apps: agents that know one small business and never invent or leak
anything. On the same skeleton, Kiro built two very different apps:

| App | What it does | Try it |
|---|---|---|
| **ContentBu** | Turns what the owner already researches into educational posts for their customers, in the owner's voice, with every claim linked to its source. | https://contentbu.web.app: pick *Demo Home Repairs* to see its ideas and drafts, read-only |
| **SupportBu** | Answers a customer using only what the business made public, gathers what the owner needs to quote, and **never gives prices**. | https://supportbu.web.app: public demo, no sign-in |

The skeleton: https://agentbu.web.app · How Kiro built it: **[KIRO.md](KIRO.md)**

**Video (2:18):** https://youtu.be/rkdaICYRu38

## The problem

A small business owner has no time to write content or to answer every customer. A generic chatbot would do it, but it invents: a
price the owner never gave can cost them a job, and a customer's detail that ends up in public can cost them that customer's trust.
The author works as a bookkeeper for small businesses and sees this every month.

## Try it in 3 minutes

> The first load can take about 20 seconds: the server sleeps when nobody is using it.

1. **SupportBu** (https://supportbu.web.app): click *Try the demo (Demo Home Repairs)* and talk like a customer. **Ask for a price:**
   it won't give one, and it asks for what the owner needs to prepare a quote.
2. **The owner's view** (https://supportbu.web.app/owner/): click *See it as the owner (demo)*. You will see made-up example requests,
   read-only.
3. **ContentBu** (https://contentbu.web.app): under *Or look around a demo*, pick *Demo Home Repairs*. It opens on the idea board:
   each idea says where it came from, and the drafts show their sources.
4. **The real model:** SupportBu has a live mode. The access code is in the Devpost testing instructions.

## How the skeleton works

<img src="docs/img/skeleton.gif" width="675" alt="The skeleton grows: the base, ContentBu, SupportBu, and a new app's skeleton from one APP.md">

- **The spine (the base, [`agentbu/`](agentbu/)):** each business's memory, the rules, and the tools that touch money or private data.
  The apps cannot go around it. The base imports and names no app, and a test checks that on every push.
- **The ribs (the apps, [`apps/`](apps/)):** each app is a folder. The `new-app` hook creates one from an `APP.md` and verifies it
  in **29.2 s**.
- **How long does a new app take with what is already here?** To measure it, Kiro built a third one, ReviewBu
  ([`apps/reviewbu/`](apps/reviewbu/)): the owner pastes a review and gets a reply checked by the same base tools. Kiro took it from its
  `APP.md` to its last checkpoint in **about 55 minutes** (the detail is in [`docs/kiro-log.md`](docs/kiro-log.md),
  "ReviewBu: timing"). It runs in production next to the other two, but only for the owner with their token: it is not part of the
  demo or of the submission.
- **Shared industries:** construction and professional services. Each industry has one half in the base (rules, languages, example
  business) and one half in the app. Adding an industry does not mean touching the apps.
- **The honesty rules every app inherits:**
  - everything comes from material the owner captured or made public, and every claim links to its source;
  - no invented projects, clients or numbers;
  - no AI-generated images;
  - a price or an offer never goes out without the code checking it;
  - the owner publishes; the apps never do.

![Ten tricky reviews with the real model: three drafts stopped by the code](docs/img/stopped.gif)

*The measurement app with the real model: of ten tricky reviews, three drafts broke a rule (a price, a discount,
a stray number), and the base's checks stopped all three before the owner saw them.*

## How Kiro built it

Specs (12), steering (10 files), hooks (7), a custom agent and property-based tests. The explanation, with a real example for each of
the hackathon's questions and the measured times, is in **[KIRO.md](KIRO.md)**. The full build diary is
[`docs/kiro-log.md`](docs/kiro-log.md).

**Tests:** more than 540 in the base, more than 970 in ContentBu and 160 in SupportBu (Python), plus the tests of both web apps. They
run on every push (the badge at the top).

## Made during the hackathon

This whole repository was made during Kiroween 2026, and the git history shows it: the first commit is from 6 Nov and every commit
keeps its real date. The ideas come from what the author learned building ContaBu; none of its code or data is here.

## The demo business

The demo uses **Demo Home Repairs**, an invented business. The construction case is inspired by **Master of the Fixes**, a real
contractor: its profile in this repository is a template the owner will fill in after the hackathon, and it is not public.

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

- The apps will become part of ContaBu, for small business owners.
- The owner will talk to their business's data from WhatsApp, on the same skeleton.

## License

MPL-2.0. See [LICENSE](LICENSE).
