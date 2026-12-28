"""Build the TREK client for a config entry."""

from __future__ import annotations

from homeassistant.const import CONF_API_KEY, CONF_URL, CONF_VERIFY_SSL
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_entry_oauth2_flow
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import AuthKind, TrekClient
from .api.mcp_client import TrekMcpClient
from .api.rest import TrekRestClient
from .const import CONF_AUTH_KIND, CONF_OAUTH_CLIENT_ID, CONF_OAUTH_CLIENT_SECRET
from .data import TrekConfigEntry
from .oauth import (
    ClientCredentialsTokenSource,
    async_register_entry_implementation,
    oauth_session_token_provider,
    token_url_for,
)
from .scopes import parse_scope


async def async_create_client(
    hass: HomeAssistant, entry: TrekConfigEntry
) -> TrekClient:
    """Return the client that matches the entry's credential type."""
    url: str = entry.data[CONF_URL]
    session = async_get_clientsession(hass, entry.data.get(CONF_VERIFY_SSL, True))
    auth_kind = AuthKind(entry.data[CONF_AUTH_KIND])

    if auth_kind is AuthKind.API_KEY:
        return TrekRestClient(session, url, entry.data[CONF_API_KEY])

    if auth_kind is AuthKind.OAUTH:
        async_register_entry_implementation(hass, entry.data)
        implementation = (
            await config_entry_oauth2_flow.async_get_config_entry_implementation(
                hass, entry
            )
        )
        oauth_session = config_entry_oauth2_flow.OAuth2Session(
            hass, entry, implementation
        )
        return TrekMcpClient(
            session,
            url,
            oauth_session_token_provider(oauth_session),
            auth_kind,
            # Read the stored token each time: a refresh may change its scopes.
            scopes_provider=lambda: parse_scope(entry.data["token"].get("scope")),
        )

    source = ClientCredentialsTokenSource(
        session,
        token_url_for(url),
        entry.data[CONF_OAUTH_CLIENT_ID],
        entry.data[CONF_OAUTH_CLIENT_SECRET],
    )
    return TrekMcpClient(
        session,
        url,
        source.async_get_token,
        auth_kind,
        scopes_provider=lambda: source.granted_scopes,
    )
