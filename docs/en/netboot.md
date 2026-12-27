# Network boot (PXE / iPXE)

LLNG can boot a ready-made Linux gaming system over the network, so that every player has the same prerequisites: all drivers (network, sound, Nvidia, AMD and Intel graphics), Wine, Proton and LANLauncherNG are already in the image. The decision is recorded in [ADR-0008](../shared/adr/ADR-0008.md).

| Part | What it does |
| --- | --- |
| **Image** (a tool in the catalog) | Built with Docker (`tools/netboot/build.sh`), based on CachyOS (fallback Arch Linux). Distributed like a game through LLNG Share, but only downloaded, never installed. |
| **Boot service** (LLNG server) | A Linux server in server mode hands out the boot loader (proxyDHCP or its own DHCP), TFTP, the boot menu and the image files over HTTP, and can answer DNS. |
| **Player computer** | Starts from the network (PXE, BIOS or UEFI), keeps the image and its own settings on a local disk, mounts the local disks and finds the LAN folder. |

![Tools section with the network boot settings](../assets/screenshots/en/tools-netboot.webp)

## Requirements

- The server is a **Linux computer in server mode**. On Windows the section is not offered.
- Player computers: network boot enabled in the firmware (BIOS or UEFI), **Secure Boot off** (the boot loader iPXE is not signed), 8 GB RAM or more, a local disk with at least 20 GB free (NTFS, ext4, btrfs, xfs, exFAT).
- The image is large (about 3 to 5 GB). Each player computer downloads it once per version and keeps it on its disk.

## Build the image

On the server (needs Docker, no other tools):

```bash
tools/netboot/build.sh --version 2026.12.22            # CachyOS
tools/netboot/build.sh --version 2026.12.22 --base arch # Arch Linux
```

The result is the folder `dist/netboot/<version>` with `vmlinuz`, `initramfs.img`, `rootfs.sfs` (squashfs, zstd) and `netboot.json` (version, sizes, SHA-256). The build uses only the generic x86-64 repositories, so older computers boot as well. The kernel is `linux-cachyos` with prebuilt Nvidia modules (Turing and newer; older cards run with nouveau/NVK), Mesa with Vulkan (AMD, Intel), 32-bit libraries, Wine (staging), Proton with `umu-launcher`, PipeWire, NetworkManager and KDE Plasma with automatic login (dark theme, a random background at every login, no KDE Wallet; winetricks and protontricks are installed). LLNG is installed from the normal Linux package.

Publish the folder like a game: put it in the game library under its own ID and add an entry with `"kind": "tool"` and `"tool_type": "netboot-image"` to the signed catalog index. Clients that sync the channel then see it in **Tools**.

## Set up the server

1. **Tools → Network boot** (only visible on a Linux server in server mode). Download the image in the list first. The section itself offers **Download to the server** too, also on a client logged in as admin of a [headless server](headless.md).
2. **Allow network services** once. The services use ports below 1024; the button asks for an administrator password (`pkexec`) and gives only the bundled `dnsmasq` the right to open them. LLNG itself keeps running without administrator rights. After an update that replaces `dnsmasq` the button appears again.
3. Choose the **image** and the **network interface** (automatic uses the default route).
4. Choose how addresses are given:
    - **proxyDHCP (recommended):** the router keeps giving the addresses; LLNG only adds the boot information. No conflict with an existing DHCP server.
    - **Own DHCP server:** enter the first and last address, the gateway and the lease time. Switch the router's DHCP server off first. LLNG asks the network before the start whether another DHCP server answers and refuses to start if one does (`netboot_dhcp_conflict`). The question needs UDP port 68, which a normal user may not open: LLNG then cannot check, starts anyway and shows the warning `netboot_dhcp_probe_unavailable`, so make sure yourself that no other DHCP server runs. Servers that only answer known computers are not seen by the check.
5. **Answer DNS queries** (optional) makes LLNG a name server: it forwards to the servers you list (for example `1.1.1.1`) and knows the local names (`llng-server.lan` and the computers that got an address from it). Under **Own DNS entries** you add, change and remove entries by hand (name and IPv4 address; a name without a dot belongs to the domain, `nas` becomes `nas.lan`).
With the own DHCP server the **first and last address** and the **lease time** (for example `12h`, `1d`), the **gateway** and the **DNS servers** handed to the computers are set here as well (DNS empty: this server when its DNS is on, otherwise the forwarding servers). The list **Assigned addresses** shows each lease with a **Delete** button; deleting restarts the service briefly, and the computer gets a new address at its next request.
6. **Start network boot.** The list **Computers that boot** shows each computer and how much of the image it has fetched.

    **Start automatically with the server** is on: DNS (when switched on), the own DHCP server and, with an image chosen, network boot start at every start of the server, also if you stopped them before. If the network is not ready yet, the server tries again every 30 seconds. Switch the option off and save to start by hand only.

