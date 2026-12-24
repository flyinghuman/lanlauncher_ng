- [x] LLNG-455 Deleting with an empty or dot game id removed the whole library (review finding); the same for removing extra sync entries.
- [x] LLNG-456 Updates had no health check: the updaters now require the new version to load.
- [x] LLNG-457 Switch and documentation for the LAN page statistics (default stays on).
- [x] LLNG-458 "Install Now" reported into the settings view.
- [x] LLNG-459 Filter link targets in the frontend.
- [ ] LLNG-460 Windows: the elevated updater script runs from the temp folder, a program of the same user could replace it. Needs an elevated part that verifies the signed manifest itself; decide before redesigning.
- [x] LLNG-461 Windows: installing from an Ouisync repository failed with `ouisync_repository_mount_failed` although the mount worked; the real error was not logged.
- [ ] LLNG-462 Faster Ouisync index and download, no throttling for LAN peers. Built and tested locally; transfer rates in a real LAN still to be checked. Open: receive while saving, cheaper index summary updates.
- [x] LLNG-463 Show the progress of a running installation where the download progress was shown.
- [x] LLNG-508 Netboot image: no KDE Wallet at the first start (Chromium with a basic password store), dark theme and a random desktop background from original CC0 gaming artwork, winetricks and protontricks installed (the runtime packages are not cached in the image: wine prefix creation does not work in the build container).
- [x] LLNG-509 The welcome wizard waits for the service instead of showing empty fields after a slow start (settings were asked again after a restart).
- [x] LLNG-510 LLNG Headless mode: the server services run on a headless server and are configured from a client with the admin password.
- [x] LLNG-511 Headless: systemd services that start LLNG Headless at boot (repository path as setting, the server code to connect is printed to the journal and a file).
- [x] LLNG-512 Headless instances are filtered out of the player list and all other party features.
- [x] LLNG-513 Fallback for the LAN server search when the UDP search does not work: search on the resolved address of `launcher.lan`.
- [x] LLNG-514 Pairing without a code when exactly one server is found; the code is only needed when several servers answer.
- [x] LLNG-515 Seating plan: the admin can seat other players and change the plan.
- [x] LLNG-517 Arcfall: cooperative mode against bots (players play together against computer opponents).
- [x] LLNG-520 Jukebox streaming mode: the server names the device that plays; any client (or an admin on its behalf) can be the player, a headless server has none.
- [x] LLNG-548 On Windows the Resilio widget showed "failed" for a moment during start: its API answers later than the 8 s that start() waits. A process started by LLNG now counts as "starting" for up to 60 s (and is not restarted); extra sync folders are applied when it comes up.
- [x] LLNG-547 After start the LLNG Share and Resilio widgets showed "stopped" while the automatic start was still waiting or under way (a slow first Resilio start delayed both by about 20 s): they now show "starting" until the provider has run, at most for two minutes.
- [x] LLNG-546 Since 0.8.047 the backend could freeze (game details unreachable, tile images missing, LLNG Share stalled): the version comparison was a Python function called from SQL on the database connection that all request threads share, which deadlocks SQLite's connection mutex against the GIL. Versions are now compared in Python after the query; a child-process test reproduces the freeze.
- [x] LLNG-545 "Update available" was shown when the installed version was higher than the offered one (any difference counted): an update now needs a newer offered version, compared by number runs (20251025 < 20260201, 1.9 < 1.10); catalog queries, detail, game manager and the updates filter use one helper.
- [x] LLNG-544 The game detail did not show "Start Server" (and similar controls) when an install finished while the detail stayed open; the server script flag is now read again when the install state changes.
- [x] LLNG-543 A cover that arrives after the tile was drawn (catalog sync, replaced image) stayed missing until a restart: the status poll now reports the picture's version (modification time) per game and tiles swap their image in place when it changes.
- [x] LLNG-542 A fast LAN download (1 Gbit) made the window sluggish and left tile images unloaded: llng-share now runs with lower CPU and disk priority, tile images are cacheable (validators, 304 without reading the file), and concurrent status askers no longer queue behind one slow reply of the transfer program.
- [x] LLNG-541 Upgrade tree opens in a dialog (button shows the points) instead of a block on the Bulwark and Swarm Watch pages.
- [x] LLNG-540 Docs: guide for packaging a game for LLNG Share (iroh), EN and DE (layout, metadata, start scripts, three distribution routes, key handling without secrets).
- [x] LLNG-539 Settings: Library and Network & LAN show all fields (no "More"); the LAN party admin (with the kids list) moved to the LAN server category; the list of local game folders offered for sharing leaves out games LLNG already knows (shared ones stay); Available games gets a search field and sits next to the kids list.
- [x] LLNG-532 Upgrade tree for Bulwark and Swarm Watch: a won round (all 20 waves) earns each player one point, spent between rounds on the next step of one of three paths; progress per player in `techtree.json`, server-side gating, actions `bulwark.unlock` / `swarmwatch.unlock`.
- [x] LLNG-533 Bulwark: five more towers (mortar, sniper, flame, tesla, storm) and four more weapons (rail rifle, burst gun, flamethrower, arc caster) unlocked by the tree.
- [x] LLNG-534 Swarm Watch: weapons (shotgun, railgun, grenade launcher, burst gun, twin gun, switched with Q) and turrets (sentry, pulse, lancer, medic) unlocked by the tree.
- [x] LLNG-535 Tree view shared by both games (`minigames/techtree.js`): paths, what each step unlocks, states, unlock button.
- [x] LLNG-536 Swarm Watch has 20 waves (a queen in waves 5, 10, 15 and 20), the creature strength is rescaled so wave 20 is about as tough as the old wave 15.
- [x] LLNG-537 Glowtrail: the heat ends when every person is out, even if bots are still riding (no winner in that case).
- [x] LLNG-538 Schedule: the fields of the entry editor line up (labels no longer push inputs out of line) and the floating party bar no longer covers the last fields.
- [x] LLNG-531 Jukebox: search field that finds audio files of the shared storage by name (all words, ignoring case and accents, best matches first) with a request button per hit.
- [x] LLNG-530 Code review of the whole codebase: legacy catalog import ranked dotted versions by their digits ("1.99" beat "2.0"), the update check ranked suffixed versions on another scale, the game metadata save accepted the id ".." and wrote into the parent of the library; and the party image cache was shared by HTTP threads without a lock; fixed with regression tests.
- [x] LLNG-529 Pulseball: match length 11, 21 or 25 points chosen by the host before the start (`pulseball.configure`, lead of two stays, hard cap four above); the own dome has a golden rim and name so it can be told from the team mate.
- [x] LLNG-528 Glowtrail: food boxes lie around the arena; eating one keeps the own wall 24 cells longer (max 360), new boxes keep appearing during the heat (`box_taken`/`box_new` in the tick event, `boxes` in the round view); bots steer towards them.
- [x] LLNG-527 Bulwark: ten more maps with lakes and rocks (host picks the map in the lobby, `configure` with `map`; terrain blocks building, walking and jumping, attackers path around it, flyers and shots cross it; tests check that core and portals stay free and connected on every map).
- [x] LLNG-526 Bulwark: all buildings have three levels (walls too: spikes with contact damage from level 2; towers already gained 1.6x damage per level); a 4x4 building-free zone around every portal, drawn on the map and refused by the server (`party_bulwark_protected`).
- [x] LLNG-525 Skidfire checkpoints: seven gates plus the start line; a lap counts only when all gates are passed in order; ranking by gates passed and distance to the next gate; the client draws the gates and highlights the next one.
- [x] LLNG-524 Open minigames list: the whole row opens the game, not only the button.
- [x] LLNG-522 Game controller in the action minigames (Rowstorm, Glowtrail, Pulseball, Skidfire, Arcfall, Bulwark, Swarm Watch): `minigames/gamepad.js` turns stick, d-pad and buttons into the keys of the game and the right stick/trigger into the aiming cursor and fire while a round runs; Select hands the controller back to the menu. Untested with a real controller; installed games (Wine/Proton) and a keyboard fallback for them are still open (LLNG-523).
- [x] LLNG-523 Game controller in installed games: keep the launcher from taking the controller while a game runs; optional mapping to keyboard events for games without controller support (uinput on Linux).
- [x] LLNG-521 Bug (seen in 0.8.033): the party entries of the left menu were missing when a server started in normal mode. Cause: the LAN role only applied with the first round of the watchdog (after the start-up imports, and behind the netboot refresh); the window asked once, got role "off" and never asked again. Fix: role applied during bootstrap, party refreshed before discovery/netboot (netboot errors caught), window retries while the role is "off".
- [x] LLNG-518 Network boot on the headless server, controlled from a client (settings, start/stop, leases, DNS entries via the server admin actions). Action `netboot.call` (server admin, allowlist), systemd unit with ambient capabilities for dnsmasq; Tools tab for a client logged in as manager of a headless server. Untested end to end with a real second machine.
- [x] LLNG-519 Console in the network boot section: live view of who requests what and what is being loaded, including DHCP and DNS requests. Ring buffer fed by the dnsmasq log (DHCP/PXE/TFTP/DNS with `log-queries`) and the image server (progress in 10 % steps); `POST /netboot/events` with `since`.
- [x] LLNG-516 The list of open games was hidden in the minigame fullscreen; it stays visible there (compact).
- [x] LLNG-500 Netboot (ADR-0008): bundled dnsmasq and iPXE loaders, built reproducibly in a container (`tools/scripts/build-netboot-deps.sh`), declared in the tool manifest.
- [x] LLNG-501 Catalog kind "tool" (type `netboot-image`): own entry "Tools" in the left navigation, not shown as game tiles; synchronised only, never installed.
- [x] LLNG-502 Netboot image build in a Docker container (`tools/netboot`): CachyOS (fallback Arch), drivers, Wine, Proton, LLNG, KDE Plasma.
- [x] LLNG-503 Netboot client: initramfs hook with local image cache, overlay root and per-machine ext4 persistence file on a local disk.
- [x] LLNG-504 Netboot client: mount local disks, find and link the LAN folder, keep the choice after restarts.
- [x] LLNG-505 Netboot service in LLNG server mode (Linux only): dnsmasq child process, HTTP boot server, settings, API and status.
- [x] LLNG-506 DHCP (proxyDHCP by default, optional full DHCP with conflict check) and DNS for the server mode.
- [x] LLNG-507 Netboot documentation EN/DE, demo content and screenshots, lab test with BIOS and UEFI PXE boot (`tools/lab/pxe/smoke.sh`). Open: test the GPU drivers (Nvidia, AMD, Intel) on real hardware; the lab VM only covers the boot path.
- [x] LLNG-499 Windows updater: the administrator prompt names "LLNG Updater" instead of PowerShell, and the update notice at the bottom right is a self-scrolling console-style log of the update steps, including a hint about the prompt (tested on Windows 10 and 11 in the lab).
- [x] LLNG-498 Cooperative minigame Swarm Watch (arena, waves, reviving, upgrades between waves), following the other minigames.
- [x] LLNG-497 Remove an unused import left after the install queue change.
- [x] LLNG-496 Warn before downloading or installing a game that probably does not fit on the drive; the warning can be overridden.
- [x] LLNG-495 Sidebar shows the fill level of the drive with the game folder.
- [x] LLNG-494 Filters "syncing" / "not syncing" and a sync mark on tiles whose sync is active.
- [x] LLNG-493 "Waiting for installation" with the place in the queue for downloaded games; installations wait in order.
- [x] LLNG-492 "Start sync only" per game: download without installing.
- [x] LLNG-491 "Installing" badge on the cover in grid and list view, and a filter for it.
- [x] LLNG-490 Windows: disk read and write rates always showed 0.
- [x] LLNG-489 Linux packages built from a clean checkout lacked executable rights (scripts and `llng-share` were tracked without them).
- [x] LLNG-488 Kids mode: softer game sounds.
- [x] LLNG-487 Fullscreen for every minigame with all controls visible.
- [x] LLNG-486 Bulwark: jump over walls and towers with the space bar.
- [x] LLNG-485 Bulwark: zoom further out and in.
- [x] LLNG-484 Bulwark: the others see the cell someone is about to build on.
- [x] LLNG-483 Arcfall: a shot could stay invisible and the picture stood still until the impact; show where a charge above the field is.
- [x] LLNG-482 Minigame performance: draw at most at about 1080p and scale up, rest the background effects, and cut per-frame work in Glowtrail.
- [x] LLNG-481 Rowstorm: rematch with the previous and waiting players; late joiners watch until the next round.
- [x] LLNG-480 Rowstorm shows the ranking when a round ends.
- [x] LLNG-479 First start: the repository tile stays until the games are listed, and the index is read as soon as it is downloaded.
- [x] LLNG-478 Use neutral "legacy provider" wording in docs, guides, comments and test data; names the code needs for legacy content stay.
- [x] LLNG-477 Installer build scripts copy nothing from the local `ng_provider` folder.
- [x] LLNG-476 Windows first setup: create the game folder, and offer one elevated step when Windows refuses it.
- [x] LLNG-475 Kids mode: managers mark devices as a child's and keep a list of allowed games; the device shows only those, also offline; Bulwark and Arcfall show water instead of weapons.
- [x] LLNG-474 Read the game index as soon as the provider folder is complete.
- [x] LLNG-473 Make Bulwark smoother on large screens.
- [x] LLNG-472 Keep the game detail console scrolled to the newest line.
- [x] LLNG-471 Refresh the progress of busy game tiles more often, staggered and only while the view is open.
- [x] LLNG-470 Keep the Windows uninstaller across in-app updates.
- [x] LLNG-469 Create the llng-share firewall rules (program and port) on installation and update, before the program starts.
- [x] LLNG-468 Sync view: click a channel to see its peers with connection details and traffic.
- [ ] LLNG-467 Replace Ouisync with an own distribution program over iroh (ADR-0007). Done: program `llng-share`, game actions, extra sync items and update channel, paired LAN server, pause, sync view, migration of existing installations (Linux and Windows lab), removal of Ouisync, documentation, publisher. Open: a test on two real machines; a device allow-list for LAN channels is not built (the token protects access).
- [x] LLNG-466 The update check read and hashed the whole update package every 15 seconds; reuse the checksum while the file is unchanged.
- [x] LLNG-465 "Delete Game" failed for Ouisync games: the repository stayed open because the wrong file was looked up and another provider's "not found" hid the failure; the button was disabled for incomplete installations.
- [x] LLNG-464 Installing from a mounted repository read a tar.gz several times before anything was written; unpack it in one pass and drop the checksum check.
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

