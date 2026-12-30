# Sync provider reference

This reference is for administrators and developers. For setup instructions written for players, see [Using LANLauncherNG](using-lanlauncher.md).

## Provider model

![Sync & providers view](../assets/screenshots/en/providers.webp)

The **LLNG Share** tab lists every channel the bundled program downloads or offers: state, progress, size, peers and the amount received and sent. Resilio keeps its own web interface in the second tab. Click a row to see that channel's peers: role (publisher, local network), connection (direct or via relay), address, latency, and the amount received from and sent to each one since LLNG Share started.

![LLNG Share channels](../assets/screenshots/en/providers-repositories.webp)

Settings → Provider can add a provider manually or import provider entries from a `bootstrap.json`. The importer reads the top-level `items` array, imports only entries with `is_game_provider: true`, validates their required fields, and rejects duplicate IDs without replacing existing providers. IDs that consist only of dots (`.`, `..`) are rejected because they would resolve to the library root or its parent. The import is atomic: if applying an imported provider to its sync engine fails, LLNG detaches and removes all entries from that import, so the same file can be imported again after the cause is fixed.

The Status overview lists the Resilio and LLNG Share process IDs separately under the overall sync service card.

Resilio is optional and its binary is not shipped with LLNG. If the configured binary is absent, Resilio reports a blocked/unavailable state and the automatic watchdog does not retry it. If you add the binary later, Resilio can be started normally from the Provider controls or on the next launcher start. While no Resilio process of LLNG's own runs, LLNG looks at the local Resilio API port at most every ten seconds and sends no API request in between: Windows lets every attempt on a closed local port run into its timeout, which made the window's status, speed and log requests slow and delayed everything else the window sent, such as a minigame's key reports. An instance started outside LLNG is therefore noticed after up to ten seconds. Without the program the header shows no Resilio widget either.

## Stopping

A provider you stop stays stopped, also after a restart of LLNG, until you start it again. Neither the watchdog nor a download starts it on its own.

**Settings → Library and Scan → Remove All Games from Sync** stops downloading and offering every game. Downloaded and installed files stay. **Re-Add Games to Sync** brings the games with local data back. Resilio must be running for its games to be removed.

## LLNG Share

LLNG Share (`llng-share`, bundled for Windows and Linux, see [ADR-0007](../shared/adr/ADR-0007.md)) is the default provider. It replaced Ouisync.

- **Token.** A channel is named by `llng1:` followed by 128 hex digits: the channel's public key and the publisher's node id. The token only allows reading.
- **Channel.** A published folder. The publisher signs a head with a revision number and the hash of the file list. Files are split into 4 MiB pieces, each checked against its hash. A client takes only higher revisions and downloads only changed pieces.
- **Storage.** Files lie once on disk, in `<library>/<game_id>/.iroh`. Installation extracts the archive from there into `local/` and copies metadata, media, start files and the signed `editable_files` next to it. No mount and no driver are needed. **Remove downloaded data** deletes the channel files and keeps the installed game.
- **Sources.** Clients ask the publisher, peers on the local network (multicast DNS) and peers they know from before, and download from several of them at once. Every complete client serves the others. Hidden files are never published.
- **Finding each other.** The local network is searched over every connected network card, not only the one of the default route. A client paired with a LAN server also learns from that server's catalog where the publishers of the server's channels are, so a download starts even where the client cannot find the publisher itself.
- **Network.** By default LLNG Share uses the public iroh lookup and relay servers to reach the publisher without any open port. It listens on UDP `4433` (`share_listen_port`); if the port is taken it uses a free one. **LLNG Share LAN Mode** keeps only the local network.
- **Process.** LLNG starts it as a child process and talks to it over standard input and output; it has no web interface and no API port. It ends together with LLNG. Keys and subscriptions are in `data/share`, its log in `data/logs/llng-share.log`.
- **Pause.** Distribution can be paused per game and, if configured, while a game is running.

The built-in `ng_provider` entry is a channel at `<library>/ng_provider`. It delivers the signed game index, images, videos and LLNG updates. A game from the index is downloaded with the token the signed index names for it; no pairing or approval is needed.

### Switching from Ouisync

The first version with LLNG Share still arrives through Ouisync. Once LLNG Share has delivered `ng_provider` completely, LLNG deletes the old data (`.ouisync` and `ouisyncmount` folders, `data/ouisync`, Ouisync logs); installed games stay. On Windows, the first start of the new version asks once for administrator rights, before LLNG Share starts: it adds the firewall rules for the program and the ports and uninstalls the Dokany 2.3.0 driver that LLNG had installed. Other programs that use this driver lose it too. A declined prompt is asked again at the next two starts. A computer on which Ouisync ran in LAN mode starts LLNG Share in LAN mode (Windows only; on Linux press the button again). Clients paired with a LAN server must pair again. Paths saved as Ouisync repository storage are only used for the cleanup, and own providers of type Ouisync are reported as no longer supported.

Resilio remains available for existing catalog entries that explicitly select it. LLNG Share is the default for the public OpenSourceGameIndex and the private LAN workflow. LLNG owns LAN discovery, pairing, and share selection; the LAN workflow does not require an Internet connection.

LLNG **Launcher mode** controls its private LAN workflow:

- **Client** receives the shared LAN catalog and downloads game folders when requested.
- **Server** includes the client behavior and can publish selected library folders and server settings.

LLNG Share is bundled with LLNG. Resilio binaries and license material are locally supplied and are not included in the source repository.

The installed `config/bootstrap.json` seeds the built-in `ng_provider` entry. Installers can also carry an optional installer-side `bootstrap.json`, stored as `config/optional-bootstrap.json`; LLNG seeds entries from both files. The build scripts never copy anything from the local `ng_provider/` folder. To add legacy entries for a specific distribution, place a `bootstrap.json` beside the setup program (or beside `install.sh`) yourself. When an entry previously seeded from an optional file is no longer present in either bootstrap, LLNG removes that seeded row on startup; manually added entries are retained.

## Set up the LAN server

The server and clients need separate LLNG installations, a reachable shared network, and a configured library. The server should have the game files it offers. Save **Server** mode before configuring shares.

In Settings, share only the game folders intended for the event. Folders already owned by a distribution provider are excluded, including OpenSourceGameIndex, Resilio, LLNG Share, and other non-local provider entries. A local catalog entry can be shared when its `<library>/<game_id>` folder exists. OpenSourceGameIndex folders stay excluded while a removed game is still installed. Each shareable folder needs a unique game ID and title in `metadata.json`; the server editor creates or updates this file. Cover paths must point to local files inside the catalog. LLNG checks IDs against its local database, the LAN index, and available official provider databases before accepting a new entry.

LLNG writes the catalog to `<library>/locallansync/.iroh/index.json` using the Open Source Game Index structure and publishes this folder as a channel. Each shared game is published as its own channel: the downloaded originals in `<game_id>/.iroh` if there are any, otherwise the game folder without `local/` and hidden files. A client downloads the catalog after pairing and each game only when requested. Removing a share withdraws it from the catalog and stops offering it.

Server game availability and event links are stored in `<library>/locallansync/settings.json`. The file is written atomically to avoid exposing partial JSON. Clients retain their last valid copy if an update is incomplete or invalid. Until a valid LLNG server snapshot arrives, the existing `launcher.ini` integration remains the fallback. Disabling a game hides it from clients except where it is already installed.

## Pair clients

