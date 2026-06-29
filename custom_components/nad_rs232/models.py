"""NAD receiver model profiles for the RS-232 integration.

Each entry in SUPPORTED_MODELS captures the hardware-specific parameters for
one NAD model. The RS-232 command syntax is the same across all models; only
the volume range and default baud rate differ.

To add a new model, append an entry to SUPPORTED_MODELS.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class NADModelProfile:
    """Hardware capabilities for a specific NAD receiver model."""

    display_name: str
    default_baud_rate: int
    volume_min: float  # dB, hardware floor
    volume_max: float  # dB, hardware ceiling


SUPPORTED_MODELS: dict[str, NADModelProfile] = {
    "c368": NADModelProfile(
        display_name="NAD C368",
        default_baud_rate=115200,
        volume_min=-70.0,
        volume_max=10.0,
    ),
    "generic": NADModelProfile(
        display_name="NAD (generic / unknown model)",
        default_baud_rate=115200,
        volume_min=-80.0,
        volume_max=10.0,
    ),
}
