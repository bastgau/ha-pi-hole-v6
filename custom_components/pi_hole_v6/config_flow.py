"""Config flow to configure the Pi-hole V6 integration."""

from __future__ import annotations

import logging
import ssl
from typing import TYPE_CHECKING, Any, Literal

import probatio

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import (
    CONF_NAME,
    CONF_PASSWORD,
    CONF_URL,
)
from homeassistant.core import callback
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import Api as ClientAPI
from .certificate import async_get_certificate_fingerprint, format_fingerprint
from .const import (
    CONF_CERT_FINGERPRINT,
    CONF_DEVICE_TRACKER_CONSIDER_HOME,
    CONF_DEVICE_TRACKER_MAC_LIST,
    CONF_DEVICE_TRACKER_STALE_DAYS,
    CONF_DEVICE_TRACKER_WHITELIST,
    CONF_ENABLE_DEVICE_TRACKER,
    CONF_UPDATE_INTERVAL_LIVE,
    CONF_UPDATE_INTERVAL_PRESENCE,
    CONF_UPDATE_INTERVAL_STATS,
    CONF_VERIFY_SSL,
    CONFIG_ENTRY_VERSION,
    DEFAULT_DEVICE_TRACKER_CONSIDER_HOME,
    DEFAULT_DEVICE_TRACKER_MAC_LIST,
    DEFAULT_DEVICE_TRACKER_STALE_DAYS,
    DEFAULT_DEVICE_TRACKER_WHITELIST,
    DEFAULT_ENABLE_DEVICE_TRACKER,
    DEFAULT_NAME,
    DEFAULT_PASSWORD,
    DEFAULT_UPDATE_INTERVAL_PRESENCE,
    DEFAULT_URL,
    DEFAULT_VERIFY_SSL,
    DOMAIN,
    EXAMPLE_URL,
    LEGACY_VERIFY_SSL,
    MAX_DEVICE_TRACKER_CONSIDER_HOME,
    MAX_DEVICE_TRACKER_STALE_DAYS,
    MAX_UPDATE_INTERVAL_PRESENCE,
    MIN_DEVICE_TRACKER_CONSIDER_HOME,
    MIN_TIME_BETWEEN_UPDATES_LIVE,
    MIN_TIME_BETWEEN_UPDATES_STATS,
    MIN_UPDATE_INTERVAL_PRESENCE,
)
from .exceptions import (
    CertificateChangedError,
    CertificateError,
    ClientConnectorError,
    ContentTypeError,
    ForbiddenError,
    MethodNotAllowedError,
    NotFoundError,
    UnauthorizedError,
)

if TYPE_CHECKING:
    from collections.abc import Mapping

    from aiohttp import client

    from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)

# The password field: hides what is typed.
_PASSWORD_SELECTOR = selector.TextSelector(  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
)

CONF_CONFIRM_CERTIFICATE = "confirm_certificate"


def _get_pin_certificate_schema() -> probatio.Schema:
    """Build and return the probatio schema for the certificate confirmation form.

    Returns:
        probatio.Schema: The schema asking the user to confirm the certificate fingerprint.

    """
    return probatio.Schema(
        {
            probatio.Required(
                CONF_CONFIRM_CERTIFICATE,
                default=False,
            ): selector.BooleanSelector(),  # pyright: ignore[reportUnknownMemberType]
        }
    )


def _map_errors(errors: dict[str, str], fields: set[str]) -> dict[str, str]:
    """Attach each error to the form field it concerns, or to the whole form when that field is not on the form.

    Args:
        errors (dict[str, str]): The errors returned by the connection check, keyed by field.
        fields (set[str]): The fields present on the form that displays the errors.

    Returns:
        dict[str, str]: The errors keyed by form field, or by "base" when the field is missing from the form.

    """
    return {(key if key in fields else "base"): value for key, value in errors.items()}


