"""Config flow for TREK."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable, Mapping
from typing import Any, Final, override

import probatio as vol
from aiohttp import ClientSession
from homeassistant.config_entries import (
    SOURCE_REAUTH,
    SOURCE_RECONFIGURE,
    ConfigEntry,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_API_KEY, CONF_URL, CONF_VERIFY_SSL
from homeassistant.core import DOMAIN as HOMEASSISTANT_DOMAIN
from homeassistant.core import callback
from homeassistant.helpers import config_entry_oauth2_flow
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
from yarl import URL

from .api import (
    AuthKind,
    TrekAccount,
    TrekAuthError,
    TrekClient,
    TrekConnectionError,
    TrekDNSError,
    TrekError,
    TrekFeatureUnavailableError,
    TrekNotTrekError,
    TrekPermissionError,
    TrekRateLimitError,
    TrekServerError,
    TrekSSLError,
    TrekTimeoutError,
    TrekUnsupportedVersionError,
)
from .api.mcp_client import TrekMcpClient
from .api.oauth import (
    OAuthMetadata,
    OAuthRedirectRejectedError,
    async_discover,
    async_register_client,
    async_revoke_token,
)
from .api.rest import TrekRestClient
from .const import (
    CONF_AUTH_KIND,
    CONF_OAUTH_CLIENT_ID,
    CONF_OAUTH_CLIENT_SCOPES,
    CONF_OAUTH_CLIENT_SECRET,
    DEFAULT_SCAN_INTERVAL_MINUTES,
    DOMAIN,
    LEGACY_OAUTH_CLIENT_SCOPES,
    MAX_SCAN_INTERVAL_MINUTES,
    MIN_SCAN_INTERVAL_MINUTES,
    MIN_TREK_VERSION,
    OPT_INCLUDE_ARCHIVED,
    OPT_SCAN_INTERVAL,
    OPT_SHOW_UNPLANNED_PLACES,
    REQUIRED_API_KEY_SCOPES,
)
from .issues import (
    ISSUE_MISSING_SCOPES,
    REAUTH_MISSING,
    REAUTH_REASON,
    scope_placeholders,
)
from .oauth import (
    ClientCredentialsTokenSource,
    TrekOAuth2Implementation,
    authorize_url_for,
    oauth_session_token_provider,
    revocation_url_for,
    server_metadata,
    token_url_for,
)
from .scopes import (
    missing_required_scopes,
    missing_scopes,
    oauth_scopes,
    parse_scope,
)

_LOGGER = logging.getLogger(__name__)

CONF_CLIENT_ID = "client_id"
CONF_CLIENT_SECRET = "client_secret"  # noqa: S105
CONF_AUTH_IMPLEMENTATION = "auth_implementation"
CONF_TOKEN = "token"  # noqa: S105

_PASSWORD = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))
_URL = TextSelector(TextSelectorConfig(type=TextSelectorType.URL))

# Shown in the URL field's help text; hassfest wants URLs as placeholders.
EXAMPLE_URL = "https://trek.example.com"
URL_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_URL): _URL,
        vol.Required(CONF_VERIFY_SSL, default=True): BooleanSelector(),
    }
)
API_KEY_SCHEMA = vol.Schema({vol.Required(CONF_API_KEY): _PASSWORD})
CLIENT_CREDENTIALS_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_CLIENT_ID): TextSelector(),
        vol.Required(CONF_CLIENT_SECRET): _PASSWORD,
    }
)
# Setup forms: fields are optional so that submitting them empty returns to the
# sign-in menu (HA flows have no back button).
SETUP_API_KEY_SCHEMA = vol.Schema({vol.Optional(CONF_API_KEY): _PASSWORD})
SETUP_CLIENT_CREDENTIALS_SCHEMA = vol.Schema(
    {
        vol.Optional(CONF_CLIENT_ID): TextSelector(),
        vol.Optional(CONF_CLIENT_SECRET): _PASSWORD,
    }
)


def normalize_url(raw: str) -> str | None:
    """Return ``scheme://host[:port][/path]`` without a trailing slash.

    Credentials, query strings and fragments are dropped so no secret ends up
    in the entry.
    Returns ``None`` when the value is not an absolute HTTP(S) URL.
    """
    try:
        url = URL(raw.strip())
    except ValueError:
        return None
    if url.scheme not in ("http", "https") or not url.host:
        return None
    return str(url.with_user(None).with_query(None).with_fragment(None)).rstrip("/")


def _title(url: str, account: TrekAccount | None = None) -> str:
    if account is not None and account.username:
        return f"TREK ({account.username})"
    return f"TREK ({URL(url).host})"


def _unique_id(url: str, account: TrekAccount) -> str:
    return f"{url}#{account.unique_id}"


# Form error keys for connection problems, most specific first.
_CONNECTION_ERROR_KEYS: Final[tuple[tuple[type[TrekConnectionError], str], ...]] = (
    (TrekDNSError, "cannot_resolve"),
    (TrekSSLError, "ssl_error"),
    (TrekTimeoutError, "timeout_connect"),
    (TrekServerError, "server_error"),
)


def _error_key(err: Exception) -> str:
    """Map a validation error onto a form error key."""
    if isinstance(err, TrekAuthError):
        return "invalid_auth"
    if isinstance(err, TrekPermissionError):
        return "missing_scope"
    if isinstance(err, TrekRateLimitError):
        return "rate_limited"
    if isinstance(err, TrekConnectionError):
        _LOGGER.debug("Cannot connect to TREK: %s", err)
        for error_type, key in _CONNECTION_ERROR_KEYS:
            if isinstance(err, error_type):
                return key
        return "cannot_connect"
    if isinstance(err, TrekNotTrekError):
        return "not_trek"
    if isinstance(err, TrekUnsupportedVersionError):
        return "unsupported_version"
    if isinstance(err, TrekFeatureUnavailableError):
        return "mcp_unavailable"
    _LOGGER.exception("Unexpected error validating TREK")
    return "unknown"


def _placeholders(err: Exception | None = None, **extra: str) -> dict[str, str]:
    """Placeholders shared by the forms.

    ``scope`` names missing scopes; ``host`` and ``cause`` say which server
    could not be reached and why.
    """
    if isinstance(err, TrekPermissionError) and err.missing_scopes:
        scope = ", ".join(err.missing_scopes)
    else:
        scope = ", ".join(REQUIRED_API_KEY_SCOPES)
    host = cause = ""
    if isinstance(err, TrekConnectionError):
        host = err.host
        cause = err.detail or str(err) or type(err).__name__
    return {
        "scope": scope,
        "min_version": MIN_TREK_VERSION,
        "host": host,
        "cause": cause,
        **extra,
    }


class _FixedToken:
    """Token provider for an access token that was just obtained."""

    def __init__(self, token: str) -> None:
        self._token = token

    async def __call__(self) -> str:
        return self._token


type _Step = Callable[[], Awaitable[ConfigFlowResult]]


async def _async_validate(
    client: TrekClient,
) -> tuple[TrekAccount, frozenset[str] | None]:
    """Validate the credentials; return the account and the granted scopes.

    A missing required scope raises ``TrekPermissionError`` naming it, also
    when TREK hides the tools that need it (``TrekFeatureUnavailableError``).
    """
    try:
        account = await client.async_validate()
    except TrekFeatureUnavailableError:
        if missing := missing_required_scopes(client.auth_kind, client.granted_scopes):
            raise TrekPermissionError("Required scope missing", missing) from None
        raise
    finally:
        await client.async_close()
    granted = client.granted_scopes
    if missing := missing_required_scopes(client.auth_kind, granted):
        raise TrekPermissionError("Required scope missing", missing)
    return account, granted


class TrekConfigFlow(config_entry_oauth2_flow.AbstractOAuth2FlowHandler, domain=DOMAIN):
    """Handle a TREK config flow."""

    DOMAIN = DOMAIN
    VERSION = 1

    def __init__(self) -> None:
        """Initialise the flow."""
        super().__init__()
        self._url = ""
        self._verify_ssl = True
        self._metadata: OAuthMetadata | None = None
        self._oauth_client_id = ""
        self._oauth_client_scopes: tuple[str, ...] = ()
        self._revocation_url: str | None = None
        # A token this flow obtained but has not stored: (client ID, token).
        self._pending_token: tuple[str, Mapping[str, Any]] | None = None
        # Both are replaced before the missing scopes menu is shown.
        self._scope_finish: _Step = self.async_step_user
        self._scope_retry: _Step = self.async_step_user
        self._scope_missing: tuple[str, ...] = ()
        self._reauth_placeholders: dict[str, str] = {}

    @property
    @override
    def logger(self) -> logging.Logger:
        """Return the logger used by the OAuth2 helper."""
        return _LOGGER

    @staticmethod
    @callback
    @override
    def async_get_options_flow(config_entry: ConfigEntry) -> TrekOptionsFlow:
        """Return the options flow."""
        return TrekOptionsFlow()

    def _session(self) -> ClientSession:
        return async_get_clientsession(self.hass, self._verify_ssl)

    async def _async_check_url(
        self, user_input: dict[str, Any], errors: dict[str, str]
    ) -> str | None:
        """Normalise and store the submitted address; fill ``errors``."""
        url = normalize_url(user_input[CONF_URL])
        if url is None:
            errors[CONF_URL] = "invalid_url"
            return None
        self._url = url
        self._verify_ssl = user_input[CONF_VERIFY_SSL]
        return url

    # Server and credential type

    @override
    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the TREK address and check that it is TREK."""
        errors: dict[str, str] = {}
        placeholders = _placeholders(example_url=EXAMPLE_URL)
        if user_input is not None and (
            url := await self._async_check_url(user_input, errors)
        ):
            try:
                self._metadata = server_metadata(
                    await async_discover(self._session(), url), url
                )
            except TrekFeatureUnavailableError:
                # TREK without OAuth metadata still accepts API keys.
                self._metadata = None
            except Exception as err:
                errors["base"] = _error_key(err)
                placeholders = _placeholders(err, example_url=EXAMPLE_URL)
            if not errors:
                return await self.async_step_auth_method()
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                URL_SCHEMA, user_input or {}
            ),
            errors=errors,
            description_placeholders=placeholders,
        )

    async def async_step_auth_method(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Let the user pick a credential type."""
        # Credentials validated earlier in this flow but not used may have
        # set the unique ID of another account.
        await self.async_set_unique_id(None)
        return self.async_show_menu(
            step_id="auth_method",
            menu_options=["oauth", "api_key", "client_credentials"],
        )

    # Scopes the credentials lack

    async def _async_check_scopes(
        self,
        auth_kind: AuthKind,
        granted: frozenset[str] | None,
        finish: _Step,
        retry: _Step,
    ) -> ConfigFlowResult:
        """Finish, or first ask what to do when optional scopes are missing."""
        missing = missing_scopes(auth_kind, granted)
        if not missing:
            return await finish()
        self._scope_finish = finish
        self._scope_retry = retry
        self._scope_missing = missing
        if auth_kind is AuthKind.OAUTH:
            return await self.async_step_missing_scopes_oauth()
        if auth_kind is AuthKind.API_KEY:
            return await self.async_step_missing_scopes_api_key()
        return await self.async_step_missing_scopes_client_credentials()

    # One menu per credential type: the scope names and what to do differ.
    # The translations explain the scopes, as placeholders are not translated
    # for the viewer.

    async def async_step_missing_scopes_oauth(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Name the permissions not granted on TREK's consent page."""
        return self._missing_scopes_menu("missing_scopes_oauth", "scopes_sign_in")

    async def async_step_missing_scopes_api_key(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Name the scopes the API key lacks."""
        return self._missing_scopes_menu(
            "missing_scopes_api_key", "scopes_change_credentials"
        )

    async def async_step_missing_scopes_client_credentials(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Name the scopes the machine client may not use."""
        return self._missing_scopes_menu(
            "missing_scopes_client_credentials", "scopes_change_credentials"
        )

    def _missing_scopes_menu(self, step_id: str, retry: str) -> ConfigFlowResult:
        return self.async_show_menu(
            step_id=step_id,
            menu_options=["scopes_continue", retry],
            description_placeholders=scope_placeholders(self._scope_missing),
        )

    async def async_step_scopes_continue(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Keep the credentials and go without the affected features."""
        return await self._scope_finish()

    async def async_step_scopes_sign_in(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Sign in again to allow the missing scopes."""
        await self._async_discard_pending_token()
        return await self._scope_retry()

    async def async_step_scopes_change_credentials(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Enter other credentials that hold the missing scopes."""
        return await self.async_step_scopes_sign_in()

    # API key and machine client

    async def async_step_api_key(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Set up with a TREK integration API key."""
        errors: dict[str, str] = {}
        placeholders = _placeholders()
        if user_input is not None:
            api_key = user_input.get(CONF_API_KEY, "").strip()
            if not api_key:
                return await self.async_step_auth_method()
            self._async_abort_entries_match(
                {CONF_URL: self._url, CONF_API_KEY: api_key}
            )
            try:
                _, granted = await _async_validate(
                    TrekRestClient(self._session(), self._url, api_key)
                )
            except Exception as err:
                errors["base"] = _error_key(err)
                placeholders = _placeholders(err)
            else:
                data = {
                    CONF_URL: self._url,
                    CONF_VERIFY_SSL: self._verify_ssl,
                    CONF_AUTH_KIND: AuthKind.API_KEY.value,
                    CONF_API_KEY: api_key,
                }

                async def _finish() -> ConfigFlowResult:
                    return self.async_create_entry(title=_title(self._url), data=data)

                return await self._async_check_scopes(
                    AuthKind.API_KEY, granted, _finish, self.async_step_api_key
                )
        return self.async_show_form(
            step_id="api_key",
            data_schema=SETUP_API_KEY_SCHEMA,
            errors=errors,
            description_placeholders=placeholders,
        )

    async def _async_validate_client_credentials(
        self, url: str, client_id: str, client_secret: str
    ) -> tuple[TrekAccount, frozenset[str] | None]:
        session = self._session()
        source = ClientCredentialsTokenSource(
            session,
            self._metadata.token_endpoint if self._metadata else token_url_for(url),
            client_id,
            client_secret,
        )
        return await _async_validate(
            TrekMcpClient(
                session,
                url,
                source.async_get_token,
                AuthKind.CLIENT_CREDENTIALS,
                scopes_provider=lambda: source.granted_scopes,
            )
        )

    async def _async_submit_client_credentials(
        self,
        user_input: dict[str, Any],
        errors: dict[str, str],
        placeholders: dict[str, str],
    ) -> tuple[dict[str, str], TrekAccount, frozenset[str] | None] | None:
        """Validate submitted machine credentials, filling ``errors`` on failure.

        Returns the entry data for the credentials, the account and the
        granted scopes.
        """
        client_id = user_input[CONF_CLIENT_ID].strip()
        client_secret = user_input[CONF_CLIENT_SECRET].strip()
        try:
            account, granted = await self._async_validate_client_credentials(
                self._url, client_id, client_secret
            )
        except Exception as err:
            errors["base"] = _error_key(err)
            placeholders |= _placeholders(err)
            return None
        data = {
            CONF_OAUTH_CLIENT_ID: client_id,
            CONF_OAUTH_CLIENT_SECRET: client_secret,
        }
        return data, account, granted

    def _client_credentials_form(
        self,
        step_id: str,
        user_input: dict[str, Any] | None,
        errors: dict[str, str],
        placeholders: dict[str, str],
        schema: vol.Schema = CLIENT_CREDENTIALS_SCHEMA,
    ) -> ConfigFlowResult:
        return self.async_show_form(
            step_id=step_id,
            data_schema=self.add_suggested_values_to_schema(
                schema,
                {CONF_CLIENT_ID: (user_input or {}).get(CONF_CLIENT_ID)},
            ),
            errors=errors,
            description_placeholders=placeholders,
        )

    async def async_step_client_credentials(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Set up with an OAuth machine client created in TREK."""
        errors: dict[str, str] = {}
        placeholders = _placeholders()
        if user_input is not None:
            client_id = user_input.get(CONF_CLIENT_ID, "").strip()
            client_secret = user_input.get(CONF_CLIENT_SECRET, "").strip()
            if not client_id and not client_secret:
                return await self.async_step_auth_method()
            if not client_id or not client_secret:
                errors["base"] = "credentials_incomplete"
        if (
            user_input is not None
            and not errors
            and (
                result := await self._async_submit_client_credentials(
                    user_input, errors, placeholders
                )
            )
        ):
            credentials, account, granted = result
            await self.async_set_unique_id(_unique_id(self._url, account))
            self._abort_if_unique_id_configured()

            async def _finish() -> ConfigFlowResult:
                return self.async_create_entry(
                    title=_title(self._url, account),
                    data={
                        CONF_URL: self._url,
                        CONF_VERIFY_SSL: self._verify_ssl,
                        CONF_AUTH_KIND: AuthKind.CLIENT_CREDENTIALS.value,
                        **credentials,
                    },
                )

            return await self._async_check_scopes(
                AuthKind.CLIENT_CREDENTIALS,
                granted,
                _finish,
                self.async_step_client_credentials,
            )
        return self._client_credentials_form(
            "client_credentials",
            user_input,
            errors,
            placeholders,
            SETUP_CLIENT_CREDENTIALS_SCHEMA,
        )

    # OAuth authorization code with PKCE

    async def _async_register_client(self, metadata: OAuthMetadata) -> str:
        """Register a public client for the scopes this version requests."""
        scopes = oauth_scopes()
        client_id = await async_register_client(
            self._session(),
            metadata,
            redirect_uri=config_entry_oauth2_flow.async_get_redirect_uri(self.hass),
            scopes=scopes,
        )
        self._oauth_client_scopes = scopes
        return client_id

    def _start_oauth(
        self, client_id: str, authorize_url: str, token_url: str
    ) -> Awaitable[ConfigFlowResult]:
        """Open TREK's consent page for a registered client.

        A new implementation is created every time because the PKCE verifier
        is generated when it is constructed.
        """
        self._oauth_client_id = client_id
        self.flow_impl = TrekOAuth2Implementation(
            self.hass,
            client_id,
            authorize_url,
            token_url,
            verify_ssl=self._verify_ssl,
        )
        return self.async_step_auth()

    def _registration_abort(self, err: TrekError) -> ConfigFlowResult:
        """Abort because TREK refused to register a client."""
        if isinstance(err, OAuthRedirectRejectedError):
            return self.async_abort(
                reason="redirect_uri_rejected",
                description_placeholders={
                    "redirect_uri": config_entry_oauth2_flow.async_get_redirect_uri(
                        self.hass
                    )
                },
            )
        if isinstance(err, TrekFeatureUnavailableError):
            return self.async_abort(reason="oauth_unavailable")
        if isinstance(err, TrekRateLimitError):
            return self.async_abort(reason="registration_rate_limited")
        _LOGGER.debug("Client registration failed: %s", err)
        return self.async_abort(reason="oauth_error", translation_domain=DOMAIN)

    async def _async_revoke_token(
        self, client_id: str, token: Mapping[str, Any]
    ) -> None:
        """Revoke a token at TREK, best effort.

        Revoking the refresh token also ends its access token and the MCP
        sessions of that client.
        """
        if not (raw := token.get("refresh_token") or token.get("access_token")):
            return
        try:
            await async_revoke_token(
                self._session(),
                self._revocation_url or revocation_url_for(self._url),
                client_id,
                raw,
            )
        except TrekError as err:
            _LOGGER.debug("Revoking a token of client %s failed: %s", client_id, err)

    async def _async_discard_pending_token(self) -> None:
        """Revoke the token this flow obtained but will not store."""
        if pending := self._pending_token:
            self._pending_token = None
            await self._async_revoke_token(*pending)

    @callback
    @override
    def async_remove(self) -> None:
        """Revoke an unstored token when the flow is cancelled or aborted."""
        if self._pending_token:
            self.hass.async_create_background_task(
                self._async_discard_pending_token(), "trek revoke unused token"
            )

    async def async_step_oauth(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Register a public client with TREK, then start the browser flow."""
        if self._metadata is None:
            return self.async_abort(reason="oauth_unavailable")
        try:
            client_id = await self._async_register_client(self._metadata)
        except TrekError as err:
            return self._registration_abort(err)
        metadata = self._metadata
        self._revocation_url = metadata.revocation_endpoint

        async def _consent() -> ConfigFlowResult:
            return await self._start_oauth(
                client_id, metadata.authorization_endpoint, metadata.token_endpoint
            )

        self._scope_retry = _consent
        return await _consent()

    @override
    async def async_oauth_create_entry(self, data: dict[str, Any]) -> ConfigFlowResult:
        """Identify the account behind the new token and store it."""
        token: dict[str, Any] = data[CONF_TOKEN]
        self._pending_token = (self._oauth_client_id, token)
        try:
            account, granted = await _async_validate(
                TrekMcpClient(
                    self._session(),
                    self._url,
                    _FixedToken(token["access_token"]),
                    AuthKind.OAUTH,
                    scopes_provider=lambda: parse_scope(token.get("scope")),
                )
            )
        except TrekPermissionError as err:
            return self.async_abort(
                reason="missing_scope", description_placeholders=_placeholders(err)
            )
        except TrekFeatureUnavailableError:
            return self.async_abort(reason="mcp_unavailable")
        except TrekUnsupportedVersionError:
            return self.async_abort(
                reason="unsupported_version",
                description_placeholders=_placeholders(),
            )
        except TrekError as err:
            _LOGGER.debug("Validating the OAuth token failed: %s", err)
            return self.async_abort(reason="oauth_error", translation_domain=DOMAIN)

        await self.async_set_unique_id(_unique_id(self._url, account))
        if self.source in (SOURCE_REAUTH, SOURCE_RECONFIGURE):
            self._abort_if_unique_id_mismatch(reason="wrong_account")
            entry = self._get_entry()
            updates: dict[str, Any] = {CONF_TOKEN: token}
            if self._oauth_client_id != entry.data[CONF_OAUTH_CLIENT_ID]:
                # A client registered for scopes added since setup.
                updates |= {
                    CONF_AUTH_IMPLEMENTATION: data[CONF_AUTH_IMPLEMENTATION],
                    CONF_OAUTH_CLIENT_ID: self._oauth_client_id,
                    CONF_OAUTH_CLIENT_SCOPES: list(self._oauth_client_scopes),
                }

            async def _update() -> ConfigFlowResult:
                return await self._async_store_oauth_token(entry, updates)

            async def _again() -> ConfigFlowResult:
                return await self._async_reauth_oauth(entry, new_client=True)

            return await self._async_check_scopes(
                AuthKind.OAUTH, granted, _update, _again
            )

        self._abort_if_unique_id_configured()

        async def _create() -> ConfigFlowResult:
            self._pending_token = None
            self.async_register_implementation(
                self.hass,
                self.flow_impl,  # type: ignore[arg-type]
            )
            return self.async_create_entry(
                title=_title(self._url, account),
                data={
                    CONF_URL: self._url,
                    CONF_VERIFY_SSL: self._verify_ssl,
                    CONF_AUTH_KIND: AuthKind.OAUTH.value,
                    CONF_AUTH_IMPLEMENTATION: data[CONF_AUTH_IMPLEMENTATION],
                    CONF_TOKEN: token,
                    CONF_OAUTH_CLIENT_ID: self._oauth_client_id,
                    CONF_OAUTH_CLIENT_SCOPES: list(self._oauth_client_scopes),
                },
            )

        return await self._async_check_scopes(
            AuthKind.OAUTH, granted, _create, self._scope_retry
        )

    async def _async_store_oauth_token(
        self, entry: ConfigEntry, updates: dict[str, Any]
    ) -> ConfigFlowResult:
        """Store a new token on an existing entry.

        With a new client the old refresh token is revoked once the entry has
        been reloaded with the new one, so TREK ends the old session.
        """
        self._pending_token = None
        if CONF_OAUTH_CLIENT_ID not in updates:
            return self.async_update_reload_and_abort(entry, data_updates=updates)
        old_client_id: str = entry.data[CONF_OAUTH_CLIENT_ID]
        old_token: Mapping[str, Any] = entry.data.get(CONF_TOKEN) or {}
        self.async_register_implementation(
            self.hass,
            self.flow_impl,  # type: ignore[arg-type]
        )
        self.hass.config_entries.async_update_entry(
            entry, data={**entry.data, **updates}
        )
        await self.hass.config_entries.async_reload(entry.entry_id)
        await self._async_revoke_token(old_client_id, old_token)
        return self.async_abort(
            reason="reconfigure_successful"
            if self.source == SOURCE_RECONFIGURE
            else "reauth_successful",
            translation_domain=HOMEASSISTANT_DOMAIN,
        )

    # Reauthentication and signing in again

    def _get_entry(self) -> ConfigEntry:
        """Return the entry of a reauth or reconfigure flow."""
        if self.source == SOURCE_REAUTH:
            return self._get_reauth_entry()
        return self._get_reconfigure_entry()

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Start reauthentication when TREK rejects the credentials.

        The missing scopes repair issue starts it too, to grant more scopes.
        """
        self._url = entry_data[CONF_URL]
        self._verify_ssl = entry_data.get(CONF_VERIFY_SSL, True)
        if entry_data.get(REAUTH_REASON) == ISSUE_MISSING_SCOPES and (
            missing := tuple(entry_data.get(REAUTH_MISSING, ()))
        ):
            self._reauth_placeholders = scope_placeholders(missing)
            auth_kind = AuthKind(entry_data[CONF_AUTH_KIND])
            return await self._async_sign_in_step(
                f"reauth_scopes_{auth_kind.value}", None
            )
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for new credentials, or confirm signing in again."""
        return await self._async_sign_in_step("reauth_confirm", user_input)

    async def async_step_reauth_scopes_oauth(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Sign in again to allow the scopes the token lacks."""
        return await self._async_sign_in_step("reauth_scopes_oauth", user_input)

    async def async_step_reauth_scopes_api_key(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for an API key that holds the scopes the current one lacks."""
        return await self._async_sign_in_step("reauth_scopes_api_key", user_input)

    async def async_step_reauth_scopes_client_credentials(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for a machine client that may use the missing scopes."""
        return await self._async_sign_in_step(
            "reauth_scopes_client_credentials", user_input
        )

    async def _async_sign_in_step(
        self, step_id: str, user_input: dict[str, Any] | None
    ) -> ConfigFlowResult:
        """Replace the credentials of the entry being reauthenticated or reconfigured.

        OAuth confirms first (except when reconfiguring, which the user chose
        from a menu) and then opens TREK's consent page. API keys and machine
        clients ask for new credentials.
        """
        entry = self._get_entry()
        auth_kind = AuthKind(entry.data[CONF_AUTH_KIND])
        placeholders = _placeholders(title=entry.title, scopes="")
        placeholders |= self._reauth_placeholders

        async def _again() -> ConfigFlowResult:
            return await self._async_sign_in_step(step_id, None)

        if auth_kind is AuthKind.OAUTH:
            if user_input is None and self.source == SOURCE_REAUTH:
                return self.async_show_form(
                    step_id=step_id, description_placeholders=placeholders
                )
            # TREK skips the consent page when the client already holds
            # consent for the requested scopes, so signing in again on the
            # user's request uses a new client.
            return await self._async_reauth_oauth(
                entry, new_client=step_id != "reauth_confirm"
            )

        errors: dict[str, str] = {}
        if auth_kind is AuthKind.CLIENT_CREDENTIALS:
            if user_input is not None and (
                result := await self._async_submit_client_credentials(
                    user_input, errors, placeholders
                )
            ):
                credentials, account, granted = result
                await self.async_set_unique_id(_unique_id(self._url, account))
                self._abort_if_unique_id_mismatch(reason="wrong_account")

                async def _update_client() -> ConfigFlowResult:
                    return self.async_update_reload_and_abort(
                        entry, data_updates=credentials
                    )

                return await self._async_check_scopes(
                    auth_kind, granted, _update_client, _again
                )
            return self._client_credentials_form(
                step_id,
                user_input or {CONF_CLIENT_ID: entry.data[CONF_OAUTH_CLIENT_ID]},
                errors,
                placeholders,
            )

        if user_input is not None:
            api_key = user_input[CONF_API_KEY].strip()
            # Like setup, but the entry may keep its own key.
            if any(
                other.entry_id != entry.entry_id
                and other.data.get(CONF_URL) == self._url
                and other.data.get(CONF_API_KEY) == api_key
                for other in self._async_current_entries(include_ignore=False)
            ):
                return self.async_abort(reason="already_configured")
            try:
                _, granted = await _async_validate(
                    TrekRestClient(self._session(), self._url, api_key)
                )
            except Exception as err:
                errors["base"] = _error_key(err)
                placeholders |= _placeholders(err)
            else:

                async def _update_key() -> ConfigFlowResult:
                    return self.async_update_reload_and_abort(
                        entry, data_updates={CONF_API_KEY: api_key}
                    )

                return await self._async_check_scopes(
                    auth_kind, granted, _update_key, _again
                )
        return self.async_show_form(
            step_id=step_id,
            data_schema=API_KEY_SCHEMA,
            errors=errors,
            description_placeholders=placeholders,
        )

    async def _async_reauth_oauth(
        self, entry: ConfigEntry, *, new_client: bool = False
    ) -> ConfigFlowResult:
        """Sign in again, with a new client when ``new_client`` is set.

        Otherwise the client registered during setup is reused. TREK only
        grants the scopes a client was registered for, so a new client is
        registered too when this version requests more. The entry only
        changes once the new sign-in has succeeded.
        """
        self._oauth_client_scopes = tuple(
            entry.data.get(CONF_OAUTH_CLIENT_SCOPES, LEGACY_OAUTH_CLIENT_SCOPES)
        )
        client_id: str = entry.data[CONF_OAUTH_CLIENT_ID]
        try:
            metadata = server_metadata(
                await async_discover(self._session(), self._url), self._url
            )
        except TrekError as err:
            if new_client:
                return self._registration_abort(err)
            _LOGGER.debug("OAuth discovery failed, using default endpoints: %s", err)
            return await self._start_oauth(
                client_id, authorize_url_for(self._url), token_url_for(self._url)
            )
        self._revocation_url = metadata.revocation_endpoint
        if new_client or not set(oauth_scopes()) <= set(self._oauth_client_scopes):
            try:
                client_id = await self._async_register_client(metadata)
            except TrekError as err:
                if new_client:
                    return self._registration_abort(err)
                _LOGGER.debug("Registering a client for new scopes failed: %s", err)
        return await self._start_oauth(
            client_id, metadata.authorization_endpoint, metadata.token_endpoint
        )

    # Reconfiguration

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Let the user change the address or sign in again."""
        return self.async_show_menu(
            step_id="reconfigure",
            menu_options=["reconfigure_url", "reconfigure_sign_in"],
        )

    async def async_step_reconfigure_sign_in(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Sign in again, for example to grant scopes added in a new version."""
        entry = self._get_reconfigure_entry()
        self._url = entry.data[CONF_URL]
        self._verify_ssl = entry.data.get(CONF_VERIFY_SSL, True)
        return await self._async_sign_in_step("reconfigure_sign_in", user_input)

    async def async_step_reconfigure_url(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the TREK address or TLS verification."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        placeholders = _placeholders(example_url=EXAMPLE_URL)
        if user_input is not None and (
            url := await self._async_check_url(user_input, errors)
        ):
            try:
                account = await self._async_validate_existing(entry, url)
            except Exception as err:
                errors["base"] = _error_key(err)
                placeholders = _placeholders(err, example_url=EXAMPLE_URL)
            else:
                return await self._async_finish_reconfigure(entry, url, account)
        return self.async_show_form(
            step_id="reconfigure_url",
            data_schema=self.add_suggested_values_to_schema(
                URL_SCHEMA,
                user_input
                or {
                    CONF_URL: entry.data[CONF_URL],
                    CONF_VERIFY_SSL: entry.data.get(CONF_VERIFY_SSL, True),
                },
            ),
            errors=errors,
            description_placeholders=placeholders,
        )

    async def _async_validate_existing(
        self, entry: ConfigEntry, url: str
    ) -> TrekAccount:
        """Validate the entry's credentials against a new address."""
        auth_kind = AuthKind(entry.data[CONF_AUTH_KIND])
        if auth_kind is AuthKind.API_KEY:
            account, _ = await _async_validate(
                TrekRestClient(self._session(), url, entry.data[CONF_API_KEY])
            )
            return account
        if auth_kind is AuthKind.CLIENT_CREDENTIALS:
            account, _ = await self._async_validate_client_credentials(
                url,
                entry.data[CONF_OAUTH_CLIENT_ID],
                entry.data[CONF_OAUTH_CLIENT_SECRET],
            )
            return account
        implementation = TrekOAuth2Implementation(
            self.hass,
            entry.data[CONF_OAUTH_CLIENT_ID],
            authorize_url_for(url),
            token_url_for(url),
            verify_ssl=self._verify_ssl,
        )
        oauth_session = config_entry_oauth2_flow.OAuth2Session(
            self.hass, entry, implementation
        )
        account, _ = await _async_validate(
            TrekMcpClient(
                self._session(),
                url,
                oauth_session_token_provider(oauth_session),
                auth_kind,
            )
        )
        return account

    async def _async_finish_reconfigure(
        self, entry: ConfigEntry, url: str, account: TrekAccount
    ) -> ConfigFlowResult:
        unique_id = entry.unique_id
        if unique_id is None:
            self._async_abort_entries_match(
                {CONF_URL: url, CONF_API_KEY: entry.data[CONF_API_KEY]}
            )
        else:
            if unique_id.rsplit("#", 1)[-1] != account.unique_id:
                return self.async_abort(reason="wrong_account")
            unique_id = _unique_id(url, account)
            if unique_id != entry.unique_id:
                await self.async_set_unique_id(unique_id)
                self._abort_if_unique_id_configured()
        title = entry.title
        if title == _title(entry.data[CONF_URL]):
            title = _title(url)
        return self.async_update_reload_and_abort(
            entry,
            unique_id=unique_id,
            title=title,
            data_updates={CONF_URL: url, CONF_VERIFY_SSL: self._verify_ssl},
        )


class TrekOptionsFlow(OptionsFlowWithReload):
    """Polling interval, archived trips and unplanned places on the map."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage the options."""
        if user_input is not None:
            return self.async_create_entry(
                data={
                    OPT_SCAN_INTERVAL: int(user_input[OPT_SCAN_INTERVAL]),
                    OPT_INCLUDE_ARCHIVED: user_input[OPT_INCLUDE_ARCHIVED],
                    OPT_SHOW_UNPLANNED_PLACES: user_input[OPT_SHOW_UNPLANNED_PLACES],
                }
            )
        options = self.config_entry.options
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        OPT_SCAN_INTERVAL,
                        default=options.get(
                            OPT_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL_MINUTES
                        ),
                    ): NumberSelector(
                        NumberSelectorConfig(
                            min=MIN_SCAN_INTERVAL_MINUTES,
                            max=MAX_SCAN_INTERVAL_MINUTES,
                            step=1,
                            mode=NumberSelectorMode.BOX,
                            unit_of_measurement="min",
                        )
                    ),
                    vol.Required(
                        OPT_INCLUDE_ARCHIVED,
                        default=options.get(OPT_INCLUDE_ARCHIVED, False),
                    ): BooleanSelector(),
                    vol.Required(
                        OPT_SHOW_UNPLANNED_PLACES,
                        default=options.get(OPT_SHOW_UNPLANNED_PLACES, False),
                    ): BooleanSelector(),
                }
            ),
        )
