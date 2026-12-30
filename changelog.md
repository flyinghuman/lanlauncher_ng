# Changelog

Newest first. Entries are grouped by version, then by date. Work after the latest release is listed
under "Unreleased". Ticket numbers (LLNG-nnn) refer to the project's ticket list.

## Unreleased

## 0.8.076

### 2026-12-30

- LLNG-647: Arcfall uses the whole width of the window up to the player list.
- LLNG-648: Every minigame can be given up while it runs; the others play on.
- LLNG-649: New minigame Turfline: win ground by closing loops and cut rivals' lines, against people and bots or together against the bots.
- LLNG-650: Party managers can end a minigame from the game list, also one that hangs.
- LLNG-651: Arcfall option: charges that leave one side come back on the other.
- LLNG-652: After a round the minigames stay open: players can leave and join before the next one starts.

## 0.8.075

### 2026-12-28

- LLNG-646: A game folder without write access, or on a drive that is not available, is now reported on the game page and in the log instead of the install button doing nothing.

## 0.8.074

### 2026-12-27

- LLNG-645: Development: the tests run on all processor cores.

## 0.8.073

### 2026-12-27

- LLNG-643: A sync provider you stop stays stopped, also after a restart, until you start it again.
- LLNG-644: Settings offer "Remove All Games from Sync"; the files stay, and "Re-Add Games to Sync" brings the games back.

## 0.8.072

### 2026-12-27

- LLNG-641: LLNG Share searches the local network over every network card, so downloads also start on computers with more than one connection.
- LLNG-642: A client paired with a LAN server also learns from it where to get the games.

## 0.8.071

### 2026-12-27

- LLNG-640: Linux: Resilio's setup commands no longer fail on output that is not valid UTF-8.

## 0.8.070

### 2026-12-27

- LLNG-640: Linux: Resilio starts again; its license is no longer refused because the identity was still being set up.

## 0.8.069

### 2026-12-27

- LLNG-639: A changed nickname reaches games hosted by players; a refused name is shown.
- LLNG-638: Netboot console: live text filter.
- LLNG-637: The party dock and its chat use more of the window height.
- LLNG-636: The sidebar shows the IP addresses of this computer.
- LLNG-635: The traffic readout in the top bar is wide enough for the disk value.
- LLNG-634: The network graph in the background connects to the party server, not to another player.
- LLNG-633: Tournaments can be changed afterwards and their sign-up reopened.
- LLNG-632: Food order, tallies and payments are reset separately.
- LLNG-631: Drinks tally: food admins book several of an item at once for anyone and edit entries.
- LLNG-630: Food and drinks: admins see their own orders and tallies.
- LLNG-629: Opening a new minigame ends the creator's game that is still running.
- LLNG-628: Running minigames are marked with a still frame in the design colours instead of a green pulsing one.

## 0.8.068

### 2026-12-27

- LLNG-627: Light theme: notices, announcements, the catalog context menu, the traffic details and the netboot console are readable again (light background instead of a dark one under dark text).

## 0.8.067

### 2026-12-27

- LLNG-626: Installing a game whose archive holds folders that differ only in upper and lower case no longer fails on Windows; the folders are merged.

## 0.8.066

### 2026-12-25

- LLNG-625: Running minigames glow like games being played, on their tab and as a button on the start page.
- LLNG-624: Space Engineer: a see-through green arrow shows where to go next, and a minimap at the top left shows where you are and the target.

## 0.8.065

### 2026-12-25

- LLNG-623: Space Engineer: rail tubes connect the buildings and carry the goods; an automatic building crew lays them. Warehouses hold more.
- LLNG-622: Space Engineer has a second goal, a spaceship. Research lab, fuel refinery, alloy works, factory and shipyard build on one another.
- LLNG-621: Space Engineer: clicking a building shows its production and what the next level needs, with the button to start the upgrade. High levels now need a research lab.
- LLNG-620: Space Engineer can be played with the mouse: pick the part in a menu at the pad, click its place, right-click to turn.
- LLNG-619: Space Engineer: the landing pad can be moved.
- LLNG-617: Space Engineer: a game no longer runs on with only bots: it is saved and ends when nobody has had it open for a while.
- LLNG-616: Questions before deleting or resetting, the folder rename and notices appear in LLNG's own dialog instead of the browser's boxes. For deletions, Cancel is preselected.
- LLNG-615: The big screen view shows a bar above the footer that fills until the next page comes.
- LLNG-614: A player's device that was chosen to play the music now moves on to the next song; before, only an admin's device did.
- LLNG-614: The jukebox has an endless random mode: while nothing is requested, it plays random audio files from Files.
- LLNG-613: Minigames can be picked in the schedule and for tournaments, beside library games and free text. A planned minigame has an "Open minigame" button.

### 2026-12-24

- LLNG-612: Settings > LAN server is readable again: its sections use the whole width instead of narrow columns, game cards and server settings are arranged side by side.

## 0.8.064

### 2026-12-24

- LLNG-611: While a game is being unpacked it is no longer marked as installed by the library scan, which showed **Installed: -** before the version was written.

## 0.8.063

### 2026-12-24

- LLNG-611: A deleted game's tile and details change at once, also while a sync had been running; the installed version of another game no longer appears in the detail view.
- LLNG-610: New minigame Space Engineer: build a colony on a distant planet together in 3D. Everybody holds different part types; buildings are generated anew, supply the colony with water, air, food, material and power, can be upgraded, and grow it to a million residents. Bots help small crews.

## 0.8.062

### 2026-12-24

- LLNG-609: LLNG asks Resilio far less often: one folder list serves the status of all games, and a status endpoint Resilio does not offer is no longer tried for every folder.
- LLNG-608: The traffic display in the top bar also names the disk activity, so its chart bars are no longer mistaken for downloads or uploads.
- LLNG-607: A game is installed only once at a time. An installation started by hand is no longer started again by the automatic installation, so the tile switches to **Installing** with its progress instead of staying on **Waiting for installation**. A download that nothing installs by itself shows **Ready to install**, and LLNG Share waits for the archive file before it installs.

## 0.8.061

### 2026-12-24

- LLNG-604: Windows update: the updater ends programs still running from the program folder, waits for files to be
  released and moves the folder contents one by one if the folder itself cannot be renamed. If something stays in
  use, nothing is changed and a message says what to do instead of a raw error.
- LLNG-606: Changing the library folder: the syncs of the old folder are ended, the provider folders are set up in the
  new one and games are used as they lie there; they rejoin the sync only when added again. Downloads in the new
  folder no longer show as complete while it is empty, and
  "add to sync again" uses the right program for each game instead of failing for Resilio games.
- LLNG-605: LAN party cash box: a LAN fee per person as a tally item, calculated from the LAN expenses and the number
  of participants; a list of LAN expenses; the food admin books for launcher users and other people and can edit and
  delete tallies, payments and food orders, also after ordering has closed.

## 0.8.060

### 2026-12-24

- LLNG-603: Full code review. Party: only the server's own connection may pass on another player's game actions;
  admin login guesses are limited across all devices; a game host registers again after a failed attempt.
- LLNG-603: LLNG Share continues a download after a peer drops, asks a peer with bad data again later, and limits
  what one peer can hold. Updaters check the checksum of what they really unpack and need one at all.
- LLNG-603: Fixed: a '%' in a version file stopped the start; a rejected settings change stayed; broken settings
  writes and database upgrades; script links from launcher.ini; nickname characters that reach the Windows shell;
  folder paths with spaces or '&' for the legacy provider; a slow game click showing another game.
- LLNG-603: The Linux uninstaller also removes the headless service; downloaded build sources are checksummed.

## 0.8.059

### 2026-12-24

- LLNG-599: An admin client shows the version of a headless server and installs a waiting update there with a button; an info sign marks the settings when one is waiting.
- LLNG-601: On Windows the launcher window has no **Stop App** button any more: closing hides it to the notification area, where **Quit** ends the launcher.
- LLNG-602: **Quit** in the tray menu installs a waiting update.
- LLNG-600: DNS, DHCP and image boot each show whether they are active, off or blocked; DHCP can be forced although another DHCP server answers, and the address of that server is shown.

## 0.8.058

### 2026-12-24