def _candidate_config(entry_data: Mapping[str, Any], user_input: Mapping[str, Any]) -> dict[str, Any]:
    """Build the connection settings a form would save, dropping a certificate fingerprint that no longer applies.

    The fingerprint belongs to one URL and only protects a verified connection: it is removed when verification
    is disabled or when the URL changes.

    Args:
        entry_data (Mapping[str, Any]): The data currently stored in the config entry.
        user_input (Mapping[str, Any]): The values submitted in the form.

    Returns:
        dict[str, Any]: The configuration to test and to store.

    """
    config: dict[str, Any] = {**entry_data, **user_input}
    if not config[CONF_VERIFY_SSL] or config[CONF_URL] != entry_data.get(CONF_URL):
        config.pop(CONF_CERT_FINGERPRINT, None)
    return config


def _warn_insecure_settings(url: str, verify_ssl: bool) -> None:
    """Log a warning when the settings saved by the user expose the password on the network.

    Called only when the configuration is saved, so the warning is not repeated at every start.

    Args:
        url (str): The Pi-hole API URL.
        verify_ssl (bool): Whether the TLS certificate is verified.

    """
    if not verify_ssl:
        _LOGGER.warning(
            "TLS certificate verification is disabled for %s: the password could be intercepted on your network",
            url,
        )
    if url.lower().startswith("http://"):
        _LOGGER.warning(
            "%s uses an unencrypted connection: the password and session are sent in clear text",
            url,
        )


def _get_data_config_schema(user_input: Any) -> probatio.Schema:
    """Build and return the probatio schema for the main config flow form.

    Args:
        user_input (Any): Previously entered user input used to pre-fill default values.

    Returns:
        probatio.Schema: The schema to be used in the config flow form.

    """
    return probatio.Schema(
        {
            probatio.Required(
                CONF_NAME,
                default=user_input.get(CONF_NAME, DEFAULT_NAME),
            ): str,
            probatio.Required(
                CONF_URL,
                default=user_input.get(CONF_URL, DEFAULT_URL),
            ): str,
            probatio.Optional(
                CONF_PASSWORD,
                default=user_input.get(CONF_PASSWORD, DEFAULT_PASSWORD),
            ): _PASSWORD_SELECTOR,
            probatio.Optional(
                CONF_VERIFY_SSL,
                default=user_input.get(CONF_VERIFY_SSL, DEFAULT_VERIFY_SSL),
            ): selector.BooleanSelector(),  # pyright: ignore[reportUnknownMemberType]
        }
    )


def _get_reconfigure_schema() -> probatio.Schema:
    """Build and return the probatio schema for the reconfigure form.

    Returns:
        probatio.Schema: The schema asking for the address, the optional new password and the verification setting.

    """
    return probatio.Schema(
        {
            probatio.Required(CONF_URL): selector.TextSelector(  # pyright: ignore[reportUnknownMemberType]
                selector.TextSelectorConfig(type=selector.TextSelectorType.URL)
            ),
            probatio.Optional(CONF_PASSWORD): _PASSWORD_SELECTOR,
            probatio.Required(CONF_VERIFY_SSL): selector.BooleanSelector(),  # pyright: ignore[reportUnknownMemberType]
        }
    )


