"""Analog input module: 16 inputs, 24-bit, +/-25 V, streaming."""
import collections
import time

from ._device import Device
from .errors import DeviceTimeoutError

COMMON = 16  # the AIN_COM pin, used as the negative side of single-ended inputs
FULL_SCALE_VOLTS = 25.0
NUM_INPUTS = 16
_MAX_VALUES_PER_PACKET = 128  # the module's packet buffer is 1 kB

# Nominal single-input conversion rates (samples/s) for filter index 0..21.
# The real scan rate depends on the filter and how many inputs are enabled;
# ask the module with scan_period() rather than computing it from this table.
ODR_RATES = (125000, 125000, 62500, 62500, 31250, 25000, 15625, 10390, 4994,
             2498, 1000, 500, 395.5, 200, 100, 59.87, 49.92, 20, 16.67, 10, 5, 2.5)

Scan = collections.namedtuple("Scan", "time volts")
Scan.__doc__ = """One reading of every enabled input.

time:  seconds since the first scan after configure(), flush() or a fresh read()
volts: {input: volts}; a differential input is keyed by its positive pin
"""


class AnalogInput(Device):
    kind = "ai"
    RAILS = ("+1v1", "+1v25", "+2v5", "+5v", "+15v", "-2v5", "-15v")

    def __init__(self, transport, hw_type=None):
        super().__init__(transport, hw_type)
        self._pending = collections.deque()
        self._first_count = None

    # -- configuration ------------------------------------------------------
    def configure(self, inputs, rate=None, filter="sinc5"):
        """Choose which inputs to measure and how fast.

        inputs: list of inputs.  An int n measures pin n against AIN_COM
                (single-ended).  A pair (p, n) measures pin p minus pin n
                (differential) and is reported as input p.
        rate:   wanted scans per second (every enabled input once per scan).
                The module offers fixed steps; the slowest step that reaches
                `rate` is used.  None keeps the current filter setting.
        filter: "sinc5" (fast settling, the default) or "sinc3" (better
                rejection of mains hum at low rates).

        Returns the actual scan period in seconds.  The setting stays in the
        module until it is changed again or power-cycled.
        """
        if isinstance(inputs, int):
            inputs = [inputs]
        slots = [{"enable": False, "setup": 0, "inpPos": i, "inpNeg": COMMON} for i in range(NUM_INPUTS)]
        for item in inputs:
            pos, neg = (item, COMMON) if isinstance(item, int) else item
            if not (0 <= pos < NUM_INPUTS and 0 <= neg <= COMMON):
                raise ValueError(f"input {item!r} out of range")
            if slots[pos]["enable"]:
                raise ValueError(f"input {pos} listed twice")
            slots[pos] = {"enable": True, "setup": 0, "inpPos": pos, "inpNeg": neg}
        if filter not in ("sinc3", "sinc5"):
            raise ValueError("filter must be 'sinc3' or 'sinc5'")
        self.set(channels=slots)
        n = len(inputs)
        if rate is not None:
            # Scan period grows with the filter index; find the slowest index
            # that still meets the requested rate.
            lo, hi = 0, len(ODR_RATES) - 1
            while lo < hi:
                mid = (lo + hi + 1) // 2
                if self._set_filter(filter, mid) <= 1.01 / rate:  # 1 % slack for rounding
                    lo = mid
                else:
                    hi = mid - 1
            self._set_filter(filter, lo)
        period = self.scan_period()
        # About 20 packets a second, whole scans only.
        scans = max(1, min(int(0.05 / period), _MAX_VALUES_PER_PACKET // n))
        self.set(samples=scans * n)
        self.flush()
        return period

    def _set_filter(self, filter, odr):
        setup = {"sinc5": {"odr": odr, "enhFilt": 0}} if filter == "sinc5" else {"sinc3": {"odr": odr}}
        self.set(setups=[setup])
        return self.scan_period()

    def scan_period(self):
        """Seconds between consecutive readings of the same input."""
        return self.get("sampleTime")["sampleTime"]

    def inputs(self):
        """The enabled inputs as a list: n for single-ended, (p, n) for differential."""
        out = []
        for c in self.get("channels")["channels"]:
            if c["enable"]:
                out.append(c["inpPos"] if c["inpNeg"] == COMMON else (c["inpPos"], c["inpNeg"]))
        return out

    # -- reading ------------------------------------------------------------
    def flush(self):
        """Discard samples taken before now (old configuration, stale data)."""
        self._pending.clear()
        self._first_count = None
        deadline = time.monotonic() + 0.05
        while time.monotonic() < deadline:
            if not list(self._t.packets(5)):
                break
        self._t.unsolicited.clear()

    def stream(self, timeout=None):
        """Yield Scan after Scan, forever, as the module produces them.

        for scan in ai.stream():
            print(scan.time, scan.volts[0])

        timeout: seconds to wait for data before raising DeviceTimeoutError
                 (default: 10 scan periods, at least 3 s).
        """
        if timeout is None:
            timeout = max(3.0, 10 * self.scan_period())
        pending = self._pending
        last = time.monotonic()
        while True:
            while pending:
                yield pending.popleft()
                last = time.monotonic()
            while self._t.unsolicited:
                pending.extend(self._scans(self._t.unsolicited.popleft()))
            if pending:
                continue
            for pkt in self._t.packets(100):
                pending.extend(self._scans(pkt))
            if not pending and time.monotonic() - last > timeout:
                raise DeviceTimeoutError("no samples from the analog input module")

    def read(self, count=1, fresh=True):
        """Return the next `count` scans as a list of Scan.

        fresh=True (default) throws away anything buffered first, so the
        readings were taken after this call.  Use fresh=False for gap-free
        back-to-back blocks.
        """
        if fresh:
            self.flush()
        out = []
        for scan in self.stream():
            out.append(scan)
            if len(out) >= count:
                return out

    def read_voltage(self, input=None):
        """One fresh reading.  Returns volts for `input`, or {input: volts} for all."""
        volts = self.read(1)[0].volts
        if input is None:
            return volts
        return volts[input[0] if isinstance(input, tuple) else input]

    def _scans(self, pkt):
        """Split one streaming packet into Scan tuples."""
        a = pkt.get("analog") if isinstance(pkt, dict) else None
        if not isinstance(a, dict) or "data" not in a:
            return
        chans = a["channel"] if isinstance(a["channel"], list) else [a["channel"]]
        period = a.get("sampleTime", 0.0)
        rows = a["data"]
        if len(chans) == 1:
            rows = [[v] for v in rows]
        # Time comes from the packet counter, so a lost packet shows as a gap.
        count = pkt.get("count", 0)
        if self._first_count is None or count < self._first_count:
            self._first_count = count
        t0 = (count - self._first_count) * len(rows) * period
        for i, row in enumerate(rows):
            if len(row) == len(chans):  # skip a partial scan at the end of a packet
                yield Scan(t0 + i * period, dict(zip(chans, row)))
