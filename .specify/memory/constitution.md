<!--
Sync Impact Report
- Version change: 1.1.0 → 1.2.0
- Modified sections: Scope and Constraints (bundled, read-only Lovelace cards
  and a dashboard strategy are in scope; specified in specs/002-trek-cards)
- Templates: no changes needed
- Previous: 1.0.0 → 1.1.0, I. Stable, respectful use of TREK (allows two
  anonymous, read-only probes: `/api/health` and the version in
  `/api/auth/app-config`, best effort only)
- Previous: template → 1.0.0 (initial ratification)
- Principles: I. Stable, respectful use of TREK; II. Secure, least-privilege
  authentication; III. Honest Home Assistant behaviour; IV. Evidence before
  delivery; V. Reproducible, reviewable delivery
- Added sections: Scope and Constraints, Development Workflow, Governance
- Removed sections: none
- Deferred TODOs: none
-->
# Home Assistant TREK Constitution

## Core Principles

### I. Stable, respectful use of TREK

The integration MUST only use TREK interfaces documented as integration
contracts: the versioned public REST API (`/api/v1`), the MCP endpoint (`/mcp`)
and the OAuth 2.1 endpoints advertised in TREK's discovery metadata. Internal,
session-cookie endpoints (`/api/...` outside `/api/v1`) and HTML scraping MUST
NOT be used. Two anonymous, read-only exceptions are allowed: `GET /api/health`
to recognise a TREK server and `GET /api/auth/app-config` to read the server
version. The version check MUST be best effort: if that response changes or
disappears, setup continues. All entities of a config entry MUST share one data coordinator per
entry, so a refresh costs a bounded, documented number of requests that stays
well inside TREK's published limits (120 requests/minute on `/api/v1`, 300 on
`/mcp`). Failures MUST back off, and `429`/`Retry-After` MUST be honoured.

Rationale: TREK is self-hosted on modest hardware and v1 promises only additive
changes; relying on anything else breaks on upgrades.

### II. Secure, least-privilege authentication

Users MUST be able to authenticate with a TREK integration API key. OAuth 2.1
(authorization code with PKCE S256, refresh tokens) against TREK's own
authorization server MUST be offered, so identity providers configured in TREK,
such as Pocket ID, are used transparently through TREK's login. The integration
MUST request only read scopes, MUST store credentials solely in the config
entry, MUST redact tokens, secrets, personal data and URLs containing secrets
from logs and diagnostics, and MUST offer reauthentication when credentials
are rejected. TLS certificate verification MUST stay on by default; turning it
off is an explicit, per-entry choice.

Rationale: travel plans reveal when a home is empty; the integration must never
widen that exposure.

### III. Honest Home Assistant behaviour

Use asynchronous, supported Home Assistant interfaces only: config flows,
`runtime_data`, the shared aiohttp session, entity and device registries,
translations, diagnostics and repairs. Unknown, unavailable and "no trip" MUST
be distinct states. Large or personal payloads MUST NOT be stored in state
attributes that the recorder keeps; such attributes MUST be excluded from the
recorder. The Home Assistant integration quality scale (Gold, Platinum where
practical) guides engineering, but this custom integration MUST NOT claim an
official tier.

### IV. Evidence before delivery

Unit and integration tests MUST run offline using synthetic data shaped by
fixtures captured from a real, pinned TREK release. Every integration module
MUST exceed 95% line coverage and the config flow MUST reach 100%. Before a
change that touches the API client, authentication or entity behaviour is
delivered, the containerised end-to-end suite MUST pass against pinned TREK,
Pocket ID and Home Assistant images, covering token setup, OAuth setup through
Pocket ID, entity states and reauthentication. Typing (mypy strict), linting
and hassfest/HACS validation are release gates.

### V. Reproducible, reviewable delivery

Work follows GitHub Spec Kit artifacts: constitution, specification, plan,
tasks, implementation and convergence. Tools are pinned in `.mise.toml`,
Python dependencies in `uv.lock`, images by digest, and actions by commit SHA,
with Renovate keeping them current. Changes land through small,
Conventional-Commit pull requests with signed commits. Nothing is published,
released or installed on a live Home Assistant without the maintainer's
sign-off.

## Scope and Constraints

HACS-first custom integration (`custom_components/trek`), read-only towards
TREK. In scope: trip, itinerary, reservation, statistics, bucket list, budget,
packing and to-do data exposed as sensors, binary sensors, calendar and to-do
entities, documented dashboard examples, and bundled read-only Lovelace cards
with a dashboard strategy that read Home Assistant state only (never TREK
directly). The card bundle is committed build output, pinned and reproducible
like the rest. Out of scope for the first release: writing to TREK, and
realtime websocket subscriptions on internal endpoints. English copy is
required; Dutch is welcome. Examples use synthetic trips only.

## Development Workflow

Resolve the official Spec Kit templates, capture decisions and evidence in
`specs/`, write acceptance tests, implement, then converge against the recorded
intent. Fixtures are refreshed from the E2E environment, never from personal
data. Quality exemptions must explain the product or upstream constraint and
never hide a failing check. Maintenance changes update affected tests and docs
in the same pull request.

## Governance

This constitution governs all feature artifacts and supersedes ad-hoc practice.
Amendments need a rationale, an updated version and date, and a review of the
requirements and tests they affect. Removing or redefining a principle bumps
the major version, adding one bumps the minor version, and clarifications bump
the patch version. Reviewers MUST check credential handling and request-budget
evidence on every change that touches networking or authentication.

**Version**: 1.2.0 | **Ratified**: 2026-12-28 | **Last Amended**: 2026-12-28
