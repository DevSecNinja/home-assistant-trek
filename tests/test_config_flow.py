"""Tests for the TREK config flow."""

from __future__ import annotations

from collections.abc import Generator
from typing import Any
from unittest.mock import ANY, AsyncMock, call, patch
from urllib.parse import parse_qs, urlsplit

import pytest
from homeassistant import config_entries
from homeassistant.const import CONF_API_KEY, CONF_URL, CONF_VERIFY_SSL
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import config_entry_oauth2_flow
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMocker,
)
from pytest_homeassistant_custom_component.typing import ClientSessionGenerator

from custom_components.trek.api import (
    AuthKind,
    TrekAccount,
    TrekAuthError,
    TrekConnectionError,
    TrekDNSError,
    TrekFeatureUnavailableError,
    TrekNotTrekError,
    TrekPermissionError,
    TrekRateLimitError,
    TrekResponseError,
    TrekServerError,
    TrekSSLError,
    TrekTimeoutError,
    TrekUnsupportedVersionError,
)
from custom_components.trek.api.oauth import OAuthMetadata, OAuthRedirectRejectedError
from custom_components.trek.api.rest import API_KEY_SCOPES
from custom_components.trek.config_flow import EXAMPLE_URL, normalize_url
from custom_components.trek.const import (
    CONF_AUTH_KIND,
    CONF_OAUTH_CLIENT_ID,
    CONF_OAUTH_CLIENT_SCOPES,
    CONF_OAUTH_CLIENT_SECRET,
    DOMAIN,
    OAUTH_SCOPES,
    OPT_INCLUDE_ARCHIVED,
    OPT_SCAN_INTERVAL,
    OPT_SHOW_UNPLANNED_PLACES,
)
from custom_components.trek.issues import (
    ISSUE_MISSING_SCOPES,
    REAUTH_MISSING,
    REAUTH_REASON,
)

from .common import API_KEY, URL, FakeTrekClient, token_data

NEW_URL = "https://travel.example.org"
REDIRECT_URI = "https://example.com/auth/external/callback"
# TREK advertises its public APP_URL while Home Assistant reaches it on the LAN.
PUBLIC_URL = "https://trek.public.example"
METADATA = OAuthMetadata(
    issuer=PUBLIC_URL,
    authorization_endpoint=f"{PUBLIC_URL}/oauth/authorize",
    token_endpoint=f"{PUBLIC_URL}/oauth/token",
    registration_endpoint=f"{PUBLIC_URL}/oauth/register",
    revocation_endpoint=f"{PUBLIC_URL}/oauth/revoke",
    userinfo_endpoint=f"{PUBLIC_URL}/oauth/userinfo",
)
NEW_TOKEN = {
    "access_token": "trekoa_" + "n" * 64,
    "refresh_token": "trekrf_" + "m" * 64,
    "token_type": "Bearer",
    "expires_in": 3600,
    "scope": " ".join(OAUTH_SCOPES),
}
CLIENT_SECRET = "trekcs_" + "s" * 48

FLOW = "custom_components.trek.config_flow"


class Transports:
    """Fake transports created by the config flow."""

    def __init__(self) -> None:
        self.rest = FakeTrekClient(AuthKind.API_KEY)
        self.mcp = FakeTrekClient(AuthKind.OAUTH)
        self.rest_args: list[tuple[Any, ...]] = []
        self.mcp_args: list[tuple[Any, ...]] = []
        self.mcp_kwargs: list[dict[str, Any]] = []

    def make_rest(self, *args: Any) -> FakeTrekClient:
        self.rest_args.append(args)
        return self.rest

    def make_mcp(self, *args: Any, **kwargs: Any) -> FakeTrekClient:
        self.mcp_args.append(args)
        self.mcp_kwargs.append(kwargs)
        return self.mcp


@pytest.fixture(autouse=True)
def mock_setup_entry() -> Generator[AsyncMock]:
    """Do not set up the integration after the flow."""
    with patch("custom_components.trek.async_setup_entry", return_value=True) as mock:
        yield mock


@pytest.fixture(autouse=True)
def mock_revoke() -> Generator[AsyncMock]:
    """Token revocation at TREK succeeds."""
    with patch(f"{FLOW}.async_revoke_token") as mock:
        yield mock


def _revoked(client_id: str, token: dict[str, Any]) -> Any:
    return call(ANY, f"{URL}/oauth/revoke", client_id, token["refresh_token"])


@pytest.fixture
def transports() -> Generator[Transports]:
    """Replace the REST and MCP clients used for validation."""
    fakes = Transports()
    with (
        patch(f"{FLOW}.TrekRestClient", side_effect=fakes.make_rest),
        patch(f"{FLOW}.TrekMcpClient", side_effect=fakes.make_mcp),
    ):
        yield fakes


@pytest.fixture
def mock_discover() -> Generator[AsyncMock]:
    """OAuth discovery returns TREK's metadata."""
    with patch(f"{FLOW}.async_discover", return_value=METADATA) as mock:
        yield mock


@pytest.fixture
def mock_register() -> Generator[AsyncMock]:
    """Dynamic client registration returns a client ID."""
    with patch(f"{FLOW}.async_register_client", return_value="dcr-client-id") as mock:
        yield mock


async def _start(hass: HomeAssistant, url: str = URL) -> dict[str, Any]:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert result["description_placeholders"]["example_url"] == EXAMPLE_URL
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_URL: url + "/", CONF_VERIFY_SSL: True}
    )
    assert result["type"] is FlowResultType.MENU
    assert result["step_id"] == "auth_method"
    return result


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("https://trek.example.com/", "https://trek.example.com"),
        (" http://user:pw@10.0.0.2:3000/trek/?x=1#f ", "http://10.0.0.2:3000/trek"),
        ("trek.example.com", None),
        ("ftp://trek.example.com", None),
        ("http://[::1", None),
    ],
)
def test_normalize_url(raw: str, expected: str | None) -> None:
    """Addresses are normalised and secrets in them dropped."""
    assert normalize_url(raw) == expected


# User step


