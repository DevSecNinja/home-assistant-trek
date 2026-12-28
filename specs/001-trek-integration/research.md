# Research: TREK integration for Home Assistant

Evidence comes from static reading of `liketrek/trek` v5.3.1 and from probing
a live TREK 5.3.1 + Pocket ID v3.5.0 stack. The raw findings and captured
payloads are in [`tests/e2e/README.md`](../../tests/e2e/README.md#findings-trek-531)
and `tests/fixtures/trek/`.

## R1. Which TREK interface to read

- **Decision**: API keys use `/api/v1`; OAuth credentials use `/mcp`. Both map
  into one domain model (`custom_components/trek/api/models.py`).
- **Rationale**: `/api/v1` is TREK's only versioned, additive-only REST
  contract, but it rejects OAuth tokens and lacks budget, packing, to-dos and
  notifications. `/mcp` accepts OAuth tokens and offers all of it, including
  `get_trip_summary` (one call per trip).
- **Alternatives**: internal `/api/*` session endpoints (unstable, cookie
  auth, violates Principle I); ICS feeds (no stats, no extras, secret URLs).

## R2. OAuth client registration

- **Decision**: register a public client (`token_endpoint_auth_method: none`)
  through dynamic client registration during the config flow, store its
  `client_id` in the entry, and use `LocalOAuth2ImplementationWithPkce`.
- **Rationale**: DCR is open and accepts both
  `https://my.home-assistant.io/redirect/oauth` and loopback redirects, so users
  never copy secrets (SC-002). Public client + PKCE avoids storing a client
  secret.
- **Alternatives**: `application_credentials` (manual client creation per
  instance); confidential DCR client (extra secret to protect, no benefit).
- **Limitation**: TREK rejects plain-HTTP LAN redirect URIs. Instances without
  the `my` integration must reach Home Assistant over HTTPS or loopback for
  the browser flow; client credentials remain available otherwise.

## R3. Refresh-token rotation

- **Decision**: one `OAuth2Session` per entry; every token use goes through a
  per-entry `asyncio.Lock`, and the rotated token is written to the entry
  before the lock is released.
- **Rationale**: TREK rotates refresh tokens and revokes the whole family when
  an old one is reused after 30 seconds.

## R4. Unattended machine access

- **Decision**: offer an OAuth "machine client" path (client ID + secret
  created in TREK's UI, `client_credentials` grant). Re-request a token when it
  is within 60 s of expiry; there is no refresh token.

## R5. Pocket ID

- **Decision**: no direct Pocket ID integration. TREK delegates its login to
  Pocket ID (OIDC), so the OAuth flow above covers it transparently.
- **Rationale**: TREK does not accept IdP tokens on its APIs. The E2E suite
  proves the path by configuring TREK with Pocket ID and completing the HA
  OAuth flow through it.

## R6. MCP transport

- **Decision**: a small typed client: `initialize` →
  `notifications/initialized` → `tools/call`, `Accept: application/json,
  text/event-stream`, parse the single SSE `message` event, keep the
  `Mcp-Session-Id`, re-initialise once on 404, protocol `2025-06-18`.
- **Alternatives**: the `mcp` PyPI SDK (heavy dependency tree for six calls).

## R7. Account identity and duplicates

- **Decision**: OAuth entries use `"<origin>#<sub>"` from `/oauth/userinfo` as
  unique ID. API-key entries are de-duplicated on (URL, key) with
  `_async_abort_entries_match`, because `/api/v1` has no identity endpoint and
  keys are opaque.

## R8. Server detection and version

- **Decision**: `GET /api/health` must return JSON; any `/api/v1` response that
  is not `application/json` is treated as "not a TREK server" (unknown v1
  paths return the SPA HTML with 200). TREK 5.3.1 is the documented minimum.
  TREK has no versioned version endpoint; the anonymous
  `GET /api/auth/app-config` includes `version`. Setup reads it best effort
  and rejects only a parsable version below the minimum (constitution 1.1.0).
- **Endpoint origin**: TREK builds its discovery metadata from `APP_URL`,
  which may be a public name Home Assistant cannot reach. Only the browser
  redirect uses the advertised `authorization_endpoint`; every
  server-to-server call (registration, token, userinfo) uses the configured
  address.

## R9. Request budget

- **Decision**: default refresh every 15 minutes. API key: `trips` + up to two
  `trips/{id}` + `stats` + `bucket-list` = at most 5 requests. OAuth: one MCP
  session reused across refreshes; `list_trips`, up to two `get_trip_summary`,
  `get_atlas_stats`, `list_bucket_list`, `get_unread_notification_count` = at
  most 6 tool calls. Neither path sends `Retry-After`; on 429 back off to
  the next interval and double it up to 1 hour.

## R10. Time handling

- **Decision**: TREK sends naive local dates/times (`2026-12-26T07:05`). The
  API layer returns naive values; the coordinator attaches the Home Assistant
  time zone. Documented for users.

## R11. Missing scopes

- **Problem**: TREK's consent page lets the user untick requested scopes and
  issues a token for the ticked ones only. API keys and machine clients can
  hold any subset too. Without a check, entities fed by a missing scope show
  `unknown`, which reads as "no data".
- **Decision**: one map from scope to feature to entity keys
  (`scopes.py`). Granted scopes come from the token's `scope` (OAuth, read
  again after each refresh; client credentials). TREK has no endpoint that
  lists an API key's scopes, so the key is probed at validation with
  `trips/{id}?include=reservations,accommodations` (TREK checks named
  sections before the trip lookup and its 403 names the first missing scope)
  and `bucket-list`, and every later 403 `required_scope` is remembered.
  Missing optional scopes are shown in a config flow menu before the entry is
  created or updated, and as a fixable repair issue at runtime whose fix
  starts reauth. Entities fed only by a missing scope are not created.
- **Future scopes**: requested OAuth scopes are read from `OAUTH_SCOPES` at
  runtime, so a scope added later is reported as missing on existing entries.
  A DCR client's allowed scopes are fixed at registration, so signing in again
  registers a new client when `OAUTH_SCOPES` exceeds the stored
  `oauth_client_scopes`. TREK keeps the old client; it has no way for a public
  client to delete itself.
- **Alternatives**: treat any missing scope as an error (blocks users who
  deliberately share less); only log it (the original problem); a
  `binary_sensor` per scope (noise for a configuration problem).

## R12. Signing in again shows TREK's consent page

- **Problem**: **Reconfigure > Sign in again** opened TREK and finished at
  once, without the consent page, so the user could not pick other scopes.
- **Cause** (TREK v5.3.1, `server/src/nest/oauth/oauth.service.ts`): consent
  is stored per client and user. The authorize check sets
  `consentRequired = !existingConsent || !isConsentSufficient(existing,
  requested)`; `saveConsent` only adds scopes to the stored consent, never
  removes them; there is no `prompt=consent`. The public `POST /oauth/revoke`
  (`revokeToken`) revokes a token and the client's MCP sessions but keeps the
  consent; only revoking a session in TREK's settings
  (`revokeTokenAndConsent`) withdraws it.
- **Decision**: signing in again on the user's request registers a new public
  DCR client, which has no consent, so TREK shows the consent page with
  selectable scopes. The entry keeps its old client and token until the new
  sign-in succeeds for the same account; then it switches to the new client,
  reloads and revokes the old refresh token. Tokens the flow does not keep are
  revoked as well. Automatic reauth after rejected credentials keeps the
  registered client: TREK has already ended that session, and the user did not
  ask to change scopes.
- **Trade-off**: every sign-in on request leaves a client row in TREK (with
  the old client's consent). A public client cannot delete itself, and TREK
  caps anonymous clients at 500 for the whole server.
- **Alternatives**: `prompt=consent` (not supported); revoking the old token
  first (does not remove consent through `/oauth/revoke`, and would break the
  entry if the user then cancels).
