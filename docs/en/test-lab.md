# Local Test Lab

The test lab runs several LLNG instances on one development machine so the clean smoke test and LAN debugging work without real hardware. It lives in `tools/lab/` and only creates resources named `llng-lab` (Compose project, Docker network, images `llng-lab-linux:*`). It never touches other Compose projects or virtual machines, in particular not a productive WinBoat instance.

## Layout

| Instance | Address on the lab network | UI on the host |
| --- | --- | --- |
| `server` (Debian 13, LAN server) | 10.77.0.10 | http://127.0.0.1:18081 |
| `client-debian` (Debian 13) | 10.77.0.11 | http://127.0.0.1:18082 |
| `client-ubuntu` (Ubuntu 24.04) | 10.77.0.12 | http://127.0.0.1:18083 |
| `client-windows` (Windows 11 Enterprise Evaluation, German, libvirt VM) | 10.77.0.50 (DHCP) | http://127.0.0.1:18084 via `windows/vm.sh tunnel` |
| `client-windows10` (Windows 10 22H2, German, libvirt VM, optional) | 10.77.0.51 (DHCP) | http://127.0.0.1:18085 via `LLNG_LAB_WINDOWS=win10 windows/vm.sh tunnel` |

All instances share the Docker bridge `llnglab0` (10.77.0.0/24), so LAN broadcast discovery, pairing, the party channel and LLNG Share work like on a real LAN. The bundled programs require glibc 2.36 or newer, which both images provide. The launcher API only answers loopback clients; inside each container `socat` forwards the published port to `127.0.0.1:18080`, and the host publishes it on `127.0.0.1` only.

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
3. `tools/lab/windows/deploy.sh [setup.exe]` copies the Windows setup (default `dist/windows/installer/lanlauncherng-setup-<VERSION>.exe`) into the VM, installs it silently with the desktop icon task, creates `C:\LAN` and starts LLNG through a logon task in the interactive session.
4. `tools/lab/windows/vm.sh tunnel` forwards the VM's loopback-only launcher API to `127.0.0.1:18084`.

`tools/lab/lab.sh smoke --windows` runs all four steps and includes the Windows client in every chat check. Rebuild the Windows setup after code changes with `pwsh tools/scripts/build-installer-windows.ps1 -PackageRoot dist/windows/lanlauncherng`.

Interact with the VM in virt-manager (`vm.sh console`), over RDP (`xfreerdp3 /v:10.77.0.50 /u:player`) or SSH (`vm.sh ssh`). The lab never starts, stops or changes the WinBoat container or its storage. The base image has User Account Control switched off and runs everything with administrator rights; to test anything that depends on rights (the self-update under `Program Files`, firewall setup), set `EnableLUA` to 1 under `HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System` and reboot (`ConsentPromptBehaviorAdmin` 0 confirms prompts without a click).

### Windows 10 variant

`LLNG_LAB_WINDOWS=win10` makes `windows/vm.sh`, `windows/build-base.sh` and `windows/deploy.sh` work on a second VM (libvirt domain `llng-lab-win10`, MAC ...:51, address 10.77.0.51, files under `~/llng-lab/windows/win10`). Without the variable everything targets the Windows 11 VM as before. Both VMs share the bridge and the lab DHCP service; start only the one you test (`lab.sh up` restarts `dhcp` with the second address entry).

1. `LLNG_LAB_WINDOWS=win10 LLNG_LAB_WIN10_ISO=<path to the German Windows 10 22H2 x64 ISO> tools/lab/windows/build-base.sh` installs it unattended with the same dockur/windows container approach (`llng-lab-win10-install`, viewer on `http://127.0.0.1:18007`) and the same OEM script (user `player`, password `llng-lab`, auto-logon, OpenSSH, no BitLocker, private networks). Windows 10 needs no TPM or Secure Boot. The result is `base.qcow2` in the win10 folder; unlike the Windows 11 evaluation the installation does not expire by itself but is unlicensed.
2. `LLNG_LAB_WINDOWS=win10 tools/lab/windows/vm.sh reset|start|stop|status|wait|ssh|tunnel|destroy` and `LLNG_LAB_WINDOWS=win10 tools/lab/windows/deploy.sh [setup.exe]` behave as for Windows 11 (tunnel on port 18085).
3. WebView2: the native launcher window `llng-window.exe` needs the Evergreen WebView2 runtime; without it the launcher falls back to a browser app window. The plain base image is left as installed, so both cases can be tested. `LLNG_LAB_WINDOWS=win10 tools/lab/windows/vm.sh webview2` reports whether the runtime is present in the running VM. `... vm.sh webview2-image` (needs internet in the VM) resets the VM, installs the runtime silently and stores `base-webview2.qcow2`; `LLNG_LAB_BASE=webview2 ... vm.sh reset` then boots from it. The same variable works for Windows 11.

## Network boot test

`tools/lab/pxe/smoke.sh [--image <folder>] [--firmware bios|uefi|both] [--full-dhcp] [--dirty]` boots a VM without an operating system from the real netboot service ([Network boot](netboot.md)), once with BIOS and once with UEFI firmware (`LLNG_LAB_PXE_FIRMWARE=bios|uefi` for `tools/lab/pxe/vm.sh`). It needs a built image (`tools/netboot/build.sh`, newest folder in `dist/netboot` by default), Docker and libvirt as for the Windows client.

- The compose service `netboot` (profile `pxe`, 10.77.0.3, started only by the test) runs `NetbootService` of the repository (`tools/lab/pxe/serve.py`) and writes its state for the test. The lab DHCP stays in charge (proxyDHCP); with `--full-dhcp` the lab DHCP is stopped and the netboot service hands out addresses and DNS. Before that the test checks that the service refuses to start its own DHCP beside the running lab DHCP.
- `tools/lab/pxe/vm.sh` defines the libvirt domains `llng-lab-pxe-bios` (10.77.0.52) and `llng-lab-pxe-uefi` (10.77.0.53) on the bridge `llnglab0` and makes the data disk: NTFS, label `LANDISK`, folder `LAN\ng_provider` (`--dirty` leaves the volume dirty). `vm.sh exec '<command>'` runs a command in the guest through the guest agent; `shot <file>` saves a screenshot.
- The test checks: the loader, kernel and image are fetched; the system runs from the image; the disk is mounted under its label; the LAN folder is the library; the settings file lives on the disk; LLNG answers; after a restart a file written before is still there and the image comes from the disk (no second download). A real GPU can only be tested on hardware.