@pytest.mark.usefixtures("mock_discover", "transports")
async def test_user_invalid_url(hass: HomeAssistant) -> None:
    """A malformed address shows an error on the field."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_URL: "trek.local", CONF_VERIFY_SSL: True}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {CONF_URL: "invalid_url"}


@pytest.mark.parametrize(
    ("error", "key", "host", "cause"),
    [
        (TrekNotTrekError("html"), "not_trek", "", ""),
        (
            TrekDNSError("dns", host="trek.lan", detail="Name or service not known"),
            "cannot_resolve",
            "trek.lan",
            "Name or service not known",
        ),
        (
            TrekSSLError("tls", host="trek.lan", detail="self-signed certificate"),
            "ssl_error",
            "trek.lan",
            "self-signed certificate",
        ),
        (
            TrekTimeoutError("slow", host="trek.lan"),
            "timeout_connect",
            "trek.lan",
            "slow",
        ),
        (TrekServerError("proxy", status=502), "server_error", "", "HTTP 502"),
        (
            TrekConnectionError("down", host="trek.lan", detail="Connection refused"),
            "cannot_connect",
            "trek.lan",
            "Connection refused",
        ),
        (TrekConnectionError(""), "cannot_connect", "", "TrekConnectionError"),
        (TrekRateLimitError("busy", retry_after=30), "rate_limited", "", ""),
        (RuntimeError("bug"), "unknown", "", ""),
    ],
)
async def test_user_discovery_errors(
    hass: HomeAssistant,
    mock_discover: AsyncMock,
    error: Exception,
    key: str,
    host: str,
    cause: str,
) -> None:
    """Discovery errors are shown with their cause, and the user can retry."""
    mock_discover.side_effect = error
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_URL: URL, CONF_VERIFY_SSL: True}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": key}
    assert result["description_placeholders"]["host"] == host
    assert result["description_placeholders"]["cause"] == cause

    mock_discover.side_effect = None
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_URL: URL, CONF_VERIFY_SSL: True}
    )
    assert result["type"] is FlowResultType.MENU


# API key


@pytest.mark.usefixtures("mock_discover")
async def test_api_key_success(
    hass: HomeAssistant, transports: Transports, mock_setup_entry: AsyncMock
) -> None:
    """A valid API key creates an entry without a unique ID."""
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "api_key"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "api_key"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_KEY: f" {API_KEY} "}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "TREK (trek.example.com)"
    assert result["data"] == {
        CONF_URL: URL,
        CONF_VERIFY_SSL: True,
        CONF_AUTH_KIND: "api_key",
        CONF_API_KEY: API_KEY,
    }
    assert result["result"].unique_id is None
    assert transports.rest_args[0][1:] == (URL, API_KEY)
    assert transports.rest.closed
    assert len(mock_setup_entry.mock_calls) == 1


@pytest.mark.parametrize(
    ("error", "key", "scope"),
    [
        (TrekAuthError("bad"), "invalid_auth", "trips"),
        (
            TrekPermissionError("scope", ("atlas:read",)),
            "missing_scope",
            "atlas:read",
        ),
        (TrekRateLimitError("slow"), "rate_limited", "trips"),
        (TrekUnsupportedVersionError("old"), "unsupported_version", "trips"),
    ],
)
@pytest.mark.usefixtures("mock_discover")
async def test_api_key_errors(
    hass: HomeAssistant,
    transports: Transports,
    error: Exception,
    key: str,
    scope: str,
) -> None:
    """Validation errors are shown and the user can retry."""
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "api_key"}
    )
    transports.rest.errors["async_validate"] = error
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_KEY: API_KEY}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": key}
    assert scope in result["description_placeholders"]["scope"]
    assert transports.rest.closed

    transports.rest.errors.clear()
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_KEY: API_KEY}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY


@pytest.mark.usefixtures("mock_discover", "transports")
async def test_api_key_already_configured(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry
) -> None:
    """The same URL and key cannot be added twice."""
    mock_config_entry.add_to_hass(hass)
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "api_key"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_KEY: API_KEY}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


@pytest.mark.parametrize(
    ("step_id", "empty"),
    [
        ("api_key", {}),
        ("api_key", {CONF_API_KEY: "  "}),
        ("client_credentials", {}),
        ("client_credentials", {"client_id": " ", "client_secret": ""}),
    ],
)
@pytest.mark.usefixtures("mock_discover", "transports")
async def test_empty_submit_returns_to_menu(
    hass: HomeAssistant, step_id: str, empty: dict[str, str]
) -> None:
    """Submitting a credential form empty goes back to the method menu."""
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": step_id}
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], empty)
    assert result["type"] is FlowResultType.MENU
    assert result["step_id"] == "auth_method"
    assert result["menu_options"][0] == "oauth"


@pytest.mark.parametrize(
    "partial",
    [{"client_id": "machine"}, {"client_secret": CLIENT_SECRET}],
)
@pytest.mark.usefixtures("mock_discover")
async def test_client_credentials_incomplete(
    hass: HomeAssistant, transports: Transports, partial: dict[str, str]
) -> None:
    """Only one machine credential shows an error without contacting TREK."""
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "client_credentials"}
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], partial)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "credentials_incomplete"}
    assert not transports.mcp_args


# Client credentials


async def test_client_credentials_success(
    hass: HomeAssistant, transports: Transports, mock_discover: AsyncMock
) -> None:
    """A machine client creates an entry keyed by the account."""
    mock_discover.side_effect = TrekFeatureUnavailableError("no metadata")
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "client_credentials"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "client_credentials"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"client_id": " machine ", "client_secret": CLIENT_SECRET},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "TREK (sso-user)"
    assert result["result"].unique_id == f"{URL}#2"
    assert result["data"] == {
        CONF_URL: URL,
        CONF_VERIFY_SSL: True,
        CONF_AUTH_KIND: "client_credentials",
        CONF_OAUTH_CLIENT_ID: "machine",
        CONF_OAUTH_CLIENT_SECRET: CLIENT_SECRET,
    }
    _, url, provider, kind = transports.mcp_args[0]
    assert url == URL
    assert kind is AuthKind.CLIENT_CREDENTIALS
    assert provider.__self__._token_url == f"{URL}/oauth/token"


@pytest.mark.usefixtures("mock_discover")
async def test_client_credentials_error_and_duplicate(
    hass: HomeAssistant,
    transports: Transports,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Errors keep the client ID; an existing account aborts."""
    MockConfigEntry(domain=DOMAIN, unique_id=f"{URL}#2").add_to_hass(hass)
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "client_credentials"}
    )
    transports.mcp.errors["async_validate"] = TrekAuthError("invalid_client")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"client_id": "machine", "client_secret": "bad"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_auth"}
    provider = transports.mcp_args[0][2]
    assert provider.__self__._token_url == f"{URL}/oauth/token"

    transports.mcp.errors["async_validate"] = TrekFeatureUnavailableError("mcp")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"client_id": "machine", "client_secret": "bad"}
    )
    assert result["errors"] == {"base": "mcp_unavailable"}

    transports.mcp.errors.clear()
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"client_id": "machine", "client_secret": CLIENT_SECRET}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


