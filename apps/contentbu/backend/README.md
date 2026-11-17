# ContentBu backend

The backend module of ContentBu, an AI ghostwriter for small businesses: it turns what the owner researches and
photographs into educational posts for the owner's customers, in the owner's voice, every claim linked to its source.
It registers on the AgentBu base (`../../../agentbu/backend`) through the entry point
`agentbu.apps: contentbu = contentbu.plugin:plugin`. The base never imports this package.

## Install and run

```
python3.14 -m venv .venv
.venv/bin/pip install -e ../../../agentbu/backend -e ".[dev]"
cp .env.example .env            # then fill it in; .env is gitignored
.venv/bin/python -m pytest      # the app suite (needs TEST_DATABASE_URL)
.venv/bin/uvicorn agentbu.api.app:create_default_app --factory --port 8001 --no-access-log
```

`agentbu.api.app:create_default_app` is the one production entry point: it starts the base and every installed app
(here, ContentBu). `contentbu.api.app:create_app(...)` builds the same application with only ContentBu registered
(the tests use it).

## Configuration

The base variables are in `../../../agentbu/backend/README.md`. ContentBu adds:

| Variable | Default | Purpose |
|---|---|---|
| `CAPTURE_MAX_CONTENT_CHARS` | `20000` | Longest capture content accepted (REST and MCP) |
| `CAPTURE_MAX_SOURCES` | `10` | Most source links per capture (REST and MCP) |
| `MCP_ALLOWED_HOSTS` | empty | Public host names of the MCP endpoint. Empty: localhost only. `*` disables the host check (a throwaway quick tunnel only) |
| `PUBLIC_DEMO_BUSINESS_IDS` | empty | Comma-separated business ids listed by `GET /api/demo-businesses` |
| `CONTENTBU_INDUSTRIES_DIR` | `apps/contentbu/industries` | Folder with `<industry>/pack.py` and the prompts |

The settings file is `.env` in the working directory, or the file named by `AGENTBU_ENV_FILE`.

## Style packs

`../industries/<industry>/pack.py` exposes `build_pack(industry)`; it adds the networks, the four prompts, the hard and
advisory rules, the first-person words, the capture inputs and the check list to the industry half in
`../../../agentbu/industries/<industry>/industry.py`. See `contentbu/pack.py`.

## Migrations, seeding and tokens

```
.venv/bin/alembic -c ../../../agentbu/backend/alembic.ini upgrade head
.venv/bin/python -m agentbu.seed --industry professional-services --business contabu
.venv/bin/python -m agentbu.token issue --business <uuid> --label pwa
```

## Extension capture route (hybrid-capture)

`POST /api/extension/captures` takes a note from private capture (`../private-capture/`). No business in the path: the
`extension` token decides it, and the token's label fixes `source_type = extension`. Body (JSON, unknown fields are `422`, so
`owner_override` is refused):

```
{"content": "...", "source_url": "https://...", "source_title": "...", "sources": [], "origin_app": ""}
```

The answer has the same shape as the PWA route (`201` with the idea, or `200` with `discarded_count`; there is no owner override on
this channel). Captures share the token's hourly capture budget.

- **Issue a token** (run from this folder; it is printed once, keep it out of the repository):
  `python -m agentbu.token issue --business <uuid> --label extension`
- **Allow the hosted page's origin** with the setting `CORS_ALLOWED_ORIGINS` (comma-separated origins, for example the page's
  `https://<project>.web.app` address) in the service's environment. Empty means no cross-origin access.

## Publishing and businesses on a device (publishing spec)
- `POST /api/businesses/{id}/posts/{post_id}/post` marks an approved post as posted. Optional body `{"url": "https://..."}`: the public link
  of the published post. It must be `https`, with no credentials and no port but 443, on one of the network's `post_domains` (declared by the
  style pack); anything else is `422` and nothing changes. A post that fails a rule check is refused with `409`, even if it was approved before.
  The answer carries `posted_at` and `posted_url`.
- A pack's network declares `open_url` (where the owner posts), `text_param` (the query parameter that takes prefilled text, empty when the
  network documents none) and `post_domains`; `GET /networks` and `GET /app` return them. `GET /app` also returns `business_name`.
- `GET /api/me` (a `pwa` token, any other label is `403`) returns `{id, name, industry}` of the token's business and nothing else. The PWA uses
  it to learn which business a pasted token belongs to.
- `GET /api/demo-businesses` is open and returns `[{id, name}]` for the ids in `PUBLIC_DEMO_BUSINESS_IDS` (comma-separated UUIDs, default empty,
  so nothing is listed). An entry that is not a UUID stops the start-up, naming the setting and not the value.
- Migration `0007` adds `content_posts.posted_at` and `posted_url`.

## Manual check: Claude custom connector (capture spec)

The MCP endpoint is `https://<host>/mcp/<token>` with a token labeled `mcp`. It needs the real database, the seeded
business and a real `NEBIUS_API_KEY`, so you see a real idea. `cloudflared` must be installed
(https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/).

1. Seed the business and issue an `mcp` token (the seed prints `... id=<uuid>`):
   ```
   python -m agentbu.seed --industry professional-services --business contabu
   python -m agentbu.token issue --business <uuid> --label mcp
   ```
2. A quick tunnel's host name changes on every run, so tell the MCP host check to accept any host for this test only
   (put it in `.env` in this folder, which is gitignored): `MCP_ALLOWED_HOSTS=*`. For a fixed public name, list it
   instead (`MCP_ALLOWED_HOSTS=api.example.com`).
3. Make sure nothing else uses port 8001 (an old backend may still be running), then start the backend:
   ```
   uvicorn agentbu.api.app:create_default_app --factory --port 8001 --no-access-log
   ```
4. In a second terminal start the tunnel and copy the printed `https://<random>.trycloudflare.com` address:
   ```
   cloudflared tunnel --url http://localhost:8001
   ```
5. In Claude (web): Settings, Connectors, add a custom connector with the URL
   `https://<random>.trycloudflare.com/mcp/<token>` and no authentication.
6. In a chat ask a ContaBu-relevant question, then say "save this for content". Check that the tool is called, that
   Claude looked up and sent source links (the description asks it to), and that the Idea Board shows an idea. Say it
   again with a personal sentence and check that it is discarded. Ask Claude to save something without looking
   anything up and check that the result says the figures can't be published until a source is added.
7. Record the result in `docs/kiro-log.md`. The quick-tunnel URL is public and temporary: anyone with the full URL
   can call the tool. Revoke the token afterwards with `python -m agentbu.token revoke --token-id <id>`.

## Capture origin, trust and the date (capture spec)

Every capture stores where it came from: `source_type` (`manual`, `mcp`, `extension`), `source_url`, `source_title`,
`origin_app`, `captured_at` and `sources` (a list of `{url, title}`; the first entry is `source_url`/`source_title`).
Only `http`/`https` links are accepted.

`verified` says whether the owner can vouch for the capture. It is true for manual captures and for `mcp`/`extension`
captures that carry at least one source link. It is false for a capture with no link and for a search query (a query
is a topic, not evidence). A claim that cites an unverified capture does not cover its numbers, so a post that uses
them stays non-compliant and cannot be approved until the owner edits them out or adds a source. A claim that cites a
search-query capture is dropped.

An idea may only contain numbers that its capture (or its source link titles) contains. When the idea generator
invents one, it is asked once more; after a second miss the idea becomes the capture's first line (80 characters at
most) with an empty summary.

The idea and generation prompts include today's date in the business time zone. The zone is a profile field
(`timezone`, optional in `profile.json`, an IANA name, default `America/Los_Angeles`).
