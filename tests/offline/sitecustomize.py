"""Test-process Python audit policy. Loaded at interpreter startup via PYTHONPATH.

This restricts Python socket operations, not arbitrary native executables. It is
an offline regression guard for this Python-only stage, not a repository sandbox.
"""

import ipaddress
import sys
from typing import Any


def check_host(host: Any) -> None:
    if isinstance(host, bytes):
        host = host.decode("ascii")
    if host in (None, "", "localhost"):
        return
    try:
        if ipaddress.ip_address(host).is_loopback:
            return
    except ValueError:
        pass
    raise PermissionError("stage1 offline policy: non-loopback network denied")


def audit(event: str, args: tuple[Any, ...]) -> None:
    if event in {"socket.connect", "socket.sendto", "socket.bind"}:
        address = args[1]
        if isinstance(address, tuple):
            check_host(address[0])
    elif event in {"socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr"}:
        check_host(args[0])


sys.addaudithook(audit)
