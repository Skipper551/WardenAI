"""Registry of all simulated device types."""
from .base import Device, CommandError
from . import it, building, industrial, medical

_MODULES = (it, building, industrial, medical)

DEVICE_TYPES = {}
for _m in _MODULES:
    for _name in dir(_m):
        _cls = getattr(_m, _name)
        if isinstance(_cls, type) and issubclass(_cls, Device) and _cls is not Device and _cls.__module__ == _m.__name__:
            DEVICE_TYPES[_cls.TYPE] = _cls


def create(spec, company):
    cls = DEVICE_TYPES.get(spec["type"], Device)
    return cls(spec, company)


__all__ = ["Device", "CommandError", "DEVICE_TYPES", "create"]
