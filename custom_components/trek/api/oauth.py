"""TREK OAuth 2.1 helpers (discovery, registration, machine tokens, identity).

Pure aiohttp so the config flow and the clients can share it without Home
Assistant imports.
"""

from __future__ import annotations

import time
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

import aiohttp

from ._parse import (
    RawResponse,
    as_object,
    async_request,
    opt_float,
    opt_str,
    raise_for_transient,
    req_str,
)
from .errors import (
    TrekAuthError,
    TrekError,
    TrekFeatureUnavailableError,
    TrekNotTrekError,
    TrekPermissionError,
    TrekResponseError,
)
from .models import TrekAccount

TIMEOUT = 30.0

_AUTH_ERRORS = frozenset({"invalid_client", "invalid_grant", "unauthorized_client"})
_REDIRECT_ERRORS = frozenset({"invalid_client_metadata", "invalid_redirect_uri"})


class OAuthRedirectRejectedError(TrekError):
    """Dynamic client registration rejected the redirect URI or metadata.

    TREK only accepts HTTPS, loopback HTTP or private-scheme redirect URIs.
    """


@dataclass(frozen=True, slots=True)
class OAuthMetadata:
    """The parts of the authorization server metadata the integration uses."""

    issuer: str
    authorization_endpoint: str
    token_endpoint: str
    registration_endpoint: str | None = None
    revocation_endpoint: str | None = None
    userinfo_endpoint: str | None = None
    scopes_supported: tuple[str, ...] = ()


async def async_discover(session: aiohttp.ClientSession, url: str) -> OAuthMetadata:
    """Read ``/.well-known/oauth-authorization-server``.

    Raises ``TrekNotTrekError`` for a non-JSON answer and
    ``TrekFeatureUnavailableError`` when the server has no OAuth metadata.
    """
    resp = await async_request(
        session,
        "GET",
        f"{url.rstrip('/')}/.well-known/oauth-authorization-server",
        headers={"Accept": "application/json"},
        request_timeout=TIMEOUT,
    )
    raise_for_transient(resp)
    body = resp.json()
    if resp.status >= 400:
        raise TrekFeatureUnavailableError(f"oauth: HTTP {resp.status}")
    data = as_object(body, "OAuth metadata")
    scopes = data.get("scopes_supported")
    if not isinstance(scopes, list):
        scopes = []
    return OAuthMetadata(
        issuer=req_str(data, "issuer"),
        authorization_endpoint=req_str(data, "authorization_endpoint"),
        token_endpoint=req_str(data, "token_endpoint"),
        registration_endpoint=opt_str(data.get("registration_endpoint")),
        revocation_endpoint=opt_str(data.get("revocation_endpoint")),
        userinfo_endpoint=opt_str(data.get("userinfo_endpoint")),
        scopes_supported=tuple(s for s in scopes if isinstance(s, str)),
    )


async def async_register_client(
    session: aiohttp.ClientSession,
    metadata: OAuthMetadata,
    *,
    redirect_uri: str,
    scopes: Iterable[str],
    client_name: str = "Home Assistant",
) -> str:
    """Register a public PKCE client and return its ``client_id``."""
    if metadata.registration_endpoint is None:
        raise TrekFeatureUnavailableError("oauth: dynamic client registration")
    resp = await async_request(
        session,
        "POST",
        metadata.registration_endpoint,
        headers={"Accept": "application/json"},
        json_body={
            "client_name": client_name,
            "redirect_uris": [redirect_uri],
            "token_endpoint_auth_method": "none",
            "grant_types": ["authorization_code", "refresh_token"],
            "response_types": ["code"],
            "scope": " ".join(scopes),
        },
        request_timeout=TIMEOUT,
    )
    raise_for_transient(resp)
    if resp.status >= 400:
        error, description = _oauth_error(resp)
        if error in _REDIRECT_ERRORS:
            raise OAuthRedirectRejectedError(description or error)
        if resp.status in (403, 404):
            raise TrekFeatureUnavailableError(
                f"oauth: dynamic client registration (HTTP {resp.status})"
            )
        raise TrekResponseError(f"Client registration failed: {description or error}")
    return req_str(as_object(resp.json(), "registration"), "client_id")