The server advertises itself on the local IPv4 network using UDP port `28384`. Discovery can be broadcast or sent to a known IPv4 address. Discovery only identifies a server; it does not enroll a device. Pairing verifies an explicit four-digit code and returns the token of the LAN catalog and the server's LLNG Share node id and port, authenticated with an HMAC over the reply, both device identities and the request nonce. The client stores this locally and uses it to download `locallansync`.

This pairing flow is exclusively for private LAN Server sessions that share custom/event games. It is not used for global OpenSourceGameIndex distribution. Anyone who knows a channel token can read that channel, so treat LAN tokens like the event's content.

Pairing itself is a single UDP exchange of the code. The catalog then syncs in the background. The client logs `lan_pair_start`, `lan_pair_ok` or `lan_pair_no_reply`; the server logs `lan_pair_request`.

The code is reusable by multiple clients, persists across launcher restarts, and expires after three days. Renewing it invalidates the previous code immediately. Five distinct failed proofs temporarily block pairing for one minute. A short numeric code is suitable for a trusted LAN event, not for protecting against an observer who can capture and brute-force LAN traffic. The LLNG control API remains loopback-only; it is not exposed for discovery or remote administration.

## LAN party connection

![LAN party dock with lobby, game vote and chat](../assets/screenshots/en/party-dock.webp)

The LAN party connection is the base for the planned party features, such as chat, food orders and the shared file storage (see [ADR-0004](../shared/adr/ADR-0004.md)). It is off by default. To turn it on, set `"lan_party": true` in `config/feature-flags.json` or set the environment variable `LLNG_FF_LAN_PARTY=1`. Do this on the server and on every client.

