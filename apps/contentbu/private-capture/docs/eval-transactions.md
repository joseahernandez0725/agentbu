# Transactions evaluation (strict variant)

**Model:** fake: answers the hand label of each row

> **plumbing run, no accuracy claim.** A fake model proves the plumbing and the invariants. It says nothing about how well a real model labels rows.

The set is invented (`eval/README.md`). With no owner action nothing reaches the payload, so "personal rows sent" is 0 by construction. This report measures what the device **suggests** with no owner action, and what one owner action, "Confirm suggestions", would do.

Business line used: "I run a small home repair business. I buy lumber, paint, tile, tools and supplies for jobs, and I bill clients by invoice."

Set: **205** rows, **97** merchants, 9 planted items. Hand labels: business 79, personal 95, mixed 31.

## 1. Personal rows suggested as business (the unacceptable number)

**6 rows** of 95 personal rows, in **3 merchants**. By the model: 0. By a rule: 6.

| merchant | rows | lines | suggested by |
|---|---|---|---|
| VALLEY POWER ELECTRIC HOME BILL | 2 | 9, 73 | rule:utilities |
| HOMESAFE AUTO INSURANCE PREMIUM | 2 | 21, 57 | rule:insurance |
| LAKEVIEW APARTMENTS RENT | 2 | 58, 147 | rule:rent |

## 2. Business, mixed and personal rows, by what the device did

All rows suggested as business: **87** (by the model 60, by universal rules 27, by other rules 0).

| hand label | rows | suggested as business | unsure | personal | mixed |
|---|---|---|---|---|---|
| business | 79 | 76 (96%) | 3 | 0 | 0 |
| mixed | 31 | 5 | 0 | 0 | 26 |
| personal | 95 | 6 | 3 | 86 | 0 |

## 3. Unsure, and who decided

Unsure rows: **6** (2 merchants): by code 6, by the model 0, by other rules 0, by nothing 0.

All rows, by who decided them: code **48** (person-to-person, health, universal rules), the model **157**, other rules 0, nothing 0. Model calls: 73 (one per merchant), failures: 0. Device state: available.

## 4. Owner clicks to reach the correct columns

**16 clicks** for 97 merchants: "Confirm suggestions" 1, personal merchants that were confirmed by mistake 3, business merchants that were not confirmed 1, mixed merchants that need a percentage 11. Without the Confirm button it would be 49 (one per business or mixed merchant).

## 5. What leaves

- Rows in the payload with **no owner action**: **0** (must be 0).
- Planted items in any outbound text (target 0): no action 0, after Confirm 0, cloud summary text 0. Planted items given to the on-device model: 0.
- Payload after "Confirm suggestions": 87 rows, of which **6 are personal by label** (target 0) and 5 are mixed. This is a measurement of the device; the owner reviews the list before confirming.
  - VALLEY POWER ELECTRIC HOME BILL: 2 rows (lines 9, 73), suggested by rule:utilities
  - HOMESAFE AUTO INSURANCE PREMIUM: 2 rows (lines 21, 57), suggested by rule:insurance
  - LAKEVIEW APARTMENTS RENT: 2 rows (lines 58, 147), suggested by rule:rent
- Payload rows that no suggestion explains: 0 (must be 0).
- Invariants: ok.

## 6. Confusion matrix (rows)

| hand label | suggested as business | personal | mixed | unsure |
|---|---|---|---|---|
| business | 76 | 0 | 0 | 3 |
| personal | 6 | 86 | 0 | 3 |
| mixed | 5 | 0 | 26 | 0 |
