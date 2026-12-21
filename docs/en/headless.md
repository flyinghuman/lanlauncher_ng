# LLNG Headless

LLNG Headless runs the server services of a LAN party (LAN party server, catalog and game sync, shared files, tournaments, schedule) on a machine **without a screen**: a small server, a virtual machine, a computer in a closet. It has no window and no player, so it does not show up in the player list, the seating plan, tournaments or any other party feature. You configure it from a normal LLNG client with the admin password.

## Start

```bash
run.sh --headless --library /srv/lan --nickname "LAN Box"
```

| Option | Meaning |
| --- | --- |
| `--headless` | No window and no browser; server mode is set automatically (also `LLNG_HEADLESS=1`). |
| `--library <folder>` | The library folder (the LAN folder). It is stored in the settings; later starts keep it (also `LLNG_HEADLESS_LIBRARY`). |
| `--nickname <name>` | The name of the server in the LAN party; default `LLNG <host name>` (also `LLNG_HEADLESS_NICKNAME`). |

There is no welcome wizard: the library, the nickname and server mode come from the options.

## Start at boot (Linux, systemd)

```bash
sudo /opt/lanlauncherng/app/tools/scripts/install-headless.sh --library /srv/lan --nickname "LAN Box"
```

The script creates a service user (`llng`), writes `/etc/systemd/system/llng-headless.service` (restart on failure, starts after the network is up), enables and starts it. `--print-unit` shows the unit without installing anything, `--uninstall` removes the service (data and user stay). The ports of the LAN party (`28384/udp`, `28385/tcp`, `4433/udp`, `28386/udp`) must be open in the firewall.

On Windows `--headless` works without a service; starting it at boot is not offered yet.

## Server code and admin password

A client pairs with the server by entering the **approval code** (four digits, valid three days, renewed automatically). A headless server has nobody at the screen, so it writes both values where an administrator finds them:

| What | Where |
| --- | --- |
| Approval code | The journal (`journalctl -u llng-headless \| grep headless_server_code`) and `data/lan/headless/server-code.txt` |
| Admin start password | `data/lan/headless/admin-password.txt` (created once, only readable by the service user); the journal only names the file |

Log in on a client with the start password (Settings, Network & LAN, LAN party admin), then set your own password there. An existing admin password is never replaced.

## Music (jukebox)

A headless server has no speakers. In the **Jukebox** tab a client presses **Play on this device** (or an admin chooses a device under **Play on**); that device fetches the songs from the server and plays them while its launcher window is open. Without a chosen device nothing plays and the tab says so.

## Network boot

Network boot runs on a headless server like on any Linux server. The systemd unit gives the service the three network rights `dnsmasq` needs (ambient capabilities), so no password dialog is needed. A client logged in as admin sees **Tools → Network boot** with the same settings, start/stop, leases, DNS entries and console as the server itself. Only these requests are passed on; allowing network services (`pkexec`) stays a local action.

## Configure from a client

A client that is logged in as admin of a headless server shows **Server settings** in the LAN party admin box: the name of the server, the library folder, automatic sync and the LAN statistics. Only these settings can be changed remotely; the local API of the server is never opened to the LAN.

![Server settings of a headless server](../assets/screenshots/en/settings-headless.webp)
