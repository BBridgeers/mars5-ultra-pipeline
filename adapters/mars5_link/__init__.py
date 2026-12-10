"""Read-only SDCP adapter for the Elegoo Mars 5 Ultra.

Scope: UDP discovery and status only. There is deliberately no upload, file-delete, or
start-print code here. Those actions live behind the ledger's approval gate and are not
implemented until a supervised pilot.

Security: the printer's web server is unauthenticated and exposes its filesystem, including
WiFi credentials (nakomis/cthulhu real capture). Run this only on an isolated LAN with no
internet and no port forwarding.

Usage:
    python -m adapters.mars5_link.discover --timeout 2
    python -m adapters.mars5_link.status --host 192.168.1.50 --mainboard <id>
"""

__all__ = ["protocol", "discover", "status"]
