- [x] LLNG-454 Versions use `MAJOR.MINOR.NNN` with three digits; 999 rolls over to the next minor.
- [x] LLNG-453 "Remove downloaded data" seemed to do nothing: the result went to the settings view, a wanted download recreated the repository, and the finished job kept reporting 100 %.
- [ ] LLNG-452 Windows: an update is rolled back because copying `data` stumbles over the dead junction a Dokan mount leaves in `data/ouisync/mounts`. Fixed in both updaters and the provider; open: verify on Windows. Installations up to 0.7.998 with such a link need it removed once by hand before updating.
- [x] LLNG-451 Sync & providers: more room for the repository list, repository settings collapsed at the bottom.
- [ ] LLNG-450 Option to stop the sync services while a game runs (frees memory); during an installation or mount Ouisync stays, offline. Built; open: check the game detection, the restart and mounting with sync switched off (Dokan) on Windows.
- [x] LLNG-449 Pause and resume the distribution of a single game, kept across restarts.
- [x] LLNG-448 Show download progress and a running installation on the game tiles.
- [x] LLNG-447 After a failed install the game cannot be installed again: the start button is disabled while the complete download keeps syncing and the watchdog does not retry.
- [x] LLNG-446 Windows: the install after an Ouisync download fails with `ouisync_mount_path_unsafe` because the mount root becomes a junction when mounting.
- [x] LLNG-445 Resilio start on Linux flaps between starting and failed: the forked daemon is treated as gone (closed-port cache, exit code 0) and the watchdog restarts it.
- [ ] LLNG-444 Ouisync: the index stalls on the LAN because queued requests are sent while choked; fix it and prefer local peers. Built and shipped; open: LAN test with several machines, memory use during large downloads, then decide about an upstream pull request.
- [x] LLNG-443 Ouisync: a replica with an incomplete index never requests blocks; detect this stall and create the replica again.
- [x] LLNG-442 Ouisync: stopping a download failed with a timeout on a busy repository and the download resumed by itself.
- [x] LLNG-441 Bulwark: the core repairs 3 points after every survived wave.
- [x] LLNG-440 Bulwark mana boxes: brutes and bosses scatter boxes that fly to a reachable spot, stay there and give extra mana to whoever walks over them.
- [x] LLNG-439 Bulwark balancing and core shield: more mana per player for small teams, boss hit points follow the team size, host setting for mana per wave (50–300 %), a core shield the attackers have to break first, recharging after a quiet time, with five levels to buy.
- [x] LLNG-438 Lab smoke test: wait until the server can hand out a pairing code instead of asking once right after the role change (failed with `lan_pair_unavailable` when LAN discovery had not started yet).
- [x] LLNG-436 Minigame Bulwark, phase 1: cooperative 3D tower defence (WebGL2, no library) with an own figure per player, walls that redirect the attackers (the way can never be closed), three towers, three weapons, mana per wave with gifting, four attacker kinds plus a boss, 20 waves, one map.
- [ ] LLNG-437 Bulwark, later phases: more maps, more towers and attacker kinds, bots, richer effects and models, balancing after play tests with several players, touch controls.
- [x] LLNG-435 Glowtrail: the chase camera swings softly after a turn (exponential easing, about 0.45 s) instead of snapping, and walls fade like in Tron: 120 cells long, the old end vanishes and is no obstacle any more (server `_expire_trails_locked`, tick field `expired`), crashed bikes dissolve 4 cells per tick and keep the crash cell; the client rebuilds the fixed walls every tick and slides the tail per frame.
## Scope and Constraints
- Target platforms: Windows and Linux.
- Distribution model: fully runnable package with bundled runtime tools in `vendor/bin`.
- Dependency policy: prefer standard library and small, auditable dependencies; avoid heavy frameworks unless there is a clear payoff.
- Languages: all user-facing features must ship in English and German at the same time.

## LAN Party Features
- [ ] LLNG-350 Statistics and LAN awards: playtime per game and per player during the event (from launch tracking, opt-out per client), end-of-event awards (for example most played game, night owl, most games tried), exportable summary.
