"""RLY-100 relay module: 24 relays, numbered 1 to 24 as on the board."""
from ._device import Device

NUM_RELAYS = 24


class Relay(Device):
    kind = "relay"
    RAILS = ("+1v1", "+12v")

    def get_mask(self):
        """State of all relays as an integer; bit 0 is relay 1, set = energized."""
        return self.get("relay")["relay"]

    def set_mask(self, mask):
        """Set all 24 relays at once; bit 0 is relay 1, set = energized."""
        self.set(relay=mask & (1 << NUM_RELAYS) - 1)

    def energize(self, *relays):
        """Energize the given relays (1..24), leaving the others as they are."""
        self.set_mask(self.get_mask() | self._bits(relays))

    def release(self, *relays):
        """Release the given relays (1..24), leaving the others as they are."""
        self.set_mask(self.get_mask() & ~self._bits(relays))

    def release_all(self):
        """Release every relay."""
        self.set_mask(0)

    def is_energized(self, relay):
        """True if `relay` (1..24) is energized."""
        return bool(self.get_mask() & self._bits([relay]))

    @staticmethod
    def _bits(relays):
        mask = 0
        for r in relays:
            if not 1 <= r <= NUM_RELAYS:
                raise ValueError(f"relay {r} out of range 1..{NUM_RELAYS}")
            mask |= 1 << (r - 1)
        return mask
