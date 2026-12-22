"""Tests that need no hardware: framing, token decoding and packet handling."""
import collections
import os

import pytest

from incredidaq._tokens import untokenize, TOKEN_NAMES
from incredidaq._transport import cobs_decode, cobs_encode
from incredidaq.ai import AnalogInput
from incredidaq.dio import DigitalIO
from incredidaq.errors import DeviceError
from incredidaq.relay import Relay


class FakeTransport:
    """Records requests and answers them from a function."""

    location = "fake"

    def __init__(self, answer=lambda msg: {"set": {}}):
        self.sent = []
        self.answer = answer
        self.unsolicited = collections.deque()

    def request(self, message, timeout=2.0):
        self.sent.append(message)
        return self.answer(message)

    def packets(self, timeout_ms=100):
        return iter(())

    def close(self):
        pass


@pytest.mark.parametrize("n", [0, 1, 253, 254, 255, 600])
def test_cobs_round_trip(n):
    data = os.urandom(n) + b"\x00\x00" + bytes(range(256)) * 3
    encoded = cobs_encode(data)
    assert b"\x00" not in encoded
    assert cobs_decode(encoded) == data


def test_untokenize_nested():
    get, hw, channels, enable = (TOKEN_NAMES.index(n) for n in ("get", "hwType", "channels", "enable"))
    raw = {get: {hw: 65537, channels: [{enable: True}]}, 2: 7}
    assert untokenize(raw) == {"get": {"hwType": 65537, "channels": [{"enable": True}]}, "id": 7}


def test_ai_packet_to_scans():
    ai = AnalogInput(FakeTransport())
    pkt = {"count": 5, "analog": {"channel": [0, 2], "time": [0, 0], "sampleTime": 0.5,
                                  "bits": [24, 24], "data": [[1.0, 2.0], [3.0, 4.0]]}}
    scans = list(ai._scans(pkt))
    assert [s.volts for s in scans] == [{0: 1.0, 2: 2.0}, {0: 3.0, 2: 4.0}]
    assert [s.time for s in scans] == [0.0, 0.5]
    pkt["count"] = 6
    assert [s.time for s in ai._scans(pkt)] == [1.0, 1.5]


def test_ai_single_input_packet():
    ai = AnalogInput(FakeTransport())
    pkt = {"count": 1, "analog": {"channel": 3, "time": 0, "sampleTime": 0.1, "bits": 24, "data": [1.0, 2.0]}}
    assert [s.volts for s in ai._scans(pkt)] == [{3: 1.0}, {3: 2.0}]


def test_dio_word_packing():
    t = FakeTransport()
    dio = DigitalIO(t)
    dio.write_line(9, True)
    assert t.sent[-1] == {"set": {"digital": 0x020202, "port": 1}}
    dio.configure(mask=0xFFFF, outputs=0x00FF, levels=0x00A5)
    assert t.sent[-1] == {"set": {"digital": [0xFFFFA5, 0xFF0000], "port": [0, 1]}}


def test_relay_numbering():
    state = {"mask": 0}

    def answer(msg):
        if "set" in msg:
            state["mask"] = msg["set"]["relay"]
            return {"set": {"relay": 0}}
        return {"get": {"relay": state["mask"]}}

    relay = Relay(FakeTransport(answer))
    relay.energize(1, 24)
    assert state["mask"] == 0x800001
    relay.release(1)
    assert state["mask"] == 0x800000
    with pytest.raises(ValueError):
        relay.energize(0)


def test_rejected_set_raises():
    dio = DigitalIO(FakeTransport(lambda msg: {"set": {"digital": -102}}))
    with pytest.raises(DeviceError):
        dio.all_inputs()
