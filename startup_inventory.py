"""Read-only inventory of named Windows startup registry entries."""

from __future__ import annotations

import platform


def get_startup_apps(registry=None, system=None) -> str:
    """List Run-key entry names without exposing their command values."""
    if (system or platform.system()) != "Windows":
        return "Startup app inventory is available on Windows only."

    if registry is None:
        try:
            import winreg as registry_module
        except ImportError:
            return "I cannot access the Windows startup registry on this system."
        registry = registry_module

    locations = (
        ("Current user", registry.HKEY_CURRENT_USER,
         r"Software\Microsoft\Windows\CurrentVersion\Run"),
        ("All users", registry.HKEY_LOCAL_MACHINE,
         r"Software\Microsoft\Windows\CurrentVersion\Run"),
    )
    entries = []
    for label, hive, path in locations:
        try:
            with registry.OpenKey(hive, path) as key:
                count = registry.QueryInfoKey(key)[1]
                for index in range(count):
                    try:
                        name, _value, _kind = registry.EnumValue(key, index)
                        entries.append((label, str(name)))
                    except OSError:
                        continue
        except OSError:
            continue

    if not entries:
        return "I could not find named startup entries in the standard Run keys."

    lines = ["Startup apps (registry Run entries):"]
    lines.extend(f"- {scope}: {name}" for scope, name in sorted(entries, key=lambda item: (item[0], item[1].casefold())))
    lines.append("This is a read-only list; startup settings were not changed.")
    return "\n".join(lines)