# OAuth


async def _oauth_callback(
    hass: HomeAssistant,
    result: dict[str, Any],
    hass_client_no_auth: ClientSessionGenerator,
    aioclient_mock: AiohttpClientMocker,
    token_url: str = f"{URL}/oauth/token",
    authorize_url: str = METADATA.authorization_endpoint,
    client_id: str = "dcr-client-id",
    token: dict[str, Any] = NEW_TOKEN,
) -> dict[str, Any]:
    """Complete the browser step of the OAuth flow."""
    assert result["type"] is FlowResultType.EXTERNAL_STEP
    assert result["url"].startswith(f"{authorize_url}?")
    query = parse_qs(urlsplit(result["url"]).query)
    assert query["client_id"] == [client_id]
    assert query["redirect_uri"] == [REDIRECT_URI]
    assert query["code_challenge_method"] == ["S256"]
    assert "trips:read" in query["scope"][0]
    state = config_entry_oauth2_flow._encode_jwt(
        hass, {"flow_id": result["flow_id"], "redirect_uri": REDIRECT_URI}
    )
    assert query["state"] == [state]

    client = await hass_client_no_auth()
    resp = await client.get(f"/auth/external/callback?code=abcd&state={state}")
    assert resp.status == 200
    aioclient_mock.clear_requests()
    aioclient_mock.post(token_url, json=token)
    result = await hass.config_entries.flow.async_configure(result["flow_id"])
    sent = aioclient_mock.mock_calls[0][2]
    assert sent["code"] == "abcd"
    assert sent["client_id"] == client_id
    assert "code_verifier" in sent
    assert "client_secret" not in sent
    return result


@pytest.mark.usefixtures("current_request_with_host", "mock_discover")
async def test_oauth_success(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    aioclient_mock: AiohttpClientMocker,
    transports: Transports,
    mock_register: AsyncMock,
) -> None:
    """The browser flow registers a client and stores the token."""
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "oauth"}
    )
    assert mock_register.call_args.kwargs["redirect_uri"] == REDIRECT_URI
    registered = mock_register.call_args.args[1]
    assert registered.registration_endpoint == f"{URL}/oauth/register"
    assert registered.token_endpoint == f"{URL}/oauth/token"
    assert registered.userinfo_endpoint == f"{URL}/oauth/userinfo"
    assert registered.revocation_endpoint == f"{URL}/oauth/revoke"
    assert registered.authorization_endpoint == METADATA.authorization_endpoint
    result = await _oauth_callback(hass, result, hass_client_no_auth, aioclient_mock)

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "TREK (sso-user)"
    entry = result["result"]
    assert entry.unique_id == f"{URL}#2"
    assert entry.data[CONF_AUTH_KIND] == "oauth"
    assert entry.data["auth_implementation"] == "trek_dcr-client-id"
    assert entry.data[CONF_OAUTH_CLIENT_ID] == "dcr-client-id"
    assert entry.data[CONF_OAUTH_CLIENT_SCOPES] == list(OAUTH_SCOPES)
    assert mock_register.call_args.kwargs["scopes"] == OAUTH_SCOPES
    assert entry.data["token"]["access_token"] == NEW_TOKEN["access_token"]
    provider = transports.mcp_args[0][2]
    assert await provider() == NEW_TOKEN["access_token"]
    scopes_provider = transports.mcp_kwargs[0]["scopes_provider"]
    assert scopes_provider() == frozenset(OAUTH_SCOPES)
    implementations = await config_entry_oauth2_flow.async_get_implementations(
        hass, DOMAIN
    )
    assert "trek_dcr-client-id" in implementations


@pytest.mark.parametrize(
    ("error", "reason"),
    [
        (TrekFeatureUnavailableError("mcp off"), "mcp_unavailable"),
        (TrekAuthError("token"), "oauth_error"),
        (TrekUnsupportedVersionError("5.0.0"), "unsupported_version"),
    ],
)
@pytest.mark.usefixtures("current_request_with_host", "mock_discover", "mock_register")
async def test_oauth_validation_errors(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    aioclient_mock: AiohttpClientMocker,
    transports: Transports,
    mock_revoke: AsyncMock,
    error: Exception,
    reason: str,
) -> None:
    """A token that cannot read TREK aborts the flow and is revoked."""
    transports.mcp.errors["async_validate"] = error
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "oauth"}
    )
    result = await _oauth_callback(hass, result, hass_client_no_auth, aioclient_mock)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == reason
    await hass.async_block_till_done(wait_background_tasks=True)
    assert mock_revoke.call_args_list == [_revoked("dcr-client-id", NEW_TOKEN)]


@pytest.mark.usefixtures("current_request_with_host", "mock_discover", "mock_register")
async def test_oauth_already_configured(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    aioclient_mock: AiohttpClientMocker,
    transports: Transports,
) -> None:
    """The same account on the same server is only added once."""
    MockConfigEntry(domain=DOMAIN, unique_id=f"{URL}#2").add_to_hass(hass)
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "oauth"}
    )
    result = await _oauth_callback(hass, result, hass_client_no_auth, aioclient_mock)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


@pytest.mark.parametrize(
    ("error", "reason"),
    [
        (OAuthRedirectRejectedError("http"), "redirect_uri_rejected"),
        (TrekFeatureUnavailableError("no dcr"), "oauth_unavailable"),
        (TrekRateLimitError("too_many_requests"), "registration_rate_limited"),
        (TrekResponseError("odd"), "oauth_error"),
    ],
)
@pytest.mark.usefixtures("current_request_with_host", "mock_discover", "transports")
async def test_oauth_registration_errors(
    hass: HomeAssistant,
    mock_register: AsyncMock,
    error: Exception,
    reason: str,
) -> None:
    """Registration failures abort with a reason the user can act on."""
    mock_register.side_effect = error
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "oauth"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == reason
    if reason == "redirect_uri_rejected":
        assert result["description_placeholders"] == {"redirect_uri": REDIRECT_URI}