- LLNG-598: The jukebox no longer has a free title field: only songs that exist as audio files in Files can be requested.
- LLNG-597: A server can serve a big screen view for a projector or TV (schedule, games being played, tournaments, votes, chat, announcements, jukebox). It is a web page on TCP 28387 without login, off by default, and an administrator can choose it to play the music.

## 0.8.057

### 2026-12-24

- LLNG-595: The start view shows which games are being played in the LAN party, with a glowing frame and a badge, and has a filter for them.
- LLNG-596: If another DHCP server answers, DNS starts anyway with a warning, and DHCP is tried again until it can be activated.

## 0.8.056

### 2026-12-24

- LLNG-594: DNS and the own DHCP server run without a boot image. Network boot joins them once the chosen image is there.
- LLNG-593: A server now starts what is set up (DNS, DHCP, network boot) by itself at every start, also after it was stopped. A new option switches back to starting by hand.

### 2026-12-23

- LLNG-592: Rommé: the first meld needs 30 points and may not contain jokers. Out of turn a player can knock for the discard and gets it with two stock cards unless the player on turn takes it.
- LLNG-590: The list of available games in the LAN server settings now follows the server: when its games change, an admin client gets the new list without reconnecting. Unsaved ticks stay.
- LLNG-591: While a server allows connecting without a code, the text above the launcher mode says that new devices are added automatically.

## 0.8.055

### 2026-12-23

- LLNG-588: The LAN links menu in the header only appears when the server offers at least one link.
- LLNG-589: The header no longer shows a Resilio widget when the Resilio program is not available.

## 0.8.054

### 2026-12-23

- LLNG-587: A client logged in as admin of a headless server can run it completely: LAN settings and links, admin and food admin passwords, file share, own games of the server (share and describe), pairing code, game downloads and the network boot with its image and console. Name and library changed from a client survive a restart. The installation can allow pairing without a code.
- LLNG-587: The network boot console shows the DHCP exchange of the computers again (request, offer, confirmation).
- LLNG-587: A server's own game folder stays in the list after it has been shared, so it can be taken back.
- LLNG-586: LLNG Headless gets a manual update command that checks the signed package, installs it and returns to the old version if the new one does not serve. The documentation lists the required packages and installs a headless server step by step.
- LLNG-585: In Glowtrail's overview and top-down views the steering can be switched so that the keys mean up, left, down and right on the map.
- LLNG-584: The minigame Raft Colony is removed.
- LLNG-583: Metro Link lets lines of different colours run side by side between the same stops, and its map zooms with the mouse wheel and can be dragged.

## 0.8.053

### 2026-12-23

- LLNG-582: The card games now include Rommé for two to six players, with bots.
- LLNG-580: The minigames Tiny Trains, Island Zero, Rocket Factory and Whiteout Valley are removed.
- LLNG-581: Raft Colony now says what to do next and highlights where, shows prices, effects and what slows the raft, and offers only the buttons that fit. Salvaged driftwood no longer reappears at once.
- LLNG-579: Metro Link now shows trains running along the lines. Every game week brings a wagon to attach, each engine and wagon carries a set number of passengers, and trains can be upgraded for speed and with double-deck wagons.

## 0.8.052

### 2026-12-23

- LLNG-549–578: Update package with the six cooperative minigames of 0.8.051; no further changes.

## 0.8.051

### 2026-12-23

- LLNG-554–558 Added Whiteout Valley with five-day winter survival, a radio rescue expedition and a winter festival view for kids in the same round.
- LLNG-549–553 Added Metro Link with shared routes, passenger transfers and weekly votes.
- LLNG-559–563 Added Tiny Trains with freight contracts, switches and signals.
- LLNG-564–568 Added Raft Colony with deck construction, supplies and sailing.
- LLNG-569–573 Added Island Zero with shared exploration and a timed escape.
- LLNG-574–578 Added Rocket Factory with cooperative assembly and lunar landing. All six games support simultaneous kids and standard views.
- LLNG-549–578 Added planning tickets for six cooperative LAN minigames, including shared network editing in Metro Link and simultaneous standard and kids views in every game.

## 0.8.049

### 2026-12-23

- LLNG-548: Resilio shows "starting" instead of briefly "failed" while it takes longer to come up, as happens on Windows.

## 0.8.048

### 2026-12-23

- LLNG-546: Fixed a freeze introduced in 0.8.047: the program stopped answering shortly after start, so game details could not be opened, tile images were missing and transfers stalled.
- LLNG-547: While the programs for transfers are still starting, the LLNG Share and Resilio widgets show "starting" instead of "stopped".

## 0.8.047

### 2026-12-23

- LLNG-545: "Update available" is shown only when the offered version is newer than the installed one; before, any difference counted, so a higher installed version (for example 20260201 against an offered 20251025) was flagged.

## 0.8.046

### 2026-12-22

- LLNG-544: The game detail shows "Start Server" as soon as an install finishes while it stays open; before, the game had to be deselected and selected again.
- LLNG-543: Game tiles show a cover that arrives or changes after the list was drawn (for example with the catalog sync) without a restart: the status poll reports each picture's version and the tile reloads its image.
- LLNG-541: The game packaging guide's example `metadata.json` now shows every supported field with a short explanation (EN/DE).

## 0.8.044

### 2026-12-22

- LLNG-542: A fast download no longer makes the window sluggish: the transfer program runs with lower CPU and disk priority, tile images are cached by the window and revalidated without reading the file, and requests no longer queue behind a slow status reply of the transfer program.
- LLNG-541: The upgrade tree of Bulwark and Swarm Watch opens in a dialog from a button that shows the points, instead of taking vertical space on the game page.
- LLNG-540: New documentation page on packaging a game for LLNG Share (iroh), English and German.

## 0.8.043

### 2026-12-21

- LLNG-539: Settings: Library and Network & LAN show all fields instead of a "More" block; the LAN party admin and the kids list moved to the LAN server category, where Available games (now with a search field) and the kids list sit side by side; game folders LLNG already knows are no longer offered for sharing.
- LLNG-538: Schedule: the fields of the entry editor line up and the floating party bar no longer covers the last fields.
- LLNG-537: Glowtrail: the heat ends when every person is out, even if bots are still riding (nobody wins in that case).
- LLNG-536: Swarm Watch has 20 waves instead of 15 (a queen in waves 5, 10, 15 and 20); the creatures were rescaled so the last wave is about as tough as the old wave 15.
- LLNG-535: Both games show the upgrade tree in the lobby and after a game: three paths, what each step unlocks, one click to spend a point.
- LLNG-534: Swarm Watch: five more weapons (shotgun, railgun, grenade launcher, burst gun, twin gun, switched with Q) and four turrets (sentry, pulse, lancer, medic) that stand where they were picked, unlocked by the tree.
- LLNG-533: Bulwark: five more towers (mortar, sniper, flame, tesla, storm) and four more weapons (rail rifle, burst gun, flamethrower, arc caster), unlocked by the tree.
- LLNG-532: Upgrade tree for Bulwark and Swarm Watch: every won round earns each player one point; a point unlocks the next step on one of three paths. Progress belongs to the player and is kept across rematches and restarts.

## 0.8.042

### 2026-12-21

- LLNG-531: Jukebox: search field that finds audio files by name and requests them with one click.
- LLNG-530: The legacy catalog import compares versions component-wise, so a newer duplicate such as "2.0" is no longer replaced by "1.99".
- LLNG-530: The update check ranks versions with a suffix (for example a release candidate) on the same scale as plain release numbers.
- LLNG-530: Game metadata saves refuse dot-only ids (for example ".." or "...") instead of writing into the parent of the game library.
- LLNG-530: The party image cache is guarded by a lock, because image requests are served on several threads.

## 0.8.041

### 2026-12-21

- LLNG-513: The LAN server search asks the address that `launcher.lan` resolves to when the broadcast finds nothing.
- LLNG-523: While a library game runs the launcher no longer navigates with the game controller; optional Linux setting that turns the controller into key presses for games without controller support (uinput).
- LLNG-517: Arcfall: cooperative mode against bots (people form one team without friendly fire, the bots only aim at people).
- LLNG-515: Seat plan: an admin picks a player and clicks a seat to seat them there (a person on that seat swaps places with them).
- LLNG-514: Optional pairing without a code: when the admin allows it and exactly one server answers, the client connects without typing the code.

