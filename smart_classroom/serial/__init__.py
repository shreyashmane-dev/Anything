import os
import sys

# Extend package __path__ with site-packages/serial so pyserial and local serial_manager coexist seamlessly
for p in sys.path:
    if "site-packages" in p:
        sp_serial = os.path.join(p, "serial")
        if os.path.isdir(sp_serial) and sp_serial not in __path__:
            __path__.append(sp_serial)

from .serial_manager import SerialManager, serial_manager

__all__ = ["SerialManager", "serial_manager"]