@pytest.mark.usefixtures("transports")
async def test_oauth_without_metadata(
    hass: HomeAssistant, mock_discover: AsyncMock
) -> None:
    """Servers without OAuth metadata cannot use the browser flow."""
    mock_discover.side_effect = TrekFeatureUnavailableError("404")
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "oauth"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "oauth_unavailable"


# Reauthentication


async def test_reauth_api_key(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    transports: Transports,
) -> None:
    """A new API key replaces the rejected one."""
    mock_config_entry.add_to_hass(hass)
    result = await mock_config_entry.start_reauth_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reauth_confirm"
    assert result["description_placeholders"]["title"] == mock_config_entry.title

    transports.rest.errors["async_validate"] = TrekPermissionError("scope")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_KEY: "trek_new"}
    )
    assert result["errors"] == {"base": "missing_scope"}

    transports.rest.errors.clear()
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_KEY: " trek_new "}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert mock_config_entry.data[CONF_API_KEY] == "trek_new"


async def test_reauth_api_key_duplicate(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    transports: Transports,
) -> None:
    """The key of another entry on the same server is refused; its own is not."""
    mock_config_entry.add_to_hass(hass)
    MockConfigEntry(
        domain=DOMAIN,
        data={**mock_config_entry.data, CONF_API_KEY: "trek_other"},
    ).add_to_hass(hass)
    result = await mock_config_entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_KEY: " trek_other "}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert mock_config_entry.data[CONF_API_KEY] == API_KEY
    assert not transports.rest_args

    result = await mock_config_entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_KEY: API_KEY}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"


@pytest.mark.parametrize("auth_kind", [AuthKind.CLIENT_CREDENTIALS])
async def test_reauth_client_credentials(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    transports: Transports,
) -> None:
    """New machine credentials for the same account are stored."""
    mock_config_entry.add_to_hass(hass)
    result = await mock_config_entry.start_reauth_flow(hass)
    assert result["step_id"] == "reauth_confirm"
    schema_keys = {str(key): key for key in result["data_schema"].schema}
    assert schema_keys["client_id"].description == {
        "suggested_value": "machine-client-id"
    }

    transports.mcp.errors["async_validate"] = TrekConnectionError("down")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"client_id": "machine-2", "client_secret": "x"}
    )
    assert result["errors"] == {"base": "cannot_connect"}

    transports.mcp.errors.clear()
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"client_id": "machine-2", "client_secret": CLIENT_SECRET}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert mock_config_entry.data[CONF_OAUTH_CLIENT_ID] == "machine-2"
    assert mock_config_entry.data[CONF_OAUTH_CLIENT_SECRET] == CLIENT_SECRET


@pytest.mark.parametrize("auth_kind", [AuthKind.CLIENT_CREDENTIALS])
async def test_reauth_client_credentials_wrong_account(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    transports: Transports,
) -> None:
    """Credentials of another account are refused."""
    mock_config_entry.add_to_hass(hass)
    transports.mcp.account = TrekAccount(unique_id="3", username="other")
    result = await mock_config_entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"client_id": "other", "client_secret": CLIENT_SECRET}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "wrong_account"


@pytest.mark.parametrize(
    ("account", "reason"),
    [
        (TrekAccount(unique_id="2", username="sso-user"), "reauth_successful"),
        (TrekAccount(unique_id="3", username="other"), "wrong_account"),
    ],
)
@pytest.mark.parametrize("auth_kind", [AuthKind.OAUTH])
@pytest.mark.usefixtures("current_request_with_host", "mock_discover")
async def test_reauth_oauth(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    hass_client_no_auth: ClientSessionGenerator,
    aioclient_mock: AiohttpClientMocker,
    transports: Transports,
    mock_register: AsyncMock,
    mock_revoke: AsyncMock,
    account: TrekAccount,
    reason: str,
) -> None:
    """OAuth reauth reuses the registered client and checks the account."""
    mock_config_entry.add_to_hass(hass)
    transports.mcp.account = account
    result = await mock_config_entry.start_reauth_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reauth_confirm"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    result = await _oauth_callback(hass, result, hass_client_no_auth, aioclient_mock)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == reason
    assert not mock_register.called
    expected = NEW_TOKEN if reason == "reauth_successful" else token_data()
    assert mock_config_entry.data["token"]["access_token"] == expected["access_token"]
    await hass.async_block_till_done(wait_background_tasks=True)
    # Only a token from another account is revoked; the client is the same.
    revoked = (
        [_revoked("dcr-client-id", NEW_TOKEN)] if reason == "wrong_account" else []
    )
    assert mock_revoke.call_args_list == revoked


@pytest.mark.parametrize("auth_kind", [AuthKind.OAUTH])
@pytest.mark.usefixtures("current_request_with_host")
async def test_reauth_oauth_without_discovery(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    hass_client_no_auth: ClientSessionGenerator,
    aioclient_mock: AiohttpClientMocker,
    mock_discover: AsyncMock,
    mock_revoke: AsyncMock,
    transports: Transports,
) -> None:
    """Default endpoints are used when discovery fails during reauth."""
    mock_config_entry.add_to_hass(hass)
    mock_discover.side_effect = TrekConnectionError("down")
    transports.mcp.account = TrekAccount(unique_id="3")
    result = await mock_config_entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    result = await _oauth_callback(
        hass,
        result,
        hass_client_no_auth,
        aioclient_mock,
        authorize_url=f"{URL}/oauth/authorize",
    )
    assert result["reason"] == "wrong_account"
    await hass.async_block_till_done(wait_background_tasks=True)
    assert mock_revoke.call_args_list == [_revoked("dcr-client-id", NEW_TOKEN)]


# Reconfiguration


async def _reconfigure(
    hass: HomeAssistant, entry: MockConfigEntry, option: str
) -> dict[str, Any]:
    result = await entry.start_reconfigure_flow(hass)
    assert result["type"] is FlowResultType.MENU
    assert result["menu_options"] == ["reconfigure_url", "reconfigure_sign_in"]
    return await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": option}
    )