## Cooperative LAN minigames

For each game, use the existing party rooms, hosting and pause, stop and reset controls. Test late join and reconnect. Ship EN/DE text, documentation and demo screenshots. Test an adult and a child device in the same round. Kids mode changes local visuals, wording and sounds only. Keep shared markers, actions, costs, timing, difficulty and outcomes identical.

### Metro Link (variant C, 1–12 players)
- [x] LLNG-549 Build a growing city with numbered stations, shared funds and a demand overlay. Let everyone draw and edit any line or assign vehicles across all districts.
- [x] LLNG-550 Show teammates' route previews and pins. Resolve simultaneous edits without losing changes or charging twice. Release temporary edit reservations on disconnect.
- [x] LLNG-551 Simulate passenger destinations, transfers, vehicle capacity and queues. Show where passengers are waiting and why a route is congested.
- [x] LLNG-552 Add rush hours, closures and a weekly team vote on upgrades. Show a shared service target, overload countdown and final ridership.
- [x] LLNG-553 Kids mode shows a toy city with animal passengers and gentle queue alerts. Preserve station numbers, symbols and line colours.

### Whiteout Valley (1–8 players)
- [x] LLNG-554 Generate a snowy valley with a campfire, forest, mine and frozen lake. Let players gather wood, coal and food into shared stores.
- [x] LLNG-555 Simulate day, night, wind and snowstorms. Show the forecast, personal warmth and energy, and the reach of each heat source.
- [x] LLNG-556 Build shelters, kitchens and heaters. Let teammates carry exhausted players to warmth and serve meals to restore energy.
- [x] LLNG-557 Add a five-day survival round and a radio repair expedition. Show supplies needed, rescue progress and the team's outcome.
- [x] LLNG-558 Kids mode turns the expedition into a winter festival. Show snowmen warming up with cocoa and use gentle storm warnings.

