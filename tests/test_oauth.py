"""Tests for the Home Assistant side of TREK OAuth."""

from __future__ import annotations

import asyncio
import time
from http import HTTPStatus
from typing import Any
from unittest.mock import Mock, patch

import pytest
from aiohttp import ClientError, ContentTypeError
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import (
    OAuth2TokenRequestConnectionError,
    OAuth2TokenRequestReauthError,
    OAuth2TokenRequestTransientError,
)
from homeassistant.helpers import config_entry_oauth2_flow
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMocker,
    AiohttpClientMockResponse,
)

from custom_components.trek.api import (
    AuthKind,
    TrekAuthError,
    TrekConnectionError,
    TrekPermissionError,
)
from custom_components.trek.api.oauth import OAuthMetadata
from custom_components.trek.const import OAUTH_SCOPES
from custom_components.trek.oauth import (
    ClientCredentialsTokenSource,
    TrekOAuth2Implementation,
    async_register_entry_implementation,
    oauth_session_token_provider,
    rebase_endpoint,
    server_metadata,
)

from .common import URL, token_data

TOKEN_URL = f"{URL}/oauth/token"
NEW_URL = "https://travel.example.org"
NEW_TOKEN = {
    "access_token": "trekoa_new",
    "refresh_token": "trekrf_new",
    "token_type": "Bearer",
    "expires_in": 3600,
}


@pytest.fixture
def implementation(hass: HomeAssistant) -> TrekOAuth2Implementation:
    """A TREK implementation for a registered public client."""
    return TrekOAuth2Implementation(
        hass, "dcr-client-id", f"{URL}/oauth/authorize", TOKEN_URL
    )


async def test_implementation_properties(
    implementation: TrekOAuth2Implementation,
) -> None:
    """The implementation is named TREK and asks for the read scopes."""
    assert implementation.name == "TREK"
    assert implementation.domain == "trek_dcr-client-id"
    data = implementation.extra_authorize_data
    assert data["scope"] == " ".join(OAUTH_SCOPES)
    assert data["code_challenge_method"] == "S256"


async def test_refresh_without_client_secret(
    implementation: TrekOAuth2Implementation,
    aioclient_mock: AiohttpClientMocker,
) -> None:
    """Refreshing sends the client ID but no client secret."""
    aioclient_mock.post(TOKEN_URL, json=NEW_TOKEN)
    token = await implementation.async_refresh_token(token_data())
    assert token["access_token"] == "trekoa_new"
    sent = aioclient_mock.mock_calls[-1][2]
    assert sent["client_id"] == "dcr-client-id"
    assert sent["grant_type"] == "refresh_token"
    assert "client_secret" not in sent


@pytest.mark.parametrize(
    ("status", "body", "error"),
    [
        (
            HTTPStatus.BAD_REQUEST,
            '{"error": "invalid_grant"}',
            OAuth2TokenRequestReauthError,
        ),
        (HTTPStatus.UNAUTHORIZED, "not json", OAuth2TokenRequestReauthError),
        (HTTPStatus.BAD_REQUEST, "[]", OAuth2TokenRequestReauthError),
        (HTTPStatus.TOO_MANY_REQUESTS, "{}", OAuth2TokenRequestTransientError),
        (HTTPStatus.BAD_GATEWAY, "{}", OAuth2TokenRequestTransientError),
    ],
)
async def test_token_request_errors(
    implementation: TrekOAuth2Implementation,
    aioclient_mock: AiohttpClientMocker,
    caplog: pytest.LogCaptureFixture,
    status: HTTPStatus,
    body: str,
    error: type[Exception],
) -> None:
    """Rejected refreshes need reauth; throttling and outages are transient."""
    aioclient_mock.post(TOKEN_URL, status=status, text=body)
    with pytest.raises(error):
        await implementation.async_refresh_token(token_data())
    assert "trekrf_" not in caplog.text


@pytest.mark.parametrize("exc", [ClientError(), TimeoutError()])
async def test_token_request_connection_error(
    implementation: TrekOAuth2Implementation,
    aioclient_mock: AiohttpClientMocker,
    exc: Exception,
) -> None:
    """Network errors are reported as connection errors."""
    aioclient_mock.post(TOKEN_URL, exc=exc)
    with pytest.raises((OAuth2TokenRequestConnectionError, TimeoutError)):
        await implementation.async_refresh_token(token_data())


async def test_token_request_invalid_json(
    implementation: TrekOAuth2Implementation,
    aioclient_mock: AiohttpClientMocker,
) -> None:
    """A success response that is not JSON is a connection error."""
    aioclient_mock.post(TOKEN_URL, text="<html>")
    with pytest.raises(OAuth2TokenRequestConnectionError):
        await implementation.async_refresh_token(token_data())