async def test_reconfigure_api_key(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    transports: Transports,
) -> None:
    """A new address is validated with the stored key and the title follows."""
    mock_config_entry.add_to_hass(hass)
    result = await _reconfigure(hass, mock_config_entry, "reconfigure_url")
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reconfigure_url"
    assert result["description_placeholders"]["example_url"] == EXAMPLE_URL

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_URL: "not a url", CONF_VERIFY_SSL: True}
    )
    assert result["errors"] == {CONF_URL: "invalid_url"}

    transports.rest.errors["async_validate"] = TrekNotTrekError("html")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_URL: NEW_URL, CONF_VERIFY_SSL: False}
    )
    assert result["errors"] == {"base": "not_trek"}
    assert result["description_placeholders"]["example_url"] == EXAMPLE_URL

    transports.rest.errors.clear()
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_URL: NEW_URL, CONF_VERIFY_SSL: False}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert transports.rest_args[-1][1:] == (NEW_URL, API_KEY)
    assert mock_config_entry.data[CONF_URL] == NEW_URL
    assert mock_config_entry.data[CONF_VERIFY_SSL] is False
    assert mock_config_entry.title == "TREK (travel.example.org)"
    assert mock_config_entry.unique_id is None


@pytest.mark.usefixtures("transports")
async def test_reconfigure_api_key_duplicate(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry
) -> None:
    """Moving onto an address that already has this key aborts."""
    mock_config_entry.add_to_hass(hass)
    MockConfigEntry(
        domain=DOMAIN, data={CONF_URL: NEW_URL, CONF_API_KEY: API_KEY}
    ).add_to_hass(hass)
    result = await _reconfigure(hass, mock_config_entry, "reconfigure_url")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_URL: NEW_URL, CONF_VERIFY_SSL: True}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


@pytest.mark.parametrize("auth_kind", [AuthKind.CLIENT_CREDENTIALS])
async def test_reconfigure_client_credentials(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    transports: Transports,
) -> None:
    """The unique ID follows the address; custom titles are kept."""
    mock_config_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(mock_config_entry, title="My TREK")
    result = await _reconfigure(hass, mock_config_entry, "reconfigure_url")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_URL: NEW_URL, CONF_VERIFY_SSL: True}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert mock_config_entry.unique_id == f"{NEW_URL}#2"
    assert mock_config_entry.title == "My TREK"
    provider = transports.mcp_args[-1][2]
    assert provider.__self__._token_url == f"{NEW_URL}/oauth/token"

    result = await _reconfigure(hass, mock_config_entry, "reconfigure_url")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_URL: NEW_URL, CONF_VERIFY_SSL: False}
    )
    assert result["reason"] == "reconfigure_successful"
    assert mock_config_entry.unique_id == f"{NEW_URL}#2"
    assert mock_config_entry.data[CONF_VERIFY_SSL] is False


@pytest.mark.parametrize("auth_kind", [AuthKind.CLIENT_CREDENTIALS])
async def test_reconfigure_duplicate_account(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    transports: Transports,
) -> None:
    """Moving onto an address where the account already exists aborts."""
    mock_config_entry.add_to_hass(hass)
    MockConfigEntry(domain=DOMAIN, unique_id=f"{NEW_URL}#2").add_to_hass(hass)
    result = await _reconfigure(hass, mock_config_entry, "reconfigure_url")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_URL: NEW_URL, CONF_VERIFY_SSL: True}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


@pytest.mark.parametrize("auth_kind", [AuthKind.OAUTH])
async def test_reconfigure_oauth_wrong_account(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    transports: Transports,
) -> None:
    """OAuth reconfiguration checks that the account stays the same."""
    mock_config_entry.add_to_hass(hass)
    transports.mcp.account = TrekAccount(unique_id="3")
    result = await _reconfigure(hass, mock_config_entry, "reconfigure_url")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_URL: NEW_URL, CONF_VERIFY_SSL: True}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "wrong_account"
    _, url, provider, kind = transports.mcp_args[-1]
    assert url == NEW_URL
    assert kind is AuthKind.OAUTH
    assert await provider() == token_data()["access_token"]
    assert mock_config_entry.data[CONF_URL] == URL


# Permissions (scopes) the credentials lack

NO_RESERVATIONS = " ".join(s for s in OAUTH_SCOPES if s != "reservations:read")


def _missing(result: dict[str, Any], auth_kind: AuthKind) -> None:
    assert result["type"] is FlowResultType.MENU
    assert result["step_id"] == f"missing_scopes_{auth_kind.value}"
    retry = (
        "scopes_sign_in" if auth_kind is AuthKind.OAUTH else "scopes_change_credentials"
    )
    assert result["menu_options"] == ["scopes_continue", retry]


@pytest.mark.usefixtures("mock_discover")
async def test_api_key_missing_scopes(
    hass: HomeAssistant, transports: Transports
) -> None:
    """A key without optional scopes asks before creating the entry."""
    transports.rest.granted_scopes = frozenset(API_KEY_SCOPES) - {
        "reservations",
        "bucket-list",
    }
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "api_key"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_KEY: API_KEY}
    )
    _missing(result, AuthKind.API_KEY)
    assert result["description_placeholders"] == {"scopes": "reservations, bucket-list"}

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "scopes_change_credentials"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "api_key"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_KEY: API_KEY}
    )
    _missing(result, AuthKind.API_KEY)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "scopes_continue"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_API_KEY] == API_KEY


@pytest.mark.usefixtures("mock_discover")
async def test_api_key_missing_required_scope(
    hass: HomeAssistant, transports: Transports
) -> None:
    """A key that validates but lacks a required scope is refused."""
    transports.rest.granted_scopes = frozenset(API_KEY_SCOPES) - {"stats"}
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "api_key"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_KEY: API_KEY}
    )
    assert result["errors"] == {"base": "missing_scope"}
    assert result["description_placeholders"]["scope"] == "stats"


@pytest.mark.usefixtures("mock_discover")
async def test_client_credentials_missing_scopes(
    hass: HomeAssistant, transports: Transports
) -> None:
    """A machine client without optional scopes can retry or continue."""
    transports.mcp.granted_scopes = frozenset({"trips:read", "atlas:read"})
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "client_credentials"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"client_id": "machine", "client_secret": CLIENT_SECRET}
    )
    _missing(result, AuthKind.CLIENT_CREDENTIALS)
    assert "atlas:read" not in result["description_placeholders"]["scopes"]
    assert transports.mcp_kwargs[0]["scopes_provider"]() is None

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "scopes_change_credentials"}
    )
    assert result["step_id"] == "client_credentials"
    transports.mcp.granted_scopes = None
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"client_id": "machine", "client_secret": CLIENT_SECRET}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY


@pytest.mark.usefixtures("mock_discover")
async def test_back_to_menu_clears_unique_id(
    hass: HomeAssistant, transports: Transports
) -> None:
    """An API key entry does not keep the ID of a machine client left unused."""
    transports.mcp.granted_scopes = frozenset({"trips:read", "atlas:read"})
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "client_credentials"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"client_id": "machine", "client_secret": CLIENT_SECRET}
    )
    _missing(result, AuthKind.CLIENT_CREDENTIALS)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "scopes_change_credentials"}
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["step_id"] == "auth_method"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "api_key"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_KEY: API_KEY}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_AUTH_KIND] == "api_key"
    assert result["result"].unique_id is None


@pytest.mark.usefixtures("mock_discover")
async def test_client_credentials_missing_required_scope(
    hass: HomeAssistant, transports: Transports
) -> None:
    """Without trips:read TREK hides the tools; the scope is named."""
    transports.mcp.granted_scopes = frozenset({"atlas:read"})
    transports.mcp.errors["async_validate"] = TrekFeatureUnavailableError("tool")
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "client_credentials"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"client_id": "machine", "client_secret": CLIENT_SECRET}
    )
    assert result["errors"] == {"base": "missing_scope"}
    assert result["description_placeholders"]["scope"] == "trips:read"


@pytest.mark.usefixtures("current_request_with_host", "mock_discover")
async def test_oauth_missing_scopes(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    aioclient_mock: AiohttpClientMocker,
    transports: Transports,
    mock_register: AsyncMock,
    mock_revoke: AsyncMock,
) -> None:
    """An unticked scope on the consent page offers to sign in again."""
    transports.mcp.granted_scopes = frozenset(NO_RESERVATIONS.split())
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "oauth"}
    )
    token = NEW_TOKEN | {"scope": NO_RESERVATIONS}
    result = await _oauth_callback(
        hass, result, hass_client_no_auth, aioclient_mock, token=token
    )
    _missing(result, AuthKind.OAUTH)
    assert result["description_placeholders"] == {"scopes": "reservations:read"}
    assert transports.mcp_kwargs[0]["scopes_provider"]() == frozenset(
        NO_RESERVATIONS.split()
    )

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "scopes_sign_in"}
    )
    result = await _oauth_callback(
        hass, result, hass_client_no_auth, aioclient_mock, token=token
    )
    _missing(result, AuthKind.OAUTH)
    assert mock_register.call_count == 1
    assert mock_revoke.call_args_list == [_revoked("dcr-client-id", token)]

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "scopes_continue"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["token"]["scope"] == NO_RESERVATIONS
    await hass.async_block_till_done(wait_background_tasks=True)
    assert mock_revoke.call_count == 1
    implementations = await config_entry_oauth2_flow.async_get_implementations(
        hass, DOMAIN
    )
    assert "trek_dcr-client-id" in implementations


@pytest.mark.usefixtures("current_request_with_host", "mock_discover", "mock_register")
async def test_oauth_missing_required_scope(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    aioclient_mock: AiohttpClientMocker,
    transports: Transports,
) -> None:
    """A token without trips:read aborts and names the scope."""
    transports.mcp.granted_scopes = frozenset({"places:read"})
    transports.mcp.errors["async_validate"] = TrekFeatureUnavailableError("tool")
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "oauth"}
    )
    result = await _oauth_callback(hass, result, hass_client_no_auth, aioclient_mock)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "missing_scope"
    assert result["description_placeholders"]["scope"] == "trips:read"


async def test_reauth_scopes_api_key(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    transports: Transports,
) -> None:
    """The repair issue's reauth explains which scopes are missing."""
    mock_config_entry.add_to_hass(hass)
    result = await mock_config_entry.start_reauth_flow(
        hass,
        data={REAUTH_REASON: ISSUE_MISSING_SCOPES, REAUTH_MISSING: ["reservations"]},
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reauth_scopes_api_key"
    assert result["description_placeholders"]["scopes"] == "reservations"

    transports.rest.granted_scopes = frozenset(API_KEY_SCOPES) - {"accommodations"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_KEY: "trek_new"}
    )
    _missing(result, AuthKind.API_KEY)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "scopes_change_credentials"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reauth_scopes_api_key"

    transports.rest.granted_scopes = None
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_KEY: "trek_new"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert mock_config_entry.data[CONF_API_KEY] == "trek_new"
    assert REAUTH_REASON not in mock_config_entry.data
    assert REAUTH_MISSING not in mock_config_entry.data


async def test_reauth_scopes_without_missing(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry
) -> None:
    """Without missing scopes the regular reauth step is shown."""
    mock_config_entry.add_to_hass(hass)
    result = await mock_config_entry.start_reauth_flow(
        hass, data={REAUTH_REASON: ISSUE_MISSING_SCOPES}
    )
    assert result["step_id"] == "reauth_confirm"


@pytest.mark.parametrize("auth_kind", [AuthKind.CLIENT_CREDENTIALS])
async def test_reauth_client_credentials_missing_scopes(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    transports: Transports,
) -> None:
    """Machine credentials that still lack scopes can be kept."""
    mock_config_entry.add_to_hass(hass)
    transports.mcp.granted_scopes = frozenset({"trips:read"})
    result = await mock_config_entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"client_id": "machine-2", "client_secret": CLIENT_SECRET}
    )
    _missing(result, AuthKind.CLIENT_CREDENTIALS)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "scopes_continue"}
    )
    assert result["reason"] == "reauth_successful"
    assert mock_config_entry.data[CONF_OAUTH_CLIENT_ID] == "machine-2"


@pytest.mark.parametrize("auth_kind", [AuthKind.CLIENT_CREDENTIALS])
async def test_reauth_scopes_client_credentials(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    transports: Transports,
) -> None:
    """The repair issue's reauth asks for a client that may use the scopes."""
    mock_config_entry.add_to_hass(hass)
    result = await mock_config_entry.start_reauth_flow(
        hass,
        data={REAUTH_REASON: ISSUE_MISSING_SCOPES, REAUTH_MISSING: ["budget:read"]},
    )
    assert result["step_id"] == "reauth_scopes_client_credentials"
    assert result["description_placeholders"]["scopes"] == "budget:read"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"client_id": "machine-2", "client_secret": CLIENT_SECRET}
    )
    assert result["reason"] == "reauth_successful"
    assert mock_config_entry.data[CONF_OAUTH_CLIENT_ID] == "machine-2"