class ConfigFlowHandler(ConfigFlow, domain=DOMAIN):
    """Handle a Pi-hole V6 config flow.

    Attributes:
        _config (dict[str, Any]): The configuration being entered: name, URL, password, certificate verification and, once confirmed, the pinned certificate fingerprint.
        _certificate_fingerprint (str | None): SHA-256 fingerprint of the certificate read from the Pi-hole, awaiting confirmation.
        _untrusted (bool): Whether the last connection attempt was refused because the certificate is not trusted.
        _pin_origin (Literal["user", "reauth", "reconfigure"]): The flow the certificate confirmation step runs for.

    """

    VERSION = CONFIG_ENTRY_VERSION

    def __init__(self) -> None:
        """Initialize the config flow."""
        self._config: dict[str, Any] = {}
        self._certificate_fingerprint: str | None = None
        self._untrusted: bool = False
        self._pin_origin: Literal["user", "reauth", "reconfigure"] = "user"

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Handle a flow initiated by the user.

        Args:
            user_input (dict[str, Any] | None): The input submitted by the user, or None when displaying the form.

        Returns:
            ConfigFlowResult: The result of the config flow step.

        """
        errors = {}

        if user_input is not None:
            if CONF_NAME in user_input:
                user_input[CONF_NAME] = user_input[CONF_NAME].strip()

            if CONF_URL in user_input:
                user_input[CONF_URL] = user_input[CONF_URL].strip()

            self._config = {
                CONF_NAME: user_input[CONF_NAME],
                CONF_URL: user_input[CONF_URL],
                CONF_PASSWORD: user_input[CONF_PASSWORD],
                CONF_VERIFY_SSL: user_input.get(CONF_VERIFY_SSL, DEFAULT_VERIFY_SSL),
            }

            await self.async_set_unique_id(user_input[CONF_URL].lower())
            self._abort_if_unique_id_configured()

            if not (errors := await self._async_try_connect()):
                _warn_insecure_settings(self._config[CONF_URL], self._config[CONF_VERIFY_SSL])
                return self.async_create_entry(title=user_input[CONF_NAME], data=self._config)
            if self._untrusted:
                # Read the certificate of the URL just submitted, never a fingerprint left over from an earlier attempt.
                self._certificate_fingerprint = None
                return await self.async_step_pin_certificate()
            user_input["password"] = ""

        return self._show_user_form(user_input or {}, errors)

    def _show_user_form(self, user_input: dict[str, Any], errors: dict[str, str]) -> ConfigFlowResult:
        """Show the main form, pre-filled with the given values, and display the errors on their fields.

        Args:
            user_input (dict[str, Any]): The values to pre-fill the form with.
            errors (dict[str, str]): The errors to display, keyed by field.

        Returns:
            ConfigFlowResult: The form to show.

        """
        return self.async_show_form(
            step_id="user",
            data_schema=_get_data_config_schema(user_input),
            errors=errors,
            description_placeholders={
                "example_url": EXAMPLE_URL,
            },
        )

    def _show_reauth_form(self, user_input: dict[str, Any], errors: dict[str, str]) -> ConfigFlowResult:
        """Show the reauthentication form, which only asks for the password.

        Args:
            user_input (dict[str, Any]): The values to pre-fill the form with.
            errors (dict[str, str]): The errors to display, keyed by field or "base".

        Returns:
            ConfigFlowResult: The form to show.

        """
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=probatio.Schema(
                {
                    probatio.Optional(
                        CONF_PASSWORD,
                        default=user_input.get(CONF_PASSWORD, DEFAULT_PASSWORD),
                    ): _PASSWORD_SELECTOR,
                }
            ),
            errors=errors,
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """Perform reauth if the user credentials have changed.

        Args:
            entry_data (Mapping[str, Any]): The existing config entry data.

        Returns:
            ConfigFlowResult: The result of the reauth flow step.

        """
        self._config = {
            CONF_NAME: entry_data[CONF_NAME],
            CONF_URL: entry_data[CONF_URL],
            CONF_PASSWORD: entry_data.get(CONF_PASSWORD, DEFAULT_PASSWORD),
            CONF_VERIFY_SSL: entry_data.get(CONF_VERIFY_SSL, LEGACY_VERIFY_SSL),
        }

        stored_fingerprint: str | None = entry_data.get(CONF_CERT_FINGERPRINT)
        if stored_fingerprint is not None:
            self._config[CONF_CERT_FINGERPRINT] = stored_fingerprint
            try:
                current_fingerprint = await async_get_certificate_fingerprint(self.hass, self._config[CONF_URL])
            except (OSError, ValueError, ssl.SSLError):
                # Unreachable: the password step reports the connection problem.
                current_fingerprint = None

            if current_fingerprint is not None and current_fingerprint != stored_fingerprint:
                self._certificate_fingerprint = current_fingerprint
                self._pin_origin = "reauth"
                return await self.async_step_pin_certificate()

        return await self.async_step_reauth_confirm()

    async def async_step_pin_certificate(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask the user to confirm the certificate of the Pi-hole, then pin its fingerprint.

        The certificate is read without validating it, so the user must compare the fingerprint shown
        here with the one displayed by the Pi-hole before confirming.

        Args:
            user_input (dict[str, Any] | None): The input submitted by the user, or None when displaying the form.

        Returns:
            ConfigFlowResult: The result of the confirmation step.

        """
        errors: dict[str, str] = {}

        if self._certificate_fingerprint is None:
            try:
                self._certificate_fingerprint = await async_get_certificate_fingerprint(
                    self.hass, self._config[CONF_URL]
                )
            except (OSError, ValueError, ssl.SSLError):
                return self.async_abort(reason="cannot_connect")

        if user_input is not None:
            if not user_input.get(CONF_CONFIRM_CERTIFICATE):
                errors[CONF_CONFIRM_CERTIFICATE] = "certificate_not_confirmed"
            else:
                self._config[CONF_CERT_FINGERPRINT] = self._certificate_fingerprint
                connection_errors, _ = await _async_check_connection(self.hass, self._config)
                if not connection_errors:
                    return self._async_finish_pinned()
                # The password or the URL is wrong: the pin step cannot fix it, so go back to the form that owns it.
                self._config.pop(CONF_CERT_FINGERPRINT, None)
                return self._show_form_after_pin_failure(connection_errors)

        return self.async_show_form(
            step_id="pin_certificate",
            data_schema=_get_pin_certificate_schema(),
            errors=errors,
            description_placeholders={
                "url": self._config[CONF_URL],
                "fingerprint": format_fingerprint(self._certificate_fingerprint or ""),
            },
        )

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Change the address, the password or the certificate verification of an existing entry.

        The name is not editable: it names the coordinators and the entity ids. An empty password keeps the
        stored one. The connection is always tested, and the certificate is confirmed again when the address or
        the verification setting changed.

        Args:
            user_input (dict[str, Any] | None): The input submitted by the user, or None when displaying the form.

        Returns:
            ConfigFlowResult: The result of the reconfigure step.

        """
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}

        if user_input is not None:
            url = user_input[CONF_URL].strip()
            other_entry = self.hass.config_entries.async_entry_for_domain_unique_id(DOMAIN, url.lower())
            if other_entry is not None and other_entry.entry_id != entry.entry_id:
                errors[CONF_URL] = "already_configured"
            else:
                self._config = _candidate_config(
                    entry.data,
                    {
                        CONF_URL: url,
                        CONF_VERIFY_SSL: user_input.get(
                            CONF_VERIFY_SSL, entry.data.get(CONF_VERIFY_SSL, LEGACY_VERIFY_SSL)
                        ),
                    },
                )
                if new_password := user_input.get(CONF_PASSWORD):
                    self._config[CONF_PASSWORD] = new_password
                self._pin_origin = "reconfigure"
                return await self._async_check_reconfigure()
            return self._show_reconfigure_form({**user_input, CONF_URL: url}, errors)

        return self._show_reconfigure_form(
            {
                CONF_URL: entry.data[CONF_URL],
                CONF_VERIFY_SSL: entry.data.get(CONF_VERIFY_SSL, LEGACY_VERIFY_SSL),
            },
            errors,
        )

    async def _async_check_reconfigure(self) -> ConfigFlowResult:
        """Test the connection with the reconfigured settings, then save them or ask for what is missing.

        Returns:
            ConfigFlowResult: The update of the entry, the certificate confirmation, or the form with its errors.

        """
        errors = await self._async_try_connect()
        if errors.get(CONF_URL) == "certificate_changed":
            # The user changed the connection on purpose: forget the old pin and let the server prove itself again.
            self._config.pop(CONF_CERT_FINGERPRINT, None)
            errors = await self._async_try_connect()

        if not errors:
            return self._async_finish_reconfigure()
        if self._untrusted:
            # Read the certificate of the URL just submitted, never a fingerprint left over from an earlier attempt.
            self._certificate_fingerprint = None
            return await self.async_step_pin_certificate()
        return self._show_reconfigure_form(self._config, _map_errors(errors, {CONF_URL, CONF_PASSWORD}))

    def _async_finish_reconfigure(self) -> ConfigFlowResult:
        """Replace the data and the unique id of the reconfigured entry, then reload it.

        The whole data is replaced, not merged, so that a fingerprint that no longer applies is removed. Home
        Assistant aborts a reauthentication in progress for the entry when it reloads it.

        Returns:
            ConfigFlowResult: The abort result that ends the flow.

        """
        _warn_insecure_settings(self._config[CONF_URL], self._config[CONF_VERIFY_SSL])
        return self.async_update_reload_and_abort(
            self._get_reconfigure_entry(),
            unique_id=self._config[CONF_URL].lower(),
            data=self._config,
        )

    def _show_reconfigure_form(self, user_input: Mapping[str, Any], errors: dict[str, str]) -> ConfigFlowResult:
        """Show the reconfigure form, pre-filled with the address and the verification setting, never the password.

        Args:
            user_input (Mapping[str, Any]): The values to pre-fill the form with.
            errors (dict[str, str]): The errors to display, keyed by field or "base".

        Returns:
            ConfigFlowResult: The form to show.

        """
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                _get_reconfigure_schema(),
                {key: user_input[key] for key in (CONF_URL, CONF_VERIFY_SSL) if key in user_input},
            ),
            errors=errors,
            description_placeholders={"example_url": EXAMPLE_URL},
        )

    def _async_finish_pinned(self) -> ConfigFlowResult:
        """Save the configuration whose certificate the user just confirmed, according to the flow that asked for it.

        Returns:
            ConfigFlowResult: The reauth or reconfigure abort, or the created entry.

        """
        if self._pin_origin == "reauth":
            return self.async_update_reload_and_abort(
                self._get_reauth_entry(),
                data_updates={
                    CONF_PASSWORD: self._config[CONF_PASSWORD],
                    CONF_CERT_FINGERPRINT: self._config[CONF_CERT_FINGERPRINT],
                },
            )
        if self._pin_origin == "reconfigure":
            return self._async_finish_reconfigure()
        return self.async_create_entry(title=self._config[CONF_NAME], data=self._config)

    def _show_form_after_pin_failure(self, connection_errors: dict[str, str]) -> ConfigFlowResult:
        """Go back to the form of the flow that asked for the certificate, with the errors of the connection check.

        Args:
            connection_errors (dict[str, str]): The errors of the connection check, keyed by field.

        Returns:
            ConfigFlowResult: The reauth, reconfigure or user form.

        """
        if self._pin_origin == "reauth":
            return self._show_reauth_form({}, _map_errors(connection_errors, {CONF_PASSWORD}))
        errors = _map_errors(connection_errors, {CONF_URL, CONF_PASSWORD})
        if self._pin_origin == "reconfigure":
            return self._show_reconfigure_form(self._config, errors)
        # The password is never sent back to the form in clear text.
        return self._show_user_form({**self._config, CONF_PASSWORD: ""}, errors)

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Handle user's reauth credentials.

        Args:
            user_input (dict[str, Any] | None): The input submitted by the user, or None when displaying the form.

        Returns:
            ConfigFlowResult: The result of the reauth confirmation step.

        """
        if not user_input:
            return self._show_reauth_form({}, {})

        self._config[CONF_PASSWORD] = user_input[CONF_PASSWORD]

        if not (errors := await self._async_try_connect()):
            return self.async_update_reload_and_abort(
                self._get_reauth_entry(),
                data_updates=user_input,
            )

        if self._untrusted:
            # No fingerprint stored yet, or the certificate is no longer trusted: ask the user to confirm it.
            self._certificate_fingerprint = None
            self._pin_origin = "reauth"
            return await self.async_step_pin_certificate()

        del user_input[CONF_PASSWORD]
        return self._show_reauth_form({}, _map_errors(errors, {CONF_PASSWORD}))

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: Any) -> OptionsFlowHandler:  # noqa: ARG004
        """Get the options flow for this handler.

        Args:
            config_entry (Any): The current config entry (unused).

        Returns:
            OptionsFlowHandler: The options flow handler instance.

        """
        return OptionsFlowHandler()

    async def _async_try_connect(self) -> dict[str, str]:
        """Attempt to connect to the Pi-hole API using the current config.

        Returns:
            dict[str, str]: An empty dict on success, or a dict mapping a field key
            to an error string on failure.

        """
        errors, self._untrusted = await _async_check_connection(self.hass, self._config)
        return errors


async def _async_check_connection(hass: HomeAssistant, config: dict[str, Any]) -> tuple[dict[str, str], bool]:
    """Attempt to connect to the Pi-hole API with the given configuration.

    Args:
        hass (HomeAssistant): The Home Assistant instance.
        config (dict[str, Any]): The URL, password, certificate verification and pinned fingerprint to test.

    Returns:
        tuple[dict[str, str], bool]: An empty dict on success, or a dict mapping a field key to an error string,
        and whether the failure is an untrusted certificate that the user can confirm.

    """
    session: client.ClientSession = async_get_clientsession(hass, verify_ssl=config[CONF_VERIFY_SSL])

    fingerprint: str | None = config.get(CONF_CERT_FINGERPRINT)

    api_client: ClientAPI = ClientAPI(
        session=session,
        url=config[CONF_URL],
        password=config[CONF_PASSWORD],
        certificate_fingerprint=bytes.fromhex(fingerprint) if fingerprint else None,
    )

    try:
        await api_client.call_authentification_status()
    except CertificateError:
        _LOGGER.error("Certificate not trusted (%s)", api_client.url)  # noqa: TRY400
        return {CONF_URL: "untrusted_certificate"}, True
    except CertificateChangedError:
        _LOGGER.error("Certificate changed (%s)", api_client.url)  # noqa: TRY400
        return {CONF_URL: "certificate_changed"}, False
    except ClientConnectorError:
        _LOGGER.error("Connection failed (%s)", api_client.url)  # noqa: TRY400
        return {CONF_URL: "cannot_connect"}, False
    except (
        NotFoundError,
        ContentTypeError,
        MethodNotAllowedError,
    ):
        _LOGGER.error("Connection failed (%s)", api_client.url)  # noqa: TRY400
        return {CONF_URL: "invalid_path"}, False
    except (UnauthorizedError, ForbiddenError):
        _LOGGER.error("Connection failed (%s)", api_client.url)  # noqa: TRY400
        return {CONF_PASSWORD: "invalid_auth"}, False

    return {}, False


def _get_data_option_schema() -> probatio.Schema:
    """Build and return the probatio schema for the options flow form.

    Returns:
        probatio.Schema: The schema to be used in the options flow form.

    """
    return probatio.Schema(
        {
            probatio.Required(
                CONF_UPDATE_INTERVAL_LIVE,
            ): probatio.All(
                selector.NumberSelector(  # pyright: ignore[reportUnknownMemberType]
                    selector.NumberSelectorConfig(
                        min=1,
                        max=3600,
                        step=1,
                        mode=selector.NumberSelectorMode.BOX,
                    )
                ),
                probatio.Coerce(int),
            ),
            probatio.Required(
                CONF_UPDATE_INTERVAL_STATS,
            ): probatio.All(
                selector.NumberSelector(  # pyright: ignore[reportUnknownMemberType]
                    selector.NumberSelectorConfig(
                        min=60,
                        max=86400,
                        step=1,
                        mode=selector.NumberSelectorMode.BOX,
                    )
                ),
                probatio.Coerce(int),
            ),
            probatio.Required(
                CONF_ENABLE_DEVICE_TRACKER,
            ): selector.BooleanSelector(),  # pyright: ignore[reportUnknownMemberType]
            probatio.Required(
                CONF_DEVICE_TRACKER_WHITELIST,
            ): selector.BooleanSelector(),  # pyright: ignore[reportUnknownMemberType]
            probatio.Optional(
                CONF_DEVICE_TRACKER_MAC_LIST,
            ): probatio.All(
                selector.TextSelector(  # pyright: ignore[reportUnknownMemberType]
                    selector.TextSelectorConfig(multiline=True)
                ),
                probatio.Coerce(str),
            ),
            probatio.Optional(
                CONF_DEVICE_TRACKER_CONSIDER_HOME,
            ): probatio.All(
                selector.NumberSelector(  # pyright: ignore[reportUnknownMemberType]
                    selector.NumberSelectorConfig(
                        min=MIN_DEVICE_TRACKER_CONSIDER_HOME,
                        max=MAX_DEVICE_TRACKER_CONSIDER_HOME,
                        step=1,
                        mode=selector.NumberSelectorMode.BOX,
                        unit_of_measurement="s",
                    )
                ),
                probatio.Coerce(int),
            ),
            probatio.Optional(
                CONF_DEVICE_TRACKER_STALE_DAYS,
            ): probatio.All(
                selector.NumberSelector(  # pyright: ignore[reportUnknownMemberType]
                    selector.NumberSelectorConfig(
                        min=0,
                        max=MAX_DEVICE_TRACKER_STALE_DAYS,
                        step=1,
                        mode=selector.NumberSelectorMode.BOX,
                        unit_of_measurement="d",
                    )
                ),
                probatio.Coerce(int),
            ),
            probatio.Optional(
                CONF_UPDATE_INTERVAL_PRESENCE,
            ): probatio.All(
                selector.NumberSelector(  # pyright: ignore[reportUnknownMemberType]
                    selector.NumberSelectorConfig(
                        min=0,
                        max=MAX_UPDATE_INTERVAL_PRESENCE,
                        step=1,
                        mode=selector.NumberSelectorMode.BOX,
                        unit_of_measurement="s",
                    )
                ),
                probatio.Coerce(int),
            ),
        }
    )


async def _async_validate_input(
    user_input: dict[str, Any],
) -> Any:
    """Validate the user input from the options flow form.

    Args:
        user_input (dict[str, Any]): The input submitted by the user in the options form.

    Returns:
        Any: An empty dict if the input is valid, or a dict mapping a field key to an error string.

    """
    if user_input[CONF_UPDATE_INTERVAL_LIVE] == 1:
        return {CONF_UPDATE_INTERVAL_LIVE: "invalid_update_interval_live"}

    if user_input[CONF_UPDATE_INTERVAL_STATS] < user_input[CONF_UPDATE_INTERVAL_LIVE]:
        return {CONF_UPDATE_INTERVAL_STATS: "invalid_update_interval_stats"}

    # The selector already bounds both fields in the form; these checks keep the stored values safe whatever the caller.
    consider_home = user_input.get(CONF_DEVICE_TRACKER_CONSIDER_HOME)
    if (
        consider_home is not None
        and not MIN_DEVICE_TRACKER_CONSIDER_HOME <= consider_home <= MAX_DEVICE_TRACKER_CONSIDER_HOME
    ):
        return {CONF_DEVICE_TRACKER_CONSIDER_HOME: "invalid_consider_home"}

    stale_days = user_input.get(CONF_DEVICE_TRACKER_STALE_DAYS)
    if stale_days is not None and not 0 <= stale_days <= MAX_DEVICE_TRACKER_STALE_DAYS:
        return {CONF_DEVICE_TRACKER_STALE_DAYS: "invalid_stale_days"}

    # 0 disables the presence refresh; 1 to 14 seconds would only load the Pi-hole (a login per cycle).
    presence = user_input.get(CONF_UPDATE_INTERVAL_PRESENCE)
    if (
        presence is not None
        and presence != 0
        and not MIN_UPDATE_INTERVAL_PRESENCE <= presence <= MAX_UPDATE_INTERVAL_PRESENCE
    ):
        return {CONF_UPDATE_INTERVAL_PRESENCE: "invalid_update_interval_presence"}

    return {}


