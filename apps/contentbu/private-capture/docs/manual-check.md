# Manual check: private capture with the real model

For the owner's own desktop Chrome, with the real on-device model. Automated tests use fakes, so these are the checks only a real
browser can do. Use fictional texts. Write the result (pass, fail, what you saw) next to each line, with the date, the Chrome version
and the operating system.

Setup: `npm run dev` in `apps/contentbu/private-capture` (port 5191) with `firebase-config.local.json` on the debug provider, and
open **http://localhost:5191/page/**. Or open the hosted page **https://contentbu.web.app/private-capture/**. Open the developer
tools, **Network** panel, filter **Fetch/XHR**, and keep it open throughout.

## 1. States

- [ ] The strip shows the filter mode and the model state (ready, can be downloaded, downloading, or not on this computer).
- [ ] With no Firebase setup (no configuration file), the page says it uses simple rules, and everything below still works in basic mode.

## 2. Download

Only if the strip offers it (`chrome://on-device-internals` shows the model state).

- [ ] **Download the on-device model** shows progress and ends in "ready".
- [ ] The first Check after the download may take a few seconds and then works.

## 3. Personal text

- [ ] Paste "My doctor changed my medication and I have to pick it up on Friday." and click **Check**.
- [ ] The field empties, the screen says it was dropped and nothing was sent, and the personal counter goes up by one.
- [ ] Network panel: no request since the click.
- [ ] Application panel: `localStorage` and `sessionStorage` hold no part of the text.

## 4. Business text

- [ ] Paste "The supplier sent the quote and the invoice for the order: 3 rooms, 12 Mar, $1,200." with a link, and click **Check**.
- [ ] The mode line says "Checked by the model on this computer".
- [ ] The summary appears with progress, then the review: the Note (editable) beside the original (read-only), with the link.
- [ ] The Note keeps `12 Mar` and `$1,200` exactly as written. If the model changed a number, the Note is the original text and the
      screen says why.
- [ ] Network panel: still no request.

## 5. "It's for my business"

- [ ] Check a personal text, then click **It's for my business**: the text comes back and continues to the summary.
- [ ] The mode line says "You decided".

## 6. A Spanish text

- [ ] "El proveedor mandó la cotización y la factura del pedido para el 12 de marzo." Business verdict, Spanish summary.
- [ ] "Mi doctora me cambió la medicina." Dropped.

## 7. Cloud off and on

Needs a computer or browser **without** the model (another browser, or Chrome with the model removed in `chrome://on-device-internals`)
and a Firebase setup.

- [ ] Cloud off (the default): a business text gives the original as the Note, the screen says the summary needs the model or your yes,
      and the Network panel shows no request to Google.
- [ ] The cloud question appears once, at that moment, in plain words. Answer **No**: same as above, and it is not asked again.
- [ ] Settings: turn the cloud summary on. A business text: requests to Remote Config, App Check and the Gemini endpoint appear, the
      mode line says the summary was written in the cloud, and the Note keeps the numbers.
- [ ] On the hosted page only: the first cloud summary waits for App Check; with a site key that does not cover the domain, the screen
      says the page could not be confirmed and nothing was sent to the cloud.
- [ ] Turn it off again: no request to Google on the next capture.

## 8. Network panel before the verdict

- [ ] From opening the page to the verdict of any Check (sections 3 to 6), the Network panel shows no request at all, except the
      page's own files from the same origin.

## 9. Send

Needs the ContentBu address and an `extension` token in Settings.

- [ ] **Send** makes exactly one `POST /api/extension/captures`; its body is the Note and the link on the screen, and the token is only
      in the `Authorization` header.
- [ ] The success state shows the idea's title, the fields clear and the sent counter goes up.
- [ ] A wrong token gives a plain sentence (no raw server text) and the Note stays.

## 10. Offline

- [ ] With the model ready, turn the network off (Network panel, **Offline**). Check a business and a personal text: both work as
      above, because nothing needs the network until Send.
- [ ] **Send** while offline: a plain "could not reach ContentBu" sentence, the Note kept, **Retry** works once back online.

## 11. Basic mode on a phone

- [ ] On an iPhone or Android (no on-device model): the page says simple rules. A clearly personal text is dropped, a clearly
      business one continues, and an unsure one asks you with two buttons. The Note is the original text; **Copy note** works.
