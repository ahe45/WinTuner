import ipaddress
import os
import re

from wintuner.core.commands import run_args


def configure_static_ip(
    adapter_name: str,
    ip: str,
    netmask_or_prefix: str,
    gateway: str | None = None,
    dns1: str | None = None,
    dns2: str | None = None,
) -> None:
    if not adapter_name:
        raise ValueError("어댑터 이름이 비어 있습니다.")

    ipaddress.IPv4Address(ip)
    mask = netmask_or_prefix.strip()
    if mask.isdigit():
        mask = _prefix_to_mask(int(mask))
    ipaddress.IPv4Network(f"{ip}/{mask}", strict=False)
    if gateway:
        ipaddress.IPv4Address(gateway)
    if dns1:
        ipaddress.IPv4Address(dns1)
    if dns2:
        ipaddress.IPv4Address(dns2)

    run_args(
        [
            "netsh",
            "interface",
            "ipv4",
            "set",
            "address",
            f"name={adapter_name}",
            "source=static",
            f"address={ip}",
            f"mask={mask}",
            f"gateway={gateway}" if gateway else "gateway=none",
            "store=persistent",
        ],
        check=False,
    )

    if dns1:
        run_args(
            [
                "netsh",
                "interface",
                "ipv4",
                "set",
                "dnsservers",
                f"name={adapter_name}",
                "static",
                f"address={dns1}",
                "primary",
            ],
            check=False,
        )
        if dns2:
            run_args(
                [
                    "netsh",
                    "interface",
                    "ipv4",
                    "add",
                    "dnsservers",
                    f"name={adapter_name}",
                    f"address={dns2}",
                    "index=2",
                ],
                check=False,
            )
    else:
        _set_dns_dhcp(adapter_name)


def configure_dhcp_ip(adapter_name: str) -> None:
    if not adapter_name:
        raise ValueError("어댑터 이름이 비어 있습니다.")
    run_args(
        ["netsh", "interface", "ipv4", "set", "address", f"name={adapter_name}", "source=dhcp"],
        check=False,
    )
    _set_dns_dhcp(adapter_name)


def enumerate_net_adapters() -> list[str]:
    names: list[str] = []
    exclude = re.compile(
        r"(bluetooth|teredo|isatap|6to4|ip[- ]?https|tunnel|pseudo|virtual|vethernet|hyper-?v|vmware|tap|wintun|debugger|커널)",
        re.I,
    )
    try:
        ps_cmd = (
            "Get-NetAdapter | "
            "Where-Object { $_.Status -ne 'Disabled' -and $_.InterfaceDescription -ne $null } | "
            "Select-Object -ExpandProperty Name"
        )
        cp = run_args(["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps_cmd], check=False)
        if cp.returncode == 0:
            for line in cp.stdout.splitlines():
                name = line.strip()
                if name and not exclude.search(name) and name not in names:
                    names.append(name)
    except Exception:
        pass

    if not names:
        names = _enumerate_adapters_from_registry(exclude)

    names.sort(key=_adapter_sort_key)
    return names


def _set_dns_dhcp(adapter_name: str) -> None:
    run_args(
        ["netsh", "interface", "ipv4", "set", "dnsservers", f"name={adapter_name}", "source=dhcp"],
        check=False,
    )


def _prefix_to_mask(prefix: int) -> str:
    if not 0 <= prefix <= 32:
        raise ValueError("잘못된 프리픽스 길이")
    bits = (0xFFFFFFFF << (32 - prefix)) & 0xFFFFFFFF
    return ".".join(str((bits >> (8 * i)) & 0xFF) for i in [3, 2, 1, 0])


def _enumerate_adapters_from_registry(exclude: re.Pattern[str]) -> list[str]:
    if os.name != "nt":
        return []

    import winreg

    names: list[str] = []
    allow = re.compile(r"^(이더넷(\s*\d+)?|ethernet(\s*\d+)?|wi-?fi(\s*\d+)?|wlan(\s*\d+)?)$", re.I)
    try:
        base = r"SYSTEM\CurrentControlSet\Control\Network\{4D36E972-E325-11CE-BFC1-08002BE10318}"
        access = 0x20019 | 0x0100
        root = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base, 0, access)
        index = 0
        while True:
            try:
                guid = winreg.EnumKey(root, index)
                index += 1
            except OSError:
                break
            try:
                conn = winreg.OpenKey(root, guid + r"\Connection", 0, access)
                name, _ = winreg.QueryValueEx(conn, "Name")
                winreg.CloseKey(conn)
                if name and allow.match(name) and not exclude.search(name) and name not in names:
                    names.append(name)
            except OSError:
                pass
        winreg.CloseKey(root)
    except Exception:
        pass
    return names


def _adapter_sort_key(name: str) -> tuple[int, str]:
    lower = name.lower()
    if lower.startswith(("ethernet", "이더넷")):
        return 0, name
    if lower.startswith(("wi-fi", "wifi", "wlan", "무선")):
        return 1, name
    return 2, name
