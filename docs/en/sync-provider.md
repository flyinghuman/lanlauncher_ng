# Sync provider reference

This reference is for administrators and developers. For setup instructions written for players, see [Using LANLauncherNG](using-lanlauncher.md).

## Provider model

![Sync & providers view](../assets/screenshots/en/providers.webp)

The Ouisync console shows the game index and the repository list side by side (one third and two thirds of the width), with peers and repository contents, including the copy destination, below. The rarely needed repository settings (DHT, peer exchange, cache servers, nudge sync, mount) are at the very bottom under **More**.

![Ouisync console with the repository list](../assets/screenshots/en/providers-repositories.webp)

Settings → Provider can add a provider manually or import provider entries from a `bootstrap.json`. The importer reads the top-level `items` array, imports only entries with `is_game_provider: true`, validates their required fields, and rejects duplicate IDs without replacing existing providers. IDs that consist only of dots (`.`, `..`) are rejected because they would resolve to the library root or its parent. The import is atomic: if applying an imported provider to its sync engine fails, LLNG detaches and removes all entries from that import, so the same file can be imported again after the cause is fixed.

The Status overview lists the Resilio and Ouisync process IDs separately under the overall sync service card.

Resilio is optional and its binary is not shipped with LLNG. If the configured binary is absent, Resilio reports a blocked/unavailable state and the automatic watchdog does not retry it. If you add the binary later, Resilio can be started normally from the Provider controls or on the next launcher start. While no Resilio process of LLNG's own runs, LLNG looks at the local Resilio API port at most every ten seconds and sends no API request in between: Windows lets every attempt on a closed local port run into its timeout, which made the window's status, speed and log requests slow and delayed everything else the window sent, such as a minigame's key reports. An instance started outside LLNG is therefore noticed after up to ten seconds.

The Ouisync panel also shows the settings of the selected repository: DHT, Peer Exchange, and Use Cache Servers. DHT and Peer Exchange can be changed while repository sync is enabled. Cache-server mirroring uses Ouisync's production cache host and can be changed only when the local repository has write access; read-only repositories show the setting as unavailable. The mirror state is queried from the cache server only for writable repositories, with a short timeout, and is cached for several minutes. Offline, for example at a LAN party without Internet access, the inventory stays available and the setting is shown as unavailable instead. Changes are applied to Ouisync directly and the panel rereads their actual state.

The repository table exposes the local Ouisync database path as a hover tooltip. Repository contents can be copied to disk under the mapped game folder by choosing a relative destination directory. Read-only repositories can also be mounted beneath `<library>/<game_id>/ouisyncmount/<repository-name>`; the operating system mount remains read-only because LLNG permits this only for repositories opened with read access. If a normal unmount cannot release open handles, **Force unmount** restarts the Ouisync process, briefly interrupting synchronization for all repositories. It is refused while a game download is running, so installs are not cancelled implicitly, and it restores the previous mount root after the restart. Ouisync's progress fraction counts locally present blocks against distinct block IDs referenced by repository snapshots, rather than files. A value such as 98% therefore says some indexed blocks are not present locally; it does not identify whether those blocks are still arriving or are retained by older snapshot references. Ouisync 0.10.x has a known accounting defect after updates to an existing repository: unchanged blocks reused by the new snapshot can stay flagged as missing even though they are stored locally, so the counter stalls (for example at 98%) and older snapshots are kept as fallbacks. When the counter stops changing for 60 seconds, LLNG therefore reads every file of the current snapshot. If all reads succeed, the sync counts as complete, the update is applied, and Sync & providers shows **content complete (verified)**. If data is genuinely missing, LLNG keeps waiting and checks again with a growing interval (up to 15 minutes). A fresh replica reports 0/0 blocks until the first snapshot index arrives; LLNG shows this as 0%, not as complete. A game is installed only after its download job has received the complete snapshot, not when the block counter alone looks finished. A repository can come back paused after a restart, for example when Ouisync reopened it after its store directory was replaced. A game download or installation interrupted by quitting LLNG therefore keeps its download state and resumes automatically after the next start; failed resume attempts are retried with a growing interval (up to 15 minutes). Pausing a download yourself, or uninstalling the game, ends this. A pause is recorded first: if the repository is busy, it finishes in the background and the download does not start again.

If a repository still has no local block 60 seconds after its download started, LLNG nudges it automatically: it re-adds the known peers (LAN server, paired peers, manually added peers) and restarts the DHT lookup for repositories that use DHT. From the second attempt on, it also reconnects the repository (sync off and on again), which rebuilds its peer connections and pending requests. Attempts repeat with a doubling interval of up to 15 minutes until blocks arrive and are logged as `ouisync_repository_nudged`. Ouisync has no command to request missing data again, so these steps cannot fix every stall; restarting Ouisync remains the last resort. One stall needs more: if a part of the file index never arrives, Ouisync requests no block at all. When a download has no block and its index has not grown for 10 minutes, LLNG therefore deletes this read-only copy and creates it again, at most twice per download run (the second time after 20 minutes; a restart of the download counts anew), logged as `ouisync_repository_recreated`. Nothing is lost, because the copy held no data. **Nudge sync** in the repository settings runs all steps immediately for the selected repository. It interrupts only that repository for a moment. Repositories whose sync is switched off (paused downloads, unshared LAN games, info-hash mismatches) are never nudged; the button reports that sync is disabled instead. If a nudge is interrupted, LLNG switches DHT and sync back on, except when a pause, uninstall or stop is in progress.

Selecting a repository also shows the **Peers** card: every peer known to Ouisync with its address and transport (QUIC or TCP), how it was found (added manually, connected to this device, local discovery, DHT, or Peer Exchange), its connection state, current download/upload speed, and bytes received/sent. Ouisync 0.10.x reports peers for the whole session, not per repository, so the list is the same for every repository. If peers are not found automatically, for example in an isolated network, add one manually as `IP:port` (QUIC is assumed) or `quic/IP:port` / `tcp/IP:port`. Only literal IPv4 or bracketed IPv6 addresses are accepted, no host names. Ouisync keeps manually added peers across restarts; they can be removed again in the list. The card also shows this device's listener addresses; on another device, enter this device's LAN IP address with that port. LAN pairing adds its own peers automatically and adds them again after removal.

When automatic sync is enabled, LLNG starts the Ouisync process during first-run setup even before the library path is saved. It waits to attach/materialize repositories or run game tasks until the library path is ready. Resilio remains gated on a configured library path.

Validated local-index entries assigned to Ouisync are reconciled into the main catalog. Installable titles such as 0 A.D. therefore appear in the start overview with their missing/download state even when the legacy `game.db` is disabled.

LLNG uses the bundled Ouisync CLI as the default provider for the global OpenSourceGameIndex catalog. LLNG supervises it as a child process and controls it through Ouisync's bundled asynchronous Python session client over its authenticated local socket. Provider status and traffic are shown in the header and the Sync & providers tab. LLNG verifies v2 index signatures against a root-signed `trusted-publishers.json`, persists registry sequence/digest state locally, rejects rollback, and does not expose Ouisync read tokens in ordinary catalog payloads. Builds without a provisioned catalog-root key fail closed for v2 catalogs. Each game has a separate Ouisync repository; its owner may keep that repository on a different machine from the central `ng_provider` repository. The signed index carries only the game's read-only capability and expected repository hash. The central provider repository distributes the signed index, trust registry, update files, and catalog media; it does not need mirrored per-game repositories or a `game.db` for removals. LLNG materializes selected game repositories under `<library>/<game_id>/.ouisync/<game_id>` by default; an optional repository storage root can place them on another disk. Changing the root applies to new repositories; existing repositories are reused from their previous root and are not moved automatically. LLNG mounts a selected repository only for install/update, extracts the archive directly from that mount into writable `local/`, copies metadata, media, and launch files needed after unmount, and then unmounts. Users can remove repository data later while retaining the extracted game. Private LAN shares also get one repository per selected game folder, including local-only folders that are not in the global database. LLNG copies shareable files from the game folder through a temporary writable mount, excludes `local/`, and flattens `.ouisync` content into the repository root; `.ouisync` wins on duplicate relative paths. It issues a read-only key and publishes it with the game entry in the local LAN catalog. Linux uses FUSE. Windows includes the VFS-enabled CLI and Dokan runtime; setup offers the signed Dokan kernel driver as a checked-by-default component that requires administrator approval and remains installed after temporary mounts end. See [ADR-0003](../shared/adr/ADR-0003.md); physical Windows mount/install verification remains open.

