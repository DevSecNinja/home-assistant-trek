# Exposed contract: config flow, entry data and Python seams

Used by the offline tests, the end-to-end suite (which drives the flow through
Home Assistant's `/api/config/config_entries/flow` REST API) and the code.

## Steps

| Step                         | Kind                 | Fields / options                                                                                                                                     | Notes                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| ---------------------------- | -------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `user`                       | form                 | `url` (str), `verify_ssl` (bool, default true)                                                                                                       | URL normalised (scheme required, trailing slash stripped). Errors: `cannot_connect`, `not_trek`, `invalid_url`, `unknown`.                                                                                                                                                                                                                                                                                                                                                                                                         |
| `auth_method`                | menu                 | `oauth` (labelled recommended), `api_key`, `client_credentials`                                                                                      | Shown after `user`.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                |
| `api_key`                    | form                 | `api_key` (password selector)                                                                                                                        | Field optional: submitting it empty returns to `auth_method` (HA flows have no back button). Errors: `invalid_auth`, `missing_scope` (placeholder `scope`, required scopes only), `cannot_connect`. Abort `already_configured` on same URL + key. Missing optional scopes lead to `missing_scopes_api_key`.                                                                                                                                                                                                                        |
| `oauth`                      | external (HA OAuth2) | none                                                                                                                                                 | Discover metadata, register a public client via DCR for `OAUTH_SCOPES`, then HA's standard `auth` → `creation` steps. Granted scopes come from the token's `scope`. Aborts: `oauth_unavailable` (no DCR/metadata), `redirect_uri_rejected` (TREK refused the redirect URI, e.g. plain-HTTP LAN), `oauth_error`, `already_configured`, `missing_scope` (`trips:read` not granted). Missing optional scopes lead to `missing_scopes_oauth`.                                                                                          |
| `client_credentials`         | form                 | `client_id`, `client_secret` (password)                                                                                                              | Fields optional: both empty returns to `auth_method`; only one gives `credentials_incomplete`. Errors: `invalid_auth`, `missing_scope`, `cannot_connect`. Scopes the client may not use are dropped from the token request; missing optional scopes lead to `missing_scopes_client_credentials`.                                                                                                                                                                                                                                   |
| `missing_scopes_<auth_kind>` | menu                 | `scopes_continue`; OAuth: `scopes_sign_in`; API key and client credentials: `scopes_change_credentials`                                              | One step per credential type (`oauth`, `api_key`, `client_credentials`), as the scope names differ. Shown when optional scopes are missing, before the entry is created or updated (setup, reauth, reconfigure). Only placeholder: `scopes` (comma separated). Placeholders are not translated for the viewer, so each step's text explains what every optional scope is for. Continue creates or updates the entry with limited features; sign in again re-runs OAuth consent; change credentials returns to the credential form. |
| `reauth_confirm`             | form or OAuth        | API key: `api_key`; client credentials: `client_id`, `client_secret`; OAuth: confirm then re-run OAuth with the registered client                    | Abort `reauth_successful`; `wrong_account` if OAuth `sub` differs. Followed by the scope check.                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| `reauth_scopes_<auth_kind>`  | form or OAuth        | As `reauth_confirm`, but OAuth registers a new client (see below)                                                                                    | Shown instead of `reauth_confirm` when the reauth was started by the `missing_scopes` repair issue (reauth data `reauth_reason: missing_scopes`, `missing_scopes: [...]`). One step per credential type. Placeholders `title`, `scopes`; the text explains each optional scope.                                                                                                                                                                                                                                                    |
| `reconfigure`                | menu                 | `reconfigure_url`, `reconfigure_sign_in`                                                                                                             | Change the server address, or sign in again to pick other scopes.                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| `reconfigure_url`            | form                 | `url`, `verify_ssl`                                                                                                                                  | Validates with existing credentials. Abort `reconfigure_successful`; `wrong_account` for OAuth.                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| `reconfigure_sign_in`        | form or OAuth        | API key: `api_key`; client credentials: `client_id`, `client_secret`; OAuth: none, registers a new client and runs OAuth consent with it (see below) | Same path as reauth, then the scope check. Abort `reconfigure_successful`; `wrong_account` if the account differs.                                                                                                                                                                                                                                                                                                                                                                                                                 |
| options `init`               | form                 | `scan_interval` (int minutes, 5..120, default 15), `include_archived` (bool, default false)                                                          | Reloads the entry.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 |

Entry title: `TREK (<host>)`, or `TREK (<preferred_username>)` for OAuth
entries when known.

## Entry data (version 1)

| Key                   | API key   | OAuth                                    | Client credentials   |
| --------------------- | --------- | ---------------------------------------- | -------------------- |
| `url`                 | yes       | yes                                      | yes                  |
| `verify_ssl`          | yes       | yes                                      | yes                  |
| `auth_kind`           | `api_key` | `oauth`                                  | `client_credentials` |
| `api_key`             | yes       |                                          |                      |
| `auth_implementation` |           | `trek_<client_id>`                       |                      |
| `token`               |           | HA OAuth2 token dict                     |                      |
| `oauth_client_id`     |           | DCR client id                            | machine client id    |
| `oauth_client_secret` |           |                                          | yes                  |
| `oauth_client_scopes` |           | scopes the DCR client was registered for |                      |

Unique ID: none for API key entries (de-duplicated by URL + key); OAuth and
client credentials use `<url>#<sub>` (sub from `/oauth/userinfo`).

`oauth_client_scopes` is missing on entries created before it existed; they are
treated as registered for the scopes of that version. When `OAUTH_SCOPES`
grows beyond the registered scopes, signing in again (reauth or reconfigure)
registers a new DCR client for the new scopes and stores its `client_id`,
`auth_implementation` and `oauth_client_scopes`; if that registration fails the
old client is used.

Signing in again on the user's request (`reconfigure_sign_in`,
`reauth_scopes_oauth` from the repair issue, and **Sign in again** in the
`missing_scopes_oauth` menu during reauth or reconfigure) always registers a
new DCR client, because TREK skips the consent page for a client that already
holds consent for the requested scopes (research R12). If discovery or
registration fails the flow aborts (`oauth_error`, `oauth_unavailable`,
`redirect_uri_rejected`) and the entry is unchanged. The entry only changes
after the new sign-in succeeds for the same account: then it stores the new
`oauth_client_id`, `auth_implementation`, `oauth_client_scopes` and token,
reloads, and revokes the old refresh token (best effort) at the revocation
endpoint rebased onto the configured URL, so TREK ends the old session. A
token the flow obtained but does not store (wrong account, a failed check,
**Sign in again** in the menu, or the flow being cancelled) is revoked too.
Automatic reauth after TREK rejected the credentials (`reauth_confirm`) keeps
the registered client.

## Scope check

[`scopes.py`](../../../custom_components/trek/scopes.py) is the single map from
scopes to features and entity keys. Required scopes (`trips:read`; API keys:
`trips`, `stats`) keep their hard `missing_scope` error. Optional scopes the
credentials lack are listed in the `missing_scopes_<auth_kind>` menu before an entry is
created or updated, and at runtime in a repair issue (see
[ha-entities](ha-entities.md#repair-issue)). Granted scopes come from the
token's `scope` for OAuth (also after a refresh) and machine clients, and from
a probe of `/api/v1` for API keys (see [trek-rest-v1](trek-rest-v1.md)).

## Python seams

- `custom_components.trek.async_create_client(hass, entry) -> TrekClient` is
  imported into `__init__.py` from `client.py`; offline tests patch
  `custom_components.trek.async_create_client`.
- `entry.runtime_data` is `TrekRuntimeData(client, coordinator, account)`.
- `TrekCoordinator(hass, entry, client)` is a
  `DataUpdateCoordinator[TrekSnapshot]`.
- Platforms: `binary_sensor`, `calendar`, `sensor`, `todo`.
