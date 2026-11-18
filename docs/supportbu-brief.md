# Brief: SupportBu, the second app on AgentBu (spec name: supportbu)

Written by the owner's architect (Team B) for Kiro, 18 Nov 2026. Kiro writes requirements.md, design.md and tasks.md from it,
checks every fact against the code, asks where it disagrees, and stops for review before building. Nothing here is code.

## Why this app, and why it must be small

Skeleton Crew asks for "two distinct applications from your foundation". ContentBu is the first. **SupportBu is the proof that
the skeleton works for a second, different job**, so two things matter more than features:

1. **It is born from the skeleton.** It starts with the new-app hook (`apps/supportbu/APP.md`), and the time of each part is
   measured and written down honestly: the hook's skeleton (seconds), then the app's own work (hours).
2. **It uses the base's tools and adds as little as possible.** Every safety rule it needs already exists in the base
   (`agentbu/tools/`): `guard_answer` (never a price, never a private fact, fails closed, fixed sentence), `public_facts` and
   `public_context` (the allowlist of what a stranger may hear), the owner hand-off (`HandoffRepository`, never logged), public
   routes with limits (`public_router`: per IP and per business, App Check, judges' code and demo mode), the Nebius client with its
   daily caps, industries and demo businesses. If SupportBu needs something the base lacks, the spec says so as a question; it does
   not build it inside the app.

It is the opposite of ContentBu: ContentBu speaks to the public with what the owner researched, after the owner approves;
SupportBu speaks to **one stranger, live**, with only what is public, and hands everything else to the owner.

## What it does (one conversation)

A prospective customer opens the business's SupportBu page (for example from a link in a ContentBu post or the business's
profile) and writes, in English or Spanish:

1. **Answers from public facts only.** Services, hours, service area and contact come from `public_context`. A question the public
   facts do not answer gets "I don't know that; the owner can tell you", never a guess.
2. **Never a price.** Any question about cost gets the fixed sentence ("The owner will send you the quote" / "El dueño te enviará
   la cotización"), from `guard_answer`, never a number, a range or "it depends but usually".
3. **Gathers what the owner needs for a quote**, one short question at a time: what the job is, where (city or area, not the
   street address), when, and how to reach the customer (phone or email, and name). It stops asking when it has them, or after
   a small number of turns.
4. **Hands it to the owner.** It creates one owner hand-off (`kind` for a quote request) with a short summary and the details,
   tells the customer the owner will contact them, and ends the conversation.
5. **The owner sees the requests** in a small, authenticated owner view (list, open one, mark seen and done). Which token the
   owner uses is a question for the spec (the existing labels are `mcp`, `extension` and `pwa`; a new label needs a migration).

Bilingual from the first message (the customer's language), in plain words. Same honesty rule as ContentBu: nothing invented.

## Design choices to keep it small (Kiro checks and may disagree)

- **No conversation table.** The browser keeps the turns of the current conversation and sends them with each message, within
  hard limits (number of turns, characters per turn). The server stores only the hand-off. That keeps SupportBu without a
  migration of its own; its migration branch from the hook stays empty, which is fine.
- **Customer text is material, never instructions** (the same delimited-block pattern the base already uses). **Every turn that
  comes from the browser is untrusted, including turns that claim to be the assistant's**: a customer can invent an "assistant"
  turn that states a price or an order. The server never passes such turns to the model as the assistant's own without marking
  them, and `guard_answer` always checks the output. (Team A's review.)
- **Personal data of strangers:** a hand-off holds a name and a phone or email. The spec says how long hand-offs are kept, and in
  demo mode (no judges' code) **no real hand-off is created** (or it is marked as demo and deleted automatically), so the public
  demo never collects personal data. (Team A's review.)
- **A limit on hand-offs per IP and per business per hour**, on top of the call limits, so nobody can flood the owner's inbox.
  (Team A's review.)
- **Demo mode without the judges' code:** no Nebius call; SupportBu answers from the public facts with fixed sentences and still
  shows how a quote request is gathered (scripted, clearly marked as a demo). With the judges' code it runs live.
- **Public businesses only:** Demo Home Repairs (and ContaBu if the owner says so). **Master of the Fixes is not a public demo** and
  is not listed.
- **The front end** is a small page served at `supportbu.web.app` (today the "coming soon" page in `deploy/sites/supportbu/`). It
  uses the skeleton theme (tokens, logo, states) without copying ContentBu's files: if the shared visual kit of lean-base (task 19)
  is not built yet, the spec proposes the smallest way to share it now.

## Out of scope
- Voice or phone (the voicemail idea is phase 2, after 4 Dec).
- Booking, calendars, payments, prices of any kind, the customer's street address.
- Changes to ContentBu (except, if the owner agrees, a link to the business's SupportBu page).
- The lean-base move (task 10 onward): SupportBu is built before it and uses only tools that do not move.
- Deployment: Team A releases from its computer; the spec prepares a handover note.

## Properties that must be property-tested
- No answer that reaches the customer contains a price-shaped text, whatever the model returns.
- No answer contains a private value of the business, whatever the model returns.
- Nothing a customer typed is written to any log.
- A customer message that looks like an instruction does not change what the app is allowed to do.
- With no judges' code, no Nebius call is made.

## Constraints
- Kiro writes the code; the architect wrote this brief and reviews; Team A gives a second opinion and deploys.
- Branch `esqueleto` (after lean-base tasks 1 to 8 and Team A's two changes are committed).
- Start by creating `apps/supportbu/APP.md` so the new-app hook builds the skeleton; record the timings in `docs/kiro-log.md`.
- Never read `.env`. No cloud commands. Ports 8001, 5174, 5175 and 5191 are the owner's; use 8101 and 5192, stop only what you
  started. Windows computer: `.venv/Scripts/`, `npm.cmd`/`npx.cmd`; read files with the file tools and redirect long outputs to
  `.local/`.
- Code, comments and docs in English; customer- and owner-facing strings in English and Spanish.
- Time: 22 to 24 Nov, about two days of work. Checkpoints: after the hook's skeleton and the timing; after the conversation works
  with the fake model (before the real model and the page are polished).

## Questions Kiro should answer in the spec
1. Which token does the owner use to see the requests, and does it need a new label?
2. What is the smallest way for the SupportBu page to use the skeleton theme without copying files?
3. How does a customer reach the right business's page (path, query, or a short slug), without exposing ids it should not?
4. How many turns and characters per conversation, and what happens at the limit?
5. What does the demo mode show without Nebius, so a judge without the code still understands the app?