The **Ouisync** tab in Sync & providers is LLNG's native repository view. It distinguishes a running process from an available session and imported repositories. The table reports Ouisync's local/total block counts, transfer rates, and active/known peer counts from the Ouisync session. The block counts are not byte sizes; peer counts are session-wide, not per-repository, and the current session API does not report remote byte size. Generic Ouisync names are matched against trusted extra-sync tokens so built-in repositories display their game ID, such as `ng_provider`. **Available** reflects whether the Ouisync session is running; Ouisync has no Web UI URL, so URL presence is not a useful availability check for it. LLNG registers each repository parent as an Ouisync store directory before creating or reopening it. This is needed for the daemon to rediscover repositories stored under game/library folders after startup, including LAN seeds and the LAN catalog. On start, LLNG keeps the store directories Ouisync already persisted and only adds its own; replacing the list would make Ouisync close repositories in the dropped folders, so LAN seeds or installed games would stop being shared after a restart. At startup and during watchdog checks, LLNG verifies that the trusted `ng_provider` repository is attached by comparing its token's repository hash with the active session. If it is missing, LLNG retries attachment with a bounded backoff. The diagnostic actions inspect provider startup, the trusted `ng_provider` bootstrap capability, and whether its repository hash is attached. **Reset and reconnect ng_provider** closes its repository, deletes the local `<library>/ng_provider` cache, and reattaches it using the integrated trusted bootstrap token; it does not alter the remote repository. Ouisync actions never fall back to Resilio: without a running Ouisync provider they report `sync_provider_unavailable`. Each action opens a live log dialog. A failed automatic seed initialization is also written to the application log. The panel reads the local index and Ouisync session and does not fetch catalog data from the Internet or expose repository tokens. Resilio remains an optional compatibility provider.

After the `ng_provider` repository is attached, the watchdog waits for its complete Ouisync snapshot and copies repository files into ordinary files under `<library>/ng_provider`, including update packages, images, and videos. The Ouisync database remains under `.ouisync`. Every minute LLNG compares the synced `update/index.json`, `update/update-manifest.json`, and `update/trusted-publishers.json` with the materialized copies; a changed marker triggers a staged update of the provider files and removes stale files recorded by LLNG. Image and video revisions are published with a new signed index revision. Unchanged trees are not copied again.

Resilio remains available for existing catalog entries that explicitly select it. Ouisync is the default for the public OpenSourceGameIndex and the private LAN workflow. LLNG owns LAN discovery, pairing, and share selection; it does not require an Internet connection.

LLNG **Launcher mode** controls its private LAN workflow:

- **Client** receives the shared LAN catalog and downloads game folders when requested.
- **Server** includes the client behavior and can publish selected library folders and server settings.

The Ouisync CLI and Python `ouisync.session` binding are bundled with LLNG. Resilio binaries and license material are locally supplied and are not included in the source repository.

The installed `config/bootstrap.json` seeds the built-in `ng_provider` entry. Installers can also carry an optional installer-side `bootstrap.json`, stored as `config/optional-bootstrap.json`; LLNG seeds entries from both files. The local publisher file `ng_provider/bootstrap.json` is excluded from version control and copied beside the installer only when present, so legacy entries such as `eti_launcher` can be included for a specific distribution without shipping them by default. When an entry previously seeded from an optional file is no longer present in either bootstrap, LLNG removes that seeded row on startup; manually added entries are retained.

## Set up the LAN server

The server and clients need separate LLNG installations, a reachable shared network, and a configured library. The server should have the game files it offers. Save **Server** mode before configuring shares.

In Settings, share only the game folders intended for the event. Folders already owned by a distribution provider are excluded, including OpenSourceGameIndex, Resilio, Ouisync, and other non-local provider entries. A local catalog entry can be shared when its `<library>/<game_id>` folder exists. OpenSourceGameIndex folders stay excluded while a removed game is still installed. Each shareable folder needs a unique game ID and title in `metadata.json`; the server editor creates or updates this file. Cover paths must point to local files inside the catalog. LLNG checks IDs against its local database, the LAN index, and available official provider databases before accepting a new entry.

LLNG writes the catalog to `<library>/locallansync/.ouisync/index.json` using the Open Source Game Index structure. Ouisync serves this catalog continuously. Each shared game's shareable game-folder files are copied through a temporary writable mount into a separate per-game repository, stored under `<repository_root>/<game_id>/.ouisync/lan-repository` (or the library root when no separate path is configured). Files from `.ouisync` are flattened into the repository root. The repository excludes `local/`, its own database, and LLNG staging files. A client downloads the catalog during pairing and syncs each game repository only when requested. Installation temporarily mounts the repository, extracts the archive into writable `local/`, copies required files to the game folder, and unmounts it. Removing a share withdraws it from the catalog and pauses its server-side Ouisync seed.

Server game availability and event links are stored in `<library>/locallansync/settings.json`. The file is written atomically to avoid exposing partial JSON. Clients retain their last valid copy if an update is incomplete or invalid. Until a valid LLNG server snapshot arrives, the existing `launcher.ini` integration remains the fallback. Disabling a game hides it from clients except where it is already installed.

## Pair clients

The server advertises itself on the local IPv4 network using UDP port `28384`. Discovery can be broadcast or sent to a known IPv4 address. Discovery only identifies a server; it does not enroll a device. Pairing verifies an explicit four-digit code and returns an authenticated, read-only Ouisync catalog token, repository hash, and peer listener addresses. The client stores this capability locally and uses it to download `locallansync`.

This pairing flow is exclusively for private LAN Server sessions that share custom/event games. It is not used for global OpenSourceGameIndex distribution: clients obtain read-only repository tokens from the signed index and do not require an online owner or owner-side device approval. Private LAN game repositories disable global DHT discovery and use local discovery, peer exchange, and paired peer addresses.

The pairing response HMAC covers the canonical capability payload, both device identities, and the request nonce. The client also includes its Ouisync listener ports in the authenticated request. The server binds those ports to the observed client IPv4, persists the paired-client endpoint roster, and returns known peer endpoints to subsequently paired clients. Each client adds the owner's and paired peers' endpoints to Ouisync, so a client that already paired can continue downloading from another paired client after the owner stops. The roster is stored with the pairing state and survives owner restarts. The opt-in three-instance integration test verifies pairing, owner-to-client transfer, and client-to-client transfer after the owner stops. It has been exercised through the host's LAN IPv4; separate physical machines should still be checked before release.

Pairing itself is a single UDP exchange of the code. LLNG also uses it to hand over the LAN catalog, which lives in Ouisync: the client sends its Ouisync addresses (optional; pairing works without them), the server publishes its catalog and returns the read key, and afterwards the client adds the server as Ouisync peer and starts the catalog sync. That last step runs in the background, so the settings page reports the result right away; it gives up after 30 seconds instead of waiting forever. The client logs `lan_pair_start`, `lan_pair_ok` or `lan_pair_no_reply`, and `lan_pair_catalog_sync_started`; the server logs `lan_pair_request` with the time its Ouisync publishing took (the client waits at most five seconds for the answer).

The code is reusable by multiple clients, persists across launcher restarts, and expires after three days. Renewing it invalidates the previous code immediately. Five distinct failed proofs temporarily block pairing for one minute. A short numeric code is suitable for a trusted LAN event, not for protecting against an observer who can capture and brute-force LAN traffic. The LLNG control API remains loopback-only; it is not exposed for discovery or remote administration.



## LAN party connection

![LAN party dock with lobby, game vote and chat](../assets/screenshots/en/party-dock.webp)

The LAN party connection is the base for the planned party features, such as chat, food orders and the shared file storage (see [ADR-0004](../shared/adr/ADR-0004.md)). It is off by default. To turn it on, set `"lan_party": true` in `config/feature-flags.json` or set the environment variable `LLNG_FF_LAN_PARTY=1`. Do this on the server and on every client.

