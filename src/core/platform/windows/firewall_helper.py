"""Elevated helper that creates LANLauncherNG firewall rules with netsh (LLNG-355).

Started by the Windows adapter through one UAC prompt:
``python -m src.core.platform.windows.firewall_helper add udp:20209 tcp:28385``.
It also allows the bundled sync programs by program rule (LLNG-412).
Arguments are validated strictly; only rule names from FirewallRule are used.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

from src.core.platform.common.firewall import TRUSTED_PROGRAMS, FirewallRule

_SPEC = re.compile(r"^(udp|tcp):([0-9]{1,5})$")


def parse_specs(values: list[str]) -> list[FirewallRule]:
    rules = []
    for value in values:
        match = _SPEC.fullmatch(value)
        if match is None or not 1 <= int(match.group(2)) <= 65535:
            raise ValueError(value)
        rules.append(FirewallRule(match.group(1), int(match.group(2))))
    return rules


def _netsh(*args: str) -> int:
    completed = subprocess.run(  # noqa: S603 - fixed system tool and validated arguments
        ["netsh", "advfirewall", "firewall", *args],
        capture_output=True,
        text=True,
        check=False,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    return completed.returncode


def clear_program_rules() -> None:
    """Remove inbound rules Windows made for this launcher's own program (LLNG-410).

    After a cancelled "allow access?" question Windows keeps a block rule for
    the program, and a block rule wins over the port rules below. The port
    rules name no program, so they are not touched.
    """
    folder = Path(sys.executable).parent
    for name in ("python.exe", "pythonw.exe"):
        _netsh("delete", "rule", "name=all", "dir=in", f"program={folder / name}")


def trust_programs() -> int:
    """Allow the sync programs by program rule, as the setup does (LLNG-412).

    Every inbound rule for the program goes first: a block rule Windows kept after
    a cancelled question would win over the new allow rule.
    """
    folder = Path(sys.executable).parent.parent
    failures = 0
    for name, file_name in TRUSTED_PROGRAMS:
        program = folder / file_name
        _netsh("delete", "rule", "name=all", "dir=in", f"program={program}")
        failures += _netsh(
            "add", "rule", f"name={name}", "dir=in", "action=allow", f"program={program}", "profile=any",
        ) != 0
    return failures


def add_rules(rules: list[FirewallRule]) -> int:
    clear_program_rules()
    failures = trust_programs()
    for rule in rules:
        # Same commands as the Inno Setup installer; delete first to avoid duplicates.
        _netsh("delete", "rule", f"name={rule.name}")
        failures += _netsh(
            "add", "rule", f"name={rule.name}", "dir=in", "action=allow",
            f"protocol={rule.protocol.upper()}", f"localport={rule.port}", "profile=any",
        ) != 0
    return 0 if failures == 0 else 1


def main(argv: list[str]) -> int:
    # No port at all is valid: then only the program rules are refreshed.
    if not argv or argv[0] != "add":
        return 2
    try:
        rules = parse_specs(argv[1:])
    except ValueError:
        return 2
    return add_rules(rules)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