## 0.8.040

### 2026-12-21

- LLNG-529: Pulseball: the host chooses 11, 21 or 25 points before the match (lead of two stays); the own dome has a golden rim so it can be told from the team mate.

## 0.8.039

### 2026-12-21

- LLNG-528: Glowtrail has food boxes: eating one keeps the own light wall longer, and new boxes keep appearing during the heat.
- LLNG-527: Bulwark has ten more maps with lakes and rocks (Lakeside, Twin Lakes, River Crossing, Boulder Field, Crossroads, Island Keep, Canyon, Archipelago, Marsh, Ruins); the host picks the map in the lobby.

## 0.8.038

### 2026-12-21

- LLNG-526: Bulwark: walls have three levels as well (spikes that hurt passing attackers from level 2); a 4 × 4 zone around every portal stays free of buildings and is tinted on the map.
## 0.8.037

### 2026-12-21

- LLNG-525: Skidfire has checkpoints: a lap only counts when the car drove through all gates in order, so the track cannot be cut short; the gates are drawn across the track and the next one glows.
- LLNG-524: In the list of open minigames the whole row opens the game, not only the button at its end.
- LLNG-522: The game controller plays the action minigames (movement, action buttons, pause, aiming cursor and fire in Bulwark and Swarm Watch) while a round runs; the menu navigation steps aside and Select hands the controller back.
## 0.8.036

### 2026-12-21

- LLNG-521: Fixed the missing party entries in the left menu when a server starts in normal mode (seen in 0.8.033): the LAN role is applied during start-up instead of with the first watchdog round, the party is refreshed before discovery and network boot (whose errors can no longer hold it back), and the window asks again while the role is still off.
- LLNG-519: Console in the network boot section: live list of DHCP and PXE requests, DNS lookups, boot loader files (TFTP) and image downloads with progress, each with the address of the computer; filter by kind, pause, clear.
- LLNG-518: Network boot runs on a headless server and is controlled from a client logged in as admin (new server admin action `netboot.call` with a fixed list of allowed requests); the systemd unit gives the service the network rights dnsmasq needs, and the launcher accepts such ambient rights instead of file capabilities.

## 0.8.035

### 2026-12-21

- LLNG-520: Jukebox streaming mode: the playing device is chosen on the server (`jukebox.set_player`); any client can take the job or an admin sends the music to an online device, which fetches the songs from the server; the playback no longer needs the server machine (LLNG Headless). The launcher window starts with the autoplay policy open.

## 0.8.034

### 2026-12-21

- LLNG-510: LLNG Headless: `--headless` (also `LLNG_HEADLESS=1`) runs the server services without a window, with library folder and name from options; a start password for the LAN party admin and the approval code are written to private files and the journal; an admin logged in on a client changes the server's name, library folder and sync settings (`server.settings_get`/`server.settings_set`, fixed list of settings).
- LLNG-511: `tools/scripts/install-headless.sh` installs LLNG Headless as a systemd service that starts at boot (`--print-unit`, `--uninstall`); `run.sh` passes its arguments on.
- LLNG-512: A headless server is never listed as a player (player list, seating plan, tournaments and the other party features).

## 0.8.033

### 2026-12-21

- LLNG-516: The list of open games stays visible in the minigame fullscreen.
- LLNG-508: Network boot image: no KDE Wallet prompt at the first start (the LLNG browser window now starts Chromium with a basic password store on Linux, and the image ships no wallet service), dark theme by default, a random desktop background at every login from original CC0 artwork (`tools/netboot/make-wallpapers.py`), winetricks and protontricks installed.
- LLNG-509: The welcome wizard waits for the service after a slow start instead of showing empty fields, so stored settings are no longer asked for again after a restart; on the network boot image the wizard path field is pre-filled with the detected LAN folder or the disk named like a LAN disk.
- LLNG-500: New bundled programs for network boot: `dnsmasq` (proxyDHCP, DHCP, TFTP, DNS) and the iPXE boot loaders for BIOS and UEFI, built reproducibly in a container and declared in the tool manifest (ADR-0008).
- LLNG-501: The catalog knows entries of kind "tool" (type `netboot-image`). They are not shown as game tiles but in their own **Tools** entry in the left navigation, are only downloaded and never installed, and are hidden in kids mode.
- LLNG-502: `tools/netboot/build.sh` builds the Linux gaming image in a Docker container (CachyOS, fallback Arch Linux) with network, sound, Nvidia, AMD and Intel graphics drivers, Wine, Proton, KDE Plasma and LANLauncherNG.
- LLNG-503: The netboot image starts from the network, keeps itself on a local disk (downloaded once per version, verified by SHA-256), runs with a RAM layer on top and keeps the settings of each computer in a file on the disk, so they are still there after a restart.
- LLNG-504: The netboot image mounts all local disks under their label, finds the LAN folder and sets it as the game library; Windows volumes left dirty by hibernation or fast start are only read.
- LLNG-505: The LLNG server (Linux, server mode) can serve network boot: boot menu, kernel, initramfs and image over HTTP with range requests, settings and status in **Tools → Network boot**, administrator rights only once for the bundled `dnsmasq` ports.
- LLNG-506: Network boot comes with proxyDHCP (default, no conflict with the router), an optional own DHCP server that refuses to start beside another DHCP server, and an optional DNS server with local names.
- LLNG-506: In the server mode the DHCP range and the lease time are set under Tools → Network boot, assigned leases can be deleted, own DNS entries (name and address) can be managed by hand, and the gateway and the DNS servers given to the computers can be set.
- LLNG-507: Documentation (EN/DE) and screenshots for network boot, and a lab test that boots a VM over the network with BIOS and with UEFI firmware (`tools/lab/pxe/smoke.sh`).

## 0.8.032

### 2026-12-21

- LLNG-499: The Windows updater asks for administrator approval as "LLNG Updater" instead of PowerShell, and the update notice at the bottom right is now a console-style log that scrolls to the end and lists the update steps (with a hint about the approval prompt) in the user's language.

## 0.8.031

### 2026-12-20

- LLNG-498: New cooperative minigame Swarm Watch: one to eight players hold out against 15 waves in an arena, help each other up and pick an upgrade after every wave; with a harmless look in kids mode.

## 0.8.030

### 2026-12-20

- LLNG-497: Remove an unused import that the repository checks reported.

## 0.8.029

### 2026-12-20

- LLNG-490: Fix the disk read and write rates on Windows, which always showed 0: the drive of the game library is measured now.
- LLNG-491: A game that is being installed says so on its cover in grid and list view, and the state filter can show installations.
- LLNG-492: "Start sync only" downloads a single game without installing it.
- LLNG-493: Downloaded games that are not installed yet show "Waiting for installation" with their place in the queue; installations run in the order they became ready.
- LLNG-495: The sidebar shows how full the drive with the game folder is.
- LLNG-496: A warning appears before downloading or installing a game that probably does not fit on the drive; you can continue anyway.
- LLNG-494: New filters for games that are or are not syncing, and a sync mark on the tiles of games whose sync is active.

## 0.8.028

### 2026-12-19

- LLNG-489: Fix building the Linux installer from a clean checkout: the scripts and the share program kept no executable rights.

## 0.8.027

### 2026-12-19

- LLNG-484: Bulwark shows where the other defenders are about to build.
- LLNG-485: Bulwark can be zoomed with the mouse wheel, the + and - keys or two buttons.
- LLNG-486: In Bulwark the space bar jumps over walls and towers; shooting uses the mouse button.
- LLNG-487: Every minigame has a fullscreen view that keeps its controls visible.
- LLNG-488: In kids mode the game sounds are softer.
- LLNG-483: Fix in Arcfall: sometimes a shot was not shown and the picture stood still until the impact. An arrow at the top edge now shows where a charge is while it flies above the field.
- LLNG-482: Pulseball and Skidfire need much less drawing time per frame and move evenly instead of jerking.
- LLNG-482: Glowtrail, Pulseball, and Skidfire draw at most at about 1080p on large screens and scale the picture up, and the animated background rests while a round runs. Glowtrail also does much less work per frame and stops redrawing a finished heat.

## 0.8.026

### 2026-12-19

