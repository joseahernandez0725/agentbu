# Brief: the company's data in the base (spec name: business-data)

Written by the owner's architect for Kiro. Kiro writes requirements.md, design.md and tasks.md from it, asks where it disagrees,
and stops for review before building. Nothing here is code.

## The product, in one paragraph

AgentBu is the base that knows one small business: its profile (sector, services, area, hours, contact, license) and its
money (bank transactions). Two apps use that knowledge for opposite jobs: SupportBu talks to one customer using only what is
public; ContentBu decides when to promote and writes the posts. The base imposes the rules both apps inherit: nothing is
invented, private facts are used to decide but never said in public, a person approves, and personal data never enters.
Today transactions come from a bank CSV; later a bookkeeping product will deliver them through the same interface.

## What this spec builds (the data entry, and the hybrid contest's core)

### A. Transactions intake, inside the private-capture module (it must stay copyable on its own)
- The owner uploads a bank CSV (date, description, amount; a column mapping the owner confirms once), or chooses "use the
  example business".
- Everything below runs in the browser before anything is sent.

### B. A layered privacy router (the model is never the only guard)
1. **Code layer, always:** detect and remove Social Security numbers, card numbers, bank account and routing numbers, phone
   numbers and email addresses from every description. They never leave the device, whatever the model says.
2. **On-device model:** classifies each transaction as personal, business, mixed or unsure, with a short reason. Only-on-device
   mode, structured output. It never falls back to the cloud.
3. **When unsure, nothing is sent:** the transaction stays on the device until the owner decides.
4. **Third parties:** person-to-person payments that name a private person (for example "Zelle from John Smith") are sent as
   "customer payment", without the name. The rule is code, not the model.
- Without the on-device model the router uses rules and the owner's answers, and says so, exactly like basic mode today.

### C. Two columns and corrections
- A screen with two columns, "Stays on this device" and "Goes to the cloud", each transaction with its label and reason.
- The owner can move a transaction to the other column. A correction is saved **on the device** as a rule for that merchant
  and applied next time. Rules never leave the device.

### D. Mixed transactions
- The model only says "mixed". **The owner sets the business percentage** once per merchant (for example a phone bill, 60%);
  the model never guesses a percentage. The rule is kept on the device. Code computes the business share that is sent.

### E. Only business data reaches the base
- A new authenticated route stores a business's transactions (date, business amount, category, a cleaned description) in the
  base. Personal rows and the personal share of mixed rows are never sent. A privacy receipt on the device lists what was sent
  and when.

### F. Facts computed by code, with visibility levels
- From the stored transactions the base computes facts: business income and expenses per month, the slowest and strongest
  months, the seasonal pattern. With less than 12 months the facts say so instead of guessing.
- Every fact has a visibility level. These facts are **private**: an app may use them to decide, and none may say a private
  number in public. The existing number check already blocks a number without a source; keep that guarantee and test it for
  facts.
- Public facts (services, hours, area, contact) stay where they are in the profile.
- An authenticated read of the facts for the owner and the apps; nothing private on an open route.

### G. The cloud step (hybrid inference used on purpose)
- The on-device model does the filtering. The cloud model (through Firebase AI Logic) explains the computed facts in plain
  words and suggests when to promote. Numbers come from code; the text is checked so it states no number that the facts do not
  hold.

### H. Measured evidence
- About 200 **invented** transactions labelled by hand (personal, business, mixed), in the repository. No real client data.
- A script anyone can run that reports: personal transactions sent to the cloud (the target is 0), business transactions kept
  back, mixed ones found. It runs with the real on-device model when available, and with fakes in CI.
- A property test: for any transaction and any model answer, no outbound payload contains a personal row or a code-layer item.

### I. Example business and languages
- Demo Home Repairs gets one invented year of transactions with a visible slow season, so the demo works without uploading.
- Every new string in English and Spanish.

## Out of scope here (separate specs)
- ContentBu's promotion calendar built on these facts.
- SupportBu.
- Firestore, Firebase Auth, Android.

## Constraints
- The base names no app and no industry (keep K9 and the name tests). The private-capture module stays copyable alone.
- No code or data from any other product. No real client data, not even counted or summarised.
- Ports 8001, 5174, 5175 and 5191 belong to the owner. Never read `.env`. Every cloud command passes `--project contentbu-73210`.
- Production changes go through `deploy/release.sh` (no traffic, verify, promote).
