"""Inbound firewall rules LANLauncherNG needs, shared by platform adapters (LLNG-355)."""

from __future__ import annotations

from dataclasses import dataclass

RULE_PREFIX = "LANLauncherNG"
DISCOVERY_PORT = 28384
PARTY_PORT = 28385
DISCOVERY_REPLY_PORT = 28386
SHARE_DEFAULT_PORT = 4433
BEAMER_PORT = 28387


@dataclass(frozen=True)
class FirewallRule:
    protocol: str
    port: int

    @property
    def name(self) -> str:
        # Installers create rules with the same names, so checks find them.
        return f"{RULE_PREFIX} {self.protocol.upper()} {self.port}"

    @property
    def spec(self) -> str:
        return f"{self.port}/{self.protocol}"


# Windows: the sync programs listen on their own, so Windows asks "allow access?" for
# each of them unless an inbound allow rule names the program (LLNG-412). File names
# are relative to the bundled Windows folder; Resilio's btsync.exe is a local drop-in,
# and a rule for a file that is not there yet is harmless.
TRUSTED_PROGRAMS = (
    ("LANLauncherNG Share", "llng-share.exe"),
    ("LANLauncherNG Resilio Sync", "btsync.exe"),
)

INSTALLER_RULES = (
    FirewallRule("udp", DISCOVERY_PORT),
    FirewallRule("tcp", PARTY_PORT),
    FirewallRule("udp", SHARE_DEFAULT_PORT),
    FirewallRule("udp", DISCOVERY_REPLY_PORT),
    FirewallRule("tcp", BEAMER_PORT),
)


def required_rules(role: str, *, party_enabled: bool, share_port: int, host_games: bool = False,
                   beamer: bool = False) -> list[FirewallRule]:
    """Return the inbound rules this device needs for its LAN role.

    A LAN party client listens on the party port too: for the minigames it hosts
    (ADR-0005) and for the connection test of the network check (LLNG-410).
    ``host_games`` is kept for callers; it no longer changes the answer.
    """
    rules: list[FirewallRule] = []
    if role == "server":
        rules.append(FirewallRule("udp", DISCOVERY_PORT))
        if party_enabled:
            rules.append(FirewallRule("tcp", PARTY_PORT))
            if beamer:
                rules.append(FirewallRule("tcp", BEAMER_PORT))
    else:
        rules.append(FirewallRule("udp", DISCOVERY_REPLY_PORT))
        if role == "client" and party_enabled:
            rules.append(FirewallRule("tcp", PARTY_PORT))
    # Port 0 means the program picks one; it cannot be named in a rule in advance.
    if 0 < int(share_port) <= 65535:
        rules.append(FirewallRule("udp", int(share_port)))
    return rules
