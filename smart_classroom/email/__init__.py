import os
import sys

# Extend package __path__ with Python stdlib email directory to prevent shadowing
for p in sys.path:
    if "smart_classroom" not in p:
        stdlib_email = os.path.join(p, "email")
        if os.path.isdir(stdlib_email) and stdlib_email not in __path__:
            __path__.append(stdlib_email)

from .email_manager import EmailManager, email_manager

__all__ = ["EmailManager", "email_manager"]
