# Using LANLauncherNG

This guide covers the normal player workflow and the quickest way to share a game library at a LAN party. The interface is available in English and German; choose a language in the top bar.

## First setup

1. On the first launch, complete the Welcome wizard. Afterwards, open **Settings** to review your setup.
2. Set your player name and choose the library location. On Windows, choose the drive letter; on Linux, choose a path with enough free space.
3. Leave **Launcher mode** set to **Client** unless you are preparing the computer that will host the LAN catalog.
4. Save the settings. If your installation uses a sync provider, check its status badge at the top of the window. A stopped provider cannot download game files.

The library is where synchronized game data is stored. Changing the library path later does not move existing files for you.

The first-run wizard summarizes the distribution choices. OpenSourceGameIndex games use the bundled LLNG Share provider and do not require pairing with an owner. Resilio remains an optional legacy provider when supplied and configured for your event. Custom games shared by an LLNG computer use the separate private LAN Server mode and its pairing code.

### The game folder on Windows

LANLauncherNG keeps games in the folder `LAN` on the drive you choose and creates it when you save. The launcher runs without administrator rights. If Windows refuses the folder, choose **Create with administrator rights**: after one Windows confirmation the folder exists and all users of the computer may change it.

**Who plays what:** in a LAN party, games somebody is playing right now are marked on the start view with a glowing green frame and the badge **Playing now**; hovering shows the names. The button **Being played** shows only these games. Whoever switched off sharing their activity does not appear.

## Find and play a game