- **Server:** In server mode, LLNG listens on TCP port `28385` on all IPv4 interfaces. Allow incoming TCP `28385` in the firewall of the server machine; see [Firewall ports](#firewall-ports). Clients need no inbound rule for the party connection; only a client that hosts minigames listens on this port (see [Games on the players' computers](#games-on-the-players-computers)).
- **Pairing:** While the listener runs, each pairing reply also contains an access token for that client. Clients that paired before the feature was turned on must pair again once. The server keeps only SHA-256 hashes of the tokens, in `lan/party-clients.json`. The three newest tokens of each client stay valid, because a UDP retry can deliver an older reply. The client stores its token in `lan/party-access.json`.
- **Nickname:** The client's party nickname is its launcher nickname. Nicknames have 1 to 32 visible characters and are unique, ignoring case. The server's nickname is reserved. If a nickname is taken, the status line shows this and the client stays connected under a default name such as `Player-ABCD`. A change applies to the server and to new games at once; a name the server refuses is shown as a notice.
- **Status:** **Settings → LAN mode** shows the connection state: hosting with the number of online participants, connected as a nickname, connecting, not paired, or access revoked.
- **Reconnects:** Clients reconnect on their own, waiting 1 s at first and doubling up to 30 s. They receive the events they missed from the last 1,000. After a server restart, or after a longer outage, they get a `party.resync` event and reload the current state instead.
- **Limits:** Requests may be at most 16 KiB, with about 20 actions per second per client (bursts up to 40). The server allows up to 128 open event streams and sends a heartbeat every 15 s.

### LAN party admin

A global admin password lets a client help run the LAN party. There is no default password: until the server sets one under **Settings → LAN mode → LAN party** (6 to 64 characters), only the server machine has these rights.

A client enters the password under **Settings → LAN server → LAN party admin**. The device keeps the rights, also across restarts, until you log out there, the server changes or removes the password, or the server revokes the device. The lobby marks these participants with **Admin**.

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

Admins find the file limits and the device list under **Settings → LAN server → LAN party admin**; the server machine has the device list in the same place. A blocked device is cut off from the whole LAN party at once and loses its admin rights. Pairing again does not lift the block; **Unblock** restores access within a minute without pairing. Blocking affects the LAN party only, not game synchronisation the device already has access to.

Only the server machine can change the passwords and set the shared file folder. Admins cannot mute or block the server or each other. After 5 wrong attempts a device is locked for 5 minutes; after 30 wrong attempts from all devices together, admin login is locked for everyone for 5 minutes. The server stores only a salted hash, but like the rest of the party connection the password crosses the LAN unencrypted, so do not reuse an important password.

While the party connection is active, a **LAN party** panel appears in the bottom-right corner on every tab. Click its title bar to expand or collapse it; LLNG remembers the choice. The collapsed bar shows how many participants are online and how many chat messages are unread.

- **Lobby:** lists everyone who is online right now. The server is marked **Server**, and your own entry is outlined.
- **Chat:** press Enter to send and Shift+Enter for a new line. Messages have up to 500 characters and 10 lines. Each participant can send about one message per second, with short bursts of up to five. The server keeps the last 200 messages in `lan/party-chat.json`, so they survive a restart and appear for anyone who joins later.
- **Announcements:** on the server, the panel has an extra form. An announcement (up to 300 characters, **Info** or **Important**) appears as a popup on every connected launcher, whatever tab is open. The last 20 announcements are kept.
- **Moderation (server only):** **×** next to a message deletes it for everyone. **Mute** in the lobby stops a participant from chatting until **Unmute**; mutes survive a server restart.

### Who plays what

Every five seconds, LLNG checks whether a process runs from a game folder in the library: on Linux by the program file, the working directory and Wine paths (`Z:\...`), on Windows by the program file. Sync data in `.iroh` does not count. If several games run, the game LLNG started last wins. The lobby then shows "plays OpenTTD since 20:31" next to that participant, and the entry disappears when the game ends or the participant goes offline.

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
  - reset the food order (orders, notice, fee, status), optionally including the flyers; the drinks tally is not touched;
  - add entries while ordering is closed, for any person: pick a launcher user or a person added by hand in **Name**, or type a new name. The entry shows up for that person.
- Orders, flyers and the password hash are stored on the server in `lan/party-food.json` and `lan/party-food-flyers/`. Prices are shown in euros.

### Drinks and cash tally

The **Drinks & tab** section of the same tab works like a tally sheet at the bar. Food admins also manage it.

- **Tallying:** enter the name (prefilled with the launcher nickname, changeable to tally for someone else) and click an item to add one at its current price. You can undo your own tallies for 10 minutes. Below, you see your accounts with consumed, paid and open amounts, and your latest tallies. Players only see their own tallies and the payments for those names.
- **Food admins can:** add items with prices, rename them, change prices (tallies already booked keep their price), deactivate or delete items; see every account; book several of an item at once for anyone (**Quantity**, up to 100); book payments per name (negative amounts record refunds or corrections) and delete them; delete any tally; export everything as CSV; and reset the tally: **Tallies** and **Payments** are cleared together or each on its own, optionally including the items.
- **CSV export:** one line per tally and per payment, followed by the balance per name. German launchers write `;` as separator and decimal commas, so spreadsheet apps open the file directly. Cells that would start a spreadsheet formula get a leading `'`.
- **Cash box for others:** food admins pick a launcher user or a person added by hand in **Tally for** (or type a new name) and click the item; the tally shows up in that person's account. People without a launcher can be added, renamed (their tallies and payments move along) and deleted (what was booked stays).
- **Corrections:** food admins edit tallies (name, item, quantity, unit price) and payments (name, amount, note) or delete them. **Show all** or the name search reaches older tallies.
- Data is stored on the server in `lan/party-tally.json`.

### LAN expenses and LAN fee

![List of LAN expenses with the fee per person](../assets/screenshots/en/party-expenses.webp)

Below the tally is what the LAN costs. Everyone sees the expenses and totals; only food admins change them.

- **Expenses:** title, amount (negative for credits) and note, for example room rent or power; add, edit, delete. The summary line shows the total costs, the LAN fees already tallied and the difference.
- **Fee per person:** enter the number of participants (planned or present); LLNG divides the total costs by it and rounds up to the next cent. **Use this share** puts the value into the price field, where it can still be changed; **Save fee** applies it.
- Once a fee is saved, **LAN room rent & co** is the first item of the tally. It can be booked several times per person, for example when somebody pays for others too. Changing the price later leaves existing tallies as they are.
- **Reset tally** keeps expenses, people and the fee unless the box for them is ticked. The CSV export includes the expenses.

**Security:** The food admin password travels as plain HTTP over the LAN, like all party traffic. Change the default before the event if attendees should not be food admins.

**Security:** The pairing reply travels over UDP without encryption, like the LAN catalog token. Party traffic is plain HTTP without encryption. Between launchers it is masked so that virus scanners and proxies that inspect HTTP do not recognise it and leave it alone (they tend to hold back event streams or answer from a cache); masking is not encryption and hides nothing from someone who reads along on purpose. Anyone who can read LAN traffic or knows the pairing code can join. Use this only on a trusted event network. The server can revoke a client with the `identity.revoke` action; the client's open stream ends at the next event or heartbeat.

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

The **Tournaments** tab runs competitions. The server machine and [admins](#lan-party-admin) create a tournament with a name, an optional game (a [minigame](#minigames) from the list or **Free text**), the number of players per team and one of three modes: single elimination, double elimination (with a second grand final if the player from the losers bracket wins the first) or round robin (3 points for a win, 1 for a draw; then score difference).

1. **Sign-up:** everyone joins with one click; with teams, by typing a new or existing team name. Admins also enter guests without a launcher, alone or into a team, and remove entrants.
2. **Draw and start:** the order is drawn at random. Byes are placed automatically. At least 2 entrants are needed (3 for double elimination), at most 32 (16 for round robin).
3. **Results:** only admins enter them. The tab shows participants how many of their matches are due.
4. **Corrections:** admins edit or delete a result at any time, also after the end. If someone else advances because of it and later results build on that match, they are deleted after a confirmation.
5. **Changing a tournament:** **Edit tournament** changes name and game at any time, mode and team size only during sign-up. **Reopen sign-up** goes back to it and deletes the draw and all results.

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

In the **Jukebox** tab everyone requests songs (**Search songs** finds audio files by name, ignoring case and accents, every word must match; a button per hit requests it, Enter requests the best match), and votes. Only songs that are in the file storage as an audio file can be requested (`mp3`, `ogg`, `opus`, `m4a`, `aac`, `flac`, `wav`). The song with the most votes plays next; a second click takes a vote back. Each player can have 5 open requests.

The music comes out of one chosen device: press **Play on this device** on the computer with the speakers, the server machine or any other client. That launcher window fetches the files from the server and plays them, so it has to stay open (streaming mode). An admin can send the music to any online device with **Play on**; if the playing device leaves, any device can take over. A headless server (see [LLNG Headless](headless.md)) has no speakers, so a client plays there. Admins (also from their own computer) skip, pause and set the volume. A request without a file is only shown; play it yourself and press **Next song**. The queue is emptied when the server restarts.

**Endless random mode:** admins and the server machine can switch it on in the jukebox. With nothing requested and a device playing, random audio files from Files are played, without repeating soon. A requested song follows the current one. After a server restart the mode is off again.

### Minigames

![Rowstorm minigame before a round](../assets/screenshots/en/party-minigames.webp)

The **Minigames** tab holds the built-in multiplayer games. While someone plays, the party lobby shows it ("plays Rowstorm since …"), unless that player has switched off sharing what they play. Each game shows its playing field as soon as you open it: the empty arena, court or ridge before a round, and in the lobby what the host has set up. On large screens the games draw at about 1080p at most and scale the picture up; the animated background rests during a round.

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
- **Leaving:** if you close LLNG or go offline, your games end like a game everyone has left. Players who go offline are reported to your computer by the server; the games give their seats to bots as usual. Tournament entries and the "playing" note in the lobby go through the server as before. Opening a new game also ends a game of yours that is still running.

#### Pause, stop, reset and sound

![Glowtrail heat paused, with the control bar for pause, stop, reset and sound](../assets/screenshots/en/party-minigame-paused.webp)

Every game has the same control bar above the playing field:

- **Pause** / **Resume** (key **P**) holds the game for everyone. Every player in the round can pause; the status line says who did. After resuming, the game waits 1.5 seconds before it carries on, so nobody is caught off guard. Countdowns and the serve hold continue where they stopped. Nobody drops out of a paused Rowstorm round: a player whose connection breaks during the pause gets the usual ten seconds only once the round runs again.
- **Stop** ends the running game for everyone. A stopped game has no winner, adds no win and cannot be entered into a tournament; at the card tables the deal scores nothing and the next deal can follow.
- **Reset** starts the game again from the beginning with the same players: a new heat or match, fresh fields or a fresh first deal, and the win count or score sheet starts at zero.
- **Fullscreen** (beside the tabs) lets the minigame fill the window with all its controls; **Leave fullscreen** or **Esc** brings the launcher back.
- In kids mode the sounds are softer.
- **Sound on** / **Sound off** (key **M**) switches the game sounds for all minigames in this window. The setting is remembered. Sounds are short synthesized tones and play only for the game that is in view.

![Bulwark filling the window](../assets/screenshots/en/party-minigame-fullscreen.webp)

Stop and reset ask before they act. Only whoever opened the round, a party manager or the server can stop or reset. When practising Rowstorm alone, pause, stop and reset only affect your own window and do not ask.

**Give up.** While a game runs, **Give up** (after a confirmation) takes you out of it; the game goes on without you. Where your place matters, a bot takes it over.

**The next round.** After a round its result stays on screen and the game is an open lobby: players can leave, new ones can join, and the opener starts the next round with **Play again**, **Rematch** or **Start**. Who lost the connection and has not come back gives up the seat at that point. If the opener leaves, another player takes over. A duel can still be entered into a tournament after the lobby changed. At a card table, a change of seats after a deal returns the table to its lobby; the scores stay.

**Ending a hanging game.** Party managers see **End** next to every game in the list. It removes the game for everyone, also one whose players are gone; nothing of it counts.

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

Who arrives while a round runs and presses **Join** watches and plays from the next round on. After the end, **Rematch** (the opener, a party manager, or the server) starts a new round at once with the previous and the waiting players; who left stays out.

A short disconnect is forgiven; after 10 seconds the player is out. For a duel, an admin can press **Enter into tournament**: the result goes into the waiting match of the two in a single-player [tournament](#tournaments) whose game is named `Rowstorm`. When a round ends, the **Ranking** with place, player, score, and lines appears above the fields. The status line shows the delay with which opponents see your moves.

#### Glowtrail

![Glowtrail heat with bots in the chase camera](../assets/screenshots/en/party-glowtrail.webp)

![Glowtrail heat from the top-down camera](../assets/screenshots/en/party-glowtrail-top.webp)

Light cycles in 3D for 2 to 8 riders. Every bike drags a wall of light behind it; whoever drives into the arena wall, into a trail or head-on into another bike is out, and the last one riding wins the heat. Bikes that crash in the same tick share the place. The wall is 120 cells long (about ten seconds of riding): its old end fades away behind the bike and stops being an obstacle, and the wall of a crashed bike dissolves quickly. The chase camera follows a new heading with a soft swing instead of snapping.

One player opens a round, others join, and the opener (or an admin) can fill free seats with **bots** and start. After a three-second countdown the server moves every bike one cell per tick (12 per second) and sends the moves to all; the launcher only draws them, so nobody can cheat by sending positions. The arena grows with the number of riders. **Rematch** starts the next heat with the same riders and keeps the wins. Whoever opened the round can leave it and watch the bots.

Golden **food boxes** lie around the arena. A bike that drives over one keeps its own wall 24 cells longer (up to three times the normal length) until the heat ends. Eaten boxes are replaced every few seconds, so there are always some around; bots steer towards them.

| Key | Effect |
|---|---|
| ← → or A / D | turn left / right (as seen from the bike) |
| Space, ↑ or W | boost: two cells per tick for 1.5 seconds, then 6 seconds to recharge |
| V | camera: chase, overview or top-down (straight down on the whole arena, north up) |
| F | follow the next rider while watching |

The arena takes the height the window has left below it, so a large window shows a large arena instead of a flat strip. On touch screens buttons for left, boost and right appear under the arena. The view uses WebGL; without it the launcher shows a flat top view. For a duel of two people an admin can press **Enter into tournament**, as with Rowstorm, for a tournament whose game is named `Glowtrail`.

**Steering in the overview and top-down views:** The **Steering** button switches between left/right as the rider sees it and directions on the map. With map directions, the up arrow or W drives up, A left, S down, D right; reversing is ignored and space boosts. The choice is remembered on this computer.

#### Turfline

![Turfline round with bots, ground won and the leader board](../assets/screenshots/en/party-turfline.webp)

A territory game for up to twelve players and bots on a round arena. Everyone starts on a small patch of their own and always drives; you only steer, with the mouse, WASD or the arrows, by dragging on the field, or with a gamepad. Outside your own ground you draw a line. Back home, everything the line and your ground enclose becomes yours, rivals' ground included.

Whoever drives across a rival's line takes that rival out. Your own line and the wall around the arena are deadly; if two heads collide, the one on their own ground survives. A player who is out loses all ground and, with **Come back after being cut**, starts again after a few seconds; without it the last one standing wins. A round lasts 3, 5 or 10 minutes; then the most ground wins. With **Together against the bots** all people form one team.

The view follows your head and zooms out as your ground grows. The leader board (top right) shows the five largest shares and the leader wears a crown; the minimap (bottom left) shows your ground and the leader. At the end you see your share, the rivals you cut and your time on the field. A duel of two people can be entered into a waiting tournament match named `Turfline`.

#### Pulseball

![Pulseball, two against two, at the serve](../assets/screenshots/en/party-pulseball.webp)

Volleyball with glowing domes for two teams of one or two players. Keep the ball off the floor on your side and send it over the net; a team may touch it at most three times in a row. Every rally scores (rally point). The first team with the chosen number of points and a lead of two wins, at four points above that at the latest. The host picks **Points to win** (11, 21 or 25; 11 by default) in the lobby or before a rematch. Your own dome has a golden rim and a golden name, so you can tell it from your team mate's dome in the same colour. The team that scored serves next, in turn within the team; the ball hovers above the server until someone touches it, and drops on its own after two seconds. The domes are made of jelly: they stretch while rising, squash when they land and lean into their movement.

One player opens a match, others join (the launcher fills the smaller team), and **Switch team** moves you across while there is room. The opener (or an admin) can add **bots** and start. A player who leaves or goes offline mid-match is replaced by a bot until the match is over. **Rematch** keeps the teams and counts the wins.

| Key | Effect |
|---|---|
| ← → or A / D | move left / right |
| ↑, W or space | jump |

On touch screens buttons for left, jump and right appear under the court. The server simulates the match at 60 steps per second and sends a snapshot 30 times a second on the game channel; the launcher only sends which keys are held, each report with a running number so that a report that was overtaken on the way cannot undo a newer one. Your own dome moves at once on your screen (the launcher predicts it with the same physics as the server and corrects it softly), and the ball and the other domes are carried forward to the present between snapshots. For a duel of two people an admin can press **Enter into tournament** for a tournament whose game is named `Pulseball`.

#### Skidfire

![Skidfire race with bots, camera on the leader](../assets/screenshots/en/party-skidfire.webp)

Top-down combat racing for two to eight cars; free seats are filled with bots. Whoever opened the race picks one of 23 tracks and the number of laps: fast ones such as Speedway Oval or Orbit Ring, winding ones such as Serpent Pass or Wave Coast, and tight ones full of hairpins such as Canyon Switchback, Hairpin Heights or Fortress Walls. After a three-second countdown everyone races from the grid; whoever finishes the laps first wins. Driving off the asphalt slows the car down a lot, and a lap only counts if the car drove through all seven checkpoints (lines across the track; the next one of your car glows) in order, so no part of the track can be skipped.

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

Turn-based artillery for two to six turrets; free places are filled with bots. Each round has a new, randomly generated ridge, and the turrets stand spread over it in random turn order. Whoever's turn it is sets the **angle** (0° right, 90° straight up, 180° left) and the **power** and fires. The charge flies a real ballistic curve: gravity pulls it down, and the **wind** of this turn pushes it sideways (shown with its strength and an arrow at the top; it changes every turn). Ground and turrets stop it. While it flies above the picture, an arrow at the top edge shows where it is.

The blast tears a round crater into the ridge and hurts every turret in its radius, the more the closer; a direct hit adds bonus damage. A turret whose ground is blown away falls, and a deep fall hurts too. A turret at 0 HP is out. Whoever still stands at the end wins the round; if the last two go down with the same shot, nobody wins. Each turn lasts at most 30 seconds, otherwise it is lost. The dotted line shows your own last shot, so you can correct your aim. Faint streaks in the sky drift with the wind: the stronger it blows, the more of them and the faster.

With **Co-op against the bots** (chosen by the host before the match, at least one person and one bot) all people form one team: their shots do not hurt each other, the bots only aim at people, and the team wins together when the last bot is down; if the last person falls, the bots win. A co-op match cannot be entered into a tournament.

With **Charges come back on the other side** (chosen by the host before the match) a charge that leaves the field on the left or right comes in again on the other side. Bots take this into account.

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

The host picks the **map** in the lobby (the choice is kept for the next game): the open Meadow or one of ten maps with lakes and rocks (Lakeside, Twin Lakes, River Crossing, Boulder Field, Crossroads, Island Keep, Canyon, Archipelago, Marsh, Ruins). Water and rock cannot be built on or walked through, not even by jumping; attackers walk around them, flyers cross them, shots fly over. Around the core and at the portals there is always room, and every portal stays connected to the core.

![Bulwark on the map Archipelago](../assets/screenshots/en/party-bulwark-map.webp)

Between two waves is the **build phase** (75 seconds before the first wave, 45 after that). Everybody spends their own **mana** on walls and towers, and the next wave starts when all are **ready** or the time is up. Surviving a wave gives every player new mana. Small teams get more each: a lone defender 1.8 times the base amount, two 1.6, three 1.4, four 1.2, five and more the base (80 after the first wave, 10 more with every wave; 200 to start with). The host can change the amount with **Mana per wave** from −50 % to +200 %, in the lobby and also during a game; it counts from the next payout, and in the lobby also for the starting mana. A boss has fewer hit points against small teams.

Big attackers burst into glowing **mana boxes** that fly off and stay where they land: a brute drops one (30 mana), a boss six (40 each), both adjusted by the host's setting. Walk over a box to collect it; the mana is yours, on top of the wave reward. Boxes stay until somebody takes them. **+50** next to a name passes mana on to a team mate. Players may join a running game and get the mana of the waves already played.

![Bulwark lobby with the host's mana setting and the upgrade tree button](../assets/screenshots/en/party-bulwark-lobby.webp)

The **Upgrade tree** button opens the tree in a dialog (Close, Escape or a click beside it shuts it), so it takes no room on the game page; the button shows your points and glows while you can spend one.

![The upgrade tree dialog](../assets/screenshots/en/party-bulwark-tree.webp)

**Upgrade tree (Bulwark and Swarm Watch):** every won round (all 20 waves) earns each player who stood to the end **one point**. Between two games, in the lobby and after a game, the tree shows three paths of three steps each; a point unlocks the next step of one path, and every step shows what it gives you. The points and unlocked steps belong to the player, survive rematches and restarts of the launcher (file `techtree.json` in the party folder), and a running game is no time to spend them.

| Bulwark path | Step 1 | Step 2 | Step 3 |
|---|---|---|---|
| Artillery | Mortar tower (splash, ground) | Rail rifle (weapon) | Sniper tower (long range, hits flyers) |
| Assault | Burst gun (weapon) | Flame tower (very short range) | Flamethrower (weapon, three streams) |
| Arcane | Tesla tower (quick, hits flyers) | Arc caster (weapon, two shots) | Storm tower (splash, hits flyers) |

The new towers get their own buttons in the shop and cost mana like the others; the weapons are bought with mana as well, but only players who unlocked them can. New kinds of towers and weapons never use a number key; **Q** also cycles through the weapons you own.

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

Every building has three levels: towers can be upgraded twice, also during a wave, and every level multiplies the damage of their shots by 1.6 (and widens the reach). Walls are upgraded for their price per level too: from level 2 they get spikes and hurt ground attackers that walk along them (6 and 16 damage twice a second). Around every portal a square of 4 × 4 cells stays free: nothing can be built there (it is tinted red on the map).

| Weapon | Mana | Effect |
|---|---|---|
| Carbine | – | steady single shots |
| Scatter gun | 150 | five pellets at short range |
| Launcher | 300 | a long-range blast, also hurts flyers |

**Damage level** (up to 5) strengthens all of your weapons. Shots fly over walls.

Attackers: walkers, fast **runners** (from wave 2), armoured **brutes** (3), **flyers** that ignore walls (4) and a **boss** every fifth wave. They get tougher every wave, more gates open in waves 3, 6 and 9, and bigger teams face more of them.

While someone picks the place for a wall, tower, upgrade or sale, the others see that cell marked in the player's colour.

![Bulwark seen by the follow camera](../assets/screenshots/en/party-bulwark-follow.webp)

| Key | Action |
| --- | --- |
| WASD or arrows | move |
| Mouse, button held | aim and fire |
| Space | jump over walls and towers |
| Wheel, + / − (also as buttons) | zoom in and out |
| 1–4, then click | build a wall or tower |
| 5 / 6, then click | upgrade / sell |
| 7 | next shield level |
| Esc or right click | back to the weapon |
| Q | next owned weapon |
| R | ready |
| V | follow camera or whole map |

The 3D view needs WebGL 2; without it the launcher draws a flat map from above. On large screens at most about 1920×1080 pixels are drawn and scaled up, and the launcher's animated background rests during a round. Bulwark is played with keyboard and mouse.

#### Swarm Watch

![Swarm Watch: the first queen with her brood, the team spread over the arena](../assets/screenshots/en/party-swarmwatch.webp)

A cooperative arena game for one to eight players. Everybody stands in one arena that is visible as a whole and holds out against **20 waves** of creatures coming in from the rim. In waves 5, 10, 15 and 20 a **queen** leads the swarm. Bigger teams face more creatures and a tougher queen.

Whoever runs out of health lies on the floor: if a teammate stands next to them for about two seconds (green circle), they get up with 40 % health. With everybody down the match is lost. At the end of a wave the fallen get up with half their health and the others heal a quarter.

![Picking an upgrade after a wave](../assets/screenshots/en/party-swarmwatch-pick.webp)

Swarm Watch has the same **upgrade tree** (see Bulwark), with weapons and turrets. **Q** or the buttons below the arena switch the weapon; a **turret** shows up as an extra upgrade after a wave once it is unlocked, stands where you stood when you picked it, shoots on its own until the round ends and cannot be hurt (two per kind and player at most).

| Swarm Watch path | Step 1 | Step 2 | Step 3 |
|---|---|---|---|
| Firepower | Shotgun (five pellets, short range) | Sentry turret (shoots nearby creatures) | Railgun (slow, heavy, pierces) |
| Ordnance | Grenade launcher (bursts on impact) | Pulse turret (hits everything around it) | Burst gun (very fast, weak shots) |
| Support | Lancer turret (long range, heavy shots) | Medic turret (heals the team around it) | Twin gun (two parallel shots) |

After every wave each player picks one of three **upgrades**, by click or with 1 to 3. The next wave starts when everybody has picked, at the latest after 25 seconds (the game then picks for those who did not).

| Upgrade | Effect | at most |
|---|---|---|
| Damage | shots hit 25 % harder | – |
| Rapid fire | 18 % faster firing | 5 |
| Spread | one more shot | 3 |
| Piercing | shots go through one more creature | 3 |
| Blast | hits burst and reach the creatures nearby | 3 |
| Guard orb | an orb circles the figure | 3 |
| Vigour | 25 more health | – |
| Regrowth | slow healing | 3 |
| Boots | 10 % faster movement | 4 |
| Quick dash | the dash is ready sooner | 3 |
| Medic | help up faster and with more health | 2 |

| Key | Action |
| --- | --- |
| WASD or arrows | move |
| Mouse, hold the button | aim and fire |
| Space | dash (briefly untouchable) |
| 1–3 | pick an upgrade |

Who joins while a wave is on watches and steps in with the next pick, with as many upgrades as the others have. If somebody goes offline, their place stays and the others play on. At the end the list beside the arena ranks everybody by creatures dealt with and help given. In kids mode the creatures are friendly blobs that are caught with soap bubbles. Swarm Watch is played with keyboard and mouse.

#### Cooperative planning games

Open a room and start alone or together. Join at any time, including after a disconnect. Select the room again to rejoin. Progress stays with the group while someone remains in the room. Kids mode changes pictures, words and sounds on that device. Numbers, routes, costs and goals stay the same. Select a highlighted tool and click a site. For links, click both ends in turn. Click the starting point again to cancel.

##### Metro Link

![Metro Link](../assets/screenshots/en/party-metrolink.webp)

Everybody may edit the whole network. Every link costs two credits. A dashed preview shows the others the planned target, and the start stays reserved for twelve seconds. Mark bottlenecks with a flag. The number after the station symbol counts people waiting, the arrow shows the next destination. Hover a stop to see all destinations. If there is no way, connect the stations.

- **Parallel lines:** Different colours may link the same two stops and then run side by side. **Remove** takes the colour you built with last first, otherwise the newest.
- **Map:** The mouse wheel zooms up to three times onto the point under the pointer; drag to move the map.
- **Trains:** As soon as a colour has its first link, a train runs there. It takes four seconds per link, turns back only at an end and at a junction takes the way it has not used for the longest time. More trains cost five credits, at most three per colour. A separate segment of the same colour needs its own train: it shows **No train**, and the next train bought in that colour runs there.
- **Riding:** Passengers board if the next stop brings them closer to their destination, otherwise they change trains. The number at a train shows load and seats: the engine carries four people, every wagon six.
- **Wagons:** After every game week (60 seconds) a spare wagon is ready. Attach it with **+ Wagon** in the train list, at most four per train.
- **Upgrades per train:** **Faster** cuts the ride to three seconds (6 credits), then two (10 credits). **Double deck** (8 credits) doubles the seats of all wagons of the train, including ones attached later.
- **Rebuilding:** If you remove the link a train is on, it returns with its passengers to the last stop.

Carry 140 passengers. If 18 or more wait at one stop, you have 20 seconds to bring every queue below 18. Every game week has a rush hour and a closure; trains do not call at a closed stop. Vote for extra money or an extra wagon. A tie gives money.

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

##### Rommé

![Rommé table with melds laid out](../assets/screenshots/en/party-romme.webp)

2 to 6 players, two decks of 52 cards and six jokers, 13 cards each. A turn: **draw**, meld, **discard**. The status line names the next step.

- **Draw:** from the stock or the top discard (not discard it again right away).
- **Melds:** a set of 3–4 cards of one rank in different suits, or a run of at least 3 cards of one suit. The ace counts low (A-2-3, 1 point) or high (Q-K-A, 11 points). Jokers fill gaps, but a meld never holds more jokers than real cards, and a run never two side by side.
- **First meld:** at least 30 points **without jokers**, possibly from several groups. Click the cards, **Set group aside**, then **Meld**; the buttons show the points.
- **Knocking:** whoever is not on turn may knock for the open discard (not for one they threw themselves). The player on turn comes first: if they take the card, the knock lapses; if they draw from the stock, the knocker gets the discard and **two stock cards**. After the player on turn, whoever knocked first has the claim. The turn order stays. With two cards or fewer in the stock it is not possible.
- **After that:** choose a card and click a meld on the table to **add** it, or to **swap** a joker for the card it stands for. A joker leaves a set only once the set is complete with four cards.
- **End:** whoever has melded and added everything and **discards the last card** wins; a joker may only be discarded when nothing else is left. The others score their hands as penalty points (2–10 face value, picture 10, ace 11, joker 20). Going out in one turn without having melded before (**Hand-Rommé**) doubles them. When the stock is empty the discards are reshuffled; after the third time the deal is counted as it stands.

The rules follow the Rommé order of the German Skat association; the 30 points without jokers and knocking are house rules. Simplified are the scoring (penalty points instead of game points, no Super-Rommé), the reshuffle of an empty stock, and that a swapped joker need not be played at once.

### Seat plan

![Seat plan with two tables](../assets/screenshots/en/party-seats.webp)

The **Seats** tab shows who sits where. An admin ticks **Draw the plan**, sets columns and rows (up to 20 × 20) and clicks fields to add or remove seats. Everyone clicks a free seat to sit there; claiming another one moves. Each taken seat shows nickname, IP address and whether that device is online. Click a taken seat for **Test connection**, which starts a [network diagnostics](#network-diagnostics) test to it. Admins can free any seat, and with **Seat a player** they pick somebody from the list and click a seat to put that person there; a person who sat on the seat swaps places with them, and a seated player simply moves. The plan is kept when the server restarts.

### Schedule

![Schedule with a running game and two days](../assets/screenshots/en/party-schedule.webp)

The **Schedule** tab is the plan of the party: a calendar with one column per day, a line for every grid step and a line for the current time. Everyone sees it. Below the toolbar, cards show what is **Now** and what comes **Next**, with the buttons to take part:

- **Start game** starts the planned game on this device. If someone in the lobby already plays it, the button reads **Play too (Name)** and joins that game like the lobby's **Play too**.
- If the game is missing here or has an update, the button leads to the game page to install it first. The card says which. Admins also see how many of the devices that reported are ready (for example **3/8 ready**).
- A planned [minigame](#minigames) has **Open minigame** instead; install check, ready check and the highlight in the game list do not apply to it.
- **Open tournament** appears when the entry is linked to a [tournament](#tournaments).

In the game list, a game that is in the plan right now has a glowing frame and a **Now in the plan** badge; a game that starts within 30 minutes has a **Soon in the plan** badge. The tab shows **now** while an entry runs.

![Editing an entry](../assets/screenshots/en/party-schedule-edit.webp)

The server machine and admins build the plan:

- **Start, End and Grid** set the length of the plan (up to 7 days, so it may cross midnight) and the grid: 2 hours, 1 hour, 30 or 15 minutes. Entries snap to the grid. Changing the grid moves nothing that exists.
- **Drag** an entry to move it, also to another day; **drag its lower edge** to change the length; click an **empty slot** or **New entry** to add one. The arrow keys move a selected entry by one grid step, Shift and the arrow keys change its length. An entry that ends exactly at midnight cannot be stretched by pointer, because the pointer leaves its day; use Shift and the arrow keys or the editor. Entries may overlap and then stand side by side.
- Clicking an entry opens the editor: type (game, break, meal, ceremony, other), game from the library or a minigame (optional: without a game the entry is a free slot, and start, join, install check, ready check and the highlight in the game list do not apply), title (empty: the game's name; required without a game), start and end, note, colour and a linked tournament.
- **Delay by 15 / 30 min** and **Earlier by 15 min** shift everything that has not started yet, for when the party runs late. Entries that already started keep their time.
- **Reminder** sends a toast to everyone the chosen minutes before an entry starts, and another one when it starts. With **Ready check at the start of a game** the server also opens a [ready check](#game-vote-and-ready-check) for a game entry at its start, unless another check is open. Entries are announced once, also across server restarts; a start that was missed while the server was down is not announced afterwards.

For the server machine and admins, **Export (.ics)** downloads the plan as an iCalendar file (UTC times) for any calendar app; **Print** prints a list by day. The plan is kept in `lan/party-schedule.json` on the server and survives restarts.

While a minigame is running (your own too), the tab of that game glows green, and the start page shows a button above the games for each running minigame that leads straight there.

#### Space Engineer

![Space Engineer: the crew builds a colony on a distant planet](../assets/screenshots/en/party-colony.webp)

A cooperative 3D building puzzle for up to six players. In spacesuits and under low gravity the crew flies over a foreign planet and builds a colony, part by part. There are six part types (foundation, frame, wall, window, roof, equipment), and **everybody holds different ones**, so a building is only finished together. Bots fill the crew up to three and make room for people who join.

Fetch a part at the landing pad (keys **1–6** or with the mouse, see below), fly to its glowing place, turn it with **R** until it fits and set it with **E**; **X** puts it away. Parts need support: a frame needs the foundation below, a roof needs the frames or walls. **WASD** flies, **Space** rises, **Shift** sinks, and the mouse or the arrow keys turn the view. Every building is generated anew. With a gamepad the left stick flies, A rises, B sinks, X sets, Y turns, LB/RB look around and LT/RT take a part.

**Finding the way:** a green arrow above your astronaut shows where to go next: to the place for the part in your hand, to the landing pad while one of your part types is needed, else to the nearest building site. The map at the top left turns with your view and shows you (white wedge), the target (green), buildings, landing pad (yellow), terminal and the others.

**Mouse:** a click on the landing pad flies there and opens a small menu asking which part to take. With a part in hand, a click on a glowing place flies there and sets it; the right mouse button (or **Turn**) turns it. Any flying key cancels the approach. **Move landing pad** (or **L** for “here”) brings the pad closer to the building sites; it needs some distance to buildings and to the terminal.

![Space Engineer: the panel of the shipyard with the ship stages and the conditions of the next one](../assets/screenshots/en/party-colony-building.webp)

A click on a building shows what it makes, uses, stores and supplies, whether it is connected to the rail tubes, and every condition of its next level (✓/✗) with the button that starts the upgrade. Higher levels (from 4) need a research lab that is far enough, and apart from power plants and stores also enough power.

**Rail tubes** connect every finished building with the terminal in the middle. An automatic building crew lays them on its own, one after the other, independent of players and bots. Connected works make a quarter more, and you see the goods riding on the tubes.

The list beside the view chooses what is built next; at most two sites are open at a time:

- **Supplies:** ice wells (water), oxygen plants, fields, canteens and living quarters. The colony only grows as far as the scarcest of these allows; the panel names what is missing.
- **Materials:** ore mines, smelters (iron from ore) and tree domes (wood). Buildings and upgrades cost iron and wood.
- **Power:** solar plants (strong in summer), wind turbines (strong in winter), geothermal plants (steady), batteries and hydrogen plants, which store summer surplus for winter.
- **Warehouses** add room for every good.
- **Spaceflight:** research lab (research), alloy works (alloy from iron and ore), fuel refinery (fuel from water), factory (machines) and the shipyard. They build on one another; a lock in the list names what is still missing. Alloy works, factory and refinery leave a reserve of iron and water.
- **Shield generators** hold the air in and stop meteorites. An unshielded hit knocks parts off a building, which the crew repairs.

Summer and winter alternate; in winter heating needs extra power or wood. Finished buildings can be **upgraded** together, which adds parts and output. There are two goals: **1,000,000 residents** and a **spaceship**. The shipyard builds it in four stages (hull, tanks, engines, cockpit), then 500 fuel are loaded and somebody launches it. The colony goes on afterwards. The round ends when the last person leaves it; if nobody has had it open for a minute and a half, it ends too, bots or not. It is saved in both cases. The colony is saved for the player who opened it (in a game run on a player's computer, on that computer) and continues when they open it again. **Reset** gives it up and lands on a new planet.

## Firewall ports

| Port | Protocol | Needed on | Purpose |
| --- | --- | --- | --- |
| `28384` | UDP | server | LAN server search and pairing |
| `28385` | TCP | server and clients, only with `lan_party` on (clients: hosted minigames and the connection test) | LAN party (lobby, chat, votes, food & drinks, flyers); minigames on a player's computer |
| `4433` | UDP | server and clients | LLNG Share data transfer between computers |
| `28386` | UDP | clients | replies to the broadcast server search |
| `28387` | TCP | server, only with the big screen view switched on | web page for projector and TV |
| `67`, `69`, `4011` | UDP | server, only with network boot | DHCP/proxyDHCP, TFTP and PXE boot service (see [Network boot](netboot.md)); plus `53` UDP/TCP for the optional DNS |
| `28390` | TCP | server, only with network boot | boot menu and image files over HTTP (port changeable) |

The server answers from exactly the address the client asked, also when it has several networks (Docker bridges, VPN, Hyper-V); otherwise a client firewall would drop the reply. On Windows servers, the reply comes from the address Windows picks, so open `28386/udp` on clients there. Clients resend their search request three times within one second and log each search as `lan_discovery_search` (target, reply port, servers found); the server logs `lan_discovery_answered`.

Clients send the broadcast search from UDP port `28386`. Firewalls do not treat the server's reply as an answer to a broadcast, so a client with "deny incoming" needs this rule; a search for a known IPv4 address and pairing work without it. While a search runs, **Cancel search** stops waiting so you can enter the server's IPv4 address right away. If `28386` is busy, LLNG searches from a random port, and only the manual IP search is reliable.

LLNG Share uses `share_listen_port` from `config/core.json` (or `LLNG_SHARE_LISTEN_PORT`), default `4433`. If the port is taken, it uses a free one. Downloads also work without an open port; the rule lets other computers reach this one directly.

**Automatic setup:** the Windows setup and the Linux `install.sh` (with an active ufw or firewalld) open all four ports. The Windows setup also allows incoming connections to its bundled `llng-share.exe` (rule `LANLauncherNG Share`), so Windows does not ask on the first start. If the rule for `llng-share.exe` is missing at a start, for example after an update from a version with Ouisync, LLNG asks for administrator rights and creates the rules before LLNG Share starts (once per version). The Linux updater opens `4433/udp` in an active ufw or firewalld when it runs with root rights. Uninstalling removes all of these rules. Exception: an uninstaller written by a setup older than 0.8.014 does not know the LLNG Share rules and leaves `LANLauncherNG Share` and `LANLauncherNG UDP 4433` behind; run a current setup once before uninstalling to replace it. Updates from inside the launcher before 0.8.018 removed the uninstaller altogether; a setup run brings it back. LLNG also checks the rules this device needs for its current role at every start and under **Settings → LAN mode**:

- If rules are provably missing (Windows, or firewalld), a banner appears at the top: **Set up firewall rules** adds them after one administrator confirmation (UAC on Windows, a pkexec password prompt on Linux); **Later** hides the banner until the missing ports change.
- With ufw, the rules cannot be read without root. LLNG then shows which ports it needs and offers the same button, but no banner. Adding a rule that already exists is harmless.
- On Windows, LLNG reads the rules from the firewall's registry data (falling back to `netsh … show rule`) and creates them with a small LLNG helper that runs `netsh` after the UAC prompt, the same commands the installer uses. It does not use PowerShell, which antivirus programs such as Avast may block as suspicious.
- With the firewall turned off, LLNG shows no hint.
- Without `pkexec` (for example on a server without a desktop), add the rules manually as below.

Linux with ufw:

```bash
```bash
# server
sudo ufw allow 28384/udp
sudo ufw allow 28385/tcp
sudo ufw allow 4433/udp
# clients
sudo ufw allow 4433/udp
sudo ufw allow 28386/udp
sudo ufw allow 28387/tcp   # only a server with the big screen view
```

Linux with firewalld: `sudo firewall-cmd --permanent --add-port=28384/udp --add-port=28385/tcp --add-port=4433/udp --add-port=28387/tcp` on the server, `sudo firewall-cmd --permanent --add-port=4433/udp --add-port=28386/udp` on clients, then `sudo firewall-cmd --reload`.

Windows (administrator prompt), one rule per port, for example:

```powershell
netsh advfirewall firewall add rule name="LLNG Share" dir=in action=allow protocol=UDP localport=4433
```

Use `protocol=UDP localport=28384` and `protocol=TCP localport=28385` on the server and `protocol=UDP localport=28386` on clients.
Use `protocol=UDP localport=28384` and `protocol=TCP localport=28385` on the server and `protocol=UDP localport=28386` on clients.

## File direction and peer seeding

The server is authoritative for shared game sources. It publishes updates; client-side edits and deletions are not sent back. A client with a complete channel can serve other clients, also while the server is offline.

A game is downloaded only when a player requests it and installed once the channel is complete. **Remove downloaded data** deletes that client's channel files while leaving the installed game in place.

## Resilio and LLNG Share network controls

Under **Settings → Network & LAN → Network and Service** the same two actions exist for both providers; starting and stopping the services and the status details are under **Sync & Provider**.

The Settings actions **Resilio LAN Mode** and **Resilio Internet Mode** apply or remove host firewall restrictions for Resilio traffic. The Linux firewall action may ask for administrator authentication. On Windows, changing a public network profile to private requires administrator privileges.

The Settings actions **LLNG Share LAN Mode** and **LLNG Share Internet Mode** work the same way for the bundled LLNG Share program (firewall rules `LANLauncherNG Share LAN ...` on Windows, chain `LLNG_IROH_LAN` on Linux; multicast stays open for the LAN search). LAN mode also turns public lookup and relays off; Internet mode turns them on again and removes the rules.

## Troubleshooting

- **Provider is not running:** check the provider badge and the Sync & providers tab. The library location must be saved before sync can start.
- **Resilio is not installed:** LLNG marks the optional provider as blocked and skips its throughput metrics request, so missing Resilio does not produce repeated metrics errors in the log.
- **Resilio shows an API error while its process is running:** LLNG probes the local API several times and, if it remains unreachable, stops and starts the stuck Resilio process. The background watchdog retries recovery with a 20-second minimum interval while sync is desired; a healthy API response cancels the restart. A Resilio that LLNG has just started counts as "starting" for up to 60 seconds until its API answers, and is not restarted in that time.
- **Server discovery fails:** confirm that the devices can reach one another on IPv4 and that the server is running in Server mode. Try entering its IPv4 address manually.
- **Pairing fails:** check that the current code has not expired or been renewed and that LLNG Share is running on both devices.
- **Why was a provider (re)started?** The watchdog only starts a provider whose process is gone; slow or stalled downloads never trigger a restart. The first start is logged as `sync_watchdog_provider_start provider=…` (INFO), a later one as `sync_watchdog_provider_restart_triggered provider=… state=… reason=…` (WARNING).
- **Shutdown takes long:** every shutdown step is logged as `app_shutdown_phase phase=… elapsed_ms=… total_ms=…`, each provider as `sync_provider_stopped provider=… elapsed_ms=…`.
- **The window is slow during a fast download:** LLNG Share runs with lower CPU and disk priority and the window caches tile images, so the launcher stays usable while the library drive is busy. If it is still sluggish, keep the library on a different drive than the system and the catalog data, or limit the number of parallel downloads.
- **A download waits for a source:** neither the publisher nor a peer that has the files can be reached. Check the internet connection (or, in LAN mode, that another computer with the files runs), the firewall and `data/logs/llng-share.log`.
- **Catalog does not update:** check that the server shares `locallansync` and that the client has completed its initial sync. Invalid or incomplete JSON leaves the previous catalog active.
- **A game does not appear:** confirm the folder is shared, has valid metadata, and does not duplicate a game ID already in a catalog.
- **A game stays unavailable:** verify that the share still exists on the server. LLNG preserves installed copies but pauses unavailable folders.

## Developer interface

The provider abstraction is implemented under `src/core/sync`. LAN discovery and pairing are handled by `src/core/sync/lan_discovery.py`; LAN index publication and import live under `src/core/catalog`.

Relevant routes:

- `GET /sync/status`, `GET /sync/speed`, `GET /sync/providers`
- `GET /sync/providers/iroh/channels`
- `GET` and `POST /lan/games` for inventory, sharing, and pairing actions
- `GET /party/status`, `GET /party/events` (Server-Sent Events) and `POST /party/action` with `{ "type": "<area>.<action>", "payload": {} }` for the LAN party connection. The code lives in `src/core/party`. On the server these act as the admin client; on a client they go through the relay to the server's `/party/v1/events` and `/party/v1/actions`. Built-in actions are `party.ping`, `presence.list`, `identity.set_nickname` and `identity.revoke` (server only), plus `chat.send`, `chat.history`, `chat.delete`, `chat.mute` and `announcement.send` (the last three server only), which publish `chat.message`, `chat.deleted`, `chat.muted` and `announcement.posted`, and `activity.set` (publishes `activity.updated`; `presence.list` includes each member's `activity`). Votes use `vote.start|cast|close|cancel|state` and `ready.start|respond|cancel` (events `vote.started|updated|closed|cancelled`, `ready.started|updated|finished`). The tally uses `tally.*` actions (event `tally.changed`). The schedule uses `schedule.state|settings|add|update|remove|shift|install_report` (events `schedule.changed|reminder|started|install`; all but `state` and `install_report` need admin rights), the local action `local.schedule_install` (reports this device's install state of the planned games) and `GET /party/schedule.ics`. Food uses `food.*` actions (events `food.changed`, `food.status`, `food.notice`) plus binary routes: `POST /party/upload/flyers[?replace=<id>]` locally, `/party/v1/upload/flyers` on the LAN listener (8 MB, type checked by file signature), and `GET /party/files/flyers/<id>` (LAN: `/party/v1/files/flyers/<id>`). The local-only actions `local.share_activity`, `local.join` and `local.ready_respond` (adds this device's install state) never reach the server as such. Features add their own with `PartyService.register_action`; the frontend subscribes with `onPartyEvent(type, handler)`. Minigames use a channel of their own so their frequent updates never delay chat or orders: they register with `PartyService.register_game_action` (separate rate limit, 40 per second per device instead of 20), publish on `PartyService.game_bus` (256 events), and clients receive them through `/party/v1/games` and locally `GET /party/game-events`; after a gap the game stream sends `games.resync` instead of `party.resync`. Since LLNG-415 the minigames run over WebSockets on every hop, so they occupy none of the browser's six connections to the launcher and every action and event shares one connection: the window talks to its launcher over `GET /party/ws` (requests `{id, type, payload}`, answers `{reply, result}`, events `{event, id, data}`, resume with `?last=<event id>`; it also carries the window's other party actions), and launchers talk to the server or to a device that hosts a game over `GET /party/v1/games/ws` inside the masked LAN connection (an action forwarded for another player carries that player's ticket as `token`). A window whose socket fails three times in a row takes game events from `GET /party/game-events` again and sends actions with `POST /party/action`; a launcher whose peer does not know the socket path (older version) uses the stream and HTTP actions for five minutes.
- `POST /platform/resilio-network-mode` with `{ "mode": "lan" | "internet" }`
- `POST /platform/iroh-network-mode` with `{ "mode": "lan" | "internet" }`

Provider paths and connection settings can be overridden in `config/core.json`. A binary path that points into the bundled folder of the other platform (`vendor/bin/linux-x64/` on Windows, `vendor/bin/windows-amd64/` on Linux) is ignored and the platform's own bundled binary is used; update packages serve both platforms and therefore name no binary paths. LLNG Share keys are `share_binary_path`, `share_state_dir`, `share_log_path`, `share_listen_port` and `share_network` (`n0` or `mdns`); `lan_mode` selects Client or Server behavior. Resilio keys include `sync_binary_path`, `sync_config_path`, `sync_api_url`, `sync_api_key`, and `sync_license_key_path`. Environment overrides are documented in the sample configuration and release tooling.

On Windows, LLNG passes Resilio the absolute `sync_config_path`. The packaged config lives at `config/resilio/config.json`, while Resilio starts with the install directory as its working directory; passing only `config.json` would make it look in the wrong directory.

Before Resilio starts, LLNG resolves `storage_path` and `pid_file` against the installation root, creates their parent directories, and writes both absolute paths into the runtime config. This also handles Windows installs where the installer does not preserve empty `data/sync` directories.

On Linux, the installer and elevated directory-swap updater assign `config/resilio/` and its contents to the launcher account and grant that account write access. Resilio saves `config.json` by creating a temporary sibling file and atomically replacing the original, which requires directory write permission in addition to write permission on the JSON file.


### Changing the library folder

Titles are read again at once; no restart is needed. LLNG ends the syncs of the old folder (in LLNG Share and Resilio), then creates and syncs the provider folders (for example `ng_provider` and the legacy provider's folder) in the new one. Everything else is used as it lies in the new folder: running downloads and updates don't start there by themselves either. **Re-Add Games to Sync** adds games that already hold a download back to the sync. No files are moved or deleted; to take the library along, move it before changing the path. A LLNG Share channel always has exactly one folder.
