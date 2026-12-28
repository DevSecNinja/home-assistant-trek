"""Tests for the OAuth helpers (``api/oauth.py``)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

import pytest
from aiohttp import ClientError, ClientSession
from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMocker,
)

from custom_components.trek.api import (
    TrekAccount,
    TrekAuthError,
    TrekConnectionError,
    TrekFeatureUnavailableError,
    TrekNotTrekError,
    TrekPermissionError,
    TrekRateLimitError,
    TrekResponseError,
)
from custom_components.trek.api.oauth import (
    OAuthMetadata,
    OAuthRedirectRejectedError,
    async_client_credentials_token,
    async_discover,
    async_fetch_userinfo,
    async_register_client,
    async_revoke_token,
)
from custom_components.trek.const import OAUTH_SCOPES

from .conftest import ACCESS_TOKEN, JSON_HEADERS, URL, captured, load, ok

DISCOVERY = f"{URL}/.well-known/oauth-authorization-server"
METADATA = OAuthMetadata(
    issuer=URL,
    authorization_endpoint=f"{URL}/oauth/authorize",
    token_endpoint=f"{URL}/oauth/token",
    registration_endpoint=f"{URL}/oauth/register",
)
REDIRECT = "https://my.home-assistant.io/redirect/oauth"


async def test_discover(
    session: ClientSession, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.get(DISCOVERY, **ok(load("oauth_metadata")))

    metadata = await async_discover(session, f"{URL}/")

    base = "http://127.0.0.1:13000"
    assert metadata.issuer == base
    assert metadata.authorization_endpoint == f"{base}/oauth/authorize"
    assert metadata.token_endpoint == f"{base}/oauth/token"
    assert metadata.registration_endpoint == f"{base}/oauth/register"
    assert metadata.revocation_endpoint == f"{base}/oauth/revoke"
    assert metadata.userinfo_endpoint is None
    assert set(OAUTH_SCOPES) <= set(metadata.scopes_supported)
    assert len(metadata.scopes_supported) == 35


async def test_discover_openid_shape(
    session: ClientSession, aioclient_mock: AiohttpClientMocker
) -> None:
    payload = load("openid_configuration")
    payload["scopes_supported"] = "not a list"
    del payload["registration_endpoint"]
    aioclient_mock.get(DISCOVERY, **ok(payload))

    metadata = await async_discover(session, URL)

    assert metadata.userinfo_endpoint == "http://127.0.0.1:13000/oauth/userinfo"
    assert metadata.registration_endpoint is None
    assert metadata.scopes_supported == ()


@pytest.mark.parametrize(
    ("kwargs", "error"),
    [
        (captured("error_unknown_v1_path"), TrekNotTrekError),
        ({"status": 404, "text": "Not Found"}, TrekNotTrekError),
        (ok({"error": "not found"}, 404), TrekFeatureUnavailableError),
        (ok({"issuer": URL}), TrekResponseError),
        (ok(["x"]), TrekResponseError),
        ({"status": 500}, TrekConnectionError),
        ({"exc": ClientError()}, TrekConnectionError),
        ({"status": 429, "headers": {"RateLimit-Reset": "60"}}, TrekRateLimitError),
    ],
)
async def test_discover_errors(
    session: ClientSession,
    aioclient_mock: AiohttpClientMocker,
    kwargs: dict[str, Any],
    error: type[Exception],
) -> None:
    aioclient_mock.get(DISCOVERY, **kwargs)
    with pytest.raises(error):
        await async_discover(session, URL)


async def test_register_client(
    session: ClientSession, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.post(f"{URL}/oauth/register", **ok(load("oauth_dcr_public"), 201))

    client_id = await async_register_client(
        session, METADATA, redirect_uri=REDIRECT, scopes=OAUTH_SCOPES
    )

    assert client_id == "<dcr-client-id>"
    _, _, body, headers = aioclient_mock.mock_calls[0]
    assert body == {
        "client_name": "Home Assistant",
        "redirect_uris": [REDIRECT],
        "token_endpoint_auth_method": "none",
        "grant_types": ["authorization_code", "refresh_token"],
        "response_types": ["code"],
        "scope": " ".join(OAUTH_SCOPES),
    }
    assert headers["User-Agent"] == "HomeAssistant-TREK"


async def test_register_client_redirect_rejected(
    session: ClientSession, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.post(
        f"{URL}/oauth/register", **captured("error_dcr_http_non_loopback")
    )
    with pytest.raises(OAuthRedirectRejectedError, match="loopback"):
        await async_register_client(
            session,
            METADATA,
            redirect_uri="http://192.168.1.2:8123/auth/external/callback",
            scopes=OAUTH_SCOPES,
            client_name="HA",
        )


async def test_register_client_rate_limited(
    session: ClientSession, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.post(
        f"{URL}/oauth/register",
        status=429,
        headers={**JSON_HEADERS, "ratelimit-reset": "3378"},
        text='{"error": "Too many registrations"}',
    )
    with pytest.raises(TrekRateLimitError, match="Too many") as err:
        await async_register_client(
            session, METADATA, redirect_uri=REDIRECT, scopes=OAUTH_SCOPES
        )
    assert err.value.retry_after == 3378


@pytest.mark.parametrize(
    ("kwargs", "error"),
    [
        (ok({"error": "invalid_redirect_uri"}, 400), OAuthRedirectRejectedError),
        (ok({"error": "invalid_scope"}, 400), TrekResponseError),
        ({"status": 404, "text": "nope"}, TrekFeatureUnavailableError),
        (ok({"error": "disabled"}, 403), TrekFeatureUnavailableError),
        (ok({"client_name": "x"}, 201), TrekResponseError),
        ({"status": 503}, TrekConnectionError),
    ],
)
async def test_register_client_errors(
    session: ClientSession,
    aioclient_mock: AiohttpClientMocker,
    kwargs: dict[str, Any],
    error: type[Exception],
) -> None:
    aioclient_mock.post(f"{URL}/oauth/register", **kwargs)
    with pytest.raises(error):
        await async_register_client(
            session, METADATA, redirect_uri=REDIRECT, scopes=OAUTH_SCOPES
        )


async def test_register_client_unsupported(session: ClientSession) -> None:
    metadata = OAuthMetadata(issuer=URL, authorization_endpoint="a", token_endpoint="t")
    with pytest.raises(TrekFeatureUnavailableError):
        await async_register_client(
            session, metadata, redirect_uri=REDIRECT, scopes=OAUTH_SCOPES
        )


async def test_revoke_token(
    session: ClientSession, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.post(f"{URL}/oauth/revoke", **ok({}))

    await async_revoke_token(session, f"{URL}/oauth/revoke", "client-id", "trekrf_x")

    _, url, form, _ = aioclient_mock.mock_calls[0]
    assert str(url) == f"{URL}/oauth/revoke"
    assert form == {"token": "trekrf_x", "client_id": "client-id"}


@pytest.mark.parametrize(
    ("kwargs", "error", "message"),
    [
        (
            ok({"error": "invalid_request", "error_description": "token missing"}, 400),
            TrekResponseError,
            "token missing",
        ),
        ({"status": 404, "text": "nope"}, TrekResponseError, "404"),
        ({"status": 429}, TrekRateLimitError, None),
        ({"exc": TimeoutError()}, TrekConnectionError, None),
    ],
)
async def test_revoke_token_errors(
    session: ClientSession,
    aioclient_mock: AiohttpClientMocker,
    kwargs: dict[str, Any],
    error: type[Exception],
    message: str | None,
) -> None:
    aioclient_mock.post(f"{URL}/oauth/revoke", **kwargs)
    with pytest.raises(error, match=message):
        await async_revoke_token(session, f"{URL}/oauth/revoke", "id", "token")


async def test_client_credentials_token(
    session: ClientSession, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.post(
        f"{URL}/oauth/token", **ok(load("oauth_token_client_credentials"))
    )

    token = await async_client_credentials_token(
        session, METADATA, "client-id", "trekcs_secret", ("trips:read", "budget:read")
    )

    assert token["access_token"] == "trekoa_<redacted-access-token>"
    assert token["expires_in"] == 3600
    expected = datetime.fromisoformat("2026-12-28 10:00:00+00:00").timestamp()
    assert token["expires_at"] == pytest.approx(expected)
    assert "refresh_token" not in token
    _, url, form, _ = aioclient_mock.mock_calls[0]
    assert str(url) == f"{URL}/oauth/token"
    assert form == {
        "grant_type": "client_credentials",
        "client_id": "client-id",
        "client_secret": "trekcs_secret",
        "scope": "trips:read budget:read",
    }


async def test_client_credentials_token_url_without_scope(
    session: ClientSession, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.post(f"{URL}/custom/token", **ok({"access_token": "x"}))

    token = await async_client_credentials_token(
        session, f"{URL}/custom/token", "client-id", "secret", ()
    )

    assert token == {"access_token": "x"}
    assert "scope" not in aioclient_mock.mock_calls[0][2]


@pytest.mark.parametrize(
    ("kwargs", "error"),
    [
        (captured("error_oauth_client_credentials_bad_secret"), TrekAuthError),
        (captured("error_oauth_client_credentials_public_client"), TrekAuthError),
        (captured("error_oauth_refresh_invalid"), TrekAuthError),
        ({"status": 401, "text": "Unauthorized"}, TrekAuthError),
        (ok({"error": "invalid_scope"}, 400), TrekPermissionError),
        (ok({"error": "unsupported_grant_type"}, 400), TrekResponseError),
        ({"status": 400, "text": "bad"}, TrekResponseError),
        (ok({"token_type": "Bearer"}), TrekResponseError),
        ({"status": 429}, TrekRateLimitError),
        ({"exc": TimeoutError()}, TrekConnectionError),
    ],
)
async def test_client_credentials_token_errors(
    session: ClientSession,
    aioclient_mock: AiohttpClientMocker,
    kwargs: dict[str, Any],
    error: type[Exception],
) -> None:
    aioclient_mock.post(f"{URL}/oauth/token", **kwargs)
    with pytest.raises(error):
        await async_client_credentials_token(session, METADATA, "id", "secret")


async def test_client_credentials_token_refused_scopes(
    session: ClientSession, aioclient_mock: AiohttpClientMocker
) -> None:
    """The scopes TREK names in ``invalid_scope`` are reported."""
    aioclient_mock.post(
        f"{URL}/oauth/token",
        **ok(
            {
                "error": "invalid_scope",
                "error_description": (
                    "Scopes not allowed for this client: packing:read, other:read"
                ),
            },
            400,
        ),
    )
    with pytest.raises(TrekPermissionError) as err:
        await async_client_credentials_token(
            session, METADATA, "id", "secret", ("trips:read", "packing:read")
        )
    assert err.value.missing_scopes == ("packing:read",)


async def test_fetch_userinfo(
    session: ClientSession, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.get(f"{URL}/oauth/userinfo", **ok(load("oauth_userinfo")))

    account = await async_fetch_userinfo(session, f"{URL}/", ACCESS_TOKEN)

    assert account == TrekAccount(
        unique_id="2", username="SsoUser", email="sso.user@hatrek.test"
    )
    assert aioclient_mock.mock_calls[0][3]["Authorization"] == f"Bearer {ACCESS_TOKEN}"


async def test_fetch_userinfo_numeric_sub(
    session: ClientSession, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.get(f"{URL}/oauth/userinfo", **ok({"sub": 7, "email": ""}))
    assert await async_fetch_userinfo(session, URL, ACCESS_TOKEN) == TrekAccount(
        unique_id="7"
    )


@pytest.mark.parametrize(
    ("kwargs", "error"),
    [
        (captured("error_mcp_no_token"), TrekAuthError),
        ({"status": 401}, TrekAuthError),
        (ok({"error": "insufficient_scope"}, 403), TrekPermissionError),
        ({"status": 404, "text": "<html>"}, TrekNotTrekError),
        (ok({"error": "nope"}, 404), TrekResponseError),
        (ok({"email": "x"}), TrekResponseError),
        (ok({"sub": ""}), TrekResponseError),
        (ok({"sub": True}), TrekResponseError),
        (captured("error_unknown_v1_path"), TrekNotTrekError),
    ],
)
async def test_fetch_userinfo_errors(
    session: ClientSession,
    aioclient_mock: AiohttpClientMocker,
    kwargs: dict[str, Any],
    error: type[Exception],
) -> None:
    aioclient_mock.get(f"{URL}/oauth/userinfo", **kwargs)
    with pytest.raises(error):
        await async_fetch_userinfo(session, URL, ACCESS_TOKEN)
