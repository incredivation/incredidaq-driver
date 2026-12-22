"""Exceptions raised by the incredidaq driver."""


class IncrediError(Exception):
    """Base class for every error this driver raises."""


class DeviceNotFoundError(IncrediError):
    """No matching device is attached (or it is in use by another program)."""


class DeviceTimeoutError(IncrediError):
    """The device did not answer a request in time."""


class DeviceError(IncrediError):
    """The device rejected a request (it replied with a negative error code)."""
