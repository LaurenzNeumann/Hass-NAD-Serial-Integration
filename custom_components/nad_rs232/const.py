"""Constants for the NAD Receiver RS-232 integration."""

import logging

from homeassistant.config_entries import ConfigEntry

from .serial_client import NADSerialClient

LOGGER = logging.getLogger(__package__)
DOMAIN = "nad_rs232"

CONF_MODEL = "model"
CONF_BAUD_RATE = "baud_rate"
CONF_MAX_VOLUME = "max_volume"

DEFAULT_MAX_VOLUME = -10  # dB — conservative safety cap, user-configurable

type NADConfigEntry = ConfigEntry[NADSerialClient]