async def test_token_request_wrong_content_type(
    implementation: TrekOAuth2Implementation,
    aioclient_mock: AiohttpClientMocker,
) -> None:
    """A success response with a non-JSON content type does not start reauth."""
    aioclient_mock.post(TOKEN_URL, text="<html>")
    with (
        patch.object(
            AiohttpClientMockResponse,
            "json",
            side_effect=ContentTypeError(Mock(), (), message="text/html"),
        ),
        pytest.raises(OAuth2TokenRequestConnectionError),
    ):
        await implementation.async_refresh_token(token_data())


def _oauth_entry(hass: HomeAssistant, **token: object) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain="trek",
        data={
            "url": URL,
            "verify_ssl": False,
            "auth_kind": AuthKind.OAUTH.value,
            "auth_implementation": "trek_dcr-client-id",
            "oauth_client_id": "dcr-client-id",
            "token": token_data(**token),
        },
    )
    entry.add_to_hass(hass)
    return entry


async def test_register_entry_implementation(hass: HomeAssistant) -> None:
    """The implementation is rebuilt from the entry data."""
    entry = _oauth_entry(hass)
    implementation = async_register_entry_implementation(hass, entry.data)
    assert implementation.token_url == TOKEN_URL
    assert implementation.authorize_url == f"{URL}/oauth/authorize"
    assert (
        await config_entry_oauth2_flow.async_get_config_entry_implementation(
            hass, entry
        )
        is implementation
    )


async def test_session_provider_rotates_and_persists(
    hass: HomeAssistant,
    implementation: TrekOAuth2Implementation,
    aioclient_mock: AiohttpClientMocker,
) -> None:
    """An expired token is refreshed once and stored in the entry."""
    entry = _oauth_entry(hass, expires_at=time.time() - 10)
    session = config_entry_oauth2_flow.OAuth2Session(hass, entry, implementation)
    provider = oauth_session_token_provider(session)
    aioclient_mock.post(TOKEN_URL, json=NEW_TOKEN)

    assert await provider() == "trekoa_new"
    assert await provider() == "trekoa_new"
    assert aioclient_mock.call_count == 1
    assert entry.data["token"]["refresh_token"] == "trekrf_new"


async def test_session_provider_fresh_token(
    hass: HomeAssistant,
    implementation: TrekOAuth2Implementation,
    aioclient_mock: AiohttpClientMocker,
) -> None:
    """A valid token is returned without a request."""
    entry = _oauth_entry(hass)
    session = config_entry_oauth2_flow.OAuth2Session(hass, entry, implementation)
    assert await oauth_session_token_provider(session)() == token_data()["access_token"]
    assert aioclient_mock.call_count == 0


async def test_session_providers_share_entry_lock(hass: HomeAssistant) -> None:
    """Two sessions of one entry refresh the token once, not in parallel."""
    entry = _oauth_entry(hass, expires_at=time.time() - 10)
    refreshed: list[str] = []

    async def _refresh(token: dict[str, Any]) -> dict[str, Any]:
        refreshed.append(token["refresh_token"])
        await asyncio.sleep(0)
        return {**NEW_TOKEN, "expires_at": time.time() + 3600}

    providers = []
    for token_url in (TOKEN_URL, f"{NEW_URL}/oauth/token"):
        implementation = TrekOAuth2Implementation(
            hass, "dcr-client-id", f"{URL}/oauth/authorize", token_url
        )
        implementation.async_refresh_token = _refresh  # type: ignore[method-assign]
        session = config_entry_oauth2_flow.OAuth2Session(hass, entry, implementation)
        providers.append(oauth_session_token_provider(session))

    assert await asyncio.gather(*(provider() for provider in providers)) == [
        "trekoa_new",
        "trekoa_new",
    ]
    assert refreshed == [token_data()["refresh_token"]]


@pytest.mark.parametrize(
    ("status", "error"),
    [
        (HTTPStatus.BAD_REQUEST, TrekAuthError),
        (HTTPStatus.SERVICE_UNAVAILABLE, TrekConnectionError),
    ],
)
async def test_session_provider_errors(
    hass: HomeAssistant,
    implementation: TrekOAuth2Implementation,
    aioclient_mock: AiohttpClientMocker,
    status: HTTPStatus,
    error: type[Exception],
) -> None:
    """A revoked refresh token needs reauth; outages are retried."""
    entry = _oauth_entry(hass, expires_at=time.time() - 10)
    session = config_entry_oauth2_flow.OAuth2Session(hass, entry, implementation)
    aioclient_mock.post(TOKEN_URL, status=status, json={"error": "invalid_grant"})
    with pytest.raises(error):
        await oauth_session_token_provider(session)()