async def async_client_credentials_token(
    session: aiohttp.ClientSession,
    metadata_or_token_url: OAuthMetadata | str,
    client_id: str,
    client_secret: str,
    scopes: Iterable[str] = (),
) -> dict[str, Any]:
    """Get a machine token with the ``client_credentials`` grant.

    Returns the token response with ``expires_at`` (epoch seconds) added when
    ``expires_in`` is present. There is no refresh token. Requesting a scope
    the client may not use raises ``TrekPermissionError`` naming those scopes.
    """
    scopes = tuple(scopes)
    token_url = (
        metadata_or_token_url.token_endpoint
        if isinstance(metadata_or_token_url, OAuthMetadata)
        else metadata_or_token_url
    )
    form = {
        "grant_type": "client_credentials",
        "client_id": client_id,
        "client_secret": client_secret,
    }
    if scope := " ".join(scopes):
        form["scope"] = scope
    resp = await async_request(
        session,
        "POST",
        token_url,
        headers={"Accept": "application/json"},
        form=form,
        request_timeout=TIMEOUT,
    )
    raise_for_transient(resp)
    if resp.status >= 400:
        error, description = _oauth_error(resp)
        message = description or error or f"HTTP {resp.status}"
        if resp.status == 401 or error in _AUTH_ERRORS:
            raise TrekAuthError(message)
        if error == "invalid_scope":
            raise TrekPermissionError(message, _refused_scopes(description, scopes))
        raise TrekResponseError(f"Token request failed: {message}")
    token = as_object(resp.json(), "token")
    req_str(token, "access_token")
    if (expires_in := opt_float(token.get("expires_in"))) is not None:
        token["expires_at"] = time.time() + expires_in
    return token


async def async_revoke_token(
    session: aiohttp.ClientSession,
    revocation_url: str,
    client_id: str,
    token: str,
) -> None:
    """Revoke an access or refresh token (RFC 7009).

    TREK requires ``client_id`` and revokes the token pair the token belongs
    to. It answers 200 for unknown tokens, so only real failures raise.
    """
    resp = await async_request(
        session,
        "POST",
        revocation_url,
        headers={"Accept": "application/json"},
        form={"token": token, "client_id": client_id},
        request_timeout=TIMEOUT,
    )
    raise_for_transient(resp)
    if resp.status >= 400:
        error, description = _oauth_error(resp)
        raise TrekResponseError(
            f"Token revocation failed: {description or error or resp.status}"
        )


def _refused_scopes(
    description: str | None, requested: tuple[str, ...]
) -> tuple[str, ...]:
    """Return the requested scopes TREK named in an ``invalid_scope`` error.

    TREK answers ``Scopes not allowed for this client: a, b``.
    """
    _, sep, listed = (description or "").partition(": ")
    if not sep:
        return ()
    named = {part.strip() for part in listed.split(",")}
    return tuple(scope for scope in requested if scope in named)


async def async_fetch_userinfo(
    session: aiohttp.ClientSession,
    url: str,
    access_token: str,
    *,
    request_timeout: float = TIMEOUT,
) -> TrekAccount:
    """Identify the account behind an OAuth access token.

    ``url`` is the TREK base URL; ``/oauth/userinfo`` is appended.
    """
    resp = await async_request(
        session,
        "GET",
        f"{url.rstrip('/')}/oauth/userinfo",
        headers={
            "Authorization": f"Bearer {access_token}",
            "Accept": "application/json",
        },
        request_timeout=request_timeout,
    )
    raise_for_transient(resp)
    if resp.status == 401:
        raise TrekAuthError(_oauth_error(resp)[1] or "Access token rejected")
    if resp.status == 403:
        raise TrekPermissionError("Access token may not read /oauth/userinfo")
    if resp.status >= 400:
        if not resp.is_json:
            raise TrekNotTrekError(f"/oauth/userinfo returned HTTP {resp.status}")
        raise TrekResponseError(f"/oauth/userinfo returned HTTP {resp.status}")
    data = as_object(resp.json(), "userinfo")
    sub = data.get("sub")
    if not isinstance(sub, str | int) or isinstance(sub, bool) or sub == "":
        raise TrekResponseError("userinfo has no subject")
    return TrekAccount(
        unique_id=str(sub),
        username=opt_str(data.get("preferred_username")),
        email=opt_str(data.get("email")),
    )


def _oauth_error(resp: RawResponse) -> tuple[str | None, str | None]:
    return resp.error_field(), resp.error_field("error_description")
