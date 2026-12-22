"""Analog output module: 4 outputs, +/-12 V, with voltage and current readback."""
from ._device import Device

NUM_OUTPUTS = 4
MIN_VOLTS = -12.0
MAX_VOLTS = 12.0


class AnalogOutput(Device):
    kind = "ao"

    def write(self, output, volts=None):
        """Set output voltages.

        ao.write(0, 2.5)               one output
        ao.write([0, 1], [2.5, -1.0])  several outputs, updated together
        ao.write({0: 2.5, 3: 5.0})     the same, as a map
        """
        if isinstance(output, dict):
            outputs, values = list(output), list(output.values())
        elif isinstance(output, int):
            outputs, values = [output], [volts]
        else:
            outputs, values = list(output), list(volts)
        if len(outputs) != len(values):
            raise ValueError("need one voltage per output")
        for o, v in zip(outputs, values):
            if not 0 <= o < NUM_OUTPUTS:
                raise ValueError(f"output {o} out of range 0..{NUM_OUTPUTS - 1}")
            if not MIN_VOLTS <= v <= MAX_VOLTS:
                raise ValueError(f"{v} V out of range {MIN_VOLTS}..{MAX_VOLTS}")
        if len(outputs) == 1:
            self.set(channel=outputs[0], analog=float(values[0]))
        else:
            self.set(channel=outputs, analog=[float(v) for v in values])

    def write_all(self, volts=0.0):
        """Set every output to the same voltage (default 0 V)."""
        self.write(list(range(NUM_OUTPUTS)), [volts] * NUM_OUTPUTS)

    def read_back(self):
        """Measured voltage at each output pin, as a list of 4 volts.

        This is a coarse monitor (the processor's 12-bit ADC), good for
        checking that an output is roughly where it was set.
        """
        return list(self.get("analog")["analog"]["analog"])

    def read_current(self):
        """Current flowing out of each output, as a list of 4 amperes."""
        return list(self.get("ammeter")["ammeter"])

    # -- 1-Wire accessory bus ------------------------------------------------
    def onewire(self, tx=b"", rx_len=0, reset=True):
        """One 1-Wire transaction: optional reset, write `tx`, read `rx_len` bytes.

        Returns (presence, data).  presence is None when reset=False, and
        False when nothing answered the reset (data is then empty).
        """
        xact = {"owReset": bool(reset), "owTx": bytes(tx), "owRxLen": int(rx_len)}
        r = self.request({"set": {"owXact": xact}}).get("set", {}).get("owXact")
        if not isinstance(r, dict):
            r = {}
        return r.get("owPresence"), bytes(r.get("owRx", b""))

    def onewire_read_rom(self):
        """64-bit ROM ID of the attached accessory as 8 bytes, or None if absent."""
        presence, rom = self.onewire(b"\x33", 8)
        if not presence or len(rom) != 8 or rom in (bytes(8), b"\xff" * 8):
            return None  # nothing attached: the bus reads all zeros or all ones
        return rom
