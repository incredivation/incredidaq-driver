"""Driver for Incredivation USB measurement and control devices.

    import incredidaq as iq

    ai = iq.open_ai()               # analog input module of a DAQ-100
    print(ai.read_voltage(0))

    daq = iq.open_daq()             # all three modules of one DAQ-100
    daq.ao.write(0, 2.5)
    daq.dio.write_line(3, True)

    for dev in iq.find():           # everything that is plugged in
        print(dev.kind, dev.serial)

A DAQ-100 board appears as three USB devices behind one hub: analog input
("ai"), analog output ("ao") and digital I/O ("dio").  An RLY-100 is one
device ("relay").
"""
import collections

import usb.core

from . import errors
from ._device import Device, HW_TYPES
from ._tokens import TOKEN_FILE_VERSION
from ._transport import Transport, find_usb_devices
from .ai import AnalogInput, Scan, COMMON
from .ao import AnalogOutput
from .dio import DigitalIO
from .errors import IncrediError, DeviceNotFoundError, DeviceTimeoutError, DeviceError
from .relay import Relay

__version__ = "0.1.0"
__all__ = [
    "find", "open_ai", "open_ao", "open_dio", "open_relay", "open_daq",
    "AnalogInput", "AnalogOutput", "DigitalIO", "Relay", "Daq100", "Device",
    "Scan", "COMMON", "IncrediError", "DeviceNotFoundError",
    "DeviceTimeoutError", "DeviceError",
]

_CLASSES = {"ai": AnalogInput, "ao": AnalogOutput, "dio": DigitalIO, "relay": Relay}


def _open(usb_dev):
    """Open one USB device and return the right module object, or None."""
    try:
        transport = Transport(usb_dev)
    except (usb.core.USBError, NotImplementedError):
        return None  # in use by another program, or no permission
    hw_type = None
    for _ in range(3):  # an analog input stream can bury the first reply
        try:
            hw_type = transport.request({"get": ["hwType"]}, timeout=1.0).get("get", {}).get("hwType")
            break
        except DeviceTimeoutError:
            continue
    cls = _CLASSES.get(HW_TYPES.get(hw_type))
    if cls is None:
        transport.close()
        return None
    return cls(transport, hw_type)


def find(kind=None, serial=None):
    """Open and return every attached module, optionally filtered.

    kind:   "ai", "ao", "dio" or "relay"
    serial: 16-character serial number of one module

    Modules that another program has open are skipped.  Close the ones you
    do not need (dev.close()) so other programs can use them.
    """
    found = []
    for usb_dev in find_usb_devices():
        dev = _open(usb_dev)
        if dev is None:
            continue
        if (kind and dev.kind != kind) or (serial and dev.serial != serial.lower()):
            dev.close()
            continue
        found.append(dev)
    return found


def _open_one(kind, serial):
    devs = find(kind, serial)
    if not devs:
        which = f" with serial {serial}" if serial else ""
        raise DeviceNotFoundError(
            f"no '{kind}' module{which} found. Check the USB cable and power, and "
            "that no other program (such as the IncrediDAQ app) has it open."
        )
    for extra in devs[1:]:
        extra.close()
    return devs[0]


def open_ai(serial=None):
    """Open an analog input module (the first one found, or by serial number)."""
    return _open_one("ai", serial)


def open_ao(serial=None):
    """Open an analog output module (the first one found, or by serial number)."""
    return _open_one("ao", serial)


def open_dio(serial=None):
    """Open a digital I/O module (the first one found, or by serial number)."""
    return _open_one("dio", serial)


def open_relay(serial=None):
    """Open an RLY-100 relay module (the first one found, or by serial number)."""
    return _open_one("relay", serial)


class Daq100:
    """The three modules of one DAQ-100 board: .ai, .ao and .dio."""

    def __init__(self, ai, ao, dio):
        self.ai, self.ao, self.dio = ai, ao, dio

    @property
    def modules(self):
        return [m for m in (self.ai, self.ao, self.dio) if m is not None]

    def close(self):
        for m in self.modules:
            m.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def __repr__(self):
        return f"<Daq100 ai={self.ai} ao={self.ao} dio={self.dio}>"


def open_daq(index=0):
    """Open all three modules of one DAQ-100 board.

    With several boards attached, `index` picks one (ordered by USB location).
    """
    boards = collections.defaultdict(dict)
    devs = find()
    for dev in devs:
        if dev.kind in ("ai", "ao", "dio"):
            boards[dev._t.hub_location].setdefault(dev.kind, dev)
    complete = [boards[k] for k in sorted(boards) if len(boards[k]) == 3]
    chosen = complete[index] if index < len(complete) else None
    for dev in devs:
        if chosen is None or dev is not chosen.get(dev.kind):
            dev.close()
    if chosen is None:
        raise DeviceNotFoundError(
            f"DAQ-100 board {index} not found ({len(complete)} complete board(s) attached). "
            "Check the USB cable and power, and that no other program has it open."
        )
    return Daq100(chosen["ai"], chosen["ao"], chosen["dio"])
