"""Digital I/O module: 16 lines in two banks of 8, each bank with its own logic voltage."""
from ._device import Device

NUM_LINES = 16
NUM_BANKS = 2
MIN_VCC = 1.2
MAX_VCC = 5.5


class DigitalIO(Device):
    kind = "dio"

    # -- whole-word access (bit n = line n) -----------------------------------
    def read(self):
        """Levels on all 16 lines as an integer; bit n is line n."""
        return self._state()[0]

    def directions(self):
        """Direction of all 16 lines as an integer; bit n set means line n is an output."""
        return self._state()[1]

    def write(self, levels, mask=0xFFFF):
        """Drive the lines selected by `mask` to `levels`, making them outputs."""
        self.configure(mask=mask, outputs=mask, levels=levels)

    def configure(self, mask, outputs, levels=0):
        """Set direction and level of the lines selected by `mask`.

        mask:    bit n set = change line n; other lines are left alone
        outputs: bit n set = output, clear = input
        levels:  output level for the lines being made outputs
        """
        ports, words = [], []
        for port in range(NUM_BANKS):
            m = (mask >> 8 * port) & 0xFF
            if m:
                ports.append(port)
                words.append(m << 16 | ((outputs >> 8 * port) & 0xFF) << 8 | (levels >> 8 * port) & 0xFF)
        if len(ports) == 1:
            self.set(digital=words[0], port=ports[0])
        elif ports:
            self.set(digital=words, port=ports)

    def all_inputs(self):
        """Make every line an input (the safe state)."""
        self.configure(mask=0xFFFF, outputs=0)

    # -- single-line access --------------------------------------------------
    def read_line(self, line):
        """True if `line` is high."""
        self._check_line(line)
        return bool(self.read() >> line & 1)

    def write_line(self, line, level):
        """Make `line` an output and drive it high (True) or low (False)."""
        self._check_line(line)
        self.write(int(bool(level)) << line, mask=1 << line)

    def set_input(self, line):
        """Stop driving `line`."""
        self._check_line(line)
        self.configure(mask=1 << line, outputs=0)

    # -- logic voltage --------------------------------------------------------
    def set_vcc(self, volts, bank=None):
        """Set the logic voltage (1.2 to 5.5 V) of one bank, or of both if bank is None.

        Bank 0 powers lines 0-7, bank 1 powers lines 8-15.
        """
        if not MIN_VCC <= volts <= MAX_VCC:
            raise ValueError(f"{volts} V out of range {MIN_VCC}..{MAX_VCC}")
        if bank is None:
            self.set(analog=[float(volts)] * NUM_BANKS, channel=list(range(NUM_BANKS)))
        else:
            self.set(analog=float(volts), channel=bank)

    def get_vcc(self):
        """Measured logic voltage of each bank, as a list of 2 volts."""
        return list(self.get("analog")["analog"]["analog"])

    # -- helpers --------------------------------------------------------------
    def _state(self):
        d = self.get("digital")["digital"]
        levels = dirs = 0
        for port, word in zip(d["port"], d["digital"]):
            levels |= (word & 0xFF) << 8 * port
            dirs |= (word >> 8 & 0xFF) << 8 * port
        return levels, dirs

    @staticmethod
    def _check_line(line):
        if not 0 <= line < NUM_LINES:
            raise ValueError(f"line {line} out of range 0..{NUM_LINES - 1}")
