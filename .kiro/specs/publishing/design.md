> **Note (16 Nov 2026):** this spec is history. The repository was reorganized after it was written: `skeleton/` became
> `agentbu/` (the base, Python package `agentbu`) and `apps/contentbu/` (the ContentBu app, package `contentbu`), and
> `apps/<industry>/` became `agentbu/industries/<industry>/` plus `apps/contentbu/industries/<industry>/`. Paths and module
> names below are the old ones. See `.kiro/specs/restructure/` for the mapping.

# Design Document — publishing

## Overview

Two small features on the existing pipeline. Nothing in capture, ideas, generation or the rule checks changes.

- **Part A** adds a Publish_Panel to the Post View of an approved, compliant post (copy, share, open, mark as posted with the
  public link) and two columns (`posted_at`, `posted_url`).
- **Part B** replaces the single build-time business and single token with a list kept on the device, a switcher in the header and
  an optional list of public demo businesses, with two small routes (`GET /api/me`, `GET /api/demo-businesses`).

Five rules drive every decision:

- **One decision, one function.** Whether a post can be published is `publishOffer(post)`; which token a request carries is
  `tokenFor(device, businessId)`; whether a link is accepted is `is_allowed_posted_link` (and its web twin). The screens call them;
  the property tests (P1 to P4) test them and the real client.
- **The Caption is the API's `caption`.** The web app never joins the texts again for publishing.
- **The pack owns network behaviour.** Where to open, whether text can be prefilled and which domains a post link may use are
  fields of the pack's `Network`. The skeleton names no network (K9).
- **A token has no global.** The API client is built for one business id and reads that id's token. A request cannot name one
  business and carry another's token.
- **Fail closed.** No domains declared means no link accepted; no demo setting means no demo list; no token means no write.

## Facts checked (15 Nov 2026)

Verified against the official pages named here. Content of the pages is paraphrased.

