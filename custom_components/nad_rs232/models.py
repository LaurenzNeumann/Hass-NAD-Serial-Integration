"""NAD receiver model profiles for the RS-232 integration.

Each entry in SUPPORTED_MODELS captures the hardware-specific parameters for
one NAD model. All models share a common base set of RS-232 commands, but
capabilities differ between models, so the supported command set and the
volume range vary per model.

To add a new model, append an entry to SUPPORTED_MODELS.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class NADModelProfile:
    """Hardware capabilities for a specific NAD receiver model."""

    display_name: str
    volume_min: float  # dB, hardware floor
    volume_max: float  # dB, hardware ceiling


SUPPORTED_MODELS: dict[str, NADModelProfile] = {
    "c368": NADModelProfile(
        display_name="NAD C368",
        volume_min=-70.0,
        volume_max=10.0,
    ),
    "generic": NADModelProfile(
        display_name="NAD (generic / unknown model)",
        volume_min=-80.0,
        volume_max=10.0,
    ),
}