- LLNG-481: Rowstorm has a rematch button that starts a new round at once with the previous and the waiting players. Players who arrive during a round watch it and join the next one.
- LLNG-480: Rowstorm shows a ranking table with place, player, score, and lines when a round ends.

## 0.8.025

### 2026-12-19

- LLNG-479: On the first start the tile for the loading repository stays until the games are listed, instead of disappearing at 100 % and leaving an empty list. The game index is read as soon as it has been downloaded.

## 0.8.024

### 2026-12-19

- LLNG-477: The installer build scripts no longer copy anything from the local `ng_provider` folder into the installer output. An optional `bootstrap.json` has to be placed beside the setup program by hand.
- LLNG-478: Documentation, installer guides, and code comments use neutral "legacy provider" wording.

## 0.8.023

### 2026-12-19

- LLNG-476: Fix on Windows: the first setup failed when the folder `LAN` did not exist yet on the chosen drive. The launcher now creates it. If Windows refuses, a button creates it after one administrator confirmation; the launcher itself keeps running without those rights.

## 0.8.022

### 2026-12-19

- LLNG-475: Kids mode. The server or an admin login can set a device as a child's and keeps one list of games for children. That device then shows, installs and starts only these games, has no admin login, shared files, "who has what" view, own games or provider settings, and keeps this without a connection to the server. Bulwark and Arcfall show water towers and water balloons there instead of weapons.

## 0.8.021

### 2026-12-18

- LLNG-474: On a first start the game list fills as soon as the provider folder has been downloaded, instead of up to five minutes later.

## 0.8.020

### 2026-12-18

- LLNG-473: Bulwark runs smoother on large screens: it draws at most about 1920×1080 pixels and scales them up, no longer keeps a copy of every picture, asks for the fast graphics unit, and the animated background rests during a round.

## 0.8.019

### 2026-12-18

- LLNG-472: The console in the game details scrolls to the newest line by itself.
- LLNG-471: The progress on game tiles follows downloads and installations closely: tiles with a running operation are refreshed one at a time about every two seconds while the start view is open.

## 0.8.018

### 2026-12-17

- LLNG-469: Windows no longer asks whether llng-share may accept connections after an update: the firewall rules for program and ports are created with one administrator prompt before it starts. The Linux updater opens its port when it runs as root.
- LLNG-470: Fix: an update from inside the launcher no longer removes the Windows uninstaller. Installations that already lost it get it back by running the current setup once.
- LLNG-468: The sync view shows a channel's peers when you click its row: role, connection, address, latency and the data received from and sent to each.

## 0.8.017

### 2026-12-17

- LLNG-467: Fix: LLNG Share started before the network was ready now recovers by itself instead of waiting forever.
- LLNG-467: The game index and game metadata schemas describe LLNG Share tokens.
- LLNG-467: Documentation, packaging guides and screenshots describe LLNG Share instead of Ouisync.

## 0.8.016

### 2026-12-17

- LLNG-467: Fix: the LAN/Internet buttons of LLNG Share work on Windows and Linux, and LAN mode keeps the multicast discovery open. A computer whose Ouisync ran in LAN mode starts LLNG Share in LAN mode. The cleanup also removes the old Ouisync firewall rules.

## 0.8.015

### 2026-12-17

- LLNG-467: The sync view lists what LLNG Share downloads and offers (state, progress, size, peers, traffic) instead of the Ouisync repository browser. Settings, logs and texts name LLNG Share.

## 0.8.014

### 2026-12-17

- LLNG-467: llng-share replaces Ouisync for games, LAN sharing, the game index and updates. The program ships for Windows and Linux; Ouisync, Dokan and their bundled files are gone. Once the new program has delivered the provider folder, old Ouisync data is deleted on the first start (installed games stay), and Windows asks once for permission to uninstall the Dokany driver and to update the firewall rules. Paired LAN clients have to pair again.

## 0.8.013

### 2026-12-17

- A short outage of `llng-share` keeps a wanted download; updates wait until the new files have arrived; a failed removal at another provider is no longer reported as success; the combined sync log keeps all providers (LLNG-467).

## 0.8.012

### 2026-12-17

- Games distributed by `llng-share` can be downloaded, paused, installed without mounts, cleaned up and deleted; the program is not bundled yet (LLNG-467).

## 0.8.011

### 2026-12-17

- Configuration, provider router and game index accept the provider type `iroh`; existing games are unaffected (LLNG-467).

## 0.8.010

### 2026-12-17

- Sync provider for `llng-share`, not yet selected by the launcher; a paired server that is also the publisher keeps its addresses (LLNG-467).

## 0.8.009

### 2026-12-17

- `llng-share`: commands no longer wait for each other, repeated requests keep a running download, installations can hold a channel, computers on a LAN without internet find each other by the token alone, one connection per peer (LLNG-467).

## 0.8.008

### 2026-12-17

- New program `llng-share` that distributes folders over iroh, as the future replacement for Ouisync; not yet used by the launcher (LLNG-467).

## 0.8.007

### 2026-12-17

- The update check no longer reads the whole update package every 15 seconds; the checksum is calculated again only when the file changes (LLNG-466).

## 0.8.006

### 2026-12-17

- "Delete Game" stays available as long as the game folder exists, also after a deletion that could not remove every file (LLNG-465).

## 0.8.005

### 2026-12-17

- "Delete Game" works for games from Ouisync repositories, also after a failed installation or during a download; read-only files no longer stop it, and the result is shown on the game page (LLNG-465).

## 0.8.004

### 2026-12-17

- A running installation shows a progress bar with the unpacked share, on the game page, in the list and on the tile (LLNG-463).
- Installing is much faster to start: a `.tar.gz` is read once instead of several times, and the archive checksum is no longer verified (LLNG-464).

## 0.8.003

### 2026-12-17

- Windows: installing a game from an Ouisync repository no longer fails with "mount failed" after a complete download, and the underlying error is now logged (LLNG-461).
- Faster Ouisync index transfer and downloads; peers on the local network are no longer throttled (LLNG-462).

## 0.8.002

### 2026-12-17

- Deleting a game can no longer remove the whole library or its surroundings: ids that leave the library are refused and only games of the catalog are deleted (LLNG-455).
- An update is rolled back when the new version cannot be loaded (LLNG-456).
- The statistics report to the LAN page can be switched off and is described in the user documentation (LLNG-457).
- "Install Now" shows its result on the game page (LLNG-458).
- Links from the LAN page and game data no longer open script or local file targets (LLNG-459).

## 0.8.001

### 2026-12-17

- "Remove downloaded data" no longer fails with an internal error in 0.8.000 (LLNG-453).

## 0.8.000

### 2026-12-17

- "Remove downloaded data" now leaves a game that is not installed in its clean state: the download no longer starts again, "Install Game" is offered instead of "Install Now", and progress and result are shown on the game page (LLNG-453).
- Version numbers keep three digits in the last part: after 0.7.999 comes 0.8.000 (LLNG-454).

## 0.7.999

### 2026-12-17

- Updates no longer roll back when Ouisync left a dead mount link in its data folder; the launcher also removes such links itself. A rollback now records its cause, and a failed data copy on Linux rolls back instead of stopping half way (LLNG-452).

## 0.7.998

### 2026-12-17

- Sync & providers: the repository list uses two thirds of the width and fits without sideways scrolling; the repository settings moved to the bottom under "More", the copy destination to the repository contents (LLNG-451).

## 0.7.997

### 2026-12-17

- Game tiles show the download progress: the artwork turns from grey to color as far as the download has come, and an animation runs over the tile while a game is installed (LLNG-448).
- The distribution of a single game can be paused and resumed on its detail page; the pause survives restarts (LLNG-449).
- New setting "Pause syncing while playing": the sync services stop while a library game runs and start again afterwards, also during an installation: Ouisync then stays only to serve the files, without exchanging data (LLNG-450).

## 0.7.996

### 2026-12-17

- A game that is downloaded completely but not installed, for example after a failed install, now offers "Install Now" instead of a greyed-out button (LLNG-447).

## 0.7.995

### 2026-12-17

- Windows: installing a game from Ouisync no longer fails with "unsafe mount path". Mounting turns the mount folder into a link to a volume, which the path check did not expect (LLNG-446).

## 0.7.994

### 2026-12-17

- Resilio on Linux: the status no longer jumps between "starting" and "failed" after the launcher starts. Resilio moves itself into the background, so a freshly started one was treated as not running, or as exited, and was restarted again and again (LLNG-445).