| Fact | Source |
|---|---|
| X's Post web intent opens the composer from `https://x.com/intent/tweet`. The `text` parameter prefills the Post (UTF-8, URL-encoded) and appears selected so the user can edit it; text plus hashtags, `via` and `url` should stay within 280 characters or the user must shorten it. Intents are meant to open in a new window, open the X app on iOS and Android when it is installed, and cannot be loaded in an iframe | [X: Web intent](https://docs.x.com/x-for-websites/post-button/guides/web-intent), [X: Web Intents overview](https://docs.x.com/x-for-websites/web-intents/overview), [X: Post button](https://docs.x.com/x-for-websites/post-button/overview) |
| Facebook's web Share dialog (`https://www.facebook.com/dialog/share`) takes `app_id` (required), `href` (the link to share), `display`, `hashtag` and a deprecated `redirect_uri`. It has **no free-text parameter** and needs an app id, so ContentBu cannot prefill a caption there | [Meta: Share dialog](https://developers.facebook.com/docs/sharing/reference/share-dialog) (updated 30 Jun 2026) |
| LinkedIn's documented share plugin takes a URL (`data-url`) and nothing else; sharing text and images is done with the UGC API after OAuth (`w_member_social`), which this product does not use. Unofficial compose URLs with a `text` parameter exist and are not documented, so they are not used | [LinkedIn: Share Plugin](https://learn.microsoft.com/en-us/linkedin/consumer/integrations/self-serve/plugins/share-plugin), [LinkedIn: Share on LinkedIn](https://learn.microsoft.com/en-us/linkedin/consumer/integrations/self-serve/share-on-linkedin) |
| Instagram's documented "Sharing to Feed" passes an image or video to the app (Android implicit intent with `EXTRA_STREAM`, iOS universal links or Document Interaction). No caption is passed. `https://www.instagram.com` is a universal link that launches the app on iOS; there is no documented web URL that opens a post composer or prefills a caption | [Meta: Sharing to Feed](https://developers.facebook.com/docs/instagram/sharing-to-feed) (updated 30 Jun 2026) |
| `navigator.share()` needs a secure context, the `web-share` permission policy and **transient user activation** (a click or tap); it rejects with `NotAllowedError` without it, `AbortError` when the user cancels, `TypeError` when files are not supported. `navigator.canShare(data)` returns `false` when files are specified and the implementation cannot share files. Both are "limited availability", not Baseline | [MDN: Navigator.share()](https://developer.mozilla.org/en-US/docs/Web/API/Navigator/share), [MDN: Navigator.canShare()](https://developer.mozilla.org/en-US/docs/Web/API/Navigator/canShare) |
| `navigator.clipboard.writeText()` needs a secure context and rejects with `NotAllowedError` when writing is not allowed | [MDN: Clipboard.writeText()](https://developer.mozilla.org/en-US/docs/Web/API/Clipboard/writeText) |

What this decides for the packs (Requirement 4.6):

| Pack network | `open_url` | `text_param` | `post_domains` | Why |
|---|---|---|---|---|
| X | `https://x.com/intent/tweet` | `text` | `x.com`, `twitter.com` | documented prefill; post links are on `x.com` (older ones on `twitter.com`) |
| LinkedIn | `https://www.linkedin.com/feed/` | empty | `linkedin.com`, `lnkd.in` | no documented prefill; the feed is where the composer is |
| Instagram | `https://www.instagram.com/` | empty | `instagram.com`, `instagr.am` | no documented web composer; the universal link opens the app on a phone |
| Facebook | `https://www.facebook.com/` | empty | `facebook.com`, `fb.com`, `fb.watch` | the Share dialog needs a link and an app id |

Facts about the existing code this design builds on (read from the repository on 15 Nov 2026):

- `ContentPostOut.caption` already exists (join of `texts.values()` with a blank line) and equals `compose_caption(texts, languages)`
  used by generation, edit and the checks. `ContentPost` has no `posted_at` or `posted_url`.
- `POST /posts/{id}/post` takes no body and does `approved -> posted` through `transition_post_status` (a conditional UPDATE).
  `approve_post` blocks a non-compliant draft; `mark_posted` does not look at compliance.
- `Network(slug, max_length, display_name)` is a frozen dataclass; `NetworkOut` is served by `GET /networks` and `GET /app`.
- Every `GET /businesses/{id}/...` is open; writes need a `pwa` token of that business (`require_business_token`). `require_token`
  (token alone decides the business) exists, used by the extension route.
- The web client reads one global token (`auth.ts`, key `contentbu.pwa-token`) on every non-GET request. `BUSINESS_ID` is
  `import.meta.env.VITE_BUSINESS_ID`. `AppSetupProvider` loads `GET /app` once; `LocaleProvider` takes `owner_language` as default
  and a device choice wins. The Idea Board lists `new` ideas only. `mark posted` is a single button.
- `i18n.test.tsx` checks key and placeholder parity and scans screens and components for owner-facing text outside the tables.
- K9 (`test_k9_the_skeleton_names_no_industry`) fails the build on the words Instagram, Facebook, CSLB, contractor and the industry
  slugs anywhere in `skeleton/` outside tests.

## Architecture

```mermaid
flowchart LR
    subgraph Device["Owner's device (PWA)"]
        STORE["device store: businesses, tokens, current"]
        API["createApi(businessId): token of that id only"]
        PUB["PublishPanel: publishOffer, caption, open link, share"]
        SW["Header switcher + Settings"]
    end
    subgraph Server["ContentBu backend"]
        ME["GET /api/me (pwa token)"]
        DEMO["GET /api/demo-businesses (open)"]
        POST["POST /posts/{id}/post {url?}"]
        PACK["style pack: Network open_url, text_param, post_domains"]
    end
    SW --> STORE
    STORE --> API
    API --> POST
    SW -- "candidate token" --> ME
    SW --> DEMO
    PUB --> API
    POST --> PACK
    PUB -. "open, share, copy: leave ContentBu" .-> NET["The network (the owner posts)"]
```

Nothing is sent to a network by ContentBu. Copy, share and open hand the Caption to the owner's browser, share sheet or a link.

## Part A: backend

### Network data (`style/types.py`)

```python
@dataclass(frozen=True)
class Network:
    slug: str
    max_length: int
    display_name: str
    open_url: str = ""          # where the owner posts; https only; empty: no link shown
    text_param: str = ""        # query parameter that carries prefilled text; empty: the network takes none
    post_domains: tuple[str, ...] = ()   # host names a public post link may be on
```

`__post_init__` validates: `open_url` empty or `https://` with a host; `text_param` only with an `open_url`, and `[A-Za-z0-9_]+`;
each `post_domains` item matches `[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+` (lower-case ASCII host, at least one
dot). Defaults keep every existing `Network(...)` call (tests included) valid. `NetworkOut` gains `open_url`, `text_param`,
`post_domains` (defaults empty). `GET /app` and `GET /networks` fill them from the pack.

### Posted link (`contentbu/posted_link.py`)

```python
def is_allowed_posted_link(value: str, domains: Sequence[str]) -> bool: ...
```

Rules, in order, each a plain `return False`:

1. `domains` empty, `len(value) > 2048`, or any character that is not printable ASCII (`0x21..0x7E`). That rejects spaces, controls,
   backslashes (`\\` is `0x5C`, rejected explicitly because browsers read it as `/`) and every non-ASCII character in one step.
2. `urlsplit(value)`; scheme must be exactly `https`; `username`, `password` and `@` anywhere in the netloc rejected; `port` must be
   `None` or `443` (a bad port raises `ValueError`: rejected); `hostname` non-empty, no trailing dot.
3. `host == d` or `host.endswith("." + d)` for some declared `d`. A host that only ends with the same letters (`evilx.com` for
   `x.com`) fails the dot test.

Why the character rule comes first: Python's `urlsplit` and a browser disagree on `https://evil.example\@x.com` (Python sees host
`x.com`, the browser goes to `evil.example`). Anything the two could read differently contains a character the first rule removes.
The web twin (`isAllowedPostedLink`) uses the same rules with `new URL`. P4 runs both with generated strings built from the
dangerous pieces (`@`, `\\`, `.`, `:`, `%`, unicode, mixed case, uppercase scheme) and with real subdomains.

Host comparison is on `hostname`, which `urlsplit` lower-cases; the web side uses `URL.hostname`, also lower-case.

### Marking posted (`services/status.py`)

```python
async def mark_posted(repo, business_id, post_id, url=None, network_domains_of=...) -> ContentPostOut
```

Order: load post (404) → if `status == "approved"` and not `deterministic_compliant`: `InvalidTransitionError` (409) with the failed
checks' plain reasons, like `approve_post` → if `url` present: network from the pack (`UnknownNetworkError` 422), then
`is_allowed_posted_link` else `InvalidPostedLinkError` (422 `validation`, no value echoed) → `transition_post_status(... "approved",
"posted", extra={posted_at: now, posted_url: url or None})` in the same conditional UPDATE (so two callers cannot both win and the
link is never stored without the status).

The route takes `body: MarkPostedIn | None = None` with `MarkPostedIn(url: str | None = Field(None, max_length=4096))` and
`extra="forbid"`. A blank string means no link. The pack comes from `StylePackDep`. The existing route-registry entry (no body) still
passes.

`ContentPostOut` gets `posted_at: datetime | None = None` and `posted_url: str | None = None`. Migration `0007_posted_link.py`:
add both columns, `UPDATE content_posts SET posted_at = updated_at WHERE status = 'posted'`; downgrade drops them.

## Part B: backend

### `GET /api/me`

`me_router = APIRouter(prefix="/api")`, dependency `Depends(PWA_TOKEN_AUTH)` where `PWA_TOKEN_AUTH = require_token("pwa")`
(added to `auth/deps.py`, exported). Response `MeOut(id, name, industry)`: `id` from the token, `name` from
`repo.get_profile(id).name`, `industry` from `get_style_pack_slug`. Authentication order is the existing one: 401, then 403 for another
label. A token whose business was deleted is a plain 404 (`NotFoundError`). No other field exists in the model (`extra="forbid"` on
responses is not available, so a test compares the key set).

### `GET /api/demo-businesses`

`PUBLIC_DEMO_BUSINESS_IDS` (comma-separated UUIDs) → `AppLimits.public_demo_business_ids: tuple[UUID, ...]`. `Settings` validates with a
`field_validator`: an entry that is not a UUID raises `ValueError("PUBLIC_DEMO_BUSINESS_IDS holds an invalid id")` with no value. The route
loads, in the listed order, each id that exists (`MemoryRepository.get_business` + profile name), skips missing ones, and returns
`[DemoBusinessOut(id, name)]`. No query parameter exists, so no input can widen the list. It is open and rate limited like any `GET`
(none today).

`AppSetupOut` gains `business_name: str` (the profile name), so the device can fill a name it does not know (the migrated token's
entry, the default business).

## Part A: web

### Pure helpers (`src/publish.ts`)

```ts
publishOffer(post: Pick<ContentPost,"status"|"deterministic_compliant">): boolean   // approved && compliant
captionOf(post): string                                    // post.caption, never rebuilt
openTarget(network: Network, caption: string): { href: string; prefilled: boolean } | null
isAllowedPostedLink(value: string, domains: readonly string[]): boolean   // same rules as the server
canShareFiles(nav = navigator): boolean                    // typeof nav.canShare === "function" && nav.canShare({ files: [probe] })
shareDataFor(caption: string, photo: File | null): ShareData
```

`openTarget` appends with `?` or `&` depending on whether `open_url` already has a query, and uses `encodeURIComponent`. It returns `null`
when `open_url` is empty. `prefilled` is `text_param !== ""`.

### Components

- `components/PublishPanel.tsx` (inside `PostView`, shown when `publishOffer(post)`):
  - **Copy caption**: `copyText(caption)` → `navigator.clipboard.writeText`; success sets `copied` (a `role="status"` line); failure shows
    `CaptionBox` (a read-only `<textarea>` whose text is selected with `select()` in an effect, with the sentence "Select all and copy").
  - **Share** (only `canShareFiles()`): the photo is fetched with `useQuery(["photo-file", photoUrl])` (a `Blob` → `File` named
    `photo.jpg`, `image/jpeg`) as soon as the panel mounts, so the click handler calls `navigator.share(...)` **synchronously** (no await
    before it). While loading the button is disabled; on error `ErrorState` with Try again and no button. `AbortError` is ignored; other
    errors show `t.publish.shareFailed`.
  - **Open {network}**: `<a href target="_blank" rel="noopener noreferrer">`. For a Paste_Link `onClick` calls `copyText(caption)` before
    the browser follows the link (the click is the user activation) and shows "Caption copied: paste it there". If the copy fails the
    `CaptionBox` appears. For a Prefill_Link a muted line says the text is in the window.
  - **Download photo**: stays in the photo figure.
  - **Mark as posted**: a button that reveals the form: `<input type="url">` "Link to your post (optional)", Confirm, Cancel. The input is
    checked with `isAllowedPostedLink(value, network.post_domains)` before the request; an invalid link shows the sentence with the allowed
    domains and sends nothing. The request is `api.markPosted(post.id, url || undefined)`.
- `PostedInfo` (Post View and Idea Board row): "Posted on {date}" and the link when `posted_url` passes `safeHttpUrl` and `https`.
- `screens/IdeaBoard.tsx`: after the ideas, a `PostedList` section (`useQuery(["posts","posted"], api.listPosts("posted"))`), the latest 10
  by `posted_at ?? updated_at`, each: network `display_name`, the first line of the Caption (`snippet`), `PostedInfo`, a `Link` to the post.
  Empty: no section. Loading and error states as the rest of the board.

`Network` and `ContentPost` types gain the new fields; `caption` becomes `string` (required); `posted_at` and `posted_url` are optional.
`api.listPosts(status?)` is new (the route exists). `api.markPosted(postId, url?)` sends `{ url }` only when there is one, so the body of a
plain mark-posted is unchanged (empty).

## Part B: web

### Device store (`src/devices.ts`)

State in one JSON value, key `contentbu.businesses`, plus `contentbu.current-business`:

```ts
interface DeviceBusiness { id: string; name: string; industry: string; token: string }
interface DeviceState { businesses: DeviceBusiness[]; current: string | null; demos: { id: string; name: string }[] }
```

Pure functions (no storage inside): `addBusiness(state, entry)` (replaces the token of an existing id), `removeBusiness(state, id)`
(also clears `current` when it was that id), `chooseBusiness(state, id)` (ignored when the id is not on the device, in `demos` or the
default), `tokenFor(state, id)` (`""` when absent), `resolveCurrent(state, defaultId)` (stored `current` if known, else `defaultId`,
else `null`), `listForSwitcher(state, defaultId)` (device businesses, then demos not on the device, then the default if it is in neither,
each flagged `viewOnly` when `tokenFor` is empty). `loadDevice()` / `saveDevice()` read and write `localStorage` (try/catch, as
`auth.ts`) and run the **legacy migration**: if `contentbu.pwa-token` exists and `defaultId` is set and the default has no entry, create
`{ id: defaultId, name: "", industry: "", token }` and remove the old key. `maskToken`, `getToken`, `setToken` are deleted.

### API client (`src/api/client.ts`)

```ts
createApi(businessId: string = BUSINESS_ID, tokenOf: (id: string) => string = (id) => tokenFor(loadDevice(), id))
```

`request(path, init, token)`: the `Authorization` header is set from `token` when it is non-empty and the method is not GET; reads stay
open. Business routes pass `tokenOf(businessId)`; nothing else reads a token. `checkToken(candidate)` is `GET /me` with an explicit
`Authorization` (the only GET that carries one); `listDemoBusinesses()` is a plain GET. `listPosts(status?)` and
`markPosted(postId, url?)` are added. `ApiProvider` receives the API built for the current id.

### Provider and screens

- `src/BusinessProvider.tsx`: holds `DeviceState` in React state (initialised from `loadDevice()`), persists on every change, exposes
  `useBusinesses()`: `{ currentId, items, viewOnly, choose, add(token), remove(id), demosStatus }`. It fetches demos once (`useQuery`,
  `retry: false`) through an unscoped API; a failure leaves `demos` as saved. On `choose` it calls `queryClient.clear()` and the tree
  below is keyed by `currentId`, so `AppSetupProvider`, `LocaleProvider` and every screen restart for the new business.
- `main.tsx` composes: `QueryClientProvider` → `BusinessProvider` → keyed `<ApiProvider api={createApi(currentId)}>` →
  `AppSetupProvider` → router → `App`. With no `currentId` it renders `NoBusiness` (add form + demos) instead of the old error.
- `components/BusinessSwitcher.tsx`: header button with the current name (`business_name` from `GET /app`); a `<ul role="listbox">`-free
  disclosure (a `<details>` is not used: it does not close on selection) built as a button + list of buttons with `aria-expanded`,
  `aria-current` on the current one, "View only" tags, and an "Add a business" link to `/settings`. Closes on selection, on Escape and on a
  click outside.
- `screens/Settings.tsx`: the old token form is replaced by **Businesses on this device**: the add form (password field, "Add business"),
  and a list with name, industry and **Remove**. Errors use `describeError` (the 401 sentence for a refused token). The token field is
  cleared after the request.
- `components/ViewOnlyNotice.tsx`: shown at the top of `main` when the current business has no token: "View only. Add this business's
  token in Settings to make changes."
- `AppSetupProvider` writes the loaded `business_name` back to the device entry (when the entry exists and its name differs).

### Properties

| | Statement | Where |
|---|---|---|
| **P1** | For any post state and check result (any `status`, any `deterministic_compliant`, any failed checks, with or without a photo), copy, share and open are offered only for `approved` and compliant | web, fast-check, on `publishOffer` **and** on the rendered Post View (the buttons exist only then); backend, Hypothesis, `mark_posted` accepts exactly the approved, compliant posts |
| **P2** | For any texts and any language order, the text copied, shared or put in a Prefill_Link equals the API's `caption`, which equals `compose_caption(texts, languages)` | backend: the API's `caption` equals `compose_caption`; web: the clipboard, `navigator.share` and the href receive `post.caption`; the text from `decodeURIComponent` of the href equals it |
| **P3** | For any list of businesses and tokens and any sequence of add, remove and switch, every authenticated request carries the token of the business in its path, or none | web, fast-check, real client with a fake `fetch` and the real store in `localStorage` |
| **P4** | For any string, a posted link is accepted only if it is `https` and on a domain the pack declares for that network | backend, Hypothesis, `is_allowed_posted_link` and the route (422, nothing stored); web, fast-check, the twin function; both with an independent oracle (`URL` parse in the web test, `urllib` plus the character rule in the backend test) |

## Error handling

| Case | Result |
|---|---|
| Post not approved or not compliant | no Publish_Actions; the server answers 409 to `mark posted` |
| Clipboard unavailable | the Caption is shown selected |
| Share unsupported | no button |
| Share cancelled | nothing |
| Photo fails to load | error with Try again, no Share |
| Link not allowed | 422 `validation`; the web sentence names the allowed domains, nothing is sent |
| Token refused by `GET /api/me` | existing 401 or 403 sentence, nothing added |
| Demo list fails | switcher shows the device's businesses |
| Current business removed | default, else first remaining, else the no-business screen |

## Security notes

- The token check route returns three fields and takes the token from the header only; the token is never logged (the existing redaction
  covers `cbt_` values) and never echoed.
- A posted link is stored only after validation and rendered only after `safeHttpUrl` again; it is a text field of a business, shown with
  `rel="noopener noreferrer"`.
- `GET /api/demo-businesses` has no parameters and reads only the configured ids.
- Open links use `rel="noopener noreferrer"`. The Prefill_Link puts the Caption in a URL that goes to a network the owner chose; the
  owner already approved this text.

## Manual checks (left to the owner)

A real share sheet cannot run in Chromium on a desktop. The owner checks on an iPhone (Safari) and an Android phone (Chrome): Share with
a photo to a messaging app, Open on each network, and the Instagram caption behaviour.

## Testing

- Backend (pytest, Hypothesis): `test_network_data.py` (pack data and loader validation, K9 holds), `test_posted_link.py` (P4),
  `test_mark_posted_link.py` (route, guard, migration columns, P1 server side, P2 caption), `test_me_and_demos.py` (auth matrix, exact
  keys, demo setting, no listing), route registry entries.
- Web (vitest, fast-check): `publish.test.ts` (P1, P2, P4 web), `devices.test.ts` (store functions, migration), `businesses.test.tsx`
  (P3, switcher, Settings, no-business screen), `publish.test.tsx` (panel behaviour with stubs: clipboard, share, open, mark posted),
  and the existing parity and K9 scans.
- Playwright MCP at 390 px, English and Spanish, fictional businesses created and deleted by `scripts/publishing_check.py`, backend on
  **8201**, web on **5201**. Screenshots under `.local/screenshots-publishing/`, listed in `docs/kiro-log.md`.