@pytest.mark.parametrize("auth_kind", [AuthKind.OAUTH])
@pytest.mark.usefixtures("current_request_with_host", "mock_discover")
async def test_reauth_scopes_oauth(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    hass_client_no_auth: ClientSessionGenerator,
    aioclient_mock: AiohttpClientMocker,
    transports: Transports,
    mock_register: AsyncMock,
    mock_revoke: AsyncMock,
) -> None:
    """Re-consent uses a new client each time and revokes unused tokens."""
    mock_config_entry.add_to_hass(hass)
    mock_register.side_effect = ["dcr-client-2", "dcr-client-3"]
    result = await mock_config_entry.start_reauth_flow(
        hass,
        data={
            REAUTH_REASON: ISSUE_MISSING_SCOPES,
            REAUTH_MISSING: ["reservations:read"],
        },
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reauth_scopes_oauth"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    transports.mcp.granted_scopes = frozenset(NO_RESERVATIONS.split())
    token = NEW_TOKEN | {"scope": NO_RESERVATIONS, "refresh_token": "trekrf_2"}
    result = await _oauth_callback(
        hass,
        result,
        hass_client_no_auth,
        aioclient_mock,
        client_id="dcr-client-2",
        token=token,
    )
    _missing(result, AuthKind.OAUTH)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "scopes_sign_in"}
    )
    assert mock_revoke.call_args_list == [_revoked("dcr-client-2", token)]
    transports.mcp.granted_scopes = None
    result = await _oauth_callback(
        hass, result, hass_client_no_auth, aioclient_mock, client_id="dcr-client-3"
    )
    assert result["reason"] == "reauth_successful"
    assert mock_config_entry.data["token"]["scope"] == NEW_TOKEN["scope"]
    assert mock_config_entry.data[CONF_OAUTH_CLIENT_ID] == "dcr-client-3"
    assert mock_config_entry.data["auth_implementation"] == "trek_dcr-client-3"
    assert mock_register.call_count == 2
    await hass.async_block_till_done(wait_background_tasks=True)
    assert mock_revoke.call_args_list == [
        _revoked("dcr-client-2", token),
        _revoked("dcr-client-id", token_data()),
    ]


@pytest.mark.parametrize("auth_kind", [AuthKind.OAUTH])
@pytest.mark.usefixtures("current_request_with_host", "mock_discover")
async def test_sign_in_registers_client_for_new_scopes(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    hass_client_no_auth: ClientSessionGenerator,
    aioclient_mock: AiohttpClientMocker,
    transports: Transports,
    mock_register: AsyncMock,
    mock_revoke: AsyncMock,
) -> None:
    """A scope added in a later version needs a client registered for it."""
    mock_config_entry.add_to_hass(hass)
    scopes = (*OAUTH_SCOPES, "future:read")
    mock_register.return_value = "dcr-client-2"
    with patch("custom_components.trek.const.OAUTH_SCOPES", scopes):
        result = await _reconfigure(hass, mock_config_entry, "reconfigure_sign_in")
        assert mock_register.call_args.kwargs["scopes"] == scopes
        query = parse_qs(urlsplit(result["url"]).query)
        assert query["scope"] == [" ".join(scopes)]
        result = await _oauth_callback(
            hass,
            result,
            hass_client_no_auth,
            aioclient_mock,
            client_id="dcr-client-2",
            token=NEW_TOKEN | {"scope": " ".join(scopes)},
        )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert mock_config_entry.data[CONF_OAUTH_CLIENT_ID] == "dcr-client-2"
    assert mock_config_entry.data[CONF_OAUTH_CLIENT_SCOPES] == list(scopes)
    assert mock_config_entry.data["auth_implementation"] == "trek_dcr-client-2"
    implementations = await config_entry_oauth2_flow.async_get_implementations(
        hass, DOMAIN
    )
    assert "trek_dcr-client-2" in implementations
    assert mock_revoke.call_args_list == [_revoked("dcr-client-id", token_data())]


@pytest.mark.parametrize("auth_kind", [AuthKind.OAUTH])
@pytest.mark.usefixtures("current_request_with_host", "mock_discover")
async def test_reauth_keeps_client_when_registration_fails(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    hass_client_no_auth: ClientSessionGenerator,
    aioclient_mock: AiohttpClientMocker,
    transports: Transports,
    mock_register: AsyncMock,
) -> None:
    """Automatic reauth falls back to the registered client."""
    mock_config_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(
        mock_config_entry,
        data={**mock_config_entry.data, CONF_OAUTH_CLIENT_SCOPES: ["trips:read"]},
    )
    mock_register.side_effect = TrekResponseError("no")
    result = await mock_config_entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    result = await _oauth_callback(hass, result, hass_client_no_auth, aioclient_mock)
    assert result["reason"] == "reauth_successful"
    assert mock_config_entry.data[CONF_OAUTH_CLIENT_ID] == "dcr-client-id"
    assert mock_config_entry.data[CONF_OAUTH_CLIENT_SCOPES] == ["trips:read"]


@pytest.mark.parametrize(
    ("discover_error", "register_error", "reason"),
    [
        (TrekConnectionError("down"), None, "oauth_error"),
        (None, TrekFeatureUnavailableError("no dcr"), "oauth_unavailable"),
        (None, OAuthRedirectRejectedError("http"), "redirect_uri_rejected"),
    ],
)
@pytest.mark.parametrize("auth_kind", [AuthKind.OAUTH])
@pytest.mark.usefixtures("current_request_with_host", "transports")
async def test_reconfigure_sign_in_needs_new_client(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_discover: AsyncMock,
    mock_register: AsyncMock,
    discover_error: Exception | None,
    register_error: Exception | None,
    reason: str,
) -> None:
    """Signing in again on request aborts when no new client can be made."""
    mock_config_entry.add_to_hass(hass)
    mock_discover.side_effect = discover_error
    mock_register.side_effect = register_error
    data = dict(mock_config_entry.data)
    result = await _reconfigure(hass, mock_config_entry, "reconfigure_sign_in")
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == reason
    assert mock_config_entry.data == data