## 0.7.993

### 2026-12-17

- Ouisync: the file index no longer stops part way through with a peer on the local network. Requests are not sent any more while the peer has paused us (LLNG-444).
- Ouisync: peers on the local network are preferred for requests and have their own upload slots, so they do not wait behind slow remote peers (LLNG-444).

### 2026-12-16

- Safety net for a download that stays at 0 % because part of the file index never arrives: after 10 minutes without any data and without index growth the empty read-only copy is created again, at most twice per download run (LLNG-443).

## 0.7.992

### 2026-12-16

- Stopping a download works while the repository is busy: the launcher first records that the download is no longer wanted and lets a slow pause finish in the background, instead of reporting an error and resuming the download shortly after (LLNG-442).

## 0.7.991

### 2026-12-16

- New minigame Bulwark: cooperative 3D tower defence with an own figure for every player, walls that redirect the attackers, towers, weapons and mana per wave (LLNG-436).
- Test lab: the smoke test waits for the server to be ready for pairing instead of failing right after the role change (LLNG-438).
- Bulwark: small teams get more mana, the host can set the mana per wave, and a core shield with five levels has to be broken before the core can be damaged; it recharges when left alone (LLNG-439).
- Bulwark: brutes and bosses scatter mana boxes that can be collected for extra mana (LLNG-440).
- Bulwark: the core repairs a few points after every survived wave (LLNG-441).

### 2026-12-15

