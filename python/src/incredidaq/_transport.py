"""USB transport: msgpack maps, COBS framed, 0x00 terminated, on a vendor interface."""
import collections
import sys
import time

import msgpack
import usb.core
import usb.util

from ._tokens import untokenize
from .errors import DeviceNotFoundError, DeviceTimeoutError

VID = 0x2E8A
PID = 0x1077
_READ_SIZE = 16384


def _backend():
    """Use the libusb bundled with libusb-package when it is installed."""
    try:
        import libusb_package
        return libusb_package.get_libusb1_backend()
    except Exception:
        return None


def find_usb_devices():
    """Return every attached Incredivation USB device (unopened pyusb devices)."""
    try:
        return list(usb.core.find(find_all=True, idVendor=VID, idProduct=PID, backend=_backend()))
    except usb.core.NoBackendError as e:
        raise DeviceNotFoundError(
            "libusb was not found. Install it with 'pip install libusb-package' "
            "(macOS/Windows) or 'sudo apt install libusb-1.0-0' (Linux)."
        ) from e


def cobs_encode(data):
    """COBS-encode bytes (no terminator added)."""
    out = bytearray()
    for block in data.split(b"\x00"):
        while len(block) >= 254:
            out.append(0xFF)
            out += block[:254]
            block = block[254:]
        out.append(len(block) + 1)
        out += block
    return bytes(out)


def cobs_decode(frame):
    """Decode one COBS frame (without its 0x00 terminator)."""
    out = bytearray()
    i = 0
    n = len(frame)
    while i < n:
        code = frame[i]
        if code == 0 or i + code > n:
            raise ValueError("bad COBS frame")
        out += frame[i + 1:i + code]
        i += code
        if code < 0xFF and i < n:
            out.append(0)
    return bytes(out)


class Transport:
    """One open USB device: send request maps, receive reply and stream maps."""

    def __init__(self, dev):
        self.dev = dev
        cfg = dev.get_active_configuration()  # never set_configuration(): see below
        # The OS has already configured the device.  Re-configuring it on macOS
        # makes the vendor pipe stall, so only claim the vendor interface.
        intf = next((i for i in cfg if i.bInterfaceClass == 0xFF), cfg[(0, 0)])
        self._intf = intf.bInterfaceNumber
        if sys.platform.startswith("linux"):
            try:
                if dev.is_kernel_driver_active(self._intf):
                    dev.detach_kernel_driver(self._intf)
            except (usb.core.USBError, NotImplementedError):
                pass
        usb.util.claim_interface(dev, self._intf)

        def endpoint(direction):
            return usb.util.find_descriptor(
                intf, custom_match=lambda e: usb.util.endpoint_direction(e.bEndpointAddress) == direction)

        self._out = endpoint(usb.util.ENDPOINT_OUT)
        self._in = endpoint(usb.util.ENDPOINT_IN)
        self._buf = bytearray()
        self._id = 0
        # Packets that arrived without being asked for (AI samples, AO events).
        self.unsolicited = collections.deque(maxlen=4096)

    @property
    def location(self):
        ports = ".".join(str(p) for p in (self.dev.port_numbers or ()))
        return f"{self.dev.bus}-{ports}" if ports else f"{self.dev.bus}:{self.dev.address}"

    @property
    def hub_location(self):
        """Location of the hub this device hangs off; shared by one board's modules."""
        ports = self.dev.port_numbers or ()
        return (self.dev.bus,) + tuple(ports[:-1])

    def close(self):
        if self.dev is not None:
            usb.util.dispose_resources(self.dev)
            self.dev = None

    def _write(self, data):
        try:
            self._out.write(data, timeout=1000)
        except usb.core.USBTimeoutError:
            # The host can refuse OUT transfers until pending IN data is read.
            try:
                self._buf += self._in.read(_READ_SIZE, timeout=1000).tobytes()
            except usb.core.USBError:
                pass
            self._out.write(data, timeout=1000)

    def packets(self, timeout_ms=100):
        """Read once from the device and yield each complete decoded packet."""
        try:
            self._buf += self._in.read(_READ_SIZE, timeout=max(1, int(timeout_ms))).tobytes()
        except usb.core.USBTimeoutError:
            return
        *frames, rest = bytes(self._buf).split(b"\x00")
        self._buf = bytearray(rest)
        for frame in frames:
            if not frame:
                continue
            try:
                yield untokenize(msgpack.unpackb(cobs_decode(frame), strict_map_key=False))
            except Exception:
                continue  # a frame cut in half when we started listening

    def request(self, message, timeout=2.0):
        """Send one request map and return the reply map with the matching id."""
        self._id = self._id % 60000 + 1
        message = dict(message, id=self._id)
        self._write(cobs_encode(msgpack.packb(message, use_single_float=True)) + b"\x00")
        deadline = time.monotonic() + timeout
        reply = None
        while reply is None and time.monotonic() < deadline:
            for pkt in self.packets(100):
                if isinstance(pkt, dict) and pkt.get("id") == self._id:
                    reply = pkt
                else:
                    self.unsolicited.append(pkt)
        if reply is None:
            raise DeviceTimeoutError(f"no reply from device at {self.location} to {message!r}")
        return reply
