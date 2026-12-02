# Local Test Lab

The test lab runs several LLNG instances on one development machine so the clean smoke test and LAN debugging work without real hardware. It lives in `tools/lab/` and only creates resources named `llng-lab` (Compose project, Docker network, images `llng-lab-linux:*`). It never touches other Compose projects or virtual machines, in particular not a productive WinBoat instance.

## Layout

| Instance | Address on the lab network | UI on the host |
| --- | --- | --- |
| `server` (Debian 13, LAN server) | 10.77.0.10 | http://127.0.0.1:18081 |
| `client-debian` (Debian 13) | 10.77.0.11 | http://127.0.0.1:18082 |
| `client-ubuntu` (Ubuntu 24.04) | 10.77.0.12 | http://127.0.0.1:18083 |
| Windows VM (planned, libvirt) | 10.77.0.50 | RDP / virt-manager |

All instances share the Docker bridge `llnglab0` (10.77.0.0/24), so LAN broadcast discovery, pairing, the party channel and Ouisync work like on a real LAN. The bundled Ouisync CLI requires glibc 2.39 or newer, which both images provide. The launcher API only answers loopback clients; inside each container `socat` forwards the published port to `127.0.0.1:18080`, and the host publishes it on `127.0.0.1` only.

The host itself is also attached to the bridge (10.77.0.1). A LAN server running on the host therefore appears in the lab's server search; the smoke test only uses the lab server. To hide the host completely, drop LLNG ports on `llnglab0` in the host firewall.

## Modes

- `install` (default): each container installs `dist/linux/installer/lanlauncherng-installer.tar.gz` with `install.sh` like a fresh machine and runs the launcher as the unprivileged user `player`. Use it for the clean smoke test.
- `dev`: each container runs the repository sources (read-only bind mount at `/src`) with container-local data. Restart a container to load code changes.

## Commands

```bash
tools/lab/lab.sh build          # Linux installer + lab images
tools/lab/lab.sh up [--dev]     # start
tools/lab/lab.sh reset [--dev]  # discard all instance state and start clean
tools/lab/lab.sh smoke          # reset (install mode) and run the clean smoke test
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
