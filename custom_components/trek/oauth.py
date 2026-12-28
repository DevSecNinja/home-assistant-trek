"""Home Assistant side of TREK OAuth: PKCE implementation and token sources."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import replace
from typing import Any, cast, override

from aiohttp import ClientError, ClientResponseError, ClientSession, ContentTypeError
from homeassistant.const import CONF_URL, CONF_VERIFY_SSL
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import (
    OAuth2TokenRequestConnectionError,
    OAuth2TokenRequestError,
    OAuth2TokenRequestReauthError,
    OAuth2TokenRequestTransientError,
)
from homeassistant.helpers import config_entry_oauth2_flow
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util.hass_dict import HassKey
from yarl import URL

from .api import TrekAuthError, TrekConnectionError, TrekPermissionError
from .api.oauth import OAuthMetadata, async_client_credentials_token
from .const import CONF_OAUTH_CLIENT_ID, DOMAIN
from .scopes import oauth_scopes, parse_scope

_LOGGER = logging.getLogger(__name__)

# Re-request a client credentials token this long before it expires.
TOKEN_EXPIRY_MARGIN = 60.0

type TokenProvider = Callable[[], Awaitable[str]]

REFRESH_LOCKS: HassKey[dict[str, asyncio.Lock]] = HassKey(f"{DOMAIN}_refresh_locks")


def authorize_url_for(url: str) -> str:
    """Return TREK's authorization endpoint for a server URL."""
    return f"{url}/oauth/authorize"


def token_url_for(url: str) -> str:
    """Return TREK's token endpoint for a server URL."""
    return f"{url}/oauth/token"


def revocation_url_for(url: str) -> str:
    """Return TREK's token revocation endpoint for a server URL."""
    return f"{url}/oauth/revoke"


def rebase_endpoint(endpoint: str | None, issuer: str, url: str) -> str | None:
    """Move a discovered endpoint onto the configured TREK address.

    TREK advertises endpoints under its public ``APP_URL``, which Home
    Assistant may not be able to reach (for example on a LAN that uses the
    server's IP address). Server-to-server calls therefore keep only the part
    of the endpoint below the issuer and send it to ``url``.
    """
    if endpoint is None:
        return None
    issuer = issuer.rstrip("/")
    if issuer and endpoint.startswith(f"{issuer}/"):
        return f"{url}{endpoint[len(issuer) :]}"
    target = URL(endpoint)
    path = target.raw_path_qs if target.is_absolute() else endpoint
    return f"{URL(url).origin()}{path}"


def server_metadata(metadata: OAuthMetadata, url: str) -> OAuthMetadata:
    """Return ``metadata`` with every server-to-server endpoint on ``url``.

    Only ``authorization_endpoint`` is opened by the user's browser, so it is
    the one endpoint kept as advertised.
    """
    return replace(
        metadata,
        token_endpoint=rebase_endpoint(metadata.token_endpoint, metadata.issuer, url)
        or token_url_for(url),
        registration_endpoint=rebase_endpoint(
            metadata.registration_endpoint, metadata.issuer, url
        ),
        revocation_endpoint=rebase_endpoint(
            metadata.revocation_endpoint, metadata.issuer, url
        ),
        userinfo_endpoint=rebase_endpoint(
            metadata.userinfo_endpoint, metadata.issuer, url
        ),
    )


def implementation_domain(client_id: str) -> str:
    """Return the OAuth implementation domain for a registered client."""
    return f"{DOMAIN}_{client_id}"


class TrekOAuth2Implementation(
    config_entry_oauth2_flow.LocalOAuth2ImplementationWithPkce
):
    """PKCE implementation for a public client registered through DCR.

    TREK accepts token requests from public clients without a client secret,
    so only the client ID and the PKCE verifier are sent.
    """

    def __init__(
        self,
        hass: HomeAssistant,
        client_id: str,
        authorize_url: str,
        token_url: str,
        *,
        verify_ssl: bool = True,
    ) -> None:
        """Initialise the implementation for one registered client."""
        super().__init__(
            hass,
            implementation_domain(client_id),
            client_id,
            authorize_url,
            token_url,
        )
        self._verify_ssl = verify_ssl

    @property
    @override
    def name(self) -> str:
        """Return the name shown when picking an implementation."""
        return "TREK"

    @property
    @override
    def extra_authorize_data(self) -> dict[str, Any]:
        """Request the read-only scopes on top of the PKCE parameters."""
        return {"scope": " ".join(oauth_scopes()), **super().extra_authorize_data}

    @override
    async def _token_request(self, data: dict[str, Any]) -> dict[str, Any]:
        """Send a token request using the entry's TLS verification setting."""
        session = async_get_clientsession(self.hass, self._verify_ssl)
        data["client_id"] = self.client_id
        try:
            resp = await session.post(self.token_url, data=data)
            if resp.status >= 400:
                _LOGGER.debug(
                    "Token request for %s failed (%s): %s",
                    self.domain,
                    resp.status,
                    _error_code(await resp.text()),
                )
            resp.raise_for_status()
            return cast(dict[str, Any], await resp.json())
        except ContentTypeError as err:
            # A success response that is not JSON, such as a proxy's login
            # page, says nothing about the credentials.
            raise OAuth2TokenRequestConnectionError(domain=self.domain) from err
        except ClientResponseError as err:
            kwargs: dict[str, Any] = {
                "request_info": err.request_info,
                "history": err.history,
                "status": err.status,
                "message": err.message,
                "headers": err.headers,
                "domain": self.domain,
            }
            if err.status == 429 or err.status >= 500:
                raise OAuth2TokenRequestTransientError(**kwargs) from err
            raise OAuth2TokenRequestReauthError(**kwargs) from err
        except (ClientError, ValueError) as err:
            raise OAuth2TokenRequestConnectionError(domain=self.domain) from err


