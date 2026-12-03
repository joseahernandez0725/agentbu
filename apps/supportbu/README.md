# SupportBu

SupportBu answers one customer of a small business using only what the business made public, gathers what the owner needs to prepare a
quote, and **never gives prices**.

**Try it:** https://supportbu.web.app, a public demo with *Demo Home Repairs*, no sign-in. The owner's view:
https://supportbu.web.app/owner/

## What it does

- Answers questions about services, hours, service area and contact, with the business's public facts.
- When someone asks for a price, it explains that the owner prepares quotes, and gathers the job, the area, the timing, a name and a
  phone number or an email.
- Hands the request to the owner, who sees it in a private view and marks it seen or done.
- English and Spanish: it answers in the customer's language.

## What it never does

- Give a price or an estimate. Before any reply is sent, the code checks it for amounts, currencies and price words, in English and in
  Spanish ([`agentbu/tools/prices.py`](../../agentbu/backend/agentbu/tools/prices.py)).
- Answer with something the business did not make public.
- Send a customer's details to anyone but the owner of that business.

## Demo mode and live mode

- **Demo** (anyone): no AI and nothing saved. You tap choices and see what the request the owner receives would look like.
- **Live** (with an access code): it talks with the real model. It has limits: up to 8 customer messages per conversation and up to 3
  requests per hour per address. Judges have the code in the Devpost testing instructions.
- Requests are deleted after 30 days, and after 24 hours for a demo business.

## How it was built

SupportBu is the second app on the AgentBu skeleton. The `new-app` recipe wrote its skeleton in 0.23 s and verified it in 9.3 s. Then
Kiro built it from its own spec ([`.kiro/specs/supportbu/`](../../.kiro/specs/supportbu/)): the conversation, the hand-off to the
owner, the owner's view, two runs with the real model and the two web pages, in **2 h 4 min 48 s**. The details are in
[KIRO.md](../../KIRO.md).

## Folders

- `backend/`: the package `supportbu`, which registers on the base's server through the entry point `agentbu.apps`. It uses only the
  base's public tools.
- `web/`: the customer page (`/`) and the owner page (`/owner/`), in React and Vite.
- `scripts/support_check.py`: an end-to-end check with an invented business.

The developer guide for a new app is [`.kiro/steering/new-app.md`](../../.kiro/steering/new-app.md); this app's note is
[`.kiro/steering/supportbu.md`](../../.kiro/steering/supportbu.md).

## Run its tests

From `apps/supportbu/backend`, with the base's virtualenv:

```
../../../agentbu/backend/.venv/Scripts/python -m pytest -q      # Windows
../../../agentbu/backend/.venv/bin/python -m pytest -q          # Linux, macOS
```
