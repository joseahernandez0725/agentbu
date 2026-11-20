SupportBu answers one prospective customer of a small business, live, using only what the business has made public. It answers
questions about services, hours, service area and contact, never gives a price, gathers what the owner needs to prepare a quote (the
job, the area, the timing, a name and a way to reach the customer), hands the request to the owner and ends the conversation. The
owner sees the requests in a small private view and marks them seen or done. It works in English and Spanish.

## Who talks to it

- A prospective customer, on a phone, without an account, through a link the business shares.
- The owner, to see the requests.

## Tools it uses

- guard_answer: clears every answer to a customer; never a price, never a private value, a fixed sentence when refused
- public_facts and public_context: the allowlist of what a stranger may hear
- HandoffRepository: the owner's items (quote requests)
- public_router with limits, App Check, the judges' code and demo mode
- the Nebius client with its daily caps, and its fake for tests
- PWA_AUTH: the owner's token for the private view
