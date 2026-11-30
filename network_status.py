"""Read-only local network adapter summary for JARVIS."""

from __future__ import annotations

import ipaddress
import psutil


def get_network_status() -> str:
    """Describe active network interfaces and non-loopback IPs without probing internet."""
    try:
        addresses = psutil.net_if_addrs()
        stats = psutil.net_if_stats()
    except (OSError, RuntimeError) as exc:
        return f"I could not read local network information: {exc}"

    lines: list[str] = []
    for interface, entries in sorted(addresses.items(), key=lambda item: item[0].casefold()):
        status = stats.get(interface)
        if not status or not status.isup:
            continue
        ips: list[str] = []
        for entry in entries:
            if entry.family not in (2, 10):  # AF_INET / AF_INET6, portable on Windows
                continue
            try:
                address = ipaddress.ip_address(entry.address.split("%", 1)[0])
            except ValueError:
                continue
            if address.is_loopback or address.is_unspecified:
                continue
            ips.append(str(address))
        if ips:
            lines.append(f"{interface}: {', '.join(dict.fromkeys(ips))}")

    if not lines:
        return "No active network adapter with a usable local IP address was found."
    return "Active local network adapters:\\n" + "\\n".join(lines) + "\\n\\nThis checks local adapter data only; it does not test internet access."
