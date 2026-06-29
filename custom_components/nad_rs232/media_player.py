"""Media player platform for the NAD Receiver RS-232 integration."""

from collections.abc import Callable, Coroutine
from datetime import timedelta
from functools import wraps
from typing import Any, override

import voluptuous as vol

from homeassistant.components.media_player import (
    MediaPlayerDeviceClass,
    MediaPlayerEntity,
    MediaPlayerEntityFeature,
    MediaPlayerState,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import (
    AddConfigEntryEntitiesCallback,
    async_get_current_platform,
)

from .const import CONF_MAX_VOLUME, DOMAIN, NADConfigEntry

SCAN_INTERVAL = timedelta(seconds=10)
PARALLEL_UPDATES = 1

_SUPPORTED_FEATURES = (
    MediaPlayerEntityFeature.TURN_ON
    | MediaPlayerEntityFeature.TURN_OFF
    | MediaPlayerEntityFeature.VOLUME_SET
    | MediaPlayerEntityFeature.VOLUME_MUTE
    | MediaPlayerEntityFeature.VOLUME_STEP
    | MediaPlayerEntityFeature.SELECT_SOURCE
)


def catch_command_errors[**_P](
    func: Callable[_P, Coroutine[Any, Any, None]],
) -> Callable[_P, Coroutine[Any, Any, None]]:
    """Translate serial errors into HomeAssistantError."""

    @wraps(func)
    async def wrapper(*args: _P.args, **kwargs: _P.kwargs) -> None:
        try:
            await func(*args, **kwargs)
        except OSError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="command_failed",
                translation_placeholders={"error": str(err)},
            ) from err

    return wrapper


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: NADConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the NAD Receiver RS-232 media player."""
    entity = NADReceiverMediaPlayer(hass, config_entry)
    async_add_entities([entity])

    platform = async_get_current_platform()
    platform.async_register_entity_service(
        "send_command",
        vol.Schema({vol.Required("command"): cv.string}),
        "async_send_command",
    )


class NADReceiverMediaPlayer(MediaPlayerEntity):
    """Representation of a NAD receiver controlled over RS-232."""

    _attr_device_class = MediaPlayerDeviceClass.RECEIVER
    _attr_has_entity_name = True
    _attr_name = None
    _attr_supported_features = _SUPPORTED_FEATURES

    def __init__(self, hass: HomeAssistant, config_entry: NADConfigEntry) -> None:
        """Initialize the media player entity."""
        self._hass = hass
        self._client = config_entry.runtime_data
        self._min_volume: float = self._client.profile.volume_min
        self._max_volume: float = min(
            config_entry.data[CONF_MAX_VOLUME],
            self._client.profile.volume_max,
        )
        # Reverse map: source display name → source number
        self._source_name_to_number: dict[str, int] = {}
        self._attr_unique_id = config_entry.entry_id
        self._update_source_list()
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, config_entry.entry_id)},
            manufacturer="NAD",
            model=self._client.model,
            sw_version=self._client.firmware_version,
        )

    def _update_source_list(self) -> None:
        """Rebuild source list and reverse mapping from the client."""
        self._source_name_to_number = {
            name: num for num, name in self._client.sources.items()
        }
        self._attr_source_list = sorted(self._source_name_to_number)

    # ------------------------------------------------------------------
    # Polling
    # ------------------------------------------------------------------

    async def async_update(self) -> None:
        """Poll the receiver for its current state."""
        try:
            power = await self._hass.async_add_executor_job(self._client.get_power)
        except OSError:
            self._attr_available = False
            return

        self._attr_available = True

        if power is None:
            self._attr_state = None
            return

        self._attr_state = MediaPlayerState.ON if power else MediaPlayerState.OFF

        if self._attr_state == MediaPlayerState.ON:
            await self._update_on_state()

    async def _update_on_state(self) -> None:
        """Update attributes that are only meaningful when the receiver is on."""
        try:
            volume_db = await self._hass.async_add_executor_job(self._client.get_volume)
            mute = await self._hass.async_add_executor_job(self._client.get_mute)
            source_num = await self._hass.async_add_executor_job(self._client.get_source)
        except OSError:
            return

        self._attr_volume_level = (
            self._db_to_level(volume_db) if volume_db is not None else None
        )
        self._attr_is_volume_muted = mute
        self._attr_source = (
            self._client.sources.get(source_num) if source_num is not None else None
        )

    # ------------------------------------------------------------------
    # Commands
    # ------------------------------------------------------------------

    @catch_command_errors
    @override
    async def async_turn_on(self) -> None:
        """Turn the receiver on."""
        await self._hass.async_add_executor_job(self._client.set_power, True)

    @catch_command_errors
    @override
    async def async_turn_off(self) -> None:
        """Turn the receiver off."""
        await self._hass.async_add_executor_job(self._client.set_power, False)

    @catch_command_errors
    @override
    async def async_set_volume_level(self, volume: float) -> None:
        """Set volume level (0..1), mapped through configured dB range."""
        db = self._level_to_db(volume)
        await self._hass.async_add_executor_job(self._client.set_volume, db)

    @catch_command_errors
    @override
    async def async_volume_up(self) -> None:
        """Increment volume by one receiver step."""
        await self._hass.async_add_executor_job(self._client.volume_step, True)

    @catch_command_errors
    @override
    async def async_volume_down(self) -> None:
        """Decrement volume by one receiver step."""
        await self._hass.async_add_executor_job(self._client.volume_step, False)

    @catch_command_errors
    @override
    async def async_mute_volume(self, mute: bool) -> None:
        """Mute or unmute the receiver."""
        await self._hass.async_add_executor_job(self._client.set_mute, mute)

    @catch_command_errors
    @override
    async def async_select_source(self, source: str) -> None:
        """Select an input source by display name."""
        number = self._source_name_to_number[source]
        await self._hass.async_add_executor_job(
            self._client.set_source_by_number, number
        )

    @catch_command_errors
    async def async_send_command(self, command: str) -> None:
        """Send an arbitrary NAD RS-232 command (without framing)."""
        await self._hass.async_add_executor_job(
            self._client.send_raw_command, command
        )

    # ------------------------------------------------------------------
    # Volume helpers
    # ------------------------------------------------------------------

    def _db_to_level(self, db: float) -> float:
        """Convert dB value to 0..1 within [min_volume, max_volume]."""
        db = max(self._min_volume, min(self._max_volume, db))
        span = self._max_volume - self._min_volume
        if span == 0:
            return 0.0
        return (db - self._min_volume) / span

    def _level_to_db(self, level: float) -> float:
        """Convert 0..1 level to dB, clamped to [min_volume, max_volume]."""
        db = self._min_volume + level * (self._max_volume - self._min_volume)
        return max(self._min_volume, min(self._max_volume, db))