![Game library with the selected game's details](../assets/screenshots/en/library.webp)

1. Use the search, category, and status filters above the game list. Select a game to see its description, version, links, and current state.
2. For a game that is not on disk, choose **Start Sync**. LAN games download when requested; the launcher then installs them automatically when synchronization finishes. With **Sync archives only** enabled, use **Install Anyway** after the archive is ready. If a game is downloaded completely but not installed (for example after a failed installation), **Install Now** installs it again.
   To only download a game, choose **Start sync only**: it is not installed automatically, and **Install Now** does that later. **Install Game** lifts the choice, also while the download runs. The choice is per game and kept across restarts.
3. When installation is complete, choose **Start Game**. Use **Start Server** when the game provides a separate server launch action.
4. If a game offers an update, synchronize it before launching the updated version.

You can open the library or the selected game folder from its detail panel. The game list distinguishes downloading, installing, installed, and update-available states.

While a game downloads, its tile turns from grey to color from left to right as far as the download has come. During installation an animation runs over the tile. A progress bar on the game page and in the list shows how far the archive is unpacked, and the tile shows the percentage. Before and after unpacking (checking the archive, setting up the game) the bar moves without a number. The tiles of running downloads and installations are refreshed about every two seconds while the start view is open.

The top of the cover says **Installing** with a percentage while a game is being installed. Completely downloaded games that are not installed yet show **Waiting for installation**. Only one game is unpacked at a time; the number is the place in the queue (#1 is next). A complete download that is not installed by itself, for example after **Start sync only** or after a failure, shows **Ready to install** instead. While a game is being installed, a second installation of it is refused.

The bottom of the sidebar shows how full the drive with the `LAN` folder is. If a game probably does not fit any more, the launcher asks before downloading or installing; you can continue anyway. The estimate uses the game's size entry, once for the part still to be downloaded and once for the installation. Automatic installations do not ask again.

Two arrows in a circle mark games whose sync is active: they are downloading or being passed on to others. In the state filter, **Installing** shows running and waiting installations; **Syncing** and **Not syncing** separate by sync (paused and local games count as not syncing).

![Game page while a game is being installed](../assets/screenshots/en/library-installing.webp)

## Pause distribution and syncing

- **One game:** **Pause distribution** in the detail panel takes the game out of synchronization for good, also after a restart. It is then neither downloaded (updates included) nor passed on to others. **Resume distribution** or **Start Sync** lifts the pause. A game that is already downloaded completely can still be installed.
- **Game controller in games:** while a library game runs, the launcher no longer moves its focus with the controller, so the game has it for itself. For games without controller support, **Game controller as keyboard in games** (Settings → Library, Linux only, off by default) lets the pad press keys: stick and d-pad arrows, A space, B Escape, X E, Y F, LB Q, RB R, Select Tab, Start Enter. It reads the first joystick (`/dev/input/js*`) and needs write access to `/dev/uinput`; the controller is not taken away from the game, so leave the option off for games that read it themselves.
- **While playing:** the option **Pause syncing while playing** (Settings → Library) stops the sync services while a library game runs, which also frees their memory. They start again about 30 seconds after the game has ended. Installing stays possible during the pause. Downloaded content is already on disk as files. Sync that you stopped yourself stays stopped, and a manual start during the game is kept. A LAN server supplies no other computer during that time.

![Setting to pause syncing while playing](../assets/screenshots/en/settings-library.webp)

## Statistics for the LAN page

The launcher reports the computer name, network address (MAC), player name, system data and the running game to the LAN page (`stats_url`, by default `http://launcher.lan/stats.php`). The transfer is not encrypted. Switch it off with **Settings → Library → Send statistics to the LAN page**.

## Join a LAN game library

The LAN host must be running LANLauncherNG with LLNG Share available, have its library ready, and be on the same reachable network as the clients. LLNG handles discovery and pairing directly; LLNG Share carries the catalog and the selected games.

1. On the client, open **Settings → Network & LAN**, choose **Client** under **Launcher mode**, and save.
2. Select **Find LAN servers**. If the broadcast finds nothing (some networks block it), the launcher asks the address that the name `launcher.lan` resolves to before it gives up. If that does not find the host either, enter its IPv4 address and search again.
3. Select the intended server, enter the four-digit approval code shown in that server's settings, then choose **Connect to server**.
4. Wait for the private catalog to download. The shared catalog appears in the game list. Select a game and choose **Start Sync** to fetch its files.

Ask the host for the code over a trusted channel. A code is valid for three days and can be used by multiple clients. The host can renew it from Server settings; renewal immediately invalidates the old code. Pairing requires the server to be online, but once synchronized the client keeps its catalog copy and can use it while the server is offline.

Downloads are one-way. Metadata, media, and the original archive stay in the game folder's `.iroh`; LLNG extracts the archive into writable `local/`. Local settings and extracted files are not sent back to the server. A client with a complete download also serves other clients, even after the host goes offline.

## Host a LAN game library

![Network & LAN settings on the server with devices and the approval code](../assets/screenshots/en/settings-network.webp)

Use a computer with the game files already present and enough disk space to serve clients. Server mode includes the normal client features.

1. In **Settings → Network & LAN**, change **Launcher mode** to **Server** and save. The server must remain running while new clients pair.
2. In the LAN game list, choose **Share folder** for each game folder you want to offer. LLNG hides folders already owned by another provider or by a local game entry.
3. For a folder without metadata, choose **Create metadata**. Fill in at least a unique game ID and title; add a description, version, launch file, links, and cover as needed. Save the metadata, then share the folder. LLNG writes `metadata.json` in the game folder and publishes it in the LAN catalog.
4. In LAN server settings, select which catalog games clients can see, set event links, and save. A disabled game is hidden from clients unless it is already installed there. The **LAN Links** menu at the top of the window only appears when at least one link is set.
5. Under **Settings → Network & LAN**, choose **Show approval code** and provide the displayed code to players. Use **Renew approval code** to replace it. With **Allow connecting without a code** (off by default) a client that finds exactly this one server connects without typing the code; as soon as several servers answer, the code is needed again. Nobody checks the device in that mode, so use it only on a LAN party where everybody is welcome. The text above the launcher mode then says that new devices are added automatically.

The server's LAN catalog and server settings are published through LLNG Share from `locallansync/.iroh`. Clients receive game descriptions and images from that catalog; games are downloaded only when requested. You do not need to edit `game.db` or distribute database updates for LAN-only entries.

To stop offering a game, choose **Keep local** for its folder. Clients stop seeing it as available; installed copies and their files are preserved. Re-sharing the folder makes it available again.

## Kids mode

![Devices and the kids list in the LAN party admin settings](../assets/screenshots/en/settings-kids.webp)

Every device counts as an adult's until it is set as a child's. Open **Settings → LAN server** on the server, or on a client after logging in with the LAN party admin password.

1. Under **Kids list**, tick the games children may see and choose **Save kids list**. There is one list for all children. A new game stays hidden from them until you tick it.
2. Under **Devices**, choose **Set as child** for the device. **Set as adult** undoes it. The server and your own device cannot be set as a child, and only the server can do this to a device with an admin login.

The child's device then lists, installs and starts only the games of the kids list, also installed ones. It cannot log in as admin, add or edit own games, change providers, download shared files or open "Who has what". Titles of other games can still appear in chat, votes, the schedule or as what somebody is playing. Bulwark and Arcfall show water towers, water pistols and water balloons instead of weapons; the rules are the same, so children and adults play together. In Swarm Watch the creatures are friendly blobs that are caught with soap bubbles.

The device remembers this in the file `.is-kids-mode` in its LAN data folder, so it also applies without a connection to the server. Only the server that set it can change or end it. Without that server, delete the file to end kids mode. This keeps honest children away from games; it is not protection against somebody who can delete files or start a second copy of the launcher.

## Add a game that is already installed

Choose **Add local game** in the catalog and enter a unique ID, title, and optional start file and artwork. A local entry is stored only on this computer; it does not publish or sync the game to other users. To make a game available to LAN clients, use a server-shared game folder and its metadata editor instead.

## Navigation and look

![Profile & look settings with effect options](../assets/screenshots/en/settings-look.webp)

The side navigation groups the views into **Play**, **Party** (only during a LAN party) and **System**; the arrow at the bottom collapses it to icons. The small panel above it shows how many players are online and playing, how many gigabytes of games the party devices hold and can share, and the current traffic. Sync status, traffic and the provider consoles are under **Sync & providers**. The graph behind the top bar shows recent network and disk traffic; click the speed readout to switch between lines and bars. **Settings** has categories on the left and a search field at the top. Only the rarely used Proton and runtime paths are folded under **More**; a search opens them when they match. On the server, **LAN server** holds the LAN party admin and the lists of available games and kids games side by side. At the bottom of the sidebar are the IP addresses of this computer.

**Settings → Profile & look → Interface & effects** controls the animations: effect quality (High, Low, Off), accent colour, seasonal effects (snow in December, New Year countdown and fireworks, Halloween, Easter), interface sounds, the jukebox spectrum, the network graph, the cursor trail, gamepad control, the boot sequence and **Reduce motion**. Changes apply at once and are kept per device. Animations pause on their own while the launcher window is in the background, for example while a game runs; choose **Low** or **Off** on weak hardware.

With a gamepad, the stick or d-pad moves between buttons, A activates, B goes back, LB/RB switch tabs and Start opens the LAN party dock.

In the action minigames (Rowstorm, Glowtrail, Turfline, Pulseball, Skidfire, Arcfall, Bulwark, Swarm Watch, Space Engineer) the gamepad plays the game while a round runs: stick or d-pad steer or move, A is the main action (jump, dash, fire, boost), Start pauses. In Bulwark and Swarm Watch the right stick moves the aiming cursor and RT or RB fires; in Arcfall LT holds the fine/coarse modifier and X, Y, B, LB, RB choose weapons 1 to 5. While a round runs the menu navigation is quiet; **Select** gives the gamepad back to the menu (to leave fullscreen or open the party dock) and takes it again. The setting **Gamepad control** switches both off.

## Common problems

| What you see | What to check |
| --- | --- |
| No games appear | Check the selected library, catalog availability, and provider status. A new LAN client must complete pairing and receive `locallansync` first. |
| The LAN server is not found | Confirm both computers are on the same reachable LAN. Try the server's IPv4 address and check that LLNG Share is running on the host. |
| The code is rejected | Select the right server and enter its current four-digit code. Codes expire after three days; the host can issue a new one. |
| A shared game is missing | Ask the host to share the folder and create valid metadata. The game ID must not collide with an existing catalog entry. |
| Sync does not start | Check the LLNG Share status badge and free disk space. Ask the host whether the game is still shared. |
| A Windows game will not start on Linux | Install/configure a compatible Wine or Proton runtime in Settings, then select it for the game if needed. |

For folder sharing and provider behavior, see the [sync provider reference](sync-provider.md). For Linux runtime options, see the [game workflow reference](game-workflow.md).

## Launcher window on Windows

On Windows the launcher opens in its own window (Start menu and desktop shortcut start `llng-window.exe`); the backend runs hidden, without a console window. Closing the window only hides it: the launcher keeps running and shows a tray icon. Use the tray menu **Open** to show the window again and **Quit** to end the launcher, which also installs a waiting update (without starting it again); this window has no **Stop app** button. Starting the launcher a second time shows the existing window. If the Microsoft Edge WebView2 runtime is missing, the launcher opens in an Edge, Chrome or Brave app window instead. Linux uses the browser app window as before. `run.bat console` starts the backend in a visible console for troubleshooting.

**Missing WebView2 runtime.** Windows 11 has the Microsoft Edge WebView2 runtime; Windows 10 may not. If it is missing, the launcher asks once at the start whether to install it (Windows then asks for administrator approval) and restarts in its own window afterwards. If you answer No, the question is not asked again (delete `data\webview2-install-declined` to bring it back) and the launcher uses a browser app window. **Offline LAN parties:** the installation downloads the runtime from Microsoft, so keep the WebView2 *standalone installer for x64* (`MicrosoftEdgeWebView2RuntimeInstallerX64.exe`, from Microsoft's WebView2 download page) at hand and put it into `vendor\installers` of the program folder or into `ng_provider\tools\webview2` of the game library; the launcher then installs from there without internet access.

**Installing updates.** When an update is available, an orange hint appears in the top bar. Click it (the tooltip says so) to close LANLauncherNG, install the update and start the launcher again. Without the Windows window, "Stop App" also installs a waiting update, but does not start the launcher afterwards.

**First start.** While the repository with the game list is still downloading, the list shows a placeholder tile "Loading repository" with the share already loaded in percent. The list is read as soon as it has arrived, and the tile stays until the games are shown.

## Install or sync does not start: folder problems

Before a download, installation or update, LLNG checks that the game folder can be written. If it cannot, the game page names the folder: give your user write permission for it. If the drive of the folder is not available (Windows error 433, for example a removed or disconnected drive), connect it or choose another drive for the game library in **Settings**.