- Glowtrail: the chase camera swings softly after a turn instead of snapping; walls fade away like in Tron (120 cells long, the old end vanishes and stops being an obstacle, a crashed bike's wall dissolves quickly) (LLNG-435).
- Collapsed side menu: the schedule badge shows as a small dot instead of covering the icon (LLNG-434).

## 0.7.990

### 2026-12-15

- Schedule: export (.ics) and print are shown only with admin rights (LLNG-433).
- The glowing line under the top bar sweeps right and back left without jumping (LLNG-432).
- Schedule: the game of an entry is optional; without one the game features (start, join, install check, ready check, list highlight) are left out (LLNG-431).
- Settings → LAN mode: the admin password entry for clients moved behind "More" and is visible in client and server mode; a note separates it from the food admin password (LLNG-430).
- Saving the LAN mode now switches the LAN party on at once, so the party tabs appear on the server without waiting for a client (LLNG-429); the Schedule tab sits in the Play group directly under Start.
- LAN party schedule (LLNG-425 to LLNG-428): new Schedule tab with a calendar for games, breaks and meals (server and admin logins edit by drag and drop, resize, editor; grid 2 h / 1 h / 30 / 15 min; plan up to 7 days), planned games start, join or open from the plan, the game list highlights the game that is in the plan now, reminders and optional ready check at the start, delay buttons, install check per device, iCalendar export and print view. Tests, EN/DE texts and docs, demo data and screenshots added.

## 0.7.989

### 2026-12-10

- UI performance (LLNG-424): background polls pause while the window is hidden and run once when it is shown; game list, provider badges and status panel redraw only on changed data; list progress uses one batch request (`GET /catalog/games/sync-status?ids=`) instead of one per game. Tests, docs EN/DE.

## 0.7.984 – 0.7.988

### 2026-12-09

- Settings → Network and Service: the sync service start/stop/status buttons are gone (they live under Sync & Provider); Ouisync LAN/Internet mode added like Resilio's (`POST /platform/ouisync-network-mode`, per-provider firewall rule set, LAN mode also turns DHT and peer exchange off); the Windows uninstaller removes the LAN block rules (LLNG-423).
- Snow restarts when the top bar changes its height (update hint on small screens); `llng-window` carries the launcher version and is rebuilt with every update build; first start shows a "Loading repository" placeholder tile with the percentage until the game list arrives (LLNG-417, LLNG-422).
- "Stop App" installs a waiting update without restarting the launcher; the update hint in the top bar is clickable (tooltip) and restarts it after the update (`restart=1` on `/app/shutdown/apply`); toast text for the no-restart case (LLNG-418).
- The Windows update notice is a small toast at the bottom right instead of a centered window (no focus, short EN/DE texts, auto-close after success, click to close after a failure); llng-window 0.2.3 (LLNG-418).
- Starting LANLauncherNG a second time asks the running window to show itself (llng-window 0.2.2); before, Windows 10 showed an empty white window because another process cannot make the hidden WebView2 view visible again (LLNG-417).
- The WebView2 install offer restarts the launcher into the native window (the helper start used invalid process flags before); the native window turns the SmartScreen reputation check off; WebView2 stays unbundled (LLNG-421).
- Windows without the WebView2 runtime: the launcher asks once at the start whether to install it (offline installer from vendor/installers or the library's ng_provider/tools/webview2, else Microsoft's bootstrapper; administrator approval), then restarts in its own window; docs for offline LAN parties (LLNG-421).
- Verified on Windows 11 and Windows 10 test machines: install, native window (Windows 11) and browser fallback (Windows 10 without WebView2), uninstaller (keep data / delete data, Dokany kept / removed). Fixes: the setup now ships the llng-window license folder (no more tool_license_missing), the uninstaller accepts /DELETEDATA and /REMOVEDOKAN and reports the restart Dokany needs (LLNG-420). Windows 10 without WebView2 starts slowly through an old Edge (see LLNG-421).
- Windows uninstaller asks whether to keep the data and whether to uninstall the Dokany driver, stops the launcher, removes shortcuts, firewall rules and the rest of the program folder (LLNG-420).
- Test environment: optional Windows 10 22H2 machine and an optional WebView2 base image for `tools/lab` (LLNG-419); docs EN/DE.
- Windows updates show their progress in a native LLNG-styled window instead of a PowerShell console, restart the launcher afterwards and repoint old run.bat shortcuts to the launcher window (LLNG-418).
- Windows: native launcher window (llng-window.exe, WebView2, tray, no console) bundled as a tool with manifest entry, licenses and build script; run.bat and installer shortcuts start it; orphaned bundled Ouisync processes of a crashed launcher are ended before Ouisync starts; docs EN/DE (LLNG-417).

## 0.7.983

### 2026-12-08

- The test suite no longer re-renders the documentation screenshots; they are rendered by hand after visible UI changes (LLNG-416).
- Minigames run over WebSockets between window and launcher and between launchers (server and game hosts), so they no longer use the browser's limited connections and actions and events share one connection; older launchers fall back to the previous stream; the log view is asked only while it is shown (LLNG-415).
- Windows: the game list no longer holds the window's connections to the launcher with slow sync status requests, which delayed minigame inputs and chat by many seconds; Resilio API requests look at the port first when no Resilio runs; on Windows a stale Resilio pid file naming another program no longer makes Resilio "failed" or gets that program killed (LLNG-414).

## 0.7.982

### 2026-12-08

- Windows: status, speed and log requests no longer wait for a closed Resilio API port, which delayed minigame inputs and chat (LLNG-413).
- Setup, updater and firewall repair trust Resilio Sync (btsync.exe) by a Windows firewall program rule so Windows no longer asks; the firewall check names sync programs without a rule (LLNG-412).

## 0.7.981

### 2026-12-08

- Docs no longer name a host path for the index draft; the helper writes it next to the script (follow-up to LLNG-411).

## 0.7.980

### 2026-12-08

- Windows installs no longer start the Linux binaries after an update: the loader ignores bundled binary paths of the other platform and update payloads name none (LLNG-411).

## 0.7.979

### 2026-12-08

- Client debugging switched on from the server, logs per device on the server (LLNG-409); repeated status requests of the window no longer pile up in front of party actions (LLNG-408); connection test works on a machine that holds the party port itself, setup, updater and repair remove a firewall block rule for the launcher program, the updater refreshes the port rules (LLNG-410).
- Skidfire: oil and mines always land behind the car, touching cars push each other away instead of braking (LLNG-407). Glowtrail arena fills the window height (LLNG-406). Rowstorm: nobody drops out of a paused round, the window keeps reporting during a pause (LLNG-405).
- The traffic chart in the top bar scrolls at an even pace between samples and eases its scale instead of moving in jerks every 1.5 seconds (LLNG-404).

## 0.7.978

### 2026-12-07

- Minigame tabs show how many games are open or running; Rowstorm gets bots and always shows the nine other fields; games of Pulseball, Arcfall and Skidfire no longer stay in the list when the last person leaves and only bots remain (LLNG-403).

## 0.7.977

### 2026-12-07

- Windows self-update works with User Account Control (LLNG-402): the updater no longer ends before the administrator prompt, passes paths with spaces to its elevated copy, gives the launcher write access to its data folder again after the swap and removes its working folder.

## 0.7.976

### 2026-12-07

- LAN party traffic between launchers is masked so that HTTP virus scanners and proxies leave it alone (LLNG-401); older launchers stay compatible. Event streams to the launcher window are marked as not to be cached, rewritten or buffered.
- Minigames respond faster in the LAN (LLNG-400): party and game actions reuse kept-open connections instead of opening one per action, key reports are numbered so late ones cannot undo newer ones, the direct path to a host is checked in the background, and Pulseball and Skidfire no longer ask for the state after every round event.
- Minigames (LLNG-399): the playing field shows as soon as a game is opened, the Skidfire lobby shows the chosen track to everyone, Rowstorm takes up to 10 players, and Arcfall has bonus crates with the charges Nova, Splitter and Drill, shields and repairs.
- The traffic chart in the top bar is drawn on a canvas and no longer makes the interface stutter with every new sample (LLNG-398).
- Bundled Windows Python runtime updated from 3.14.0 to 3.14.10 (LLNG-397).
- Rowstorm shows the other players' fields again and row attacks and special blocks arrive (LLNG-396): since the game lists these actions failed on the server or host. Game and party events are sent without delay (TCP_NODELAY on the local API and the LAN listener), both servers queue more waiting connections, the event buffer is read faster, and a client logs actions it could not send.

## 0.7.975

### 2026-12-06

- Minigames run on the computer of the player who opens them (LLNG-394, ADR-0005 accepted): game-only listener on TCP 28385 while hosting, server check with key proof, signed tickets instead of pairing, direct path for players with the server as fallback (actions passed on, events republished to fallback players), lobby switch "Host my minigames on this computer", list note "runs on ...'s computer". Arcfall stutters less: cached ridge layer, round events without extra requests, capped canvas size, bot aiming outside the game lock (LLNG-395).
- Minigames get game lists (LLNG-392): several games of each minigame at once, each with its host; a list above every game shows them to watch or join. Pulseball domes wobble and the ball drops after 2 s instead of 4 s; Arcfall aims with a protractor at the own turret and shows the wind in the sky (LLNG-393). ADR-0005 proposes host-run minigames (LLNG-394).
- Skidfire gets 20 more tracks (LLNG-391), 23 in all, from fast ovals to hairpin layouts; the whole-track view no longer draws the minimap over the track.
- New minigame Arcfall (LLNG-390): turn-based artillery for 2-6 turrets with bots on a destructible ridge; angle, power, wind and real ballistic flight, craters and fall damage.
- New minigame Skidfire (LLNG-389): top-down combat racing for 2-8 cars with bots, three tracks and items fired forwards or backwards (oil, mines, laser, homing missiles, boost, shield).
- Glowtrail top-down camera (LLNG-388): V now cycles chase camera, overview and a straight top-down view of the whole arena.
- Pause, stop and reset in every minigame, plus switchable game sounds (LLNG-387): one control bar for Rowstorm, Glowtrail, Pulseball and the card tables; stopped games count nothing, reset starts again from zero.
- New minigame Pulseball (LLNG-386): volleyball with glowing domes for one or two players per team, server-side physics with client prediction, bots, rematches and tournament entry.
- Minigames on their own event channel (LLNG-385): separate bus, stream, relay and rate limit, so game traffic never delays chat, orders or other party events.
- Skat at the card table (LLNG-384): international rules with bidding, skat, hand, null and ouvert games, schneider/schwarz, game value and score sheet; bots fill free seats.
- Card games (LLNG-383): card tables with bots and score sheet, first game Mau-Mau.
- Minigame Glowtrail (LLNG-382): 3D light cycles in WebGL for 2-8 riders with bots, boost, rematch, spectator cameras and tournament entry; the server runs the simulation.
- Documentation screenshots (LLNG-381): demo backend with open-source games and LAN party demo content, headless renderer, 28 WebP screenshots in the EN/DE docs.

## 0.7.974

### 2026-12-06

- HUD polish (LLNG-380): angular controls instead of pills (status chips, dropdowns, help, stop, sub-tabs), no "Language" label in the top bar, server approval code back under Network & LAN, December snow piles up on panels and no longer falls over them; paused effects keep the last frame.
- Top bar traffic chart redesigned (LLNG-380): semi-transparent history across the whole bar with a HUD speed readout; paused effects keep a still background instead of going blank.
- New HUD interface (LLNG-380): side navigation in Play/Party/System, glass panels, Status merged into Sync & providers, settings in categories with search, and an Interface & effects section (animated background with live network graph, jukebox spectrum, December snow, New Year fireworks, boot sequence, transmission toasts, gamepad control, UI sounds, LAN stats widget with GB shared in the party); rarely used settings fold under More, the approval code moved to Advanced; no new dependency.
- Minigames tab with Rowstorm (LLNG-379) replacing Tenfall; running minigames show in the party lobby.

## 0.7.973

### 2026-12-05

- LAN party seat plan (LLNG-349).
- LAN party multiplayer game Tenfall (LLNG-353) with attacks, tournament entry and latency measurement.
- LAN party jukebox (LLNG-351): song requests, voting, playback on the server machine.
- LAN party download overview (LLNG-348): which devices have, update or download each game.
- LAN party network diagnostics (LLNG-347): Network tab with device checks, hints and a connection test between two devices.
- The startup screen disappears earlier; drive list and extra sync items load in the background (LLNG-378).
- Fix clients losing the LAN party right after pairing with a slow server (LLNG-377).
- Windows setup adds a program firewall rule for the bundled ouisync.exe so Windows no longer asks on first start (LLNG-376).
- LAN party tournaments (LLNG-346): new tab with single elimination, double elimination and round robin for players or teams, guests added by admins, results entered and editable by admins, live bracket, standings and history; EN/DE texts and docs.
- Shared files (LLNG-375): folders with moving of files, live search across all folders and a preview pane for text, NFO, CSV and image files.
- Reloading the launcher page (F5, Ctrl+R) no longer stops the launcher: the shutdown sent by a leaving page waits 5 seconds and is dropped when the page returns (LLNG-374).
- Test run fixes: the legacy provider no longer writes share secrets or API keys into logs and error texts (LLNG-371); its status check no longer blocks for about 6 s on Windows when it is not running (LLNG-372); the status page shows translated sync errors instead of raw keys such as status.error_binary_missing (LLNG-373).
- LAN party info pages (LLNG-343): new Info tab with admin-edited pages (Wi-Fi, rules, schedule, server addresses) in a small Markdown subset rendered without HTML, live updates with a tab dot, preview, reorder and protection against concurrent overwrites; admins may send larger requests (256 KiB) to the LAN listener; EN/DE texts and docs.

## 0.7.972

### 2026-12-05

- Protect the local API against other web pages (LLNG-369): loopback `Host`, own `Origin` and same-origin `Sec-Fetch-Site` are required, which also covers state-changing GET routes and DNS rebinding; EN/DE docs.
- Admin management tools (LLNG-370): global admins change shared file limits and block or unblock devices (the block survives re-pairing; the storage folder stays server-only); the Files tab filters by uploader and name, and Select all covers only listed files; EN/DE texts and docs.
- Global LAN party admin password (LLNG-368): set on the server (no default password), entered under Settings → LAN mode on a client; grants chat moderation, announcements, vote and ready check management, food and tally administration and deleting any shared file, marked Admin in the lobby; server-only functions stay server-only; EN/DE texts and docs.
- LAN party shared files (LLNG-342): new Files tab with drag & drop upload, progress and cancel; every participant sees all files with their uploader; own files can be deleted, the server deletes any, with multi-select and select all; programs are marked and confirmed before download; server settings for folder, quota (20 GB) and file size (4 GB); transfers stream over TCP 28385 and downloads are always attachments; EN/DE texts and docs.
- Faster quit (LLNG-367): background watchdogs, including the sync watchdog, stop waiting as soon as shutdown begins, and the Resilio stop probes an absent API only once; sync watchdog tests adapted; EN/DE docs.

## 0.7.971

### 2026-12-02

- Ouisync memory (LLNG-364): upstream issue equalitie/ouisync#210 and PR #211 for duplicate send events on unchoke (test environment: 4 out-of-memory kills reduced to 0). Faster quit on Windows (LLNG-367): background watchdog loops wake on their stop events and the Resilio stop probes the API once; quit time on the Windows test machine 15 s to about 8 s.
- Shutdown and watchdog diagnostics (LLNG-367): log the duration of every shutdown phase, provider stop and Ouisync stop step; the watchdog logs a provider's first start as INFO and restarts as WARNING with state and reason (for example `ouisync_process_exited:-9` after an OOM kill); EN/DE docs.
- Fix "Install Game" for legacy provider games (LLNG-366): catalog entries without a provider type but with a Resilio secret are treated as Resilio instead of Ouisync, so sync-start no longer fails with `ouisync_catalog_access_unavailable`; the result shows in the game page console with the reason and is logged as `game_sync_start`; EN/DE locale and docs.
- Test environment memory caps (LLNG-364): every container of `tools/lab` is limited to 2 GiB including swap (`LLNG_LAB_MEM_LIMIT`), the Windows machine defaults to 4 GiB, `lab.sh status` shows memory usage; EN/DE docs. Ouisync grew to several GiB while downloading the ng_provider repository in the test environment (also with 0.10.2), investigation open.
- Test environment Windows client (LLNG-362): `tools/lab/windows/` builds a Windows 11 Enterprise Evaluation base image unattended, runs it as a VM from a throw-away overlay, installs the Windows setup silently and tunnels its UI to a local port; `lab.sh smoke --windows` includes it in all chat checks; EN/DE docs.
- Local test environment (LLNG-362, Linux part): `tools/lab/` starts a LAN server and Debian/Ubuntu clients on an isolated Docker network in install mode (fresh install of the Linux installer, unprivileged user) or dev mode (repository sources); `lab.sh smoke` runs a stdlib clean smoke test covering health, discovery, pairing, party connection, chat delivery per direction, reconnect after a server restart and delivery after a network outage; EN/DE docs. Fix the party relay not aborting its event stream on interrupt, so re-pairing and shutdown no longer keep the old stream, and log party connection changes at INFO (LLNG-363).

## 0.7.970

### 2026-12-02

- Update manifests now preserve the locally supplied Resilio files of both platforms (`btsync.exe`, `rslsync`, `llng.btskey`) regardless of the build platform, so Windows installs updated from a Linux-built payload keep their `btsync.exe` (LLNG-361).
- The Ouisync CLI is cross-compiled for aarch64 on the development machine and the provider image is built from that prebuilt, SHA-256-checked binary instead of compiling Rust on the small ARM server (LLNG-360).
- Bundle the Ouisync CLI built from upstream master `499fafe5` for Linux and Windows (`0.10.2+master.499fafe5`): includes the merged reused-leaf fix, a one-time repair migration for stuck read-only databases and QUIC/network fixes; drop the LLNG source patch, regenerate the vendored Python bindings and update hashes and docs (LLNG-360); restore the original line endings of the update payload builder.
- LAN throughput issue upstream #174 remains unconfirmed and requires a matched-client LAN retest.

## 0.7.969

### 2026-12-02

- Fix the cross-platform payload builder to ship the license files of both platforms' bundled tools (Python and unrar licenses were missing, which the runtime bundle check reports as tool_license_missing) (LLNG-359).
- Windows firewall check and repair no longer use PowerShell, which Avast blocked as suspicious: LLNG reads the rules from the registry (fallback `netsh show rule`) and adds missing ones through one UAC prompt with a small helper that runs the installer's `netsh` commands; the LAN server search gets a "Cancel search" button; the sync service start/stop buttons no longer flicker when Resilio is missing (LLNG-358).

## 0.7.968

### 2026-12-02

- Stop Resilio watchdog retries when its optional binary is missing; report the provider as blocked and allow normal startup once the binary is supplied (LLNG-357).
- Fix LAN pairing hanging at "Connecting to server..." (LLNG-357): the client reports success right after storing the server's access data and adds Ouisync peers and starts the catalog sync in the background; reading its own Ouisync addresses is optional; the settings page gives up after 30 s and names the cause (no reply, no catalog, timeout); client and server log every pairing step including the server's Ouisync publishing time.
- Skip aggregate and per-game Resilio throughput requests while the optional provider is blocked, preventing repeated missing-provider API errors from filling the log (LLNG-358).

## 0.7.967

### 2026-12-02

- Welcome/setup wizard copy no longer mentions the old launcher in EN and DE; the Windows Program Files runtime-data ACL fix is included (LLNG-355, LLNG-356).
- Fix LAN server search (LLNG-356): servers with several networks (Docker, VPN, Hyper-V) now answer from the address the client asked (Linux IP_PKTINFO), so client firewalls accept the reply; a Windows ICMP error no longer stops the server's discovery listener until restart; clients resend the request three times, ignore ICMP errors and log each search; the "no servers found" message names the ports to check.

## 0.7.966

### 2026-12-02

- Fix fresh Windows installs failing to open SQLite under Program Files by granting Users Modify rights only to data/ and config/resilio/; rebuild Windows installer (LLNG-355).
- Automatic firewall rules (LLNG-355): the Windows setup adds inbound rules for 28384/udp, 28385/tcp, 20209/udp and 28386/udp (removed on uninstall), the Linux installer opens them in an active ufw or firewalld (`LLNG_SKIP_FIREWALL=1` skips); LLNG checks the rules its LAN role needs at start and in Settings → LAN mode and offers "Set up firewall rules" with one UAC/pkexec confirmation, plus a dismissible banner when rules are provably missing; EN/DE texts and docs.

## 0.7.965

### 2026-12-02

- Firewall-friendly LAN ports (LLNG-354): Ouisync now listens on the configurable QUIC port `ouisync_listen_port` (default 20209; `LLNG_OUISYNC_LISTEN_PORT`; falls back to a random port and logs `ouisync_listen_port_unavailable` if taken); clients send broadcast server searches from UDP 28386 so a narrow rule admits the replies; new EN/DE firewall section lists all ports with ufw, firewalld and Windows commands.

### 2026-12-01

- Resolve installed state from game files, remove `checks.json` and its config/package plumbing, and launch Linux shell scripts via `sh` so read-only synchronized files remain startable (LLNG-354).

## 0.7.964

### 2026-12-01

- Fix the Food & drinks tab not opening on server or clients (LLNG-340): its tab button had no click handler; a regression test now checks that every tab button is wired.

## 0.7.963

### 2026-12-01

- LAN party drinks and cash tally (LLNG-341): the Food tab becomes "Food & drinks" with a tally sheet; food admins manage items and prices, book payments (negative for corrections), see all accounts, delete tallies, export CSV (locale-aware separator, formula-injection guard) and reset; players tally for any name with one click, undo their own tallies for 10 minutes and see consumed/paid/open per name; EN/DE texts and docs.

## 0.7.962

### 2026-12-01

- LAN party food order (LLNG-340): new Food tab while the party connection is active; players add several named entries (flyer number, quantity, size, wishes, price) and edit them until ordering closes; any device can become food admin with a password (PBKDF2-hashed, 5 tries per 5 min, set on the server under LAN server settings → LAN party) to upload, reorder, rotate, crop and delete flyer images, open/close ordering, show a notice with a fee per entry as a popup, mark entries paid, edit/delete any entry, read per-person and phone-call summaries, and reset; flyers travel over new authenticated binary routes with signature-based type checks; EN/DE texts and docs.

## 0.7.961

### 2026-12-01

- Game vote and ready check (LLNG-345): in the LAN party panel anyone can start a vote over 2–8 catalog games (1/2/5 min, changeable votes, live counts, ties go to the first option, creator or server can end/cancel); afterwards a ready check for the winner shows per participant whether the game is installed, needs an update or is missing, plus ready/not ready, completes when everyone online is ready and expires after 3 min; the panel opens automatically for new votes and checks; EN/DE texts and docs.

## 0.7.960

### 2026-12-01

- Who plays what (LLNG-344): every 5 s LLNG detects a game running from the library folder (Linux: process exe, working directory and Wine Z: paths; Windows: process image paths) and shares it in the LAN party lobby ("plays X since …"), cleared when the game ends or the player goes offline; per-device opt-out "Show what I am playing"; "Play too" starts the same game and, if its metadata defines the new `game_start.join_args` with `${SERVER_ADDRESS}`, connects to that player's address; EN/DE texts and docs.

## 0.7.959

### 2026-12-01

- LAN party lobby, chat and announcements (LLNG-339): a collapsible LAN party dock in the bottom-right corner on every tab shows who is online, the chat (500 characters, 10 lines, about 1 message/s per client, last 200 kept across restarts) and unread count; the server can post Info/Important announcements that pop up on every connected launcher, delete messages and mute participants; EN/DE texts and docs.

## 0.7.958

### 2026-12-01

- LAN party foundation (LLNG-337, LLNG-338), behind feature flag `lan_party` (default off): pairing now also issues a per-client party token (server stores SHA-256 hashes, newest three valid); the server runs an authenticated LAN listener on TCP 28385 with an SSE event stream (event IDs, `Last-Event-ID` replay from 1,000 events, resync after restarts), JSON actions (16 KiB, rate-limited), stream cap 128 and 15 s heartbeat; clients relay the stream to their frontend over loopback with reconnect backoff and sync their launcher nickname (unique, 1–32 characters); presence, nickname and revoke actions; Settings → LAN mode shows the connection state; EN/DE docs include firewall rules.

## 0.7.952 – 0.7.957

### 2026-12-01

- Accept ADR-0004 (LAN party event channel: SSE plus POST, standard library only).
- Plan LAN party features (LLNG-336 to LLNG-353): add ADR-0004 (proposed) choosing Server-Sent Events plus POST over a separate authenticated LAN listener, standard library only, with WebSockets deferred until the block game measures a need; add tickets for identity, event channel, announcements and chat, food orders, tally sheet, shared files, info pages, who plays what, game vote and ready check, tournaments, network diagnostics, download overview, seat plan, statistics and awards, jukebox, quiz, and a multiplayer falling-block game; link the ADR from the EN/DE architecture pages.
- Fix Ouisync nudge review findings (LLNG-335): nudges no longer switch sync back on for paused, unshared or mismatched repositories (manual nudge reports sync disabled); an interrupted nudge restores DHT and sync unless a pause, uninstall or stop is in progress; the wait loop stops right after a nudge when cancelled, restarts escalation after blocks arrived and uses a fresh timestamp; Provider UIs shows a nudge result only for its repository and localizes the fallback error.

### 2026-11-18

- Nudge stuck Ouisync repositories (LLNG-334): when a repository still has no local block after 60 s, LLNG re-adds known peers and restarts the DHT lookup, and from the second attempt also reconnects the repository, with doubling backoff up to 15 minutes; Provider UIs → Ouisync gains a "Nudge sync" button for the selected repository.
- LAN distribution review (LLNG-333): clients join the private LAN catalog without DHT (and switch DHT off on existing private LAN replicas); an info-hash mismatch no longer pauses this device's own writable seed; the opt-in three-instance LAN integration test reads archives through the install mount again and a new real-CLI test covers LAN seeding after a provider restart; corrected the restart explanation from LLNG-329 (the CLI enables sync for loaded repositories; LLNG's store-dir reset caused the pause).
- Fix LAN repository disappearing after an Ouisync restart (LLNG-332): provider start no longer replaces Ouisync's persisted store directories (which closed library repositories), LAN publications register their seed directory, and the publication cache is cleared for each new session.
- tar.gz installs accept hard links to earlier regular files (written as copies) instead of failing with archive_member_invalid, and keep the executable bit (0755/0644, no setuid/world-write), so AppDir launchers stay runnable; documented that the archive root maps to local/ (LLNG-331).
- Provider UIs → Ouisync shows the session's peers with IP address, transport, source, state, speed, and traffic when a repository is selected, plus this device's listener addresses; peers can be added manually (IP:port, quic/ or tcp/) and removed again (LLNG-330).
- Fix Ouisync game installs (LLNG-329): a fresh repository's 0/0 blocks no longer count as 100%, so the auto-install waits for the completed download job; downloads or installs interrupted by quitting LLNG keep their state and resume after restart, because Ouisync reopens repositories paused.
- Bundle Ouisync 0.10.2 with the LLNG reused-leaf-node fix (`0.10.2+llng.1`) for Linux and Windows; ship the source patch under vendor/licenses/ouisync; rebuild the provider image from the same patched v0.10.2 tree (LLNG-328).
- Work around Ouisync 0.10.x stalled sync progress after source updates (LLNG-327): when the block counter stops changing, LLNG verifies the current snapshot by reading all files and then applies ng_provider/game updates; Provider UIs shows "content complete (verified)" instead of a stuck 98%.

