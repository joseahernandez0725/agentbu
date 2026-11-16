# Brief: publish and switch businesses (spec name: publishing)

Written by the owner's architect for Kiro. Kiro writes requirements.md, design.md and tasks.md from it and asks
where it disagrees. Nothing here is code.

## Why

Two gaps block real use and the demo:

1. **Publishing.** An approved post stays inside ContentBu. The owner has to select the text by hand, find the photo,
   open the network and paste. ContentBu does not publish for the owner (no OAuth, no auto-posting): it should make the
   last step one tap.
2. **More than one business.** The PWA shows one business, fixed at build time (`VITE_BUSINESS_ID`) with one token in
   the browser. A person who runs two businesses, and anyone trying the demo, cannot switch.

## Decisions already made

- **No auto-posting and no network accounts.** ContentBu copies, shares and opens; the owner posts.
- **Only an approved post can be published.** Copy, share and open appear after Approve, never on a draft or on a post
  that fails a deterministic check. Editing an approved post sends it back through the checks and approval, as today.
- **The device keeps the businesses.** No endpoint lists businesses to an anonymous visitor, except the businesses the
  deployment declares as public demos.
- **The skeleton stays industry-agnostic** (K9). Network behaviour comes from the pack's network data.

## Part A: publish an approved post

1. **Copy caption.** One button copies the post's Caption (the texts in order, exactly as the API's `caption`), with a
   visible confirmation. If the clipboard is not available, the Caption is shown selected so the owner can copy it.
2. **Share (phones).** Where the browser supports sharing files (Web Share API level 2, as on iPhone Safari and Android
   Chrome), one button shares the post's photo and the Caption to the app the owner picks. Where it does not, the button
   is hidden, not disabled. Without a photo it shares the Caption only.
3. **Open the network.** One link per network opens the place to post, in a new tab or the app. The pack declares, per
   network, the URL to open and whether that network accepts prefilled text by URL (for example a compose link with the
   text as a parameter). Where it does, the link carries the Caption; where it does not, the screen says "Caption copied:
   paste it there". Verify each network's current behaviour in its official documentation and cite it; do not guess.
4. **Download photo** stays as it is.
5. **Mark as posted.** After publishing, the owner marks the post as posted, optionally pasting the post's public link.
   The link is validated as an `https` URL of that network's domains (declared by the pack). The Idea Board and Post View
   show "Posted" with the date and the link.
6. Everything above is in the EN/ES tables, with the parity test.

## Part B: switch businesses

1. **Add a business with its token.** In Settings, the owner pastes a `pwa` token. The app asks the server which business
   the token belongs to (a new authenticated endpoint that returns only that business's id, name and industry; a token of
   another label is refused) and adds it to the device's list. The token is stored per business, never shown again.
2. **Switcher.** The header shows the current business's name; tapping it lists the businesses on this device and the
   public demo businesses. Choosing one reloads the app setup (`GET /app`), the language and the screens for that
   business. The choice is kept on the device.
3. **Remove a business** from the device (its token is deleted from the browser; the server is not touched).
4. **Public demo businesses.** The deployment can declare a list of business ids as public demos (a server setting).
   An open endpoint returns their id and name only. They appear in the switcher, read-only unless the device holds a token
   for them. With the setting empty, nothing is listed.
5. `VITE_BUSINESS_ID` becomes the default business when the device has none chosen, so existing setups keep working.
6. Write actions use the current business's token; a token never reaches another business's routes (a test).

## Properties (required property tests)

- **P1 Only approved posts publish.** For any post state and check result, copy, share and open are offered only for an
  approved, compliant post.
- **P2 The Caption copied is the Caption checked.** For any texts and language order, the copied or shared text equals
  the API's `caption`, which is what the length and number checks validated.
- **P3 Tokens stay with their business.** For any list of businesses and tokens on the device and any switch sequence,
  every authenticated request carries the token of the business it targets, or none.
- **P4 Posted links are safe.** For any string, a posted link is accepted only if it is `https` and on a domain the pack
  declares for that network.

## Constraints

- Ports 8001, 5174, 5175 and 5191 belong to the owner. Use your own and stop only what you started.
- Never read `.env`.
- Keep the change small: no new dependency unless needed, and say why.
