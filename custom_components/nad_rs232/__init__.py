"""The NAD Receiver RS-232 integration."""

from homeassistant.const import CONF_DEVICE, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady

from .const import CONF_BAUD_RATE, CONF_MODEL, LOGGER, NADConfigEntry
from .models import SUPPORTED_MODELS
from .serial_client import NADSerialClient

PLATFORMS = [Platform.MEDIA_PLAYER]


async def async_setup_entry(hass: HomeAssistant, entry: NADConfigEntry) -> bool:
    """Set up NAD Receiver RS-232 from a config entry."""
    profile = SUPPORTED_MODELS[entry.data[CONF_MODEL]]
    client = NADSerialClient(
        port=entry.data[CONF_DEVICE],
        profile=profile,
    )

    def _connect_and_init() -> None:
        client.connect()
        client.query_device_info()
        client.load_sources()

    try:
        await hass.async_add_executor_job(_connect_and_init)
    except OSError as err:
        raise ConfigEntryNotReady(
            f"Cannot connect to NAD receiver on {entry.data[CONF_DEVICE]}: {err}"
        ) from err

    entry.runtime_data = client

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    return True


async def async_unload_entry(hass: HomeAssistant, entry: NADConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)

    if unload_ok:
        try:
            await hass.async_add_executor_job(entry.runtime_data.disconnect)
        except OSError:
            LOGGER.warning("Error while disconnecting from NAD receiver")

    return unload_ok
