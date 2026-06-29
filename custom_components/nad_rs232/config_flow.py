"""Config flow for the NAD Receiver RS-232 integration."""

import asyncio
from typing import Any, override

import serial
import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_DEVICE
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    SerialPortSelector,
)

from .const import (
    CONF_BAUD_RATE,
    CONF_MAX_VOLUME,
    CONF_MODEL,
    DEFAULT_MAX_VOLUME,
    DOMAIN,
    LOGGER,
)
from .models import SUPPORTED_MODELS
from .serial_client import NADSerialClient

_MODEL_OPTIONS = [
    {"value": key, "label": profile.display_name}
    for key, profile in SUPPORTED_MODELS.items()
]

_MODEL_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_MODEL): SelectSelector(
            SelectSelectorConfig(
                options=_MODEL_OPTIONS,
                mode=SelectSelectorMode.LIST,
            )
        ),
    }
)


def _device_schema(suggested_baud_rate: int) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_DEVICE): SerialPortSelector(),
            vol.Required(CONF_MAX_VOLUME, default=DEFAULT_MAX_VOLUME): NumberSelector(
                NumberSelectorConfig(
                    min=-80,
                    max=0,
                    step=1,
                    mode=NumberSelectorMode.SLIDER,
                    unit_of_measurement="dB",
                )
            ),
        }
    )


async def _async_attempt_connect(port: str, baud_rate: int) -> str | None:
    """Try to open the serial port.

    Returns None on success, or an error key string on failure.
    """
    loop = asyncio.get_running_loop()
    # Profile is not needed just to open the port; use any entry.
    client = NADSerialClient(port, baud_rate, next(iter(SUPPORTED_MODELS.values())))
    try:
        await loop.run_in_executor(None, client.connect)
    except serial.SerialException:
        return "cannot_connect"
    except OSError:
        return "cannot_connect"
    except Exception:  # noqa: BLE001
        LOGGER.exception("Unexpected error connecting to NAD receiver")
        return "unknown"
    else:
        try:
            await loop.run_in_executor(None, client.disconnect)
        except OSError:
            pass
        return None


class NADReceiverRS232ConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for NAD Receiver RS-232."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialise the config flow."""
        self._model_key: str | None = None

    @override
    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step 1 — choose the receiver model."""
        if user_input is not None:
            self._model_key = user_input[CONF_MODEL]
            return await self.async_step_device()

        return self.async_show_form(step_id="user", data_schema=_MODEL_SCHEMA)

    async def async_step_device(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step 2 — configure serial port and volume safety cap."""
        assert self._model_key is not None
        profile = SUPPORTED_MODELS[self._model_key]
        errors: dict[str, str] = {}

        if user_input is not None:
            port = user_input[CONF_DEVICE]
            baud_rate = int(user_input[CONF_BAUD_RATE])

            self._async_abort_entries_match({CONF_DEVICE: port})

            error = await _async_attempt_connect(port, baud_rate)
            if error is None:
                return self.async_create_entry(
                    title=profile.display_name,
                    data={
                        CONF_MODEL: self._model_key,
                        CONF_DEVICE: port,
                        CONF_BAUD_RATE: baud_rate,
                        CONF_MAX_VOLUME: int(user_input[CONF_MAX_VOLUME]),
                    },
                )
            errors["base"] = error

        return self.async_show_form(
            step_id="device",
            data_schema=self.add_suggested_values_to_schema(
                _device_schema(profile.default_baud_rate),
                user_input or {},
            ),
            errors=errors,
        )
