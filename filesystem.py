"""Výběr rozhraní pro čtení disku podle platformy."""

import sys

if sys.platform == "darwin":
    import macfs as fs
elif sys.platform == "win32":
    import winfs as fs
else:
    raise RuntimeError("HDD Scan podporuje Windows a macOS.")
