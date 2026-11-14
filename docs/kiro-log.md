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

Manual check with a real Claude custom connector: pending (see "Manual check: Claude custom connector" in
`skeleton/backend/README.md`). Results to record here:

- What Claude showed when adding the connector:
- Whether it asked permission before calling the tool:
- Whether it sent source links (how many):
- How the tool result read:
- Errors or surprises:
