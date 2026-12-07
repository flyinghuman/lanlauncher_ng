# Local Test Lab

The test lab runs several LLNG instances on one development machine so the clean smoke test and LAN debugging work without real hardware. It lives in `tools/lab/` and only creates resources named `llng-lab` (Compose project, Docker network, images `llng-lab-linux:*`). It never touches other Compose projects or virtual machines, in particular not a productive WinBoat instance.

## Layout

| Instance | Address on the lab network | UI on the host |
| --- | --- | --- |
| `server` (Debian 13, LAN server) | 10.77.0.10 | http://127.0.0.1:18081 |
| `client-debian` (Debian 13) | 10.77.0.11 | http://127.0.0.1:18082 |
| `client-ubuntu` (Ubuntu 24.04) | 10.77.0.12 | http://127.0.0.1:18083 |
| `client-windows` (Windows 11 Enterprise Evaluation, German, libvirt VM) | 10.77.0.50 (DHCP) | http://127.0.0.1:18084 via `windows/vm.sh tunnel` |

All instances share the Docker bridge `llnglab0` (10.77.0.0/24), so LAN broadcast discovery, pairing, the party channel and Ouisync work like on a real LAN. The bundled Ouisync CLI requires glibc 2.39 or newer, which both images provide. The launcher API only answers loopback clients; inside each container `socat` forwards the published port to `127.0.0.1:18080`, and the host publishes it on `127.0.0.1` only.

The host itself is also attached to the bridge (10.77.0.1). A LAN server running on the host therefore appears in the lab's server search; the smoke test only uses the lab server. To hide the host completely, drop LLNG ports on `llnglab0` in the host firewall.

Memory is capped so the lab cannot exhaust the host: every container gets at most 2 GiB including swap (`LLNG_LAB_MEM_LIMIT`, for example `LLNG_LAB_MEM_LIMIT=4g tools/lab/lab.sh up`), the Windows VM 4 GiB (`LLNG_LAB_WIN_RAM_GIB`). A container that exceeds its cap has the process killed instead of pushing the host into swap; `tools/lab/lab.sh status` and `docker stats` show the usage.

## Modes

- `install` (default): each container installs `dist/linux/installer/lanlauncherng-installer.tar.gz` with `install.sh` like a fresh machine and runs the launcher as the unprivileged user `player`. Use it for the clean smoke test.
- `dev`: each container runs the repository sources (read-only bind mount at `/src`) with container-local data. Restart a container to load code changes.

## Commands

```bash
tools/lab/lab.sh build          # Linux installer + lab images
tools/lab/lab.sh up [--dev]     # start
tools/lab/lab.sh reset [--dev]  # discard all instance state and start clean
tools/lab/lab.sh smoke [--windows]  # reset (install mode) and run the clean smoke test
tools/lab/lab.sh status         # versions and UI addresses
tools/lab/lab.sh logs client-ubuntu
tools/lab/lab.sh shell server   # root shell (strace, ss, ip are installed)
tools/lab/lab.sh down
```

Run `build` again after code changes before an `install`-mode test.

## Clean smoke test

`tools/lab/smoke.py` uses only the standard library and the local launcher API. It checks:

1. health and version of all instances,
2. LAN server role and nicknames,
3. server discovery and pairing with a fresh pairing code,
4. the party connection of both clients,
5. chat delivery in every direction (with delivery time per direction),
6. reconnect and delivery after a server restart,
7. delivery of a message sent while one client's network is cut off (`--outage-seconds`, default 20).

A failing step prints the reason and exits with status 1. Party connection changes are logged at INFO level (`party_relay_state` on clients, `party_stream_opened`/`party_stream_closed` on the server), which the smoke test enables.

## Windows client

Requirements on the host: `qemu-desktop`, `edk2-ovmf`, a running `libvirtd` and membership in the `libvirt` group.

1. `tools/lab/windows/build-base.sh` creates the base image once. A separate container `llng-lab-win-install` (dockur/windows, its own storage under `~/llng-lab/windows/install`) downloads Windows 11 Enterprise Evaluation and installs it unattended. The OEM script `windows/oem/setup-lab.ps1` enables OpenSSH with the key `~/.ssh/llng_lab_ed25519`, permanent auto-logon of `player` (password `llng-lab`), disables BitLocker, sleep and forced update reboots, marks networks private, and powers off. The disk becomes `~/llng-lab/windows/base.qcow2` (read-only). The evaluation expires after 90 days; delete the base image and run the script again.
2. `tools/lab/windows/vm.sh reset` boots the libvirt domain `llng-lab-win` from a fresh overlay `run.qcow2` on the bridge `llnglab0`; the lab DHCP service (`dhcp`, 10.77.0.2) assigns 10.77.0.50. All changes are discarded at the next `reset`. `vm.sh` grants the QEMU user traverse-only ACLs on the folders up to the images.
3. `tools/lab/windows/deploy.sh [setup.exe]` copies the Windows setup (default `dist/windows/installer/lanlauncherng-setup-<VERSION>.exe`) into the VM, installs it silently with the desktop icon and Dokan driver tasks, creates `C:\LAN` and starts LLNG through a logon task in the interactive session.
4. `tools/lab/windows/vm.sh tunnel` forwards the VM's loopback-only launcher API to `127.0.0.1:18084`.

`tools/lab/lab.sh smoke --windows` runs all four steps and includes the Windows client in every chat check. Rebuild the Windows setup after code changes with `pwsh tools/scripts/build-installer-windows.ps1 -PackageRoot dist/windows/lanlauncherng`.

Interact with the VM in virt-manager (`vm.sh console`), over RDP (`xfreerdp3 /v:10.77.0.50 /u:player`) or SSH (`vm.sh ssh`). The lab never starts, stops or changes the WinBoat container or its storage. The base image has User Account Control switched off and runs everything with administrator rights; to test anything that depends on rights (the self-update under `Program Files`, firewall setup), set `EnableLUA` to 1 under `HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System` and reboot (`ConsentPromptBehaviorAdmin` 0 confirms prompts without a click).
