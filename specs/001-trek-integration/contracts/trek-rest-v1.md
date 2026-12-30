# Consumed contract: TREK public REST API v1

Used with API keys only. Captured from TREK 5.3.1; payload examples live in
`tests/fixtures/trek/api_v1_*.json` and `error_*.json`, and the behaviour is
described in [`tests/e2e/README.md`](../../../tests/e2e/README.md#rest-api-apiv1).

| Call                                                         | Purpose                                      | Scope                                                                          |
| ------------------------------------------------------------ | -------------------------------------------- | ------------------------------------------------------------------------------ |
| `GET /api/health`                                            | reachability, "is TREK" check (JSON)         | none                                                                           |
| `GET /api/v1/trips`                                          | trip list                                    | `trips`                                                                        |
| `GET /api/v1/trips/{id}`                                     | itinerary, unplanned places, bookings, stays | `trips` (+ `days`, `places`, `reservations`, `accommodations` for full detail) |
| `GET /api/v1/stats`                                          | lifetime statistics                          | `stats`                                                                        |
| `GET /api/v1/bucket-list`                                    | bucket list                                  | `bucket-list` (optional; entity skipped on 403)                                |
| `GET /api/v1/trips/{id}?include=reservations,accommodations` | scope probe at validation                    | 403 names the first missing section scope                                      |

TREK exposes no endpoint that lists an API key's scopes. At validation the
integration probes the optional ones: it asks for a trip (the first listed,
or an ID no account has) with the optional sections named in `?include=`.
TREK checks named sections before it looks the trip up and refuses the first
missing one with 403 `API_SCOPE_FORBIDDEN`; that section is dropped and the
request repeated, so a 200 or 404 means the rest are allowed. Then
`/bucket-list` is tried. Any later 403 at a refresh adds its
`required_scope` to the refused scopes too. This costs two to four extra
requests per validation.

Headers: `Authorization: Bearer trek_…`, `Accept: application/json`,
`User-Agent: HomeAssistant-TREK`.

Error mapping: 401 → `TrekAuthError`; 403 `API_SCOPE_FORBIDDEN` →
`TrekPermissionError(required_scope)`; 404 → `TrekResponseError`; 429 →
`TrekRateLimitError`; 5xx / network / timeout → `TrekConnectionError`;
non-JSON body → `TrekNotTrekError`.
