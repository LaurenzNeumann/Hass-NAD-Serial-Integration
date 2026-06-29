"""NAD Receiver RS-232 serial protocol client.

All public methods are synchronous and must be called via
hass.async_add_executor_job().

Protocol framing: \\r{command}\\r
Response format:  Variable=Value  (e.g. "Main.Power=On")
"""

import serial

from .models import NADModelProfile


class NADSerialClient:
    """Wraps a serial connection to a NAD receiver."""

    def __init__(self, port: str, profile: NADModelProfile) -> None:
        """Store connection parameters and model profile."""
        self._port = port
        self._baud_rate = 115200  # common for all NAD receivers
        self.profile = profile
        self._serial: serial.Serial | None = None

        # Populated after connect() by query_device_info() / load_sources()
        self.model: str | None = None
        self.firmware_version: str | None = None
        self.sources: dict[int, str] = {}  # {source_number: display_name}

    # ------------------------------------------------------------------
    # Connection management
    # ------------------------------------------------------------------

    def connect(self) -> None:
        """Open the serial port."""
        self._serial = serial.Serial(
            port=self._port,
            baudrate=self._baud_rate,
            timeout=1,
        )

    def disconnect(self) -> None:
        """Close the serial port."""
        if self._serial and self._serial.is_open:
            self._serial.close()
        self._serial = None

    # ------------------------------------------------------------------
    # Device info / setup queries
    # ------------------------------------------------------------------

    def query_device_info(self) -> None:
        """Populate self.model and self.firmware_version from the receiver."""
        self.model = self._query("Main.Model")
        self.firmware_version = self._query("Main.Version")

    def load_sources(self) -> None:
        """Populate self.sources with enabled source numbers and their names."""
        count_str = self._query("Main.Sources")
        try:
            count = int(count_str) if count_str else 0
        except ValueError:
            count = 0

        sources: dict[int, str] = {}
        for n in range(1, count + 1):
            enabled = self._query(f"Source{n}.Enabled")
            if enabled != "Yes":
                continue
            name = self._query(f"Source{n}.Name")
            if name:
                sources[n] = name
        self.sources = sources

    # ------------------------------------------------------------------
    # Power
    # ------------------------------------------------------------------

    def get_power(self) -> bool | None:
        """Return True if the receiver is on, False if off, None if unknown."""
        value = self._query("Main.Power")
        if value is None:
            return None
        return value == "On"

    def set_power(self, on: bool) -> None:
        """Turn the receiver on or off."""
        self._send_command(f"Main.Power={'On' if on else 'Off'}")

    # ------------------------------------------------------------------
    # Volume
    # ------------------------------------------------------------------

    def get_volume(self) -> float | None:
        """Return current volume in dB, or None if unavailable."""
        value = self._query("Main.Volume")
        try:
            return float(value) if value is not None else None
        except ValueError:
            return None

    def set_volume(self, db: float) -> None:
        """Set the volume to the given dB value, clamped to hardware range."""
        db = max(self.profile.volume_min, min(self.profile.volume_max, db))
        self._send_command(f"Main.Volume={db:.0f}")

    def volume_step(self, up: bool) -> None:
        """Increment or decrement the volume by one receiver step."""
        self._send_command("Main.Volume+" if up else "Main.Volume-")

    # ------------------------------------------------------------------
    # Mute
    # ------------------------------------------------------------------

    def get_mute(self) -> bool | None:
        """Return True if muted, False if unmuted, None if unknown."""
        value = self._query("Main.Mute")
        if value is None:
            return None
        return value == "On"

    def set_mute(self, mute: bool) -> None:
        """Mute or unmute the receiver."""
        self._send_command(f"Main.Mute={'On' if mute else 'Off'}")

    # ------------------------------------------------------------------
    # Source
    # ------------------------------------------------------------------

    def get_source(self) -> int | None:
        """Return the currently selected source number, or None."""
        value = self._query("Main.Source")
        try:
            return int(value) if value is not None else None
        except ValueError:
            return None

    def set_source_by_number(self, n: int) -> None:
        """Select an input source by its number."""
        self._send_command(f"Main.Source={n}")

    # ------------------------------------------------------------------
    # Arbitrary command (for the send_command HA service)
    # ------------------------------------------------------------------

    def send_raw_command(self, cmd: str) -> str | None:
        """Send a raw NAD command string and return the response."""
        return self._send_command(cmd)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _send_command(self, cmd: str) -> str | None:
        """Send a framed NAD command and return the stripped response.

        Framing: \\r{cmd}\\r  —  response ends with \\r.
        Returns None on timeout or if the port is not open.
        """
        if self._serial is None or not self._serial.is_open:
            raise serial.SerialException("Serial port is not open")

        self._serial.reset_input_buffer()
        self._serial.write(f"\r{cmd}\r".encode("ascii"))

        raw = self._serial.read_until(b"\r")
        resp = raw.decode("ascii", errors="replace").strip()
        return resp if resp else None

    def _query(self, variable: str) -> str | None:
        """Send a query for a variable and return its bare value.

        Sends "{variable}?" and strips the "{variable}=" prefix from the
        response, returning just the value part (e.g. "On", "-30", "3").
        """
        resp = self._send_command(f"{variable}?")
        if resp is None:
            return None
        prefix = f"{variable}="
        if resp.startswith(prefix):
            return resp[len(prefix) :]
        return resp
