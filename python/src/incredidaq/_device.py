"""Base class shared by every module: identity, health, calibration, raw access."""
import msgpack

from .errors import DeviceError

HW_TYPES = {
    0x00010001: "ai",
    0x00010002: "ao",
    0x00010003: "dio",
    0x00020001: "relay",
}
CAL_LAYERS = ("user", "cert_lab", "factory")


def _check(reply, what):
    """Raise DeviceError if a SET reply contains a negative error code anywhere."""
    def walk(x):
        if isinstance(x, dict):
            return any(walk(v) for v in x.values())
        if isinstance(x, list):
            return any(walk(v) for v in x)
        return isinstance(x, int) and not isinstance(x, bool) and x < 0
    if walk(reply):
        raise DeviceError(f"device rejected {what}: {reply!r}")
    return reply


class Device:
    """One USB module.  Subclasses add the measurement and control functions."""

    kind = "unknown"
    RAILS = ()

    def __init__(self, transport, hw_type=None):
        self._t = transport
        self.hw_type = hw_type
        self._info = None

    # -- context manager ----------------------------------------------------
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def close(self):
        """Release the USB device so another program can open it."""
        self._t.close()

    def __repr__(self):
        return f"<{type(self).__name__} serial={self.serial} at USB {self.location}>"

    # -- raw protocol -------------------------------------------------------
    def get(self, *names, **extra):
        """GET one or more protocol values; returns {name: value}.

        ai.get("samples", "vRef") -> {"samples": 16, "vRef": 25.0}
        """
        return self._t.request(dict({"get": list(names)}, **extra)).get("get", {})

    def set(self, **values):
        """SET protocol values and return the reply map.  Raises DeviceError on rejection."""
        return _check(self._t.request({"set": values}).get("set", {}), f"set {values!r}")

    def request(self, message, timeout=2.0):
        """Send any top-level protocol map and return the whole reply."""
        return self._t.request(message, timeout)

    # -- identity and health ------------------------------------------------
    @property
    def location(self):
        """USB location, e.g. "1-2.3" (bus-port.port)."""
        return self._t.location

    def info(self):
        """Identity: kind, serial, firmware and hardware versions (cached)."""
        if self._info is None:
            r = self.get("serialNumber", "swVersion", "hwVersion", "hwType", "tokFileVer")
            sn = r.get("serialNumber")
            self._info = {
                "kind": self.kind,
                "serial": f"{sn:016x}" if isinstance(sn, int) else sn,
                "firmware_version": r.get("swVersion"),
                "hardware_version": r.get("hwVersion"),
                "hardware_type": r.get("hwType"),
                "token_file_version": r.get("tokFileVer"),
                "location": self.location,
            }
        return self._info

    @property
    def serial(self):
        """Unique board ID as 16 hex characters."""
        return self.info()["serial"]

    def temperature(self):
        """Processor die temperature in degrees C."""
        return self.get("temp")["temp"]

    def rails(self):
        """Internal supply rail voltages as {name: volts}."""
        return self.get(*self.RAILS) if self.RAILS else {}

    def dropped_packets(self):
        """Packets the module discarded since boot because no host was reading."""
        return self.get("dropped")["dropped"]

    def calibration(self):
        """Stored calibration as {"user": ..., "cert_lab": ..., "factory": ...}.

        Each value is the decoded calibration map for that layer, or None if
        the layer has never been written.  The module applies these itself;
        readings and outputs are already calibrated.
        """
        r = self.get("cal").get("cal")
        out = dict.fromkeys(CAL_LAYERS)
        if isinstance(r, dict):  # current firmware: every layer in one reply
            layers, payloads = r.get("layer", []), r.get("cal", [])
        else:
            layers, payloads = [0], [r]
        for layer, payload in zip(layers, payloads):
            if isinstance(payload, (bytes, bytearray)):
                payload = msgpack.unpackb(payload, strict_map_key=False)
            out[CAL_LAYERS[layer]] = payload
        return out