## 0.7.950 – 0.7.951

### 2026-11-18

- Fix code-review findings (LLNG-326): index refreshes keep hidden games hidden; Ouisync inventory stays available offline (bounded, cached cache-server lookups); bootstrap import is atomic, rejects `.`/`..` IDs, and the UI shows its rejections; force-unmount refuses during downloads and restores the mount root; repository labeling resolves each token once; Ouisync actions never fall back to Resilio; one shared Resilio runtime-path helper; localized Ouisync diagnostics values.

## 0.7.949

### 2026-11-10

- Rename manual sync settings to Provider and add validated `bootstrap.json` provider import.

## 0.7.948

### 2026-11-10

- Show Resilio and Ouisync process IDs separately in the overall sync status card.

## 0.7.946 – 0.7.947

### 2026-11-10

- Give the launcher account write access to the full Linux `config/resilio/` directory during installation and elevated updates so Resilio can atomically replace `config.json`.
- Start Ouisync from the startup watchdog before first-run library initialization when automatic sync is enabled; defer repository and game tasks until the library path is ready.
- Explain Ouisync's block-based sync percentage; show repository database paths, add safe per-entry copy-to-disk actions, and support read-only VFS mounts with normal and forced unmount controls.

## 0.7.945

### 2026-11-09

- Add Provider UIs → Ouisync controls for live DHT, Peer Exchange, and write-access-gated cache-server settings per repository.