class OptionsFlowHandler(OptionsFlow):
    """Change the settings of an existing instance of the integration: refresh frequencies and device tracking."""

    async def async_step_init(self, user_input: Any) -> ConfigFlowResult:
        """Handle the initial step of the options flow.

        Validates the user input if provided, updates the config entry and
        returns the form pre-filled with current values otherwise.

        Args:
            user_input (Any): The input submitted by the user, or None when displaying the form.

        Returns:
            ConfigFlowResult: The result of the options flow step.

        """
        if user_input is not None:  # we asked to validate values entered by user
            errors = await _async_validate_input(user_input)

            if not errors:
                self.hass.config_entries.async_update_entry(
                    self.config_entry, data={**self.config_entry.data, **user_input}
                )
                return self.async_create_entry(title="", data={})
            return self._show_options_form(user_input, dict(errors))

        data = self.config_entry.data
        defaults: dict[str, Any] = {
            CONF_UPDATE_INTERVAL_LIVE: MIN_TIME_BETWEEN_UPDATES_LIVE.seconds,
            CONF_UPDATE_INTERVAL_STATS: MIN_TIME_BETWEEN_UPDATES_STATS.seconds,
            CONF_ENABLE_DEVICE_TRACKER: DEFAULT_ENABLE_DEVICE_TRACKER,
            CONF_DEVICE_TRACKER_WHITELIST: DEFAULT_DEVICE_TRACKER_WHITELIST,
            CONF_DEVICE_TRACKER_MAC_LIST: DEFAULT_DEVICE_TRACKER_MAC_LIST,
            CONF_DEVICE_TRACKER_CONSIDER_HOME: DEFAULT_DEVICE_TRACKER_CONSIDER_HOME,
            CONF_DEVICE_TRACKER_STALE_DAYS: DEFAULT_DEVICE_TRACKER_STALE_DAYS,
            CONF_UPDATE_INTERVAL_PRESENCE: DEFAULT_UPDATE_INTERVAL_PRESENCE,
        }

        # Complete an older entry with the options it does not hold yet. The two refresh frequencies also
        # replace a stored 0, as before.
        missing = {
            key: default
            for key, default in defaults.items()
            if data.get(key) is None
            or (key in (CONF_UPDATE_INTERVAL_LIVE, CONF_UPDATE_INTERVAL_STATS) and not data.get(key))
        }
        if missing:
            self.hass.config_entries.async_update_entry(self.config_entry, data={**data, **missing})

        # we asked to provide default values for the form
        return self._show_options_form(self.config_entry.data, {})

    def _show_options_form(self, user_input: Mapping[str, Any], errors: dict[str, str]) -> ConfigFlowResult:
        """Show the options form, pre-filled with the given values, and display the errors on their fields.

        Args:
            user_input (Mapping[str, Any]): The values to pre-fill the form with.
            errors (dict[str, str]): The errors to display, keyed by field or "base".

        Returns:
            ConfigFlowResult: The form to show.

        """
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(_get_data_option_schema(), user_input),
            errors=errors,
        )