def _error_code(body: str) -> str:
    """Return the OAuth error code of a response body, never the full body."""
    try:
        return str(json.loads(body).get("error", "unknown error"))
    except ValueError, AttributeError:
        return "unknown error"


def async_register_entry_implementation(
    hass: HomeAssistant, data: Mapping[str, Any]
) -> TrekOAuth2Implementation:
    """Register the implementation described by config entry data.

    The implementation is rebuilt from the stored client ID and URL, so OAuth
    entries keep working after a restart without repeating registration.
    """
    url: str = data[CONF_URL]
    implementation = TrekOAuth2Implementation(
        hass,
        data[CONF_OAUTH_CLIENT_ID],
        authorize_url_for(url),
        token_url_for(url),
        verify_ssl=data.get(CONF_VERIFY_SSL, True),
    )
    config_entry_oauth2_flow.async_register_implementation(hass, DOMAIN, implementation)
    return implementation


def entry_refresh_lock(hass: HomeAssistant, entry_id: str) -> asyncio.Lock:
    """Return the lock that serialises token refreshes of one config entry."""
    return hass.data.setdefault(REFRESH_LOCKS, {}).setdefault(entry_id, asyncio.Lock())


def oauth_session_token_provider(
    session: config_entry_oauth2_flow.OAuth2Session,
) -> TokenProvider:
    """Return a token provider backed by an entry's OAuth2 session.

    ``OAuth2Session`` writes the rotated token to the config entry, but its
    lock only covers that one session. Every session of an entry therefore
    refreshes under the entry's lock, so a second session (for example while
    reconfiguring the address) reads the new token instead of reusing the old
    refresh token. That matters because TREK revokes the whole token family
    when an old refresh token is reused after 30 seconds.
    """
    lock = entry_refresh_lock(session.hass, session.config_entry.entry_id)

    async def _async_get_token() -> str:
        try:
            async with lock:
                await session.async_ensure_token_valid()
        except OAuth2TokenRequestReauthError as err:
            raise TrekAuthError("OAuth refresh token rejected") from err
        except (OAuth2TokenRequestError, ClientError, TimeoutError) as err:
            raise TrekConnectionError("Could not refresh the OAuth token") from err
        return cast(str, session.token["access_token"])

    return _async_get_token


class ClientCredentialsTokenSource:
    """Fetch and cache tokens for a TREK machine client.

    The ``client_credentials`` grant has no refresh token; a new access token
    is requested when the cached one is within a minute of expiring.

    TREK refuses the whole request when one requested scope is not allowed
    for the client, so the refused scopes are dropped and the request is
    repeated once. The narrowed scopes are kept for later requests.
    """

    def __init__(
        self,
        session: ClientSession,
        token_url: str,
        client_id: str,
        client_secret: str,
        scopes: tuple[str, ...] | None = None,
    ) -> None:
        """Initialise the token source; ``scopes`` default to the OAuth ones."""
        self._session = session
        self._token_url = token_url
        self._client_id = client_id
        self._client_secret = client_secret
        self._scopes = scopes if scopes is not None else oauth_scopes()
        self._granted: frozenset[str] | None = None
        self._lock = asyncio.Lock()
        self._access_token: str | None = None
        self._expires_at = 0.0

    @property
    def granted_scopes(self) -> frozenset[str] | None:
        """Scopes of the last token, or ``None`` before the first one."""
        return self._granted

    async def _async_request_token(self) -> dict[str, Any]:
        try:
            return await self._async_token(self._scopes)
        except TrekPermissionError as err:
            narrowed = tuple(s for s in self._scopes if s not in err.missing_scopes)
            if not err.missing_scopes or not narrowed:
                raise
            _LOGGER.debug("Machine client may not use: %s", err.missing_scopes)
            token = await self._async_token(narrowed)
            self._scopes = narrowed
            return token

    async def _async_token(self, scopes: tuple[str, ...]) -> dict[str, Any]:
        return await async_client_credentials_token(
            self._session,
            self._token_url,
            self._client_id,
            self._client_secret,
            scopes,
        )

    async def async_get_token(self) -> str:
        """Return a valid access token, fetching a new one when needed."""
        async with self._lock:
            if (
                self._access_token is not None
                and self._expires_at - TOKEN_EXPIRY_MARGIN > time.time()
            ):
                return self._access_token
            token = await self._async_request_token()
            try:
                access_token = str(token["access_token"])
                expires_in = float(token.get("expires_in", 3600))
            except (KeyError, TypeError, ValueError) as err:
                raise TrekConnectionError("Invalid token response") from err
            self._access_token = access_token
            self._expires_at = time.time() + expires_in
            granted = parse_scope(token.get("scope"))
            self._granted = granted if granted is not None else frozenset(self._scopes)
            return access_token