## 0.7.944

### 2026-11-09

- Restore launcher-user ownership and write permissions for `config/` after elevated Linux directory-swap updates, so Resilio can persist absolute runtime paths.

## 0.7.943

### 2026-11-09

- Reconcile verified local Ouisync index entries into the main game catalog so installable games appear in the start overview without legacy `game.db`.

## 0.7.939 – 0.7.942

### 2026-11-09

- Recover Resilio when its process remains alive but its local API is unreachable; add repeated API probes and watchdog-driven process restart with cooldown.
- Watch the trusted ng_provider index, update manifest, and publisher registry so catalog, update packages, and indexed media refresh after Ouisync sync completion.
- Materialize the trusted ng_provider repository into library files after its initial sync and refresh the staged files when the synced index changes.

## 0.7.936 – 0.7.938

### 2026-11-09

- Match generic Ouisync repository names to trusted extra-sync token hashes so the repository table shows the associated game ID, including `ng_provider`.
- Sort Ouisync logs by their embedded timestamps, report availability from session readiness, and automatically verify and repair the trusted ng_provider repository attachment during startup/watchdog cycles.
- Register each repository parent as an Ouisync store directory before opening/creating its database, fixing repositories left undiscovered outside the provider config directory; add diagnostics, live logs, repository metrics, a guarded ng_provider reset/reconnect, and preserve logs on transient polling failures.

## 0.7.935

### 2026-11-08

- Resolve Resilio's pid_file to the install-root data directory and create it before startup alongside storage_path.

## 0.7.934

### 2026-11-08

- Bound Ouisync shutdown waits and force-stop the supervised CLI when an active Windows repository mount blocks graceful cleanup.

## 0.7.933

### 2026-11-08

- Create Resilio's install-relative storage directory before startup and persist its resolved absolute path in the runtime config.

## 0.7.932

### 2026-11-08

- Both packaged configuration templates carry the Resilio settings.
- Fix Windows Resilio startup to pass the installed `config/resilio/config.json` path instead of a root-relative filename.