- **Server:** In server mode, LLNG listens on TCP port `28385` on all IPv4 interfaces. Allow incoming TCP `28385` in the firewall of the server machine; see [Firewall ports](#firewall-ports). Clients need no inbound rule for the party connection; only a client that hosts minigames listens on this port (see [Games on the players' computers](#games-on-the-players-computers)).
- **Pairing:** While the listener runs, each pairing reply also contains an access token for that client. Clients that paired before the feature was turned on must pair again once. The server keeps only SHA-256 hashes of the tokens, in `lan/party-clients.json`. The three newest tokens of each client stay valid, because a UDP retry can deliver an older reply. The client stores its token in `lan/party-access.json`.
- **Nickname:** The client's party nickname is its launcher nickname. Nicknames have 1 to 32 visible characters and are unique, ignoring case. The server's nickname is reserved. If a nickname is taken, the status line shows this and the client stays connected under a default name such as `Player-ABCD`.
- **Status:** **Settings → LAN mode** shows the connection state: hosting with the number of online participants, connected as a nickname, connecting, not paired, or access revoked.
- **Reconnects:** Clients reconnect on their own, waiting 1 s at first and doubling up to 30 s. They receive the events they missed from the last 1,000. After a server restart, or after a longer outage, they get a `party.resync` event and reload the current state instead.
- **Limits:** Requests may be at most 16 KiB, with about 20 actions per second per client (bursts up to 40). The server allows up to 128 open event streams and sends a heartbeat every 15 s.

### LAN party admin

A global admin password lets a client help run the LAN party. There is no default password: until the server sets one under **Settings → LAN mode → LAN party** (6 to 64 characters), only the server machine has these rights.

A client enters the password under **Settings → LAN mode → More → LAN party admin**. The device keeps the rights, also across restarts, until you log out there, the server changes or removes the password, or the server revokes the device. The lobby marks these participants with **Admin**.

The admin password is separate from the food admin password (default `lanfood`, entered under **Food admin** in the Food tab); each one is set and entered on its own. A device that logged in as admin can also run the food order and drinks tally, as listed below.

Admin rights include:

- delete chat messages, mute and unmute participants, and post announcements;
- end or cancel any game vote and ready check;
- all food order and drinks tally administration;
- create, edit, reorder and delete [info pages](#info-pages);
- set up and run [tournaments](#tournaments), add guests and enter results;
- build and edit the [schedule](#schedule), including delays;
- delete any shared file and change the total space and largest file size of the [shared files](#shared-files);
- block and unblock devices.

Admins find the file limits and the device list under **Settings → LAN mode → More → LAN party admin**; the server machine has the device list in the same place. A blocked device is cut off from the whole LAN party at once and loses its admin rights. Pairing again does not lift the block; **Unblock** restores access within a minute without pairing. Blocking affects the LAN party only, not game synchronisation the device already has access to.

Only the server machine can change the passwords and set the shared file folder. Admins cannot mute or block the server or each other. After 5 wrong attempts a device is locked for 5 minutes. The server stores only a salted hash, but like the rest of the party connection the password crosses the LAN unencrypted, so do not reuse an important password.


While the party connection is active, a **LAN party** panel appears in the bottom-right corner on every tab. Click its title bar to expand or collapse it; LLNG remembers the choice. The collapsed bar shows how many participants are online and how many chat messages are unread.

- **Lobby:** lists everyone who is online right now. The server is marked **Server**, and your own entry is outlined.
- **Chat:** press Enter to send and Shift+Enter for a new line. Messages have up to 500 characters and 10 lines. Each participant can send about one message per second, with short bursts of up to five. The server keeps the last 200 messages in `lan/party-chat.json`, so they survive a restart and appear for anyone who joins later.
- **Announcements:** on the server, the panel has an extra form. An announcement (up to 300 characters, **Info** or **Important**) appears as a popup on every connected launcher, whatever tab is open. The last 20 announcements are kept.
- **Moderation (server only):** **×** next to a message deletes it for everyone. **Mute** in the lobby stops a participant from chatting until **Unmute**; mutes survive a server restart.

### Who plays what

Every five seconds, LLNG checks whether a process runs from a game folder in the library: on Linux by the program file, the working directory and Wine paths (`Z:\...`), on Windows by the program file. Sync data in `.ouisync` and `ouisyncmount` does not count. If several games run, the game LLNG started last wins. The lobby then shows "plays OpenTTD since 20:31" next to that participant, and the entry disappears when the game ends or the participant goes offline.

- **Opt out:** clear **Show what I am playing** below the lobby. The setting is stored per device in `lan/party-prefs.json`.
- **Play too:** starts the same game from your own library. If its metadata defines `game_start.join_args`, LLNG passes the other player's address as seen by the server; for the server itself, clients use the paired server address. Otherwise the game only starts, and you join from its own menu. The game must be installed on your device.
- Games started outside LLNG are also detected if they run from the library folder.

### Game vote and ready check

The **Next game** section of the panel decides what to play next.

- **Vote:** anyone can start one. Click **Start a vote**, add 2 to 8 games from the catalog, choose a duration of 1, 2 or 5 minutes, and click **Start vote**. The panel opens for everyone. Each participant has one vote and can change it until the vote ends; everyone sees the counts and who voted for what. The vote ends when the time is up or when its creator or the server clicks **End vote**. On a tie, the game added first wins. Only one vote runs at a time.
- **Ready check:** after a vote, anyone can click **Start ready check** for the winner. Everyone online at that moment takes part, and the panel opens for them. Each launcher reports right away whether the game is installed, needs an update or is missing, and each participant clicks **I'm ready** or **Not ready**. The check completes when everyone still online is ready, and expires after three minutes. Its creator or the server can cancel it.
- Votes and ready checks live in the server's memory; they end when the server restarts.

### Food order

![Food order with own order and drinks tally](../assets/screenshots/en/party-food.webp)

While the party connection is active, launchers show a **Food & drinks** tab.

- **Ordering:** while ordering is open, everyone enters items: name (prefilled with the launcher nickname and changeable, so you can order for a neighbour without a working PC), number on the flyer, quantity (1–20), size, wishes such as "garlic, no pineapple", and the price per item (for example `8,50`). You can add several entries and edit or delete your own entries until ordering closes. The list below the form shows your entries and your total including fees. Players only see their own entries.
- **Food admin:** any launcher, including clients, can log in under **Food admin** with the food admin password. The default is `lanfood`; change it on the server under **Settings → LAN server settings → LAN party**, which also logs out every food admin. After five wrong passwords, a device must wait five minutes. The server machine is always a food admin.
- **Food admins can:**
  - upload flyer images (PNG, JPEG or WebP, up to 8 MB, at most 20), change their order, rotate them, crop them by dragging a rectangle, and delete them;
  - open and close ordering (everyone gets a popup);
  - show a notice to everyone, optionally with a fee per entry, for example "2 € delivery fee per entry"; it appears as a popup and stays at the top of the Food tab, and all totals include the fee;
  - see all orders, mark entries or a whole person as paid, edit or delete any entry (also after ordering closed), read a merged list for the phone call, and see the grand total and the amount already paid;
  - reset everything (orders, notice, fee, status), optionally including the flyers.
- Orders, flyers and the password hash are stored on the server in `lan/party-food.json` and `lan/party-food-flyers/`. Prices are shown in euros.

### Drinks and cash tally

The **Drinks & tab** section of the same tab works like a tally sheet at the bar. Food admins also manage it.

- **Tallying:** enter the name (prefilled with the launcher nickname, changeable to tally for someone else) and click an item to add one at its current price. You can undo your own tallies for 10 minutes. Below, you see your accounts with consumed, paid and open amounts, and your latest tallies. Players only see their own tallies and the payments for those names.
- **Food admins can:** add items with prices, rename them, change prices (tallies already booked keep their price), deactivate or delete items; see every account; book payments per name (negative amounts record refunds or corrections) and delete them; delete any tally; export everything as CSV; and reset the tally, optionally including the items.
- **CSV export:** one line per tally and per payment, followed by the balance per name. German launchers write `;` as separator and decimal commas, so spreadsheet apps open the file directly. Cells that would start a spreadsheet formula get a leading `'`.
- Data is stored on the server in `lan/party-tally.json`.

**Security:** The food admin password travels as plain HTTP over the LAN, like all party traffic. Change the default before the event if attendees should not be food admins.

**Security:** The pairing reply travels over UDP without encryption, like the Ouisync catalog key. Party traffic is plain HTTP without encryption. Between launchers it is masked so that virus scanners and proxies that inspect HTTP do not recognise it and leave it alone (they tend to hold back event streams or answer from a cache); masking is not encryption and hides nothing from someone who reads along on purpose. Anyone who can read LAN traffic or knows the pairing code can join. Use this only on a trusted event network. The server can revoke a client with the `identity.revoke` action; the client's open stream ends at the next event or heartbeat.

### Shared files

![Shared files with a folder and an uploaded file](../assets/screenshots/en/party-files.webp)

While the LAN party connection is active, the **Files** tab shows a file storage kept on the server. Every participant sees all uploads together with the name of the uploader.

- Upload by dropping files on the drop zone or by clicking it. Files are sent one after another with a progress bar and can be cancelled. Folders of your computer cannot be dropped; pack them into an archive.
- **Folders:** anyone creates folders (up to 200, five levels deep). Uploads go into the folder that is open. Move selected files with **Move to**; participants move their own files, admins any file. A folder is renamed or deleted by its creator or an admin, and only empty folders can be deleted. Folders exist only in the list; the files on the server's disk do not move.
- **Search** filters as you type, across all folders; every word must occur in the name. Each hit shows its folder. Filtering by uploader (with file count and size per person) also covers all folders. **Select all** selects only the listed files, so all files of one person can be deleted in one step.
- **Preview:** clicking a `.txt`, `.nfo`, `.info` or `.csv` file or an image (PNG, JPEG, GIF, WebP, BMP) shows it on the right. Text is limited to the first 256 KB, tables to 200 rows and 30 columns, images to 25 MB. `.nfo` and `.info` files that are not UTF-8 are read with the DOS code page 437.
- **Download** saves the file in the browser's download folder. Programs and scripts are marked and need a confirmation first. LLNG does not scan files for malware.
- Participants delete their own files. The server machine deletes any file. Select several files, or **Select all**, and use **Delete selected**. Clients with the [LAN party admin password](#lan-party-admin) can delete any file too; the food admin password does not grant any rights here.
- Under **Settings → LAN mode → LAN party** the server sets the storage folder (a full path), the total space (default 20 GB) and the largest single file (default 4 GB). The default folder is `lan/party-files` next to the database. After changing the folder, older files stay in their previous folder and remain available.
- The server keeps 512 MB of the drive free, accepts at most 1,000 files and 16 simultaneous transfers. Files are stored under random names with the extension `.bin`; the original names are listed in `lan/party-files.json`.

Transfers use the LAN party port (TCP 28385), so no further firewall rule is needed. Like the rest of the party connection they are authenticated but not encrypted.

### Info pages

![Info page edited by an admin](../assets/screenshots/en/party-info.webp)

The **Info** tab shows pages for everyone at the party, for example Wi-Fi access, rules, the schedule, contacts and server addresses. The server machine and [admins](#lan-party-admin) edit them; everyone else reads. Changes appear at once, and the tab shows a dot until you have looked at them.

Pages use a small Markdown subset: headings (`#` to `####`), `**bold**`, `*italic*`, `` `code` `` and fenced code blocks, bulleted and numbered lists (one level), tables, quotes (`>`), a horizontal line (`---`) and links (`[text](https://…)` or a bare `http`/`https` address). Line breaks are kept. HTML is shown as text, other link types stay plain text, and images are not displayed. Links open in a new window.

There are at most 30 pages of 20,000 characters each. If two admins edit the same page, the second save is refused so that nothing is overwritten unnoticed. The server stores the pages in `lan/party-pages.json`.

### Tournaments

![Running single elimination bracket with standings](../assets/screenshots/en/party-tournament.webp)

The **Tournaments** tab runs competitions. The server machine and [admins](#lan-party-admin) create a tournament with a name, an optional game, the number of players per team and one of three modes: single elimination, double elimination (with a second grand final if the player from the losers bracket wins the first) or round robin (3 points for a win, 1 for a draw; then score difference).

1. **Sign-up:** everyone joins with one click; with teams, by typing a new or existing team name. Admins also enter guests without a launcher, alone or into a team, and remove entrants.
2. **Draw and start:** the order is drawn at random. Byes are placed automatically. At least 2 entrants are needed (3 for double elimination), at most 32 (16 for round robin).
3. **Results:** only admins enter them. The tab shows participants how many of their matches are due.
4. **Corrections:** admins edit or delete a result at any time, also after the end. If someone else advances because of it and later results build on that match, they are deleted after a confirmation.

Bracket and standings update live for everyone. Finished tournaments stay as history; the server keeps up to 30 tournaments in `lan/party-tournaments.json` and drops the oldest finished one for a new one.

### Network diagnostics

![Network tab with devices and the connection test](../assets/screenshots/en/party-diagnostics.webp)

The **Network** tab helps to find connection problems.

- **Check this device** measures the latency to the server and reads the local address and packet size (MTU). Admins can run **Check all devices** and see everyone's values, with hints for devices that share an address or use a reduced MTU.
- **Connection test:** measures latency and throughput between two online devices (about 2 seconds per direction, one test at a time). Everyone can test from the own device; admins can choose both ends. Results are kept until the server restarts, at most 50; players only see tests they take part in.

For a test, the receiving client listens on TCP `28385` for a few seconds and only accepts the announced peer with a one-time code. The installers already open this port; the server machine never needs to, because it always connects. A client that hosts a minigame at that moment already listens on this port itself; then its game listener answers the test (before, the test ended with "The other device could not open the test port"). Both devices need this launcher version for that.

#### Client debugging

![Network tab on the server with client debugging switched on](../assets/screenshots/en/party-client-debugging.webp)

A problem that shows on one machine only, such as late chat messages or a minigame that lags, cannot be found in the server's own log. The server and LAN admins can switch on **Client debugging** in the Network tab. Every connected launcher then collects extended log lines about its party connection and sends them to the server every few seconds:

- `action`: each action of the window, where it went (`server` or `game_host`) and how long the launcher waited; frequent game reports only when they took more than 100 ms.
- `probe_answer` and `probe_event`: every five seconds the launcher asks the server and measures the answer and the same question coming back as an event over its stream. A late or lost `probe_event` with a fast `probe_answer` points at the event stream; both slow point at the network.
- `state`: stream state, whether plain HTTP is used instead of the masked connection, hosting state, open windows.
- `log`: the launcher's own party log lines (stream ended, action could not be sent).
- `window`: what the launcher's window measures: how long its requests took including the wait in the browser, how late its timers ran, repeated requests it skipped, and its own probe to the launcher.

The server writes one file per device to `lan/party-debug/` in its data folder (`<device>-<name>.log`, at most 8 MB each); the Network tab on the server shows the folder and the files. Lines name actions, never their contents: no chat text and no passwords. Every client shows a note in its Network tab while debugging is on. The switch is off after a server restart; switch it off after the test.

### Who has what

![Who has what overview](../assets/screenshots/en/party-downloads.webp)

The **Who has what** tab shows for every game which online devices have it installed, need an update or are still downloading it (with progress). Devices report this about every 15 seconds; **Only games everyone has** helps to pick the next game. The switch that hides your running game in the lobby also hides your library: the device is then listed without information. The same reports feed the **shared in the party** figure in the sidebar widget: each game's catalog size times the number of devices holding a complete copy (installed or waiting for an update); devices that hide their library are not counted.

### Jukebox

![Jukebox with the current song and the voted queue](../assets/screenshots/en/party-jukebox.webp)

In the **Jukebox** tab everyone requests songs, either an audio file from the file storage (`mp3`, `ogg`, `opus`, `m4a`, `aac`, `flac`, `wav`) or just a title, and votes. The song with the most votes plays next; a second click takes a vote back. Each player can have 5 open requests.

The music comes out of the server machine: press **Play on this device** there. The server's launcher window plays the files and has to stay open. Admins (also from their own computer) skip, pause and set the volume. A request without a file is only shown; play it yourself and press **Next song**. The queue is emptied when the server restarts.

### Minigames

![Rowstorm minigame before a round](../assets/screenshots/en/party-minigames.webp)

The **Minigames** tab holds the built-in multiplayer games. While someone plays, the party lobby shows it ("plays Rowstorm since …"), unless that player has switched off sharing what they play. Each game shows its playing field as soon as you open it: the empty arena, court or ridge before a round, and in the lobby what the host has set up.

![Glowtrail opened without a round: the empty arena](../assets/screenshots/en/party-glowtrail-idle.webp)

#### Game lists

![Game list of Skidfire with the own race and another player's race](../assets/screenshots/en/party-minigame-rooms.webp)

Every minigame can run several games at the same time. The tab of each minigame shows a small number while games of it are open or running (finished ones do not count), and the **Minigames** entry in the navigation shows their sum, so you see where something is going on without opening every game. Above each game, **Open games** lists them, for example "Pixelfox's game · waiting for players · 3/8 players", with your own games first, then the ones still waiting for players. **Show** puts a game into the panel below; there you join it with the game's own button (Join, Sit down) or just watch. Opening a game makes you its host: you set it up and start it, as before. Each player hosts at most one open game per minigame (per card game); opening again shows that game. A game leaves the list when its last player has left, or 15 minutes after it finished. At most 16 games of one minigame can be open at once. If your window shows no game while one of your own games is open (for example after a reload), it shows that one.

#### Games on the players' computers

A client runs the games it opens itself, and the other players connect to that computer directly; the party server only lists the game, hands out access and stays the fallback ([ADR-0005](../shared/adr/ADR-0005.md)). This spreads the load of many parallel real-time games over the hosts' computers and saves a hop for the players. The list says where a game runs ("runs on Pixelfox's computer"); playing works the same either way.

- **Setting:** **Host my minigames on this computer** in the lobby (on by default, clients only). Off: your games run on the server as before. Turning it off ends the games running on your computer. The line below the switch shows whether your games run on your computer and how many hosts you reach directly or through the server.
- **Port:** while you host a game, LLNG listens on TCP `28385`, only for game actions and the game stream. The installers already open this port; portable or self-built installs need the rule from [Firewall ports](#firewall-ports). The listener closes again one minute after your last game ended. While it is open, a network test that wants this computer as the receiving side cannot start.
- **Check:** before a game opens on your computer, the server connects to it and checks that it really is your LLNG. If that fails (blocked port, other subnet), the game opens on the server and the line below the switch says so.
- **Access:** every player gets a ticket from the server, valid for ten minutes and renewed in the background; your computer accepts only these tickets. It needs no pairing with the other players.
- **Fallback:** if a player cannot reach your computer directly, their actions and your game's updates go through the server. Nobody has to do anything; the player only has one hop more.
- **Leaving:** if you close LLNG or go offline, your games end like a game everyone has left. Players who go offline are reported to your computer by the server; the games give their seats to bots as usual. Tournament entries and the "playing" note in the lobby go through the server as before.

#### Pause, stop, reset and sound

![Glowtrail heat paused, with the control bar for pause, stop, reset and sound](../assets/screenshots/en/party-minigame-paused.webp)

Every game has the same control bar above the playing field:

- **Pause** / **Resume** (key **P**) holds the game for everyone. Every player in the round can pause; the status line says who did. After resuming, the game waits 1.5 seconds before it carries on, so nobody is caught off guard. Countdowns and the serve hold continue where they stopped. Nobody drops out of a paused Rowstorm round: a player whose connection breaks during the pause gets the usual ten seconds only once the round runs again.
- **Stop** ends the running game for everyone. A stopped game has no winner, adds no win and cannot be entered into a tournament; at the card tables the deal scores nothing and the next deal can follow.
- **Reset** starts the game again from the beginning with the same players: a new heat or match, fresh fields or a fresh first deal, and the win count or score sheet starts at zero.
- **Sound on** / **Sound off** (key **M**) switches the game sounds for all minigames in this window. The setting is remembered. Sounds are short synthesized tones and play only for the game that is in view.

Stop and reset ask before they act. Only whoever opened the round, a party manager or the server can stop or reset. When practising Rowstorm alone, pause, stop and reset only affect your own window and do not ask.

#### Rowstorm

Pieces of four blocks fall into a field of 12 × 22; complete rows disappear. **Practise alone** needs no opponent. A round has 2 to 10 players: one opens it, others join, the opener or an admin starts. Everyone gets the same pieces, and the last one standing wins.

![Rowstorm round against four bots, with the nine other fields and the tab badges](../assets/screenshots/en/party-rowstorm-bots.webp)

The nine other fields are always shown next to your own, five per row, each with the key of its place. In the lobby the opener or an admin fills free places with **Add bot** (the ✕ on a bot's field removes it again), so one person can play a round too. Bots place their pieces by themselves, get faster with every level, send and receive rows and use special blocks; they make a mistake now and then, so they can be beaten. When no person is left in a round, it ends at once and the remaining bots are ranked by score. A round with a bot cannot be entered into a tournament.

| Key | Effect |
|---|---|
| ← → | move |
| ↑ or X / Z or Y | turn clockwise / counter-clockwise |
| ↓ / Space | one row down / drop |
| C or Shift | hold the piece |
| 1 – 9, 0 | use the current special block on the player with that number (your own too); 0 is the tenth place |
| D | discard the current special block |

Clicking a field uses the special on that player. **Size** scales the picture, **Show landing place** outlines where the piece will end up. The party chat is at the bottom (Enter sends, Escape returns to the game).

Clearing 2, 3 or 4 rows at once sends 1, 2 or 4 garbage rows to every opponent. For every cleared row one block of your field turns into a special block; clear its row to put it into your inventory (up to 18, used in order).

| Special | Effect on the target |
|---|---|
| Add Line | a garbage row at the bottom |
| Clear Specials | special blocks become ordinary |
| Clear Line | the bottom row disappears |
| Gravity | all blocks fall; full rows disappear |
| Left Gravity | all blocks slide left |
| Nuke | the field is emptied |
| Block Bomb | bomb blocks blow up their surroundings and scatter them higher up |
| Piece Change | the falling piece becomes another one |
| Quake | rows shift sideways |
| Random Clear | ten random blocks disappear |
| Switch Fields | the two players exchange fields; the top six rows are cleared |
| Zebra | every second column disappears |

A short disconnect is forgiven; after 10 seconds the player is out. For a duel, an admin can press **Enter into tournament**: the result goes into the waiting match of the two in a single-player [tournament](#tournaments) whose game is named `Rowstorm`. The status line shows the delay with which opponents see your moves.

#### Glowtrail

![Glowtrail heat with bots in the chase camera](../assets/screenshots/en/party-glowtrail.webp)

![Glowtrail heat from the top-down camera](../assets/screenshots/en/party-glowtrail-top.webp)

Light cycles in 3D for 2 to 8 riders. Every bike drags a wall of light behind it; whoever drives into the arena wall, into a trail or head-on into another bike is out, and the last one riding wins the heat. Bikes that crash in the same tick share the place. The wall is 120 cells long (about ten seconds of riding): its old end fades away behind the bike and stops being an obstacle, and the wall of a crashed bike dissolves quickly. The chase camera follows a new heading with a soft swing instead of snapping.

One player opens a round, others join, and the opener (or an admin) can fill free seats with **bots** and start. After a three-second countdown the server moves every bike one cell per tick (12 per second) and sends the moves to all; the launcher only draws them, so nobody can cheat by sending positions. The arena grows with the number of riders. **Rematch** starts the next heat with the same riders and keeps the wins. Whoever opened the round can leave it and watch the bots.

| Key | Effect |
|---|---|
| ← → or A / D | turn left / right (as seen from the bike) |
| Space, ↑ or W | boost: two cells per tick for 1.5 seconds, then 6 seconds to recharge |
| V | camera: chase, overview or top-down (straight down on the whole arena, north up) |
| F | follow the next rider while watching |

The arena takes the height the window has left below it, so a large window shows a large arena instead of a flat strip. On touch screens buttons for left, boost and right appear under the arena. The view uses WebGL; without it the launcher shows a flat top view. For a duel of two people an admin can press **Enter into tournament**, as with Rowstorm, for a tournament whose game is named `Glowtrail`.

#### Pulseball

![Pulseball, two against two, at the serve](../assets/screenshots/en/party-pulseball.webp)

Volleyball with glowing domes for two teams of one or two players. Keep the ball off the floor on your side and send it over the net; a team may touch it at most three times in a row. Every rally scores (rally point). The first team with 11 points and a lead of two wins, at 15 points at the latest. The team that scored serves next, in turn within the team; the ball hovers above the server until someone touches it, and drops on its own after two seconds. The domes are made of jelly: they stretch while rising, squash when they land and lean into their movement.

One player opens a match, others join (the launcher fills the smaller team), and **Switch team** moves you across while there is room. The opener (or an admin) can add **bots** and start. A player who leaves or goes offline mid-match is replaced by a bot until the match is over. **Rematch** keeps the teams and counts the wins.

| Key | Effect |
|---|---|
| ← → or A / D | move left / right |
| ↑, W or space | jump |

On touch screens buttons for left, jump and right appear under the court. The server simulates the match at 60 steps per second and sends a snapshot 30 times a second on the game channel; the launcher only sends which keys are held, each report with a running number so that a report that was overtaken on the way cannot undo a newer one. Your own dome moves at once on your screen (the launcher predicts it with the same physics as the server and corrects it softly), and the ball and the other domes are carried forward to the present between snapshots. For a duel of two people an admin can press **Enter into tournament** for a tournament whose game is named `Pulseball`.

#### Skidfire

![Skidfire race with bots, camera on the leader](../assets/screenshots/en/party-skidfire.webp)

Top-down combat racing for two to eight cars; free seats are filled with bots. Whoever opened the race picks one of 23 tracks and the number of laps: fast ones such as Speedway Oval or Orbit Ring, winding ones such as Serpent Pass or Wave Coast, and tight ones full of hairpins such as Canyon Switchback, Hairpin Heights or Fortress Walls. After a three-second countdown everyone races from the grid; whoever finishes the laps first wins. Driving off the asphalt slows the car down a lot, and a lap only counts if the car went round the far half of the track.

![Skidfire lobby with the chosen track](../assets/screenshots/en/party-skidfire-lobby.webp)

Before the start, everyone who looks at the race sees the chosen track with its item boxes, and it changes for all as soon as the host picks another one.

Item boxes lie on the track in three places. Driving through one gives you an item if you have none; the box comes back after a few seconds. You fire the item **forwards** or **backwards**:

| Item | Forwards | Backwards |
| --- | --- | --- |
| Oil slick | dropped behind the car; cars driving through spin | the same |
| Mine | dropped behind the car; it arms after half a second and stops the car that hits it | the same |
| Laser | straight beam ahead, hits the first car in line | the same towards the back |
| Homing missile | steers towards the next car ahead in the race | towards the next car behind |
| Boost | a short burst of speed | the same |
| Shield | absorbs the next hit | the same |

Oil and mines always land behind the car, whichever key fires them, so the driver does not run into the own one; behind is where the car comes from, also when it reverses. Cars that touch push each other away like two equal bodies: the car hit from behind gets faster and the one behind slower, a hit into the side makes the other car slide sideways, and cars driving door to door lose no speed.

The further back a car is, the stronger its items (missiles and boosts instead of oil and mines). Bots follow the track on their own lane, back out when they get stuck and use items when a target is in reach. If a player leaves during a race, a bot takes over the car. The race ends when all human drivers are home, or 25 seconds after the winner. Each race counts a win for the winner; rematches keep the count. A duel between two players without bots can be entered into a waiting tournament match.

| Key | Action |
| --- | --- |
| Up / W | accelerate |
| Down / S | brake, then reverse |
| Left/right or A/D | steer |
| Space or E | fire item forwards |
| Shift or Q | fire item backwards |
| V | camera: own car or whole track |

![Skidfire on Canyon Switchback, whole track](../assets/screenshots/en/party-skidfire-track.webp)

On touch screens buttons for steering, gas, brake and both item directions appear on the track. The server simulates the race; your own car moves immediately on your keys and is corrected softly if the server saw something different.

#### Arcfall

![Arcfall duel with bots, a charge in flight](../assets/screenshots/en/party-arcfall.webp)

Turn-based artillery for two to six turrets; free places are filled with bots. Each round has a new, randomly generated ridge, and the turrets stand spread over it in random turn order. Whoever's turn it is sets the **angle** (0° right, 90° straight up, 180° left) and the **power** and fires. The charge flies a real ballistic curve: gravity pulls it down, and the **wind** of this turn pushes it sideways (shown with its strength and an arrow at the top; it changes every turn). Ground and turrets stop it.

The blast tears a round crater into the ridge and hurts every turret in its radius, the more the closer; a direct hit adds bonus damage. A turret whose ground is blown away falls, and a deep fall hurts too. A turret at 0 HP is out. Whoever still stands at the end wins the round; if the last two go down with the same shot, nobody wins. Each turn lasts at most 30 seconds, otherwise it is lost. The dotted line shows your own last shot, so you can correct your aim. Faint streaks in the sky drift with the wind: the stronger it blows, the more of them and the faster.

**Bonus crates** appear over the ridge from time to time, at most three at once; the sign on a crate shows what is inside. A charge that flies through a crate collects it for the shooter and flies on, so a good shot takes a crate and still hits.

| Crate | Effect |
|---|---|
| Nova | one charge with a wide, heavy blast |
| Splitter | one charge that splits into three small ones at the top of its arc |
| Drill | two charges with little damage but a deep hole: turrets fall into it |
| Shield | 45 shield points (at most 90); the shield takes damage before the turret does |
| Repair | 35 HP back, up to 100 |

Under the battlefield, **Charge** lists what you have; choose with a click or the keys **1** to **4**, also while others are aiming. Plasma is the standard charge and never runs out. When a special charge is used up, the turret goes back to plasma. Bots fire the special charges they collect. A new round starts without crates, special charges and shields.

![Arcfall protractor at the own turret](../assets/screenshots/en/party-arcfall-aim.webp)

When it is your turn, a **protractor** opens around your turret: degree marks every 15°, rings for the power, and a knob at the end of the aiming line. Drag the knob with the mouse or a finger: its direction is the angle, its distance from the barrel the power. The mouse wheel changes the power; a double-click on the protractor fires.

Bots compute a shot on the target and add a small aiming error, so they hit often but not always. If a player leaves during a round, a bot aims for them. Each round counts a win for the winner; rematches keep the count. A duel between two players without bots can be entered into a waiting tournament match.

| Key | Action |
| --- | --- |
| Drag the protractor knob | set angle and power |
| Left/right or A/D | turn the barrel by 1° (with Shift 5°) |
| Up/down or W/S | change the power by 1 (with Shift 5) |
| Space or Enter | fire |

Below the battlefield sliders and buttons for angle, power and firing do the same on touch screens. The server computes every flight, so everyone sees the same shot.

#### Bulwark

![Bulwark in the first wave: a wall, towers and attackers on their way](../assets/screenshots/en/party-bulwark.webp)

Cooperative tower defence for one to eight players in 3D. Everybody defends one **core** (20 points) against waves of attackers that come through the gates; each player walks around as their own figure and shoots. The team wins after 20 waves and loses when the core is gone. After every survived wave the core repairs 3 points, up to 20.

Between two waves is the **build phase** (75 seconds before the first wave, 45 after that). Everybody spends their own **mana** on walls and towers, and the next wave starts when all are **ready** or the time is up. Surviving a wave gives every player new mana. Small teams get more each: a lone defender 1.8 times the base amount, two 1.6, three 1.4, four 1.2, five and more the base (80 after the first wave, 10 more with every wave; 200 to start with). The host can change the amount with **Mana per wave** from −50 % to +200 %, in the lobby and also during a game; it counts from the next payout, and in the lobby also for the starting mana. A boss has fewer hit points against small teams.

Big attackers burst into glowing **mana boxes** that fly off and stay where they land: a brute drops one (30 mana), a boss six (40 each), both adjusted by the host's setting. Walk over a box to collect it; the mana is yours, on top of the wave reward. Boxes stay until somebody takes them. **+50** next to a name passes mana on to a team mate. Players may join a running game and get the mana of the waves already played.

![Bulwark lobby with the host's mana setting](../assets/screenshots/en/party-bulwark-lobby.webp)

A **shield** surrounds the core. Attackers stop at its surface and strike it until they are destroyed or the shield breaks; only then do they get through to the core. A shield that has not been hit for a while recharges, also between waves. Every player can pay the next **shield level** from their own mana at any time, for the whole team:

| Shield level | Price | Points | Recharges after | Points per second |
|---|---|---|---|---|
| 1 | – | 80 | 8 s | 6 |
| 2 | 100 | 160 | 7 s | 10 |
| 3 | 200 | 280 | 6 s | 16 |
| 4 | 320 | 440 | 5 s | 25 |
| 5 | 480 | 640 | 4 s | 38 |

**Walls redirect the attackers:** they always take the shortest open way, shown on the ground. The way from a gate to the core can never be closed; such a wall is refused. Building and selling only work between waves. Selling in the same build phase returns the full price, later 70 %. Only the builder or the host can sell a piece.

| Building | Mana | Effect |
|---|---|---|
| Wall | 10 | blocks the way; a tower can be put on top of it |
| Gun tower | 60 | quick single shots, also at flyers |
| Cannon | 110 | slow shells with a blast, ground only |
| Frost tower | 90 | slows everybody around it, also flyers |

Towers can be upgraded twice, also during a wave.

| Weapon | Mana | Effect |
|---|---|---|
| Carbine | – | steady single shots |
| Scatter gun | 150 | five pellets at short range |
| Launcher | 300 | a long-range blast, also hurts flyers |

**Damage level** (up to 5) strengthens all of your weapons. Shots fly over walls.

Attackers: walkers, fast **runners** (from wave 2), armoured **brutes** (3), **flyers** that ignore walls (4) and a **boss** every fifth wave. They get tougher every wave, more gates open in waves 3, 6 and 9, and bigger teams face more of them.

![Bulwark seen by the follow camera](../assets/screenshots/en/party-bulwark-follow.webp)

| Key | Action |
| --- | --- |
| WASD or arrows | move |
| Mouse, button or space held | aim and fire |
| 1–4, then click | build a wall or tower |
| 5 / 6, then click | upgrade / sell |
| 7 | next shield level |
| Esc or right click | back to the weapon |
| Q | next owned weapon |
| R | ready |
| V | follow camera or whole map |

The 3D view needs WebGL 2; without it the launcher draws a flat map from above. Bulwark is played with keyboard and mouse.

#### Card games

The **Card games** tab has one table per game. Someone opens it, others sit down, and the opener (or an admin) can fill free seats with **bots** and deal. The server shuffles, checks every move and keeps everyone's hand private; after the deal all hands are shown. The **score sheet** adds up every deal. If a player stands up or stays offline for 30 seconds during a deal, a bot takes over the seat so the others can finish. The dealer moves on with every deal.

##### Mau-Mau

![Mau-Mau table with two bots](../assets/screenshots/en/party-maumau.webp)

2 to 5 players, 32 cards, 5 each. Play a card of the same suit or rank as the top card, or click the stock to draw.

| Card | Effect |
|---|---|
| 7 | the next player draws two cards unless they put another 7 on it; 7s add up |
| 8 | the next player is skipped |
| Jack | goes on anything except another jack; choose the suit that has to follow |

If you cannot or do not want to play, draw one card; you may play just that card or keep it (**Keep it and pass**). Press **Mau!** before playing your second-last card, otherwise you draw two penalty cards. Whoever plays their last card wins the deal; everybody else writes down their remaining cards as penalty points (7–9 face value, 10 = 10, jack = 20, queen = 3, king = 4, ace = 11). Fewer points are better.

##### Skat

![Skat table during a trick](../assets/screenshots/en/party-skat.webp)

Exactly three seats (fill with bots), international Skat rules, four-colour cards (clubs black, spades green, hearts red, diamonds orange).

1. **Bidding:** middlehand bids to forehand (choose a value and **Bid**, or **Pass**; the one listening says **Yes** or passes), then rearhand bids to the winner. If nobody bids, forehand may **play at 18**, otherwise the deal is thrown in.
2. **Skat:** the declarer picks up the skat and puts two cards away (click two cards, **Put away**) or plays **hand**.
3. **Game:** clubs (12), spades (11), hearts (10), diamonds (9), grand (24) or null (23, hand 35, ouvert 46, ouvert hand 59). Schneider and schwarz can be announced in hand games only; an open suit or grand game counts as schwarz announced.
4. **Tricks:** forehand leads; follow suit (in suit games and grand the jacks belong to the trumps). The declarer needs 61 of 120 points, the skat counts for the declarer; in null the declarer must not take a single trick.

The game value is base value × (matadors with/without + 1 game + hand + schneider + schneider announced + schwarz + schwarz announced + ouvert). If it stays below the bid, the game is overbid and lost, with the smallest multiple of the base value that reaches the bid. The score sheet adds the value of a won game and subtracts twice the value of a lost one. Hover over a row to see what was played.

### Seat plan

![Seat plan with two tables](../assets/screenshots/en/party-seats.webp)

The **Seats** tab shows who sits where. An admin ticks **Draw the plan**, sets columns and rows (up to 20 × 20) and clicks fields to add or remove seats. Everyone clicks a free seat to sit there; claiming another one moves. Each taken seat shows nickname, IP address and whether that device is online. Click a taken seat for **Test connection**, which starts a [network diagnostics](#network-diagnostics) test to it. Admins can free any seat. The plan is kept when the server restarts.

### Schedule

![Schedule with a running game and two days](../assets/screenshots/en/party-schedule.webp)

The **Schedule** tab is the plan of the party: a calendar with one column per day, a line for every grid step and a line for the current time. Everyone sees it. Below the toolbar, cards show what is **Now** and what comes **Next**, with the buttons to take part:

- **Start game** starts the planned game on this device. If someone in the lobby already plays it, the button reads **Play too (Name)** and joins that game like the lobby's **Play too**.
- If the game is missing here or has an update, the button leads to the game page to install it first. The card says which. Admins also see how many of the devices that reported are ready (for example **3/8 ready**).
- **Open tournament** appears when the entry is linked to a [tournament](#tournaments).

In the game list, a game that is in the plan right now has a glowing frame and a **Now in the plan** badge; a game that starts within 30 minutes has a **Soon in the plan** badge. The tab shows **now** while an entry runs.

![Editing an entry](../assets/screenshots/en/party-schedule-edit.webp)

The server machine and admins build the plan:

- **Start, End and Grid** set the length of the plan (up to 7 days, so it may cross midnight) and the grid: 2 hours, 1 hour, 30 or 15 minutes. Entries snap to the grid. Changing the grid moves nothing that exists.
- **Drag** an entry to move it, also to another day; **drag its lower edge** to change the length; click an **empty slot** or **New entry** to add one. The arrow keys move a selected entry by one grid step, Shift and the arrow keys change its length. An entry that ends exactly at midnight cannot be stretched by pointer, because the pointer leaves its day; use Shift and the arrow keys or the editor. Entries may overlap and then stand side by side.
- Clicking an entry opens the editor: type (game, break, meal, ceremony, other), game from the library (optional: without a game the entry is a free slot, and start, join, install check, ready check and the highlight in the game list do not apply), title (empty: the game's name; required without a game), start and end, note, colour and a linked tournament.
- **Delay by 15 / 30 min** and **Earlier by 15 min** shift everything that has not started yet, for when the party runs late. Entries that already started keep their time.
- **Reminder** sends a toast to everyone the chosen minutes before an entry starts, and another one when it starts. With **Ready check at the start of a game** the server also opens a [ready check](#game-vote-and-ready-check) for a game entry at its start, unless another check is open. Entries are announced once, also across server restarts; a start that was missed while the server was down is not announced afterwards.

For the server machine and admins, **Export (.ics)** downloads the plan as an iCalendar file (UTC times) for any calendar app; **Print** prints a list by day. The plan is kept in `lan/party-schedule.json` on the server and survives restarts.

## Firewall ports

| Port | Protocol | Needed on | Purpose |
| --- | --- | --- | --- |
| `28384` | UDP | server | LAN server search and pairing |
| `28385` | TCP | server and clients, only with `lan_party` on (clients: hosted minigames and the connection test) | LAN party (lobby, chat, votes, food & drinks, flyers); minigames on a player's computer |
| `20209` | UDP | server and clients | Ouisync data transfer (catalog, games, peer seeding between clients) |
| `28386` | UDP | clients | replies to the broadcast server search |

The server answers from exactly the address the client asked, also when it has several networks (Docker bridges, VPN, Hyper-V); otherwise a client firewall would drop the reply. On Windows servers, the reply comes from the address Windows picks, so open `28386/udp` on clients there. Clients resend their search request three times within one second and log each search as `lan_discovery_search` (target, reply port, servers found); the server logs `lan_discovery_answered`.

Clients send the broadcast search from UDP port `28386`. Firewalls do not treat the server's reply as an answer to a broadcast, so a client with "deny incoming" needs this rule; a search for a known IPv4 address and pairing work without it. While a search runs, **Cancel search** stops waiting so you can enter the server's IPv4 address right away. If `28386` is busy, LLNG searches from a random port, and only the manual IP search is reliable.

Ouisync uses `ouisync_listen_port` from `config/core.json` (or `LLNG_OUISYNC_LISTEN_PORT`), default `20209`. If the port is taken, LLNG falls back to a random port and logs `ouisync_listen_port_unavailable`; the active port is listed under **Sync & providers → Ouisync** in this device's listener addresses. `0` lets Ouisync pick a port, which it then keeps across restarts.

**Automatic setup:** the Windows setup and the Linux `install.sh` (with an active ufw or firewalld) open all four ports. The Windows setup also allows incoming connections to its bundled `ouisync.exe` (rule `LANLauncherNG Ouisync`), so Windows does not ask on the first start; it first removes other inbound rules for that file, including a block rule left by cancelling that question, and the uninstaller removes the rule. In-app updates do not run the setup: run the setup once to add this rule to an existing installation. LLNG also checks the rules this device needs for its current role at every start and under **Settings → LAN mode**:

- If rules are provably missing (Windows, or firewalld), a banner appears at the top: **Set up firewall rules** adds them after one administrator confirmation (UAC on Windows, a pkexec password prompt on Linux); **Later** hides the banner until the missing ports change.
- With ufw, the rules cannot be read without root. LLNG then shows which ports it needs and offers the same button, but no banner. Adding a rule that already exists is harmless.
- On Windows, LLNG reads the rules from the firewall's registry data (falling back to `netsh … show rule`) and creates them with a small LLNG helper that runs `netsh` after the UAC prompt, the same commands the installer uses. It does not use PowerShell, which antivirus programs such as Avast may block as suspicious.
- With the firewall turned off, LLNG shows no hint.
- Without `pkexec` (for example on a server without a desktop), add the rules manually as below.

Linux with ufw:

```bash
# server
sudo ufw allow 28384/udp
sudo ufw allow 28385/tcp
sudo ufw allow 20209/udp
# clients
sudo ufw allow 20209/udp
sudo ufw allow 28386/udp
```

Linux with firewalld: `sudo firewall-cmd --permanent --add-port=28384/udp --add-port=28385/tcp --add-port=20209/udp` on the server, `sudo firewall-cmd --permanent --add-port=20209/udp --add-port=28386/udp` on clients, then `sudo firewall-cmd --reload`.

Windows (administrator prompt), one rule per port, for example:

```powershell
netsh advfirewall firewall add rule name="LLNG Ouisync" dir=in action=allow protocol=UDP localport=20209
```

Use `protocol=UDP localport=28384` and `protocol=TCP localport=28385` on the server and `protocol=UDP localport=28386` on clients.

## File direction and peer seeding

The server is authoritative for shared game sources. It publishes updates; client-side edits and deletions are not sent back. A client with a complete repository can seed another client after the owner goes offline, provided Ouisync can reach that peer. Pairing supplies peer endpoints automatically; Ouisync's multicast local discovery remains an optional supplement and has not been verified between separate physical LAN devices.

The launcher creates or activates a game's Ouisync repository only when a player requests it. It waits for the repository snapshot, mounts it for the installation operation, and unmounts afterward. **Remove downloaded data** deletes that client's repository while leaving the installed game in place.

## Resilio and Ouisync network controls

Under **Settings → Network and Service → More** the same two actions exist for both providers; starting and stopping the services and the status details are under **Sync & Provider**.

The Settings actions **Resilio LAN Mode** and **Resilio Internet Mode** apply or remove host firewall restrictions for Resilio traffic. The Linux firewall action may ask for administrator authentication. On Windows, changing a public network profile to private requires administrator privileges.

The Settings actions **Ouisync LAN Mode** and **Ouisync Internet Mode** work the same way for the bundled Ouisync program (its own firewall rule set, `LANLauncherNG Ouisync LAN ...` on Windows, chain `LLNG_OUISYNC_LAN` on Linux). LAN mode additionally turns the internet peer discovery (DHT and peer exchange) off for every synchronized repository, so only the local network is used; Internet mode turns it on again and removes the rules. Repositories added later start with discovery on.

## Troubleshooting

- **Provider is not running:** check the provider badge and the Sync & providers tab. The library location must be saved before sync can start.
- **Resilio is not installed:** LLNG marks the optional provider as blocked and skips its throughput metrics request, so missing Resilio does not produce repeated metrics errors in the log.
- **Resilio shows an API error while its process is running:** LLNG probes the local API several times and, if it remains unreachable, stops and starts the stuck Resilio process. The background watchdog retries recovery with a 20-second minimum interval while sync is desired; a healthy API response cancels the restart.
- **Server discovery fails:** confirm that the devices can reach one another on IPv4 and that the server is running in Server mode. Try entering its IPv4 address manually.
- **Pairing fails:** check that the current code has not expired or been renewed and that Ouisync is running on both devices.
- **Why was a provider (re)started?** The watchdog only starts a provider whose process is gone or has no session; slow or stalled downloads never trigger a restart. The first start is logged as `sync_watchdog_provider_start provider=…` (INFO). A later restart is a WARNING `sync_watchdog_provider_restart_triggered provider=… state=… reason=…`; `reason=ouisync_process_exited:-9` means the process was killed, usually by the out-of-memory killer.
- **Shutdown takes long:** every shutdown step is logged as `app_shutdown_phase phase=… elapsed_ms=… total_ms=…`, each provider as `sync_provider_stopped provider=… elapsed_ms=…` and the Ouisync steps as `ouisync_stop_phase phase=lock|session|process elapsed_ms=…`. Background watchdogs stop waiting as soon as shutdown begins, and the Resilio stop asks a Resilio API without a known process only once, because on Windows a refused localhost connection takes about 2 s.
- **Ouisync runs but has no repositories:** use **Check Ouisync** and **Check ng_provider** under Sync & providers → Ouisync. Confirm the trusted bootstrap row is enabled and the repository is attached. LLNG now checks and repairs the built-in `ng_provider` attachment during startup and watchdog cycles. The Ouisync startup log may mention its default user repository folder before LLNG configures its repository store. Check the live Ouisync log and LLNG's `ng_provider_repository_reconcile_result` / `extra_sync_apply_failed` entries to see whether the seed token was accepted or opening failed. Reset the local provider cache only after checking the displayed path.
- **Catalog does not update:** check that the server shares `locallansync` and that the client has completed its initial sync. Invalid or incomplete JSON leaves the previous catalog active.
- **A game does not appear:** confirm the folder is shared, has valid metadata, and does not duplicate a game ID already in a catalog.
- **A game stays unavailable:** verify that the share still exists on the server. LLNG preserves installed copies but pauses unavailable folders.

## Developer interface

The provider abstraction is implemented under `src/core/sync`. LAN discovery and pairing are handled by `src/core/sync/lan_discovery.py`; LAN index publication and import live under `src/core/catalog`.

Relevant routes:

- `GET /sync/status`, `GET /sync/speed`, `GET /sync/providers`
- `GET /sync/providers/ouisync/repositories`
- `GET` and `POST /lan/games` for inventory, sharing, and pairing actions
- `GET /party/status`, `GET /party/events` (Server-Sent Events) and `POST /party/action` with `{ "type": "<area>.<action>", "payload": {} }` for the LAN party connection. The code lives in `src/core/party`. On the server these act as the admin client; on a client they go through the relay to the server's `/party/v1/events` and `/party/v1/actions`. Built-in actions are `party.ping`, `presence.list`, `identity.set_nickname` and `identity.revoke` (server only), plus `chat.send`, `chat.history`, `chat.delete`, `chat.mute` and `announcement.send` (the last three server only), which publish `chat.message`, `chat.deleted`, `chat.muted` and `announcement.posted`, and `activity.set` (publishes `activity.updated`; `presence.list` includes each member's `activity`). Votes use `vote.start|cast|close|cancel|state` and `ready.start|respond|cancel` (events `vote.started|updated|closed|cancelled`, `ready.started|updated|finished`). The tally uses `tally.*` actions (event `tally.changed`). The schedule uses `schedule.state|settings|add|update|remove|shift|install_report` (events `schedule.changed|reminder|started|install`; all but `state` and `install_report` need admin rights), the local action `local.schedule_install` (reports this device's install state of the planned games) and `GET /party/schedule.ics`. Food uses `food.*` actions (events `food.changed`, `food.status`, `food.notice`) plus binary routes: `POST /party/upload/flyers[?replace=<id>]` locally, `/party/v1/upload/flyers` on the LAN listener (8 MB, type checked by file signature), and `GET /party/files/flyers/<id>` (LAN: `/party/v1/files/flyers/<id>`). The local-only actions `local.share_activity`, `local.join` and `local.ready_respond` (adds this device's install state) never reach the server as such. Features add their own with `PartyService.register_action`; the frontend subscribes with `onPartyEvent(type, handler)`. Minigames use a channel of their own so their frequent updates never delay chat or orders: they register with `PartyService.register_game_action` (separate rate limit, 40 per second per device instead of 20), publish on `PartyService.game_bus` (256 events), and clients receive them through `/party/v1/games` and locally `GET /party/game-events`; after a gap the game stream sends `games.resync` instead of `party.resync`. Since LLNG-415 the minigames run over WebSockets on every hop, so they occupy none of the browser's six connections to the launcher and every action and event shares one connection: the window talks to its launcher over `GET /party/ws` (requests `{id, type, payload}`, answers `{reply, result}`, events `{event, id, data}`, resume with `?last=<event id>`; it also carries the window's other party actions), and launchers talk to the server or to a device that hosts a game over `GET /party/v1/games/ws` inside the masked LAN connection (an action forwarded for another player carries that player's ticket as `token`). A window whose socket fails three times in a row takes game events from `GET /party/game-events` again and sends actions with `POST /party/action`; a launcher whose peer does not know the socket path (older version) uses the stream and HTTP actions for five minutes.
- `POST /platform/resilio-network-mode` with `{ "mode": "lan" | "internet" }`
- `POST /platform/ouisync-network-mode` with `{ "mode": "lan" | "internet" }`

Provider paths and connection settings can be overridden in `config/core.json`. A binary path that points into the bundled folder of the other platform (`vendor/bin/linux-x64/` on Windows, `vendor/bin/windows-amd64/` on Linux) is ignored and the platform's own bundled binary is used; update packages serve both platforms and therefore name no binary paths. Ouisync keys include `ouisync_binary_path`, `ouisync_config_dir`, `ouisync_log_path`, and `ouisync_listen_port` (QUIC port, default `20209`, `0` = random); `lan_mode` selects Client or Server behavior. Resilio keys include `sync_binary_path`, `sync_config_path`, `sync_api_url`, `sync_api_key`, and `sync_license_key_path`. Environment overrides are documented in the sample configuration and release tooling.

On Windows, LLNG passes Resilio the absolute `sync_config_path`. The packaged config lives at `config/resilio/config.json`, while Resilio starts with the install directory as its working directory; passing only `config.json` would make it look in the wrong directory.

Before Resilio starts, LLNG resolves `storage_path` and `pid_file` against the installation root, creates their parent directories, and writes both absolute paths into the runtime config. This also handles Windows installs where the installer does not preserve empty `data/sync` directories.

On Linux, the installer and elevated directory-swap updater assign `config/resilio/` and its contents to the launcher account and grant that account write access. Resilio saves `config.json` by creating a temporary sibling file and atomically replacing the original, which requires directory write permission in addition to write permission on the JSON file.

Ouisync shutdown cancels materialization jobs and waits at most two seconds for an active repository mount. If a mount still holds the lock, LLNG skips graceful session close and terminates the supervised CLI so Windows app shutdown cannot wait indefinitely for that operation.