### Tiny Trains (1–12 players)
- [x] LLNG-559 Let everyone lay track, switches and stations on a shared map. Preview connections and reject conflicting construction without spending resources.
- [x] LLNG-560 Route freight trains using signals and reserved track sections. Highlight blocked routes and allow teammates to reroute waiting trains.
- [x] LLNG-561 Connect forests, sawmills, factories and towns. Schedule pickups and deliveries subject to wagon capacity and available stock.
- [x] LLNG-562 Add timed delivery contracts, shared earnings and station upgrades. Report completed orders and bottlenecks at round end.
- [x] LLNG-563 Kids mode uses wooden trains, toy scenery and illustrated cargo. Keep signal shapes, train numbers and destinations consistent.

### Raft Colony (1–8 players)
- [x] LLNG-564 Start on a shared raft. Collect drifting salvage, extend the deck and prevent edits that would strand a player.
- [x] LLNG-565 Build water collectors, planters and cooking stations. Share supplies and let teammates restore an exhausted crew member's energy.
- [x] LLNG-566 Coordinate sails and steering to reach islands. Show how wind, deck layout and damage affect handling and let players repair storm damage.
- [x] LLNG-567 Add island supply stops and a final harbour. Track crew readiness before departure and finish when the raft reaches safety.
- [x] LLNG-568 Kids mode shows a floating playground, playful dolphins and splashes. Keep navigation cues and repair locations visible.