7. **Console** (below the status): a live list of what the computers ask for. DHCP and PXE requests, DNS lookups (when DNS is on), the boot loader files over TFTP and the image files over HTTP with their progress, each with the address of the computer. Filter by kind or type into **Filter** (matches text and address), **Pause** to read, **Clear** to start fresh. The last 400 lines are kept; the server keeps the latest 600 and cuts its log file at 8 MB.

**Another DHCP server on the network:** with the own DHCP server chosen and another one already answering, the DNS service still starts if DNS is on. The section says that DHCP could not be activated, and LLNG looks again every 30 seconds; once the other server is gone, DHCP (and network boot) start by themselves.

**DNS and DHCP without an image:** neither needs an image. With **Answer DNS queries** or **Own DHCP server** the button **Start DNS/DHCP** starts just these services; the network services have to be allowed for that. If a chosen image is not there yet, DNS and DHCP run anyway and network boot joins them as soon as it is downloaded.

![The console of the network boot section](../assets/screenshots/en/tools-netboot-console.webp)

Firewall: UDP `67`, `69`, `4011` (and `53` for DNS), TCP `28390` (HTTP, changeable). See [Firewall ports](sync-provider.md#firewall-ports). Network boot is not available in kids mode.

**Forcing DHCP:** with **Run DHCP even if another DHCP server answers** (off by default) the own server does not step back, so nobody can switch it off by starting their own. It does **not** switch the foreign server off: computers take whichever offer arrives first. Only DHCP snooping on the network switch blocks it reliably. The section names the address of the other server; a running server looks every two minutes.

**Services:** below the status (and in the server settings of an admin client) **DNS**, **DHCP** and **Image boot** each say whether they are active, off or blocked.

## What the player computer does

1. The firmware asks for a network boot; the server answers with the iPXE loader (`undionly.kpxe` for BIOS, `ipxe.efi` for UEFI), which fetches the boot menu, kernel and initramfs over HTTP.
2. The initramfs requests an address, looks for a store folder `llng-netboot` on a local disk (the disk that holds the LAN folder is preferred, otherwise the largest) and downloads `rootfs.sfs` once into `llng-netboot/images/<version>`; later starts use the copy on the disk after checking its SHA-256. Older versions are deleted. Without a writable disk the image is kept in RAM and nothing is saved.
3. The system runs from the read-only image with a RAM layer on top, so it starts clean every time. **The settings of the computer** (home folder, LLNG data and settings, Wi-Fi and Bluetooth, sound) live in `llng-netboot/machines/<mac>.ext4` on the local disk and are still there after a restart.
4. All local disks are mounted below `/run/media/llng/<label>`. LLNG looks for the **LAN folder** (a folder with `ng_provider` or `locallansync`, otherwise a folder named `LAN`) and sets it as the game library, unless the player chose another one.
5. NTFS volumes that Windows left dirty (hibernation or fast start) are only mounted read-only and never used as the store. A volume that only LLNG left dirty (the computer was switched off) is taken over.

Boot menu entries (hold a key at the loader): start (default), without the Nvidia driver, download the image again, reset the settings of this computer.

## Troubleshooting

| Symptom | Cause and remedy |
| --- | --- |
| The computer does not get a loader | Firewall (UDP 67/69/4011), another PXE server on the network, or Secure Boot is on. |
| `netboot_privileges_missing` | Use **Allow network services** once on the server. The systemd service of LLNG Headless already has the rights; if they are missing there, run `install-headless.sh` again. |
| `netboot_dhcp_conflict` | Another DHCP server answers; switch it off, use proxyDHCP or force DHCP. DNS is not affected. |
| Boot stops with "no network address" | The network card has no driver in the initramfs; report the card. |
| Settings are lost after a restart | No writable local disk was found (the boot log `/run/llng/boot.log` says "kept in RAM"). |

The log of the network services is `data/logs/dnsmasq.log`. The Docker-based test of both firmwares is described in [Local test lab](test-lab.md#network-boot-test).
