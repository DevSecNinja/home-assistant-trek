# Consumed contract: TREK OAuth 2.1 server and MCP endpoint

Used with OAuth (browser or machine client). Payload examples:
`tests/fixtures/trek/oauth_*.json`, `mcp_*.json`. Behaviour:
[`tests/e2e/README.md`](../../../tests/e2e/README.md#oauth-21-authorization-server).

## OAuth

| Step                    | Request                                                                                                                                            |
| ----------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------- |
| Discovery               | `GET /.well-known/oauth-authorization-server` → `authorization_endpoint`, `token_endpoint`, `registration_endpoint`, `revocation_endpoint`         |
| Register (browser flow) | `POST /oauth/register` JSON `{client_name, redirect_uris:[<HA redirect>], token_endpoint_auth_method:"none", scope:<read scopes>}` → `client_id`   |
| Authorize               | `GET /oauth/authorize?response_type=code&client_id&redirect_uri&scope&state&code_challenge&code_challenge_method=S256`                             |
| Token                   | `POST /oauth/token` form: `authorization_code` + `code_verifier`; `refresh_token` (rotates!); `client_credentials` + `client_id` + `client_secret` |
| Identity                | `GET /oauth/userinfo` → `sub`, `preferred_username`, `email`                                                                                       |

Read scopes requested: see `OAUTH_SCOPES` in `custom_components/trek/const.py`.
`invalid_grant`/`invalid_client` → `TrekAuthError` → reauth.

Granted scopes: TREK's consent page lets the user untick requested scopes and
then issues a token for the ticked ones only; the token response's `scope`
lists them (also on refresh). A DCR client's allowed scopes are fixed at
registration, so a scope added to `OAUTH_SCOPES` later needs a new client.
Consent is stored per client and user and only grows, so a client that already
holds consent for the requested scopes is not shown the consent page again
(research R12). `POST /oauth/revoke` (form `token`, `client_id`) revokes a
token pair and that client's MCP sessions. For
`client_credentials`, TREK refuses the whole request with `invalid_scope`
("Scopes not allowed for this client: a, b") when one scope is not allowed;
the integration drops those scopes and asks again once.

## MCP (streamable HTTP, `POST /mcp`)

- Headers: `Authorization: Bearer trekoa_…`,
  `Accept: application/json, text/event-stream`, `Content-Type:
  application/json`, `Mcp-Session-Id` after initialize,
  `MCP-Protocol-Version: 2025-06-18`.
- Sequence: `initialize` → notification `notifications/initialized` →
  `tools/call {name, arguments}`. Responses are SSE with one `message` event.
- Tool results: JSON string in `result.content[0].text`; `isError: true` →
  `TrekFeatureUnavailableError` when the text says the tool is not found,
  `TrekResponseError` otherwise.
- 404 `Session not found` → re-initialise once and retry. 401 →
  `TrekAuthError`. 403 (MCP add-on disabled) → `TrekFeatureUnavailableError`.

| Tool                            | Arguments            | Used for                                                                              |
| ------------------------------- | -------------------- | ------------------------------------------------------------------------------------- |
| `list_trips`                    | `{include_archived}` | trips                                                                                 |
| `get_trip_summary`              | `{tripId}`           | detail (with place, stay and booking endpoint coordinates) + budget + packing + todos |
| `get_atlas_stats`               | `{}`                 | statistics                                                                            |
| `list_bucket_list`              | `{}`                 | bucket list                                                                           |
| `get_unread_notification_count` | `{}`                 | notifications                                                                         |