async def test_client_credentials_cache_and_refetch(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
) -> None:
    """The machine token is cached until a minute before it expires."""
    aioclient_mock.post(
        TOKEN_URL,
        json={"access_token": "trekoa_m1", "expires_in": 600},
        headers={"Content-Type": "application/json"},
    )
    source = ClientCredentialsTokenSource(
        async_get_clientsession(hass), TOKEN_URL, "machine", "secret"
    )
    assert await source.async_get_token() == "trekoa_m1"
    freezer.tick(500)
    assert await source.async_get_token() == "trekoa_m1"
    assert aioclient_mock.call_count == 1
    sent = aioclient_mock.mock_calls[0][2]
    assert sent["grant_type"] == "client_credentials"
    assert sent["scope"] == " ".join(OAUTH_SCOPES)

    freezer.tick(50)
    assert await source.async_get_token() == "trekoa_m1"
    assert aioclient_mock.call_count == 2


async def test_client_credentials_invalid_response(hass: HomeAssistant) -> None:
    """A token response with an unusable lifetime is a connection error."""
    source = ClientCredentialsTokenSource(
        async_get_clientsession(hass), TOKEN_URL, "machine", "secret"
    )
    with (
        patch(
            "custom_components.trek.oauth.async_client_credentials_token",
            return_value={"access_token": "x", "expires_in": "soon"},
        ),
        pytest.raises(TrekConnectionError),
    ):
        await source.async_get_token()


async def test_client_credentials_narrow_refused_scopes(hass: HomeAssistant) -> None:
    """Scopes the client may not use are dropped and the request repeated."""
    source = ClientCredentialsTokenSource(
        async_get_clientsession(hass),
        TOKEN_URL,
        "machine",
        "secret",
        ("trips:read", "budget:read", "packing:read"),
    )
    assert source.granted_scopes is None
    with patch(
        "custom_components.trek.oauth.async_client_credentials_token",
        side_effect=[
            TrekPermissionError("invalid_scope", ("budget:read",)),
            {"access_token": "a", "expires_in": 1},
            {"access_token": "b", "expires_in": 600, "scope": "trips:read"},
        ],
    ) as mock:
        assert await source.async_get_token() == "a"
        assert source.granted_scopes == frozenset({"trips:read", "packing:read"})
        assert await source.async_get_token() == "b"
    assert source.granted_scopes == frozenset({"trips:read"})
    assert [c.args[4] for c in mock.call_args_list] == [
        ("trips:read", "budget:read", "packing:read"),
        ("trips:read", "packing:read"),
        ("trips:read", "packing:read"),
    ]


@pytest.mark.parametrize(
    "error",
    [
        TrekPermissionError("invalid_scope"),
        TrekPermissionError("invalid_scope", ("trips:read",)),
    ],
)
async def test_client_credentials_refused_scopes_raise(
    hass: HomeAssistant, error: TrekPermissionError
) -> None:
    """Unnamed scopes, or none left to ask for, fail the request."""
    source = ClientCredentialsTokenSource(
        async_get_clientsession(hass), TOKEN_URL, "machine", "secret", ("trips:read",)
    )
    with (
        patch(
            "custom_components.trek.oauth.async_client_credentials_token",
            side_effect=error,
        ),
        pytest.raises(TrekPermissionError),
    ):
        await source.async_get_token()


LAN_URL = "http://192.168.1.20:3000/trek"


@pytest.mark.parametrize(
    ("endpoint", "issuer", "expected"),
    [
        (None, "https://trek.example.com", None),
        (
            "https://trek.example.com/trek/oauth/token",
            "https://trek.example.com/trek/",
            f"{LAN_URL}/oauth/token",
        ),
        (
            "https://auth.example.com/trek/oauth/register?x=1",
            "https://trek.example.com",
            "http://192.168.1.20:3000/trek/oauth/register?x=1",
        ),
        ("/trek/oauth/revoke", "", "http://192.168.1.20:3000/trek/oauth/revoke"),
    ],
)
def test_rebase_endpoint(
    endpoint: str | None, issuer: str, expected: str | None
) -> None:
    """Discovered endpoints are moved onto the configured address."""
    assert rebase_endpoint(endpoint, issuer, LAN_URL) == expected


def test_server_metadata_keeps_browser_endpoint() -> None:
    """Only the authorization endpoint stays on the advertised origin."""
    public = "https://trek.public.example"
    metadata = server_metadata(
        OAuthMetadata(
            issuer=public,
            authorization_endpoint=f"{public}/oauth/authorize",
            token_endpoint=f"{public}/oauth/token",
            registration_endpoint=f"{public}/oauth/register",
        ),
        LAN_URL,
    )
    assert metadata.authorization_endpoint == f"{public}/oauth/authorize"
    assert metadata.token_endpoint == f"{LAN_URL}/oauth/token"
    assert metadata.registration_endpoint == f"{LAN_URL}/oauth/register"
    assert metadata.revocation_endpoint is None
    assert metadata.userinfo_endpoint is None
