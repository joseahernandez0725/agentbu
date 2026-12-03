ReviewBu drafts a reply to one public review of a small business, using only what the business has made public. It thanks the reviewer, answers what the review asks about the business's services, hours or service area, never gives a price, a discount or anything free, never promises a result, and never repeats private details from the review. The owner reads each draft, edits it if needed and approves it before it is posted; nothing is posted for the owner. It works in English and Spanish.

## Who talks to it

- The owner, who pastes a review and approves the reply.

## Tools it uses

- guard_answer: clears every draft; never a price, never a private value

- public_facts and public_context: the allowlist of what a public reply may say

- the no_offer and never_a_price checks: no offer, no discount, nothing free

- HandoffRepository: the drafts waiting for the owner's approval

- the Nebius client with its daily caps, and its fake for tests

- PWA_AUTH: the owner's token
