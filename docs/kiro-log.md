# Kiro build log

Running log of how ContentBu is built with Kiro. Newest entries at the bottom.

## Capture: MCP spike (task 1 of the capture spec)

Date: 2026-11-08.

What was built:

- `contentbu/mcp_server/server.py`: one MCP tool, `save_for_content(content, sources, origin_app)`, on the official `mcp`
  SDK.
- `contentbu/mcp_server/gateway.py`: an ASGI gateway that authenticates `/mcp/<token>` before any MCP parsing and
  rewrites the path to `/mcp`, so the SDK never sees the token.
- `create_app(..., spike_mcp=SpikeMcpConfig(token, business_id))` plus a FastAPI lifespan that runs the SDK session
  manager. Enabled only when `SPIKE_MCP_TOKEN` and `SPIKE_BUSINESS_ID` are set.
- `tests/test_mcp_spike.py`: 10 tests with the SDK client over an in-process ASGI transport; fakes only.

SDK choice: `mcp==2.3.0` (pinned exactly). The 2.x API matches the design: `MCPServer` (successor of `FastMCP`),
`@mcp.tool`, `streamable_http_app(stateless_http=True, json_response=True, streamable_http_path="/mcp")`,
`session_manager.run()` in the host lifespan, `ToolError` for tool errors. No fallback to 1.x was needed.

Findings during the spike:

- The SDK's DNS-rebinding check accepts only exact hostnames or `host:*` port wildcards, so it cannot allow a quick
  tunnel's random `*.trycloudflare.com` name. The spike turns it off (the secret path authenticates); task 6 configures
  `MCP_ALLOWED_HOSTS` for fixed hostnames.
- The SDK prefixes tool errors with "Error executing tool save_for_content: ". A tool error text is therefore
  `Error executing tool ...: <our sentence>`; tests assert on the ending.
- The MCP client in 2.3.0 uses `httpx2`, not `httpx`.
- The auth context travels to the tool in a `ContextVar` set by the gateway; it reaches the tool in stateless mode
  (checked by the tests, which resolve the business through it).
- Something already listens on port 8001 on the dev machine (an older ContentBu backend without the MCP route). Stop it
  before running the spike on 8001.
- `cloudflared` is not installed on the dev machine yet.

Manual check with a real Claude custom connector (claude.ai web, Cloudflare quick tunnel
`cloudflared tunnel --url http://localhost:8001`, connector URL `https://<random>.trycloudflare.com/mcp/<token>`, no
authentication). Done by the owner.

- Adding the connector by URL worked. `save_for_content` was called when the owner said "save this for content".
- Claude sends only the content it writes into the tool call, never the chat.
- Test 1 (Claude answered from memory): 0 source links. The idea title said "2025" although the capture contained no
  year. The idea generator invented the number.
- Test 2 (Claude looked up irs.gov first): 4 source links with titles (Form 1040-ES 2026, IRS FAQ, Publications 505 and
  509) and `origin_app=Claude`. The idea was correct and timely.
- Test 3 (a personal sentence): discarded. Counter 0 to 1, nothing stored, one classification call only.

What this changed in the capture spec:

1. A capture saved without source links is unverified: its numbers cannot be published until the owner adds a source
   (Test 1 showed the model will save from memory).
2. The tool description now tells the model to look up and cite sources before saving, and the tool result says plainly
   when it saved without any.
3. The idea number guard (digits in an idea must come from its captures) applies to every capture, not only search
   queries (Test 1: an invented "2025" in an idea title).
4. The idea and generation prompts get today's date in the business time zone, so "timely" is judged against the real
   date and the model does not assume a year.

## Capture: task 2 (origin, verified captures, idea guard, date)

Date: 2026-11-08.

Built after the Claude check (see the four changes above):

- Migration `0003`: capture origin columns and `verified`, `api_tokens`, `rate_events`, `business_profiles.timezone`.
  `alembic check` shows no drift; a test migrates a database holding old rows and checks they stay valid.
- `contentbu/origin.py` (pure): URL/origin validation, `compute_verified`, `is_search_query`. `submit_capture` takes a
  `CaptureOrigin` and refuses an override off the manual channel inside the service.
- Unverified captures: claims carry `verified`; `NumberCoverageCheck` counts only verified claims and reports
  `unverified_numbers`; claims citing a search query are dropped ("a search query is a topic, not a source").
- Idea number guard for every capture (`services/idea_guard.py`): one retry naming the invented numbers, then a
  title from the capture's first line.
- Prompts get today's date in the business time zone, and the origin, trust and kind of each capture.
- MCP spike tool: description asks the model to look up and cite sources, stores the origin, and says plainly when it
  saved without sources.
- Property tests C1, C4, C9, C10 and C11 pass (fakes only). Backend suite: 417 passed.

Decisions made while building:

- `origin.py` is top level, not under `services/`: the repository imports it and `services/` imports the repository.
- A search-query capture is always unverified, even though the extension attaches the search URL as its link.
- The idea guard allows numbers from the capture text and from source link titles, not from URLs.
- `BusinessContext` was left as topics and audience only (a skeleton-core test pins that); the time zone is bound to
  the Nebius components at construction instead.

## Capture: tasks 3 to 7 (tokens, rate limits, log redaction, the full MCP tool)

Date: 2026-11-08.

- Tokens: `cbt_<id>_<secret>`, SHA-256 of the secret only, three labels (`mcp`, `extension`, `pwa`), CLI to issue, list
  and revoke. Writes and Nebius spending routes need a `pwa` token; reads stay open. 401, 403, 404 as designed, and a
  422 handler that never echoes the submitted value.
- Add a source to a capture (Requirement 11.5): the capture becomes verified and its draft and approved posts are
  re-checked, so a post blocked by an unverified number can be approved afterwards.
- Rate limit per token (30 captures and 30 generations per sliding hour, in the database, row-locked); edits count as
  generations; a 429 carries `Retry-After`.
- Log redaction (record factory plus filter plus our own access log) and the secret-hygiene property.
- MCP: the spike's shared token is gone. `/mcp/<token>` (or a bearer header on `/mcp`) with an `mcp` token, label scope,
  caps, rate limit, plain results. Spike settings removed.
- Properties C2, C3 and C8 added; C1, C4, C9, C10, C11 still pass. Backend suite: 479 passed.

Open: the manual Claude connector check against the real-token URL (task 7). The PWA does not send a token yet, so its
write actions answer 401 until task 8.
