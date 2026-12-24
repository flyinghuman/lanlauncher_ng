# LLNG Headless

LLNG Headless runs the server services of a LAN party (LAN party server, catalog and game sync, shared files, tournaments, schedule) on a machine **without a screen**: a small server, a virtual machine, a computer in a closet. It has no window and no player, so it does not show up in the player list, the seating plan, tournaments or any other party feature. You configure it from a normal LLNG client with the admin password.

## Required packages (Linux)

| Package | What for |
| --- | --- |
| `python3` (with the `venv` module, tested with 3.13) | Required: LLNG runs in its own `.venv-runtime-lin` environment; no further Python packages are needed. |
| `tar`, `systemd`, `sudo` (or a root login) | Required: unpacking, the service, the setup. |
| `unrar` | Only for the `.rar` archives of older game packages. On Debian it is in `non-free` (`unrar-free` does not replace it). |
| `unzip` | Recommended for updates; without `unzip` the headless updater unpacks with Python. |
| `python3-venv`, `python3-pip` | Not needed. |

A terminal emulator, Wine and Proton are only needed to start games on a machine with a desktop, not for the server. The `runtime_dependency_hint` line in the journal is a fixed text and not an error. The programs for LLNG Share and network boot come with the package.

## Installation step by step (Debian 13, x86-64)

1. **Install the packages.**

   ```bash
   sudo apt-get update
   sudo apt-get install python3 unzip
   ```

2. **Optionally install `unrar`.** Add the `non-free` package source for it, as a new file `/etc/apt/sources.list.d/debian-nonfree.sources`:

   ```text
   Types: deb
   URIs: http://deb.debian.org/debian
   Suites: trixie trixie-updates
   Components: non-free
   Signed-By: /usr/share/keyrings/debian-archive-keyring.pgp

   Types: deb
   URIs: http://security.debian.org/debian-security
   Suites: trixie-security
   Components: non-free
   Signed-By: /usr/share/keyrings/debian-archive-keyring.pgp
   ```

   ```bash
   sudo apt-get update
   sudo apt-get install unrar
   ```