@pytest.mark.parametrize("auth_kind", [AuthKind.OAUTH])
@pytest.mark.usefixtures("current_request_with_host", "mock_discover")
async def test_reconfigure_sign_in_oauth_new_client(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    hass_client_no_auth: ClientSessionGenerator,
    aioclient_mock: AiohttpClientMocker,
    transports: Transports,
    mock_register: AsyncMock,
    mock_revoke: AsyncMock,
) -> None:
    """Signing in again uses a new client so TREK asks for consent again."""
    mock_config_entry.add_to_hass(hass)
    mock_register.return_value = "dcr-client-2"
    mock_revoke.side_effect = TrekConnectionError("down")
    result = await _reconfigure(hass, mock_config_entry, "reconfigure_sign_in")
    assert mock_register.call_args.kwargs["scopes"] == OAUTH_SCOPES
    result = await _oauth_callback(
        hass, result, hass_client_no_auth, aioclient_mock, client_id="dcr-client-2"
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert mock_config_entry.data[CONF_OAUTH_CLIENT_ID] == "dcr-client-2"
    assert mock_config_entry.data["auth_implementation"] == "trek_dcr-client-2"
    assert mock_config_entry.data["token"]["access_token"] == NEW_TOKEN["access_token"]
    assert mock_revoke.call_args_list == [_revoked("dcr-client-id", token_data())]


@pytest.mark.parametrize("auth_kind", [AuthKind.OAUTH])
@pytest.mark.usefixtures("current_request_with_host", "mock_discover")
async def test_reconfigure_sign_in_oauth_cancelled(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    hass_client_no_auth: ClientSessionGenerator,
    aioclient_mock: AiohttpClientMocker,
    transports: Transports,
    mock_register: AsyncMock,
    mock_revoke: AsyncMock,
) -> None:
    """Cancelling keeps the entry and revokes a token that was not stored."""
    mock_config_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(
        mock_config_entry,
        data={**mock_config_entry.data, "token": {"token_type": "Bearer"}},
    )
    data = dict(mock_config_entry.data)
    mock_register.return_value = "dcr-client-2"

    result = await _reconfigure(hass, mock_config_entry, "reconfigure_sign_in")
    hass.config_entries.flow.async_abort(result["flow_id"])
    await hass.async_block_till_done(wait_background_tasks=True)
    assert not mock_revoke.called

    result = await _reconfigure(hass, mock_config_entry, "reconfigure_sign_in")
    transports.mcp.granted_scopes = frozenset(NO_RESERVATIONS.split())
    result = await _oauth_callback(
        hass, result, hass_client_no_auth, aioclient_mock, client_id="dcr-client-2"
    )
    _missing(result, AuthKind.OAUTH)
    hass.config_entries.flow.async_abort(result["flow_id"])
    await hass.async_block_till_done(wait_background_tasks=True)
    assert mock_config_entry.data == data
    assert mock_revoke.call_args_list == [_revoked("dcr-client-2", NEW_TOKEN)]

    # An old token without a refresh token has nothing to revoke.
    mock_revoke.reset_mock()
    result = await _reconfigure(hass, mock_config_entry, "reconfigure_sign_in")
    result = await _oauth_callback(
        hass, result, hass_client_no_auth, aioclient_mock, client_id="dcr-client-2"
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "scopes_continue"}
    )
    assert result["reason"] == "reconfigure_successful"
    assert mock_config_entry.data[CONF_OAUTH_CLIENT_ID] == "dcr-client-2"
    assert not mock_revoke.called


@pytest.mark.parametrize("auth_kind", [AuthKind.OAUTH])
@pytest.mark.usefixtures("current_request_with_host", "mock_discover")
async def test_reconfigure_sign_in_oauth_wrong_account(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    hass_client_no_auth: ClientSessionGenerator,
    aioclient_mock: AiohttpClientMocker,
    transports: Transports,
    mock_register: AsyncMock,
    mock_revoke: AsyncMock,
) -> None:
    """Signing in again as someone else is refused and that token revoked."""
    mock_config_entry.add_to_hass(hass)
    mock_register.return_value = "dcr-client-2"
    transports.mcp.account = TrekAccount(unique_id="3")
    result = await _reconfigure(hass, mock_config_entry, "reconfigure_sign_in")
    result = await _oauth_callback(
        hass, result, hass_client_no_auth, aioclient_mock, client_id="dcr-client-2"
    )
    assert result["reason"] == "wrong_account"
    assert mock_config_entry.data["token"] == token_data()
    assert mock_config_entry.data[CONF_OAUTH_CLIENT_ID] == "dcr-client-id"
    await hass.async_block_till_done(wait_background_tasks=True)
    assert mock_revoke.call_args_list == [_revoked("dcr-client-2", NEW_TOKEN)]


async def test_reconfigure_sign_in_api_key(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    transports: Transports,
) -> None:
    """A new API key can be entered from the reconfigure menu."""
    mock_config_entry.add_to_hass(hass)
    result = await _reconfigure(hass, mock_config_entry, "reconfigure_sign_in")
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reconfigure_sign_in"
    transports.rest.errors["async_validate"] = TrekAuthError("bad")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_KEY: "trek_bad"}
    )
    assert result["errors"] == {"base": "invalid_auth"}
    transports.rest.errors.clear()
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_KEY: "trek_new"}
    )
    assert result["reason"] == "reconfigure_successful"
    assert mock_config_entry.data[CONF_API_KEY] == "trek_new"


@pytest.mark.parametrize("auth_kind", [AuthKind.CLIENT_CREDENTIALS])
async def test_reconfigure_sign_in_client_credentials(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    transports: Transports,
) -> None:
    """New machine credentials can be entered from the reconfigure menu."""
    mock_config_entry.add_to_hass(hass)
    result = await _reconfigure(hass, mock_config_entry, "reconfigure_sign_in")
    assert result["step_id"] == "reconfigure_sign_in"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"client_id": "machine-3", "client_secret": CLIENT_SECRET}
    )
    assert result["reason"] == "reconfigure_successful"
    assert mock_config_entry.data[CONF_OAUTH_CLIENT_ID] == "machine-3"


# Options


async def test_options_flow(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry
) -> None:
    """Options store an integer interval and the archived and map flags."""
    mock_config_entry.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(mock_config_entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "init"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            OPT_SCAN_INTERVAL: 30.0,
            OPT_INCLUDE_ARCHIVED: True,
            OPT_SHOW_UNPLANNED_PLACES: True,
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert mock_config_entry.options == {
        OPT_SCAN_INTERVAL: 30,
        OPT_INCLUDE_ARCHIVED: True,
        OPT_SHOW_UNPLANNED_PLACES: True,
    }