### Island Zero (1–8 players)
- [x] LLNG-569 Generate an island with a camp, resource sites and a volcano. Ensure essential materials are reachable and share discoveries on the map.
- [x] LLNG-570 Gather food, craft tools and unlock access to rare materials. Show which supplies teammates have already contributed.
- [x] LLNG-571 Change paths as water rises and volcanic activity increases. Warn everyone before a route closes and mark safe alternatives.
- [x] LLNG-572 Build a ship in stages, assemble the crew and leave before the eruption. Show missing parts, boarding status and the shared result.
- [x] LLNG-573 Kids mode uses a treasure island and a confetti volcano. Preserve warning zones, countdowns and boarding signals.

### Rocket Factory (1–12 players)
- [x] LLNG-574 Set up shared production stations for engines, tanks and payloads. Queue parts and track materials from storage to assembly.
- [x] LLNG-575 Let teammates assemble modules together. Display mass, balance and thrust and highlight incompatible placements before committing a part.
- [x] LLNG-576 Run engine tests, fuel the rocket and coordinate launch checks. Allow roles to change hands and a solo player to complete every check.
- [x] LLNG-577 Coordinate steering, thrust and landing on a lunar mission. Show fuel, approach speed and landing targets and allow a retry after a missed landing.
- [x] LLNG-578 Kids mode shows a toy rocket, friendly aliens and biscuit planets. Use gentle retry effects and retain all instrument markings.
- [x] LLNG-586 LLNG Headless: a manual updater (`update-headless.sh`) with checks and rollback, and a step-by-step installation guide with the required packages.
- [x] LLNG-587 An admin client runs a headless server completely: LAN settings, passwords, file share, pairing, game downloads and network boot; unit values no longer undo remote changes. A shared own game no longer disappears from the server's folder list. The console shows the DHCP exchange again.
- [x] LLNG-588 The LAN links menu in the header is hidden while there are no links.
- [x] LLNG-589 The header shows no Resilio widget when the Resilio program is not there.
- [x] LLNG-590 The list of available games of a server follows changes of its catalog, also at an admin client.
- [x] LLNG-591 The text above the launcher mode says when new devices connect without approval.
- [x] LLNG-592 Rommé: first meld of 30 points without jokers; knocking for the discard brings it with two stock cards.
- [x] LLNG-593 A server starts its network boot (with DNS and DHCP) automatically by default; an option keeps it manual.
- [x] LLNG-594 DNS and DHCP of the server start without a netboot image.
- [x] LLNG-595 The start view marks games that are being played and can filter for them.
- [x] LLNG-596 With another DHCP server on the network DNS still starts, with a warning, and DHCP is tried again.
- [x] LLNG-598 The jukebox takes only songs that exist as audio files; the free title field is removed.
- [x] LLNG-597 Big screen view: the server serves a web page for projector or TV, which can also play the jukebox.
- [x] LLNG-585 Glowtrail: in the overview and top-down views, steering can be switched to directions on the map.
- [x] LLNG-584 Remove the minigame Raft Colony completely (replaces LLNG-581).
- [x] LLNG-583 Metro Link: zoom the map with the mouse wheel and allow parallel lines of different colours between the same stops.
- [x] LLNG-582 Add Rommé (German rules, 2 to 6 players, bots) to the card games.
- [x] LLNG-580 Remove the minigames Tiny Trains, Island Zero, Rocket Factory and Whiteout Valley completely.
- [x] LLNG-581 Raft Colony: make clear what to do (task guide with highlighted tile and button, one tool for field work, only fitting buttons, prices and effects shown, speed explained) and keep salvaged driftwood gone.
- [x] LLNG-579 Metro Link: trains visibly run along the lines, take weekly wagons (up to four each) and carry riders by engine and wagon capacity; speed and double-deck upgrades per train can be bought.