3. **Download LLNG** and unpack it as a normal user (not with `sudo`, or the archive keeps its wide-open file rights). From the [release page](https://github.com/flyinghuman/lanlauncher_ng/releases) take `lanlauncherng-installer-<version>-linux-x64.tar.gz` and `SHA256SUMS.txt`.

   ```bash
   sha256sum -c SHA256SUMS.txt --ignore-missing
   tar -xzf lanlauncherng-installer-<version>-linux-x64.tar.gz
   ```

4. **Install the program** (to `/opt/lanlauncherng`; the `rslsync` warning concerns Resilio mode only):

   ```bash
   sudo ./lanlauncherng-installer/install.sh
   ```

5. **Set up the service.** `/srv/lan` is the library folder and needs room for the games:

   ```bash
   sudo /opt/lanlauncherng/app/tools/scripts/install-headless.sh --library /srv/lan --nickname "LAN Box"
   ```

6. **Open the firewall** if one is active, for example with `ufw`:

   ```bash
   sudo ufw allow 28384/udp
   sudo ufw allow 28385/tcp
   sudo ufw allow 4433/udp
   sudo ufw allow 28386/udp
   sudo ufw allow 28387/tcp
   # For network boot also:
   sudo ufw allow 67/udp
   sudo ufw allow 69/udp
   sudo ufw allow 4011/udp
   sudo ufw allow 53
   sudo ufw allow 28390/tcp
   ```

7. **Check.** The service must be `active` and `enabled`, the local page answers `200`:

   ```bash
   systemctl is-active llng-headless
   systemctl is-enabled llng-headless
   python3 -c "import urllib.request as u; print(u.urlopen('http://127.0.0.1:18080/').status)"
   sudo journalctl -u llng-headless -n 50
   ```

8. **Read the approval code and the admin password:**

   ```bash
   sudo cat /opt/lanlauncherng/data/lan/headless/server-code.txt
   sudo cat /opt/lanlauncherng/data/lan/headless/admin-password.txt
   ```

9. **Pair a client.** On the client save the launcher mode **Client** under **Settings → Network & LAN**, search for LAN servers, choose the server, enter the approval code and connect to the server. A headless server asks for the code, even when it is the only one on the network. To do without the code when this is the only server, install the service with `install-headless.sh --open-pairing`, or switch it on later as a logged-in admin on a client (**Settings → Network & LAN**). Every device on the network can then pair without a code.

10. **Change the admin password.** On the paired client log in with the start password in the **LAN party admin** box and set your own.

## Updating (Linux, from version 0.8.054)

A headless server has no **Stop app** button, so `systemctl stop` and `restart` never install an update. Use this command:

```bash
sudo /opt/lanlauncherng/app/tools/scripts/update-headless.sh --check   # only look
sudo /opt/lanlauncherng/app/tools/scripts/update-headless.sh           # install
```

- **Source:** the signed package in the library's update channel (`<library>/ng_provider/update/`). `--manifest <path>/update-manifest.json` names another one; the package has to lie next to it.
- **Checks:** signature, checksum and a higher version, before the service is stopped. With nothing new, or a package that has not fully arrived, the server keeps running.
- **Rollback:** if the new version does not run and answer, the previous one comes back together with its data.
- **Files:** working data and the last backup are in `/opt/.llng-headless-update` (root only).

The command only runs when you call it; no timer is set up.

### Updating from an admin client

A client with an admin login shows the server's version under **Settings → LAN server**. When the update channel holds a newer one, **Install update on the server now** appears there, and an info sign marks the **Settings** tab and the **LAN server** category. The server restarts; if the update fails it keeps its version.

The service has no rights for this: it only leaves a request file, on which systemd (`llng-headless-update.path`) runs the command above as root. Version and package come from the signed manifest only. New installations set this up with `install-headless.sh`. On an existing server run this once, after updating it to this version:

```bash
sudo /opt/lanlauncherng/app/tools/scripts/install-headless.sh --update-button
```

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

The script creates a service user (`llng`), writes `/etc/systemd/system/llng-headless.service` (restart on failure, starts after the network is up), enables and starts it. `--print-unit` shows the unit without installing anything, `--uninstall` removes the service (data and user stay). The ports of the LAN party (`28384/udp`, `28385/tcp`, `4433/udp`, `28386/udp`, `28387/tcp`) must be open in the firewall.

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

Network boot runs on a headless server like on any Linux server. The systemd unit gives the service the three network rights `dnsmasq` needs (ambient capabilities), so no password dialog is needed. A client logged in as admin sees **Tools → Network boot** with the same settings, start/stop, leases, DNS entries and console as the server itself. The server fetches the image itself: **Download to the server**. Allowing network services (`pkexec`) stays a local action. DNS, the own DHCP server and a chosen image start with the service by default (**Start automatically with the server**), DNS and DHCP also without an image.

## Configure from a client

A client that is logged in as admin of a headless server runs that server (from version 0.8.054 on server and client):

| Place on the client | What you change on the server |
| --- | --- |
| **Settings → LAN server** | LAN title and links, sharing and describing own games, hidden games, kids list, admin and food admin password, file share (folder and limits), name, library folder and sync options |
| **Settings → LAN server → Games on the server** | Download games to the server or stop a download |
| **Settings → Network & LAN** | Show or renew the approval code, pairing without a code |
| **Tools → Network boot** | Download the image to the server, set up DHCP (also as its own DHCP server) and DNS with own entries, start it, see the assigned addresses, read the DHCP, DNS and TFTP messages in the console. The server needs its catalog for this, otherwise there is no image to choose. |

The list of available games follows the server's catalog: when it changes, the new list appears on the client after a few seconds, and ticks not saved yet stay.

A new admin password ends all other logins; whoever changes it stays logged in. It cannot be removed remotely. `admin-password.txt` holds only the start password and no longer works after a change. Remote control exists for headless servers only; a server with a window is run at its own screen. The local API of the server is never opened to the LAN, only the functions named here are passed on.

Name and library folder from the systemd unit apply on the first start and when you change them in the unit. Otherwise changes made on a client survive restarts.

![Server settings of a headless server](../assets/screenshots/en/settings-headless.webp)
