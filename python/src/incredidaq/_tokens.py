"""Protocol token table.

The firmware replies with integer token ordinals as map keys.  This table turns
them back into names.  It must match the firmware's tokens.h: the ordinal of a
name is its position in TOKEN_NAMES.  It is derived from the firmware
repository's generate_tokens.py output; regenerate it when TOKEN_FILE_VERSION
changes there.

Requests are sent with string names, which the firmware also accepts, so a
request never depends on the ordinals.
"""

TOKEN_FILE_VERSION = 9

TOKEN_NAMES = (
    "get", "set", "id", "tokFileVer", "swVersion", "hwVersion", "hwType",
    "bootloader", "serialNumber", "samples", "channels", "enable", "setup",
    "inpPos", "inpNeg", "setups", "sinc3", "deciRate", "sinc5", "odr",
    "enhFilt", "vRef", "bits", "sampleTime", "count", "analog", "digital",
    "relay", "+1v1", "+12v", "+1v25", "+15v", "+5v", "-15v", "-2v5", "+2v5",
    "channel", "port", "timePps", "time", "data", "dropped", "ammeter", "cal",
    "layer", "key", "temp", "owXact", "owSpeed", "owReset", "owTx", "owRxLen",
    "owPresence", "owRx", "owConnected",
)


def untokenize(obj):
    """Return obj with every integer map key replaced by its token name."""
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if isinstance(k, int) and not isinstance(k, bool) and 0 <= k < len(TOKEN_NAMES):
                k = TOKEN_NAMES[k]
            out[k] = untokenize(v)
        return out
    if isinstance(obj, list):
        return [untokenize(v) for v in obj]
    return obj
