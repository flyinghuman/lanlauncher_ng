(() => {
  const state = {
    locale: localStorage.getItem("llng.locale") || "de",
    dictionary: {},
    query: "",
    sort: "title",
    order: "asc",
    installed: "all",
    genreId: "all",
    genres: [],
    viewMode: localStorage.getItem("llng.view_mode") || "grid",
    gridTileSize: localStorage.getItem("llng.grid_tile_size") || "medium",
    page: 1,
    pageSize: 0,
    playing: new Map(),
    playingOnly: false,
    total: 0,
    catalogItems: [],
    listSyncStatus: {},
    listSyncPollBusy: false,
    topTrafficMode: localStorage.getItem("llng.top_traffic_mode") || "bar",
    topTrafficHistory: [],
    topTrafficSample: {
      download_bps: 0,
      upload_bps: 0,
      disk_read_bps: 0,
      disk_write_bps: 0,
      disk_total_bps: 0,
    },
    rescanStartBusy: false,
    rescanMonitorRunning: false,
    selectedGameId: "",
    selectedGame: null,
    selectedGameSync: {
      active: false,
      progress_percent: 0,
      install_state: "missing",
      sync_state: "missing",
      installed: false,
      needs_update: false,
      down_eta: 0,
      down_speed: 0,
      upload_speed: 0,
      down_status: 0,
      install_console_lines: [],
    },
    selectedGameStatus: {
      server_start_exists: false,
    },
    syncStatus: {
      provider: "none",
      running: false,
      state: "disabled",
      pid: null,
      last_error: "",
    },
    lanGameInventory: {
      root_path: "",
      folders: [],
    },
    selectedGameLaunchSettings: {
      linux_runtime_override: "",
      linux_leave_terminal_open: false,
      effective_linux_runtime: "wine",
    },
    winetricksCatalog: {
      packages: [],
      default_selected: [],
    },
    selectedGameWinetricksPackages: [],
    selectedGameProviderType: "",
    extraSyncItems: [],
    extraSyncEditingOriginalId: "",
    localGameEditingOriginalId: "",
    serverFolderEditing: null,
    syncRunning: false,
    logsPaused: false,
    logsLoading: false,
    logsSourceFilter: localStorage.getItem("llng.logs_source_filter") || "all",
    logsLimit: localStorage.getItem("llng.logs_limit") || "200",
    logsEntries: [],
    catalogRetryTimer: 0,
    catalogLoadAttempts: 0,
    catalogLoaded: false,
    catalogSyncRefreshTimer: 0,
    logsCollapsed: localStorage.getItem("llng.logs_collapsed") === "1",
    settingsCollapsed: localStorage.getItem("llng.settings_collapsed") !== "0",
    settingsDirty: false,
    activeTab: localStorage.getItem("llng.active_tab") || "home",
    activeStatusProvider:
      localStorage.getItem("llng.active_status_provider") || "iroh",
    activeProviderTab:
      localStorage.getItem("llng.active_provider_tab") || "iroh",
    shareChannelsLoading: false,
    shareChannelsLastRefresh: 0,
    shareChannelsPayload: null,
    shareOpenChannels: new Set(),
    shutdownUpdatePollTimer: 0,
    shutdownUpdateAutoCloseTimer: 0,
    shutdownUpdateSessionId: "",
    shutdownUpdateLines: [],
    shutdownUpdateRecoveryRequired: false,
    shutdownSignalSent: false,
    shutdownRestartAfterUpdate: false,
    catalogRepositoryLoading: null,
    catalogRepositoryLoadingTimer: 0,
    catalogRepositoryWasPending: false,
    updateAvailable: false,
    backendReady: false,
    storageLocations: [],
    settings: {
      nickname: "",
      theme: "dark",
      log_level: "WARNING",
      auto_start_sync: true,
      sync_only_mode: false,
      pause_sync_while_playing: false,
      gamepad_keys: false,
      send_lan_statistics: true,
      library_path_initialized: false,
      windows_game_drive_letter: "D",
      linux_install_path: "/media/library",
      linux_windows_runtime: "wine",
      linux_proton_path: "",
      linux_proton_ge_path: "",
      lan_mode: "client",
      platform: "unknown",
      effective_library_path: "/media/library",
      local_docs_file_url: "",
      local_docs_file_path: "",
      provider_interfaces: [],
    },
    launcherSite: {
      source_url: "http://launcher.lan/launcher.ini",
      reachable: false,
      last_success_at: 0,
      last_error: "",
      lan_title: "",
      lan_url: "",
      stats_url: "http://launcher.lan/stats.php",
      links: [],
      disable_games: [],
      managed_by_lan_server: false,
    },
    lanServerSettings: { settings: null, assets: [] },
    party: { role: "off" },
    partyChat: { messages: [], announcements: [], muted: [], selfMuted: false, lobby: [], unread: 0, loaded: false },
    partyVote: { poll: null, ready: null, games: [], formOptions: [], formOpen: false },
    food: null,
    tally: null,
    tallyClockOffset: 0,
    foodFlyerId: "",
    foodEditId: "",
    files: null,
    partyRights: { is_manager: false, password_set: false },
    kids: { active: false, games: new Set() },
    kidsAdmin: { children: new Set(), games: new Set(), catalog: [], dirty: false },
    filesSelected: new Set(),
    filesUploads: [],
    filesFilter: { uploader: "", name: "" },
    filesFolder: "",
    filesPreview: "",
    partyDevices: [],
    tournaments: [],
    diag: null,
    jukebox: null,
    seats: null,
    seatsSelected: "",
    schedule: null,
    scheduleOffset: 0,
    scheduleInstall: {},
    scheduleMarks: new Map(),
    scheduleMarkSignature: "",
    scheduleEdit: null,
    scheduleDrag: null,
    schedulePointer: null,
    schedulePpm: 1.2,
    scheduleSelected: "",
    minigame: "rowstorm",
    jukeboxLocalOff: false,
    jukeboxDevices: [],
    serverRemoteBeamer: false,
    serverRemoteVersion: "",
    serverUpdate: null,
    serverServices: null,
    jukeboxLoadedId: "",
    downloads: null,
    tournamentId: "",
    tournamentDrafts: {},
    tournamentEdit: "",
    tournamentMetaEdit: "",
    pages: { list: [], revision: 0 },
    pageId: "",
    pageDraft: null,
    partyDockOpen: localStorage.getItem("llng.party_dock_open") === "1",
  };

  const TOP_TRAFFIC_HISTORY_LIMIT = 2048;
  const GRID_TILE_SIZE_STORAGE_KEY = "llng.grid_tile_size";
  const GRID_TILE_SIZE_PRESETS = {
    very_small: {
      minWidth: 150,
      preferredWidth: 170,
      maxWidth: 190,
    },
    small: {
      minWidth: 170,
      preferredWidth: 200,
      maxWidth: 220,
    },
    medium: {
      minWidth: 200,
      preferredWidth: 235,
      maxWidth: 260,
    },
    big: {
      minWidth: 230,
      preferredWidth: 270,
      maxWidth: 300,
    },
    very_big: {
      minWidth: 260,
      preferredWidth: 310,
      maxWidth: 340,
    },
  };
  let topTrafficResizeObserver = null;
  let catalogResizeObserver = null;

  const el = {
    appTitle: document.getElementById("app-title"),
    appTitleLegacy: document.getElementById("app-tilte"),
    appSubtitle: document.getElementById("app-subtitle"),
    topProviderBadges: document.getElementById("top-provider-badges"),
    topActions: document.querySelector(".top-actions"),
    topTrafficToggle: document.getElementById("top-traffic-toggle"),
    topTrafficChart: document.getElementById("top-traffic-chart"),
    topTrafficReadoutDown: document.getElementById("top-traffic-readout-down"),
    topTrafficReadoutUp: document.getElementById("top-traffic-readout-up"),
    topTrafficReadoutDisk: document.getElementById("top-traffic-readout-disk"),
    topTrafficInfo: document.getElementById("top-traffic-info"),
    topTrafficInfoHint: document.getElementById("top-traffic-info-hint"),
    topTrafficInfoDownloadLabel: document.getElementById(
      "top-traffic-info-download-label",
    ),
    topTrafficInfoDownloadValue: document.getElementById(
      "top-traffic-info-download-value",
    ),
    topTrafficInfoUploadLabel: document.getElementById(
      "top-traffic-info-upload-label",
    ),
    topTrafficInfoUploadValue: document.getElementById(
      "top-traffic-info-upload-value",
    ),
    topTrafficInfoDiskReadLabel: document.getElementById(
      "top-traffic-info-disk-read-label",
    ),
    topTrafficInfoDiskReadValue: document.getElementById(
      "top-traffic-info-disk-read-value",
    ),
    topTrafficInfoDiskWriteLabel: document.getElementById(
      "top-traffic-info-disk-write-label",
    ),
    topTrafficInfoDiskWriteValue: document.getElementById(
      "top-traffic-info-disk-write-value",
    ),
    topHelpDocs: document.getElementById("top-help-docs"),
    topLinksSelect: document.getElementById("top-links-select"),
    topUpdateHint: document.getElementById("top-update-hint"),
    localeSelect: document.getElementById("locale-select"),
    stopAppBtn: document.getElementById("stop-app-btn"),
    tabHomeBtn: document.getElementById("tab-home-btn"),
    tabFoodBtn: document.getElementById("tab-food-btn"),
    tabFilesBtn: document.getElementById("tab-files-btn"),
    tabInfoBtn: document.getElementById("tab-info-btn"),
    tabSeatsBtn: document.getElementById("tab-seats-btn"),
    tabScheduleBtn: document.getElementById("tab-schedule-btn"),
    tabMinigamesBtn: document.getElementById("tab-minigames-btn"),
    tabJukeboxBtn: document.getElementById("tab-jukebox-btn"),
    tabDownloadsBtn: document.getElementById("tab-downloads-btn"),
    tabDiagBtn: document.getElementById("tab-diag-btn"),
    tabToolsBtn: document.getElementById("tab-tools-btn"),
    tabTournamentBtn: document.getElementById("tab-tournament-btn"),
    tabProvidersBtn: document.getElementById("tab-providers-btn"),
    tabSettingsBtn: document.getElementById("tab-settings-btn"),
    tabLogsBtn: document.getElementById("tab-logs-btn"),
    homePanel: document.getElementById("home-panel"),
    foodPanel: document.getElementById("food-panel"),
    filesPanel: document.getElementById("files-panel"),
    infoPanel: document.getElementById("info-panel"),
    seatsPanel: document.getElementById("seats-panel"),
    schedulePanel: document.getElementById("schedule-panel"),
    minigamesPanel: document.getElementById("minigames-panel"),
    jukeboxPanel: document.getElementById("jukebox-panel"),
    downloadsPanel: document.getElementById("downloads-panel"),
    diagPanel: document.getElementById("diag-panel"),
    toolsPanel: document.getElementById("tools-panel"),
    tournamentPanel: document.getElementById("tournament-panel"),
    providersPanel: document.getElementById("providers-panel"),
    settingsPanel: document.getElementById("settings-panel"),
    logsPanel: document.getElementById("logs-panel"),
    providerTabs: {
      iroh: document.getElementById("provider-tab-iroh-btn"),
      resilio: document.getElementById("provider-tab-resilio-btn"),
    },
    sharePanel: document.getElementById("share-panel"),
    shareStatus: document.getElementById("share-status"),
    shareChannelList: document.getElementById("share-channel-list"),
    providerFrameStatus: document.getElementById("provider-frame-status"),
    providerIframe: document.getElementById("provider-iframe"),
    providerOpenExternalBtn: document.getElementById(
      "provider-open-external-btn",
    ),
    statusOverview: document.getElementById("status-overview"),
    statusProvidersTitle: document.getElementById("status-providers-title"),
    statusProvidersDescription: document.getElementById(
      "status-providers-description",
    ),
    statusProviderList: document.getElementById("status-provider-list"),
    statusLanGamesSection: document.getElementById("status-lan-games-section"),
    statusLanGamesTitle: document.getElementById("status-lan-games-title"),
    statusLanGamesDescription: document.getElementById(
      "status-lan-games-description",
    ),
    statusLanGamesRefreshBtn: document.getElementById(
      "status-lan-games-refresh-btn",
    ),
    statusLanGamesRoot: document.getElementById("status-lan-games-root"),
    statusLanGamesStatus: document.getElementById("status-lan-games-status"),
    statusLanGamesList: document.getElementById(
      "status-lan-games-folder-list",
    ),
    searchInput: document.getElementById("search-input"),
    sortSelect: document.getElementById("sort-select"),
    installedSelect: document.getElementById("installed-select"),
    catalogContextMenu: document.getElementById("catalog-context-menu"),
    genreSelect: document.getElementById("genre-select"),
    labelGridSize: document.getElementById("label-grid-size"),
    gridSizeSelect: document.getElementById("grid-size-select"),
    rescanBtn: document.getElementById("rescan-btn"),
    installCheckBtn: document.getElementById("install-check-btn"),
    syncRemoveAllBtn: document.getElementById("sync-remove-all-btn"),
    gameList: document.getElementById("game-list"),
    viewListBtn: document.getElementById("view-list-btn"),
    viewGridBtn: document.getElementById("view-grid-btn"),
    detailEmpty: document.getElementById("detail-empty"),
    detailCard: document.getElementById("detail-card"),
    detailVideo: document.getElementById("detail-video"),
    detailImage: document.getElementById("detail-image"),
    detailGameTitle: document.getElementById("detail-game-title"),
    detailInstallingBadge: document.getElementById("detail-installing-badge"),
    detailDownloadingBadge: document.getElementById("detail-downloading-badge"),
    detailSyncingBadge: document.getElementById("detail-syncing-badge"),
    detailFullySyncedBadge: document.getElementById(
      "detail-fully-synced-badge",
    ),
    detailUpdateBadge: document.getElementById("detail-update-badge"),
    detailUpToDateBadge: document.getElementById("detail-up-to-date-badge"),
    detailProviderBadge: document.getElementById("detail-provider-badge"),
    detailGenre: document.getElementById("detail-genre"),
    detailMeta: document.getElementById("detail-meta"),
    detailDownloadProgress: document.getElementById("detail-download-progress"),
    detailDownloadProgressLabel: document.getElementById(
      "detail-download-progress-label",
    ),
    detailDownloadProgressValue: document.getElementById(
      "detail-download-progress-value",
    ),
    detailDownloadProgressTrack: document.getElementById(
      "detail-download-progress-track",
    ),
    detailDownloadProgressFill: document.getElementById(
      "detail-download-progress-fill",
    ),
    detailLinks: document.getElementById("detail-links"),
    detailLinksTitle: document.getElementById("detail-links-title"),
    detailLinksList: document.getElementById("detail-links-list"),
    detailReadme: document.getElementById("detail-readme"),
    syncStart: document.getElementById("sync-start"),
    syncStop: document.getElementById("sync-stop"),
    syncOnly: document.getElementById("sync-only"),
    distributionPause: document.getElementById("distribution-pause"),
    syncRemoveData: document.getElementById("sync-remove-data"),
    detailActionStatus: document.getElementById("detail-action-status"),
    openLibrary: document.getElementById("open-library"),
    openGameFolder: document.getElementById("open-game-folder"),
    installAnywayBtn: document.getElementById("install-anyway-btn"),
    labelDetailLinuxRuntime: document.getElementById(
      "label-detail-linux-runtime",
    ),
    detailLinuxRuntimeSelect: document.getElementById(
      "detail-linux-runtime-select",
    ),
    labelDetailLinuxLeaveTerminalOpen: document.getElementById(
      "label-detail-linux-leave-terminal-open",
    ),
    labelDetailLinuxLeaveTerminalOpenInline: document.getElementById(
      "label-detail-linux-leave-terminal-open-inline",
    ),
    detailLinuxLeaveTerminalOpenCheckbox: document.getElementById(
      "detail-linux-leave-terminal-open-checkbox",
    ),
    startGameBtn: document.getElementById("start-game-btn"),
    startServerBtn: document.getElementById("start-server-btn"),
    deleteGameBtn: document.getElementById("delete-game-btn"),
    installProtonCommonDepsBtn: document.getElementById(
      "install-proton-common-deps-btn",
    ),
    editLocalGameBtn: document.getElementById("edit-local-game-btn"),
    detailWinetricksPanel: document.getElementById("detail-winetricks-panel"),
    detailWinetricksTitle: document.getElementById("detail-winetricks-title"),
    detailWinetricksNote: document.getElementById("detail-winetricks-note"),
    detailWinetricksPackages: document.getElementById(
      "detail-winetricks-packages",
    ),
    detailWinetricksSelectCommon: document.getElementById(
      "detail-winetricks-select-common",
    ),
    detailWinetricksSelectAll: document.getElementById(
      "detail-winetricks-select-all",
    ),
    detailWinetricksSelectNone: document.getElementById(
      "detail-winetricks-select-none",
    ),
    detailWinetricksSaveBtn: document.getElementById(
      "detail-winetricks-save-btn",
    ),
    detailLocalNote: document.getElementById("detail-local-note"),
    detailWinetricksInstallBtn: document.getElementById(
      "detail-winetricks-install-btn",
    ),
    detailWinetricksRemoveBtn: document.getElementById(
      "detail-winetricks-remove-btn",
    ),
    startGameConsole: document.getElementById("start-game-console"),
    syncState: document.getElementById("sync-state"),
    syncSpeed: document.getElementById("sync-speed"),
    settingsTitle: document.getElementById("settings-title"),
    settingsSectionGeneralTitle: document.getElementById(
      "settings-section-general-title",
    ),
    settingsSectionLibraryTitle: document.getElementById(
      "settings-section-library-title",
    ),
    settingsSectionNetworkTitle: document.getElementById(
      "settings-section-network-title",
    ),
    settingsSection: document.querySelector(
      'section.settings[aria-labelledby="settings-title"]',
    ),
    settingsGeneralSection: document.getElementById("settings-section-general"),
    settingsBody: document.getElementById("settings-body"),
    settingsToggleBtn: document.getElementById("settings-toggle-btn"),
    labelAppVersion: document.getElementById("label-app-version"),
    appVersionValue: document.getElementById("app-version-value"),
    labelNickname: document.getElementById("label-nickname"),
    nicknameInput: document.getElementById("nickname-input"),
    labelTheme: document.getElementById("label-theme"),
    themeSelect: document.getElementById("theme-select"),
    labelLogLevel: document.getElementById("label-log-level"),
    logLevelSelect: document.getElementById("log-level-select"),
    autoSyncCheckbox: document.getElementById("auto-sync-checkbox"),
    labelAutoSync: document.getElementById("label-auto-sync"),
    syncOnlyModeCheckbox: document.getElementById("sync-only-mode-checkbox"),
    playPauseCheckbox: document.getElementById("play-pause-checkbox"),
    gamepadKeysCheckbox: document.getElementById("gamepad-keys-checkbox"),
    lanStatisticsCheckbox: document.getElementById("lan-statistics-checkbox"),
    labelLanStatistics: document.getElementById("label-lan-statistics"),
    hintLanStatistics: document.getElementById("hint-lan-statistics"),
    labelPlayPause: document.getElementById("label-play-pause"),
    hintPlayPause: document.getElementById("hint-play-pause"),
    labelSyncOnlyMode: document.getElementById("label-sync-only-mode"),
    lanModeSelect: document.getElementById(
      "lan-mode-select",
    ),
    labelLanMode: document.getElementById(
      "label-lan-mode",
    ),
    lanModeHint: document.getElementById(
      "lan-mode-hint",
    ),
    lanPartyStatus: document.getElementById("lan-party-status"),
    partyDock: document.getElementById("party-dock"),
    partyDockToggle: document.getElementById("party-dock-toggle"),
    partyDockTitle: document.getElementById("party-dock-title"),
    partyDockOnline: document.getElementById("party-dock-online"),
    partyDockUnread: document.getElementById("party-dock-unread"),
    partyDockBody: document.getElementById("party-dock-body"),
    partyLobbyTitle: document.getElementById("party-lobby-title"),
    partyLobbyList: document.getElementById("party-lobby-list"),
    partyShareActivity: document.getElementById("party-share-activity"),
    partyShareActivityLabel: document.getElementById("party-share-activity-label"),
    partyHostGamesRow: document.getElementById("party-host-games-row"),
    partyHostGames: document.getElementById("party-host-games"),
    partyHostGamesLabel: document.getElementById("party-host-games-label"),
    partyHostGamesState: document.getElementById("party-host-games-state"),
    partyLobbyStatus: document.getElementById("party-lobby-status"),
    partyChatTitle: document.getElementById("party-chat-title"),
    partyVoteTitle: document.getElementById("party-vote-title"),
    partyVoteBody: document.getElementById("party-vote-body"),
    partyVoteForm: document.getElementById("party-vote-form"),
    partyVoteGame: document.getElementById("party-vote-game"),
    partyVoteAdd: document.getElementById("party-vote-add"),
    partyVoteOptions: document.getElementById("party-vote-options"),
    partyVoteDuration: document.getElementById("party-vote-duration"),
    partyVoteDurationLabel: document.getElementById("party-vote-duration-label"),
    partyVoteSubmit: document.getElementById("party-vote-submit"),
    partyVoteFormCancel: document.getElementById("party-vote-form-cancel"),
    partyVoteNew: document.getElementById("party-vote-new"),
    partyVoteStatus: document.getElementById("party-vote-status"),
    partyChatList: document.getElementById("party-chat-list"),
    partyChatForm: document.getElementById("party-chat-form"),
    partyChatInput: document.getElementById("party-chat-input"),
    partyChatSend: document.getElementById("party-chat-send"),
    partyChatStatus: document.getElementById("party-chat-status"),
    partyAnnounceSection: document.getElementById("party-announce-section"),
    partyAnnounceTitle: document.getElementById("party-announce-title"),
    partyAnnounceForm: document.getElementById("party-announce-form"),
    partyAnnounceInput: document.getElementById("party-announce-input"),
    partyAnnounceLevel: document.getElementById("party-announce-level"),
    partyAnnounceSend: document.getElementById("party-announce-send"),
    partyAnnounceStatus: document.getElementById("party-announce-status"),
    partyAnnouncementPopup: document.getElementById("party-announcement-popup"),
    partyAnnouncementTitle: document.getElementById("party-announcement-title"),
    partyAnnouncementMeta: document.getElementById("party-announcement-meta"),
    partyAnnouncementText: document.getElementById("party-announcement-text"),
    partyAnnouncementClose: document.getElementById("party-announcement-close"),
    lanDiscoverySection: document.getElementById("lan-discovery-section"),
    lanDiscoveryCancel: document.getElementById("lan-discovery-cancel"),
    lanDiscoveryAddressLabel: document.getElementById("lan-discovery-address-label"),
    lanDiscoveryAddress: document.getElementById("lan-discovery-address"),
    lanDiscoveryScan: document.getElementById("lan-discovery-scan"),
    lanDiscoveryStatus: document.getElementById("lan-discovery-status"),
    lanServerLabel: document.getElementById("lan-server-label"),
    lanServerSelect: document.getElementById("lan-server-select"),
    lanPairCodeLabel: document.getElementById("lan-pair-code-label"),
    lanPairCode: document.getElementById("lan-pair-code"),
    lanPairConnect: document.getElementById("lan-pair-connect"),
    lanPairStatus: document.getElementById("lan-pair-status"),
    lanPairServerSection: document.getElementById("lan-pair-server-section"),
    lanPairOpen: document.getElementById("lan-pair-open"),
    lanPairBegin: document.getElementById("lan-pair-begin"),
    lanPairRenew: document.getElementById("lan-pair-renew"),
    lanPairServerStatus: document.getElementById("lan-pair-server-status"),
    lanServerSettingsSection: document.getElementById("lan-server-settings-section"),
    lanServerSettingsTitle: document.getElementById("lan-server-settings-title"),
    lanServerSettingsHint: document.getElementById("lan-server-settings-hint"),
    lanServerTitleLabel: document.getElementById("lan-server-title-label"),
    lanServerTitle: document.getElementById("lan-server-title"),
    lanServerUrlLabel: document.getElementById("lan-server-url-label"),
    lanServerUrl: document.getElementById("lan-server-url"),
    lanServerStatsUrlLabel: document.getElementById("lan-server-stats-url-label"),
    lanServerStatsUrl: document.getElementById("lan-server-stats-url"),
    lanServerDiscordUrlLabel: document.getElementById("lan-server-discord-url-label"),
    lanServerDiscordUrl: document.getElementById("lan-server-discord-url"),
    lanServerTs3Label: document.getElementById("lan-server-ts3-label"),
    lanServerTs3Server: document.getElementById("lan-server-ts3-server"),
    lanServerLinksTitle: document.getElementById("lan-server-links-title"),
    lanServerLinksList: document.getElementById("lan-server-links-list"),
    lanServerAssetsTitle: document.getElementById("lan-server-assets-title"),
    lanServerAssetsHint: document.getElementById("lan-server-assets-hint"),
    lanServerAssetsList: document.getElementById("lan-server-assets-list"),
    lanServerSettingsSave: document.getElementById("lan-server-settings-save"),
    lanServerSettingsStatus: document.getElementById("lan-server-settings-status"),
    labelStorage: document.getElementById("label-storage"),
    storageInput: document.getElementById("storage-input"),
    storageSelect: document.getElementById("storage-select"),
    labelLinuxRuntime: document.getElementById("label-linux-runtime"),
    linuxRuntimeSelect: document.getElementById("linux-runtime-select"),
    labelLinuxProtonPath: document.getElementById("label-linux-proton-path"),
    linuxProtonPathInput: document.getElementById("linux-proton-path-input"),
    labelLinuxProtonGePath: document.getElementById(
      "label-linux-proton-ge-path",
    ),
    linuxProtonGePathInput: document.getElementById(
      "linux-proton-ge-path-input",
    ),
    saveSettingsBtn: document.getElementById("save-settings-btn"),
    updateRollbackBtn: document.getElementById("update-rollback-btn"),
    installPrereqBtn: document.getElementById("install-prereq-btn"),
    installWineCommonDepsBtn: document.getElementById(
      "install-wine-common-deps-btn",
    ),
    syncModeLanBtn: document.getElementById("sync-mode-lan-btn"),
    syncModeInternetBtn: document.getElementById("sync-mode-internet-btn"),
    setNetworkPrivateBtn: document.getElementById("set-network-private-btn"),
    shareModeLanBtn: document.getElementById("share-mode-lan-btn"),
    shareModeInternetBtn: document.getElementById("share-mode-internet-btn"),
    extraSyncTitle: document.getElementById("extra-sync-title"),
    extraSyncAddBtn: document.getElementById("extra-sync-add-btn"),
    extraSyncImportBtn: document.getElementById("extra-sync-import-btn"),
    extraSyncImportFile: document.getElementById("extra-sync-import-file"),
    extraSyncList: document.getElementById("extra-sync-list"),
    extraSyncModal: document.getElementById("extra-sync-modal"),
    extraSyncModalTitle: document.getElementById("extra-sync-modal-title"),
    extraSyncLabelGameId: document.getElementById("extra-sync-label-game-id"),
    extraSyncGameId: document.getElementById("extra-sync-game-id"),
    extraSyncLabelKey: document.getElementById("extra-sync-label-key"),
    extraSyncKey: document.getElementById("extra-sync-key"),
    extraSyncLabelTitleEn: document.getElementById("extra-sync-label-title-en"),
    extraSyncTitleEn: document.getElementById("extra-sync-title-en"),
    extraSyncLabelTitleDe: document.getElementById("extra-sync-label-title-de"),
    extraSyncTitleDe: document.getElementById("extra-sync-title-de"),
    extraSyncLabelReleaseYear: document.getElementById(
      "extra-sync-label-release-year",
    ),
    extraSyncReleaseYear: document.getElementById("extra-sync-release-year"),
    extraSyncLabelPublisher: document.getElementById(
      "extra-sync-label-publisher",
    ),
    extraSyncPublisher: document.getElementById("extra-sync-publisher"),
    extraSyncLabelSize: document.getElementById("extra-sync-label-size"),
    extraSyncSize: document.getElementById("extra-sync-size"),
    extraSyncLabelPersons: document.getElementById("extra-sync-label-persons"),
    extraSyncPersons: document.getElementById("extra-sync-persons"),
    extraSyncLabelVersion: document.getElementById("extra-sync-label-version"),
    extraSyncVersion: document.getElementById("extra-sync-version"),
    extraSyncLabelReadmeEn: document.getElementById(
      "extra-sync-label-readme-en",
    ),
    extraSyncReadmeEn: document.getElementById("extra-sync-readme-en"),
    extraSyncLabelReadmeDe: document.getElementById(
      "extra-sync-label-readme-de",
    ),
    extraSyncReadmeDe: document.getElementById("extra-sync-readme-de"),
    extraSyncMasterRequired: document.getElementById(
      "extra-sync-master-required",
    ),
    extraSyncLabelMasterRequired: document.getElementById(
      "extra-sync-label-master-required",
    ),
    extraSyncVisible: document.getElementById("extra-sync-visible"),
    extraSyncLabelVisible: document.getElementById("extra-sync-label-visible"),
    extraSyncEnabled: document.getElementById("extra-sync-enabled"),
    extraSyncLabelEnabled: document.getElementById("extra-sync-label-enabled"),
    extraSyncIsProvider: document.getElementById("extra-sync-is-provider"),
    extraSyncLabelIsProvider: document.getElementById(
      "extra-sync-label-is-provider",
    ),
    extraSyncProviderType: document.getElementById("extra-sync-provider-type"),
    extraSyncLabelProviderType: document.getElementById(
      "extra-sync-label-provider-type",
    ),
    extraSyncHasGameDb: document.getElementById("extra-sync-has-game-db"),
    extraSyncLabelHasGameDb: document.getElementById(
      "extra-sync-label-has-game-db",
    ),
    extraSyncPackedImagePath: document.getElementById(
      "extra-sync-packed-image-path",
    ),
    extraSyncLabelPackedImagePath: document.getElementById(
      "extra-sync-label-packed-image-path",
    ),
    extraSyncPackedImagePassword: document.getElementById(
      "extra-sync-packed-image-password",
    ),
    extraSyncLabelPackedImagePassword: document.getElementById(
      "extra-sync-label-packed-image-password",
    ),
    localGameModal: document.getElementById("local-game-modal"),
    localGameModalTitle: document.getElementById("local-game-modal-title"),
    localGameModalNote: document.getElementById("local-game-modal-note"),
    localGameLabelId: document.getElementById("local-game-label-id"),
    localGameId: document.getElementById("local-game-id"),
    localGameLabelTitleEn: document.getElementById("local-game-label-title-en"),
    localGameTitleEn: document.getElementById("local-game-title-en"),
    localGameLabelTitleDe: document.getElementById("local-game-label-title-de"),
    localGameTitleDe: document.getElementById("local-game-title-de"),
    localGameLabelGenre: document.getElementById("local-game-label-genre"),
    localGameGenre: document.getElementById("local-game-genre"),
    localGameLabelReleaseYear: document.getElementById(
      "local-game-label-release-year",
    ),
    localGameReleaseYear: document.getElementById("local-game-release-year"),
    localGameLabelPublisher: document.getElementById("local-game-label-publisher"),
    localGamePublisher: document.getElementById("local-game-publisher"),
    localGameLabelSize: document.getElementById("local-game-label-size"),
    localGameSize: document.getElementById("local-game-size"),
    localGameLabelMaxPlayers: document.getElementById(
      "local-game-label-max-players",
    ),
    localGameMaxPlayers: document.getElementById("local-game-max-players"),
    localGameLabelVersion: document.getElementById("local-game-label-version"),
    localGameVersion: document.getElementById("local-game-version"),
    localGameLabelStartFile: document.getElementById("local-game-label-start-file"),
    localGameStartFile: document.getElementById("local-game-start-file"),
    localGameLabelStartArgs: document.getElementById("local-game-label-start-args"),
    localGameStartArgs: document.getElementById("local-game-start-args"),
    localGameLabelReadmeEn: document.getElementById("local-game-label-readme-en"),
    localGameReadmeEn: document.getElementById("local-game-readme-en"),
    localGameLabelReadmeDe: document.getElementById("local-game-label-readme-de"),
    localGameReadmeDe: document.getElementById("local-game-readme-de"),
    serverCoverDownload: document.getElementById("server-cover-download"),
    serverCoverUrlLabel: document.getElementById("server-cover-url-label"),
    serverCoverUrl: document.getElementById("server-cover-url"),
    serverCoverDownloadBtn: document.getElementById("server-cover-download-btn"),
    serverCoverDownloadStatus: document.getElementById("server-cover-download-status"),
    localGameLabelImage: document.getElementById("local-game-label-image"),
    localGameModalStatus: document.getElementById("local-game-modal-status"),
    localGameImage: document.getElementById("local-game-image"),
    localGameCancelBtn: document.getElementById("local-game-cancel-btn"),
    localGameSaveBtn: document.getElementById("local-game-save-btn"),
    extraSyncCancelBtn: document.getElementById("extra-sync-cancel-btn"),
    extraSyncSaveBtn: document.getElementById("extra-sync-save-btn"),
    shutdownUpdateModal: document.getElementById("shutdown-update-modal"),
    shutdownUpdateTitle: document.getElementById("shutdown-update-title"),
    shutdownUpdateText: document.getElementById("shutdown-update-text"),
    shutdownUpdateStatus: document.getElementById("shutdown-update-status"),
    shutdownUpdateConsole: document.getElementById("shutdown-update-console"),
    shutdownUpdateResumeBtn: document.getElementById(
      "shutdown-update-resume-btn",
    ),
    shutdownUpdateAbortBtn: document.getElementById(
      "shutdown-update-abort-btn",
    ),
    shutdownUpdateConfirmBtn: document.getElementById(
      "shutdown-update-confirm-btn",
    ),
    settingsStatus: document.getElementById("settings-status"),
    startupScreen: document.getElementById("startup-screen"),
    startupTitle: document.getElementById("startup-title"),
    startupText: document.getElementById("startup-text"),
    hudSidebarToggle: document.getElementById("hud-sidebar-toggle"),
    settingsSearch: document.getElementById("settings-search"),
    settingsSearchEmpty: document.getElementById("settings-search-empty"),
    settingsNav: document.getElementById("settings-nav"),
    uiEffectsSelect: document.getElementById("ui-effects-select"),
    uiAccentPicker: document.getElementById("ui-accent-picker"),
    uiPreferencesStatus: document.getElementById("ui-preferences-status"),
    logsTitle: document.getElementById("logs-title"),
    logsToggleBtn: document.getElementById("logs-toggle-btn"),
    logsSourceFilterLabel: document.getElementById("logs-source-filter-label"),
    logsSourceFilterSelect: document.getElementById("logs-source-filter-select"),
    logsLengthLabel: document.getElementById("logs-length-label"),
    logsLengthSelect: document.getElementById("logs-length-select"),
    logsLevelLabel: document.getElementById("logs-level-label"),
    logsLevelSelect: document.getElementById("logs-level-select"),
    logsPauseBtn: document.getElementById("logs-pause-btn"),
    logsRefreshBtn: document.getElementById("logs-refresh-btn"),
    logsOutput: document.getElementById("logs-output"),
    welcomeWizard: document.getElementById("welcome-wizard"),
    wizardTitle: document.getElementById("wizard-title"),
    wizardText: document.getElementById("wizard-text"),
    wizardProviderGuidanceTitle: document.getElementById(
      "wizard-provider-guidance-title",
    ),
    wizardProviderGlobal: document.getElementById("wizard-provider-global"),
    wizardProviderLegacy: document.getElementById("wizard-provider-legacy"),
    wizardProviderLan: document.getElementById("wizard-provider-lan"),
    wizardLabelNickname: document.getElementById("wizard-label-nickname"),
    wizardNicknameInput: document.getElementById("wizard-nickname-input"),
    wizardLabelStorage: document.getElementById("wizard-label-storage"),
    wizardStorageInput: document.getElementById("wizard-storage-input"),
    wizardStorageSelect: document.getElementById("wizard-storage-select"),
    wizardSaveBtn: document.getElementById("wizard-save-btn"),
    wizardConsole: document.getElementById("wizard-console"),
  };

  function t(key, fallback) {
    // Kids mode (LLNG-475): a text with a "_kids" variant is shown in that wording.
    if (state.kids?.active && state.dictionary[`${key}_kids`]) return state.dictionary[`${key}_kids`];
    // An explicit "" asks "is there a translation?"; only a missing fallback shows the key.
    return state.dictionary[key] || (fallback ?? key);
  }

  function providerErrorLabel(errorText) {
    const raw = String(errorText || "").trim();
    if (!raw) {
      return "";
    }
    const separator = raw.indexOf(":");
    const code = separator < 0 ? raw : raw.slice(0, separator);
    const detail = separator < 0 ? "" : raw.slice(separator + 1).trim();
    const translated = t(`status.error_${code}`, "");
    if (!translated) {
      return raw;
    }
    return detail ? `${translated} (${detail})` : translated;
  }

  function localizedText(raw, locale) {
    if (raw && typeof raw === "object" && !Array.isArray(raw)) {
      const normalized = String(locale || "").trim().toLowerCase();
      const preferred = String(raw[normalized] || "").trim();
      if (preferred) {
        return preferred;
      }
      const fallback = String(raw.en || raw.de || "").trim();
      if (fallback) {
        return fallback;
      }
    }
    return String(raw || "").trim();
  }

  function isRemoteHttpUrl(value) {
    return /^https?:\/\//i.test(String(value || "").trim());
  }

  function launcherDisabledGameSet() {
    const source = Array.isArray(state.launcherSite?.disable_games)
      ? state.launcherSite.disable_games
      : [];
    return new Set(
      source
        .map((id) =>
          String(id || "")
            .trim()
            .toLowerCase(),
        )
        .filter((id) => id.length > 0),
    );
  }

  function isGameDisabledByLauncher(gameId) {
    const normalized = String(gameId || "")
      .trim()
      .toLowerCase();
    if (!normalized) {
      return false;
    }
    if (!launcherDisabledGameSet().has(normalized)) {
      return false;
    }
    return !(
      state.launcherSite?.managed_by_lan_server &&
      state.catalogItems.some(
        (item) =>
          String(item?.id || "").trim().toLowerCase() === normalized &&
          String(item?.install_state || "").toLowerCase() === "installed",
      )
    );
  }

  function filterVisibleCatalogItems(items) {
    const list = Array.isArray(items) ? items : [];
    const disabled = launcherDisabledGameSet();
    if (!disabled.size) {
      return list;
    }
    return list.filter((item) => {
      const gameId = String(item?.id || "").trim().toLowerCase();
      if (!disabled.has(gameId)) return true;
      return Boolean(
        state.launcherSite?.managed_by_lan_server &&
          String(item?.install_state || "").toLowerCase() === "installed",
      );
    });
  }

  function applyLauncherSiteBranding() {
    const baseTitle = t("app.title", "LANLauncherNG");
    const lanTitle = String(state.launcherSite?.lan_title || "").trim();
    const mergedTitle = lanTitle ? `${baseTitle} - ${lanTitle}` : baseTitle;
    if (el.appTitle) {
      el.appTitle.textContent = mergedTitle;
    }
    if (el.appTitleLegacy) {
      el.appTitleLegacy.textContent = mergedTitle;
    }
    document.title = mergedTitle;
  }

  function renderLauncherLinksDropdown() {
    if (!el.topLinksSelect) {
      return;
    }
    const links = Array.isArray(state.launcherSite?.links)
      ? state.launcherSite.links
      : [];
    el.topLinksSelect.innerHTML = "";
    const placeholder = document.createElement("option");
    placeholder.value = "";
    placeholder.textContent = t("ui.lan_links", "LAN Links");
    el.topLinksSelect.append(placeholder);
    for (const link of links) {
      const url = String(link?.url || "").trim();
      if (!url) {
        continue;
      }
      const label = String(link?.label || "").trim() || url;
      const option = document.createElement("option");
      option.value = url;
      option.textContent = label;
      el.topLinksSelect.append(option);
    }
    // Without a single usable link there is nothing to choose: only the placeholder is left.
    el.topLinksSelect.hidden = el.topLinksSelect.children.length < 2;
    el.topLinksSelect.value = "";
  }

  async function apiGet(path, { timeoutMs = 0 } = {}) {
    const controller = timeoutMs > 0 && typeof AbortController === "function" ? new AbortController() : null;
    const timer = controller ? setTimeout(() => controller.abort(), timeoutMs) : 0;
    try {
      const response = await fetch(path, { cache: "no-store", signal: controller?.signal });
      if (!response.ok) {
        throw new Error(`HTTP ${response.status}`);
      }
      return await response.json();
    } finally {
      if (timer) clearTimeout(timer);
    }
  }

  // Client debugging the server switched on (LLNG-409); see party-debug.js.
  const partyDebugNonce = () => [...window.crypto.getRandomValues(new Uint8Array(8))].map((b) => b.toString(16).padStart(2, "0")).join("");
  const partyDebug = window.LLNGPartyDebug.create({
    now: () => performance.now(),
    about: () => `agent=${navigator.userAgent} hidden=${document.hidden} size=${window.innerWidth}x${window.innerHeight}`,
    ping: (nonce) => partyPost("local.debug_ping", { nonce }).then((response) => response?.result),
    send: (lines) => partyPost("local.debug_log", { lines }),
  });

  // LLNG-408: a browser opens at most six connections to the launcher, and the two
  // event streams hold two of them for good. The page asks for status, traffic,
  // logs and more on timers; started again while the last answer was still out,
  // these requests piled up on a slow machine and party actions (a game's key
  // reports, a chat message) waited behind them. Each timer now skips a turn while
  // its last one is still running, and the frequent requests give up after a while.
  const POLL_TIMEOUT_MS = 6000;
  const runningPolls = new Set();

  // Background refreshes only matter while the page is shown: a window hidden to the
  // tray (or minimized) would otherwise keep asking the launcher every second or two.
  // Showing the page again refreshes at once (see bootstrap).
  function pollOnce(name, run) {
    if (document.hidden) {
      return;
    }
    if (runningPolls.has(name)) {
      partyDebug.skippedPoll();
      return;
    }
    runningPolls.add(name);
    Promise.resolve().then(run).catch(() => {}).finally(() => runningPolls.delete(name));
  }

  // Render gates: a renderer skips its DOM work when what it would draw is unchanged.
  const renderSignatures = new Map();
  function renderChanged(key, signature) {
    if (renderSignatures.get(key) === signature) {
      return false;
    }
    renderSignatures.set(key, signature);
    return true;
  }

  async function apiPost(path, payload, { timeoutMs = 0 } = {}) {
    const controller = timeoutMs > 0 && typeof AbortController === "function" ? new AbortController() : null;
    const timer = controller ? setTimeout(() => controller.abort(), timeoutMs) : 0;
    let response;
    try {
      response = await fetch(path, {
        method: "POST",
        cache: "no-store",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
        signal: controller?.signal,
      });
    } catch (error) {
      if (error?.name === "AbortError") throw new Error("request_timeout");
      throw error;
    } finally {
      if (timer) clearTimeout(timer);
    }
    const body = await response.json();
    if (!response.ok) {
      throw new Error(body?.result?.message || `HTTP ${response.status}`);
    }
    return body;
  }

  function selectedGameWinetricksStorageKey(gameId) {
    return `llng.winetricks.packages.${String(gameId || "")
      .trim()
      .toLowerCase()}`;
  }

  function availableWinetricksPackageIds() {
    return (state.winetricksCatalog?.packages || [])
      .map((item) =>
        String(item?.id || "")
          .trim()
          .toLowerCase(),
      )
      .filter((item) => item);
  }

  function currentDefaultWinetricksPackages() {
    const metadataRecommended = recommendedWinetricksPackagesFromMetadata();
    if (metadataRecommended.length > 0) {
      return metadataRecommended;
    }
    const configured = Array.isArray(state.winetricksCatalog?.default_selected)
      ? state.winetricksCatalog.default_selected
      : [];
    const normalized = configured
      .map((item) =>
        String(item || "")
          .trim()
          .toLowerCase(),
      )
      .filter((item) => item);
    if (normalized.length > 0) {
      return normalized;
    }
    return ["d3dx9", "vcrun2008", "vcrun2010", "xact", "corefonts"];
  }

  function recommendedWinetricksPackagesFromMetadata() {
    const allowed = new Set(availableWinetricksPackageIds());
    const metadata = state.selectedGame?.metadata || {};
    const installer = metadata?.installer || {};
    const tasks = Array.isArray(installer?.tasks) ? installer.tasks : [];
    const selected = [];
    for (const task of tasks) {
      const name = String(task?.name || task?.action || "")
        .trim()
        .toLowerCase();
      if (name !== "winetricks" && name !== "protontricks") {
        continue;
      }
      const app = String(task?.app || "")
        .trim()
        .toLowerCase();
      if (app && allowed.has(app)) {
        selected.push(app);
      }
    }
    return [...new Set(selected)];
  }

  async function ensureWinetricksCatalogLoaded() {
    if ((state.winetricksCatalog?.packages || []).length > 0) {
      return;
    }
    try {
      const payload = await apiGet("/platform/winetricks-packages");
      const catalog = payload?.winetricks || {};
      state.winetricksCatalog = {
        packages: Array.isArray(catalog.packages) ? catalog.packages : [],
        default_selected: Array.isArray(catalog.default_selected)
          ? catalog.default_selected
          : [],
      };
    } catch (_err) {
      state.winetricksCatalog = {
        packages: [],
        default_selected: [],
      };
    }
  }

  function loadSelectedGameWinetricksPackages() {
    const allowed = new Set(availableWinetricksPackageIds());
    if (!state.selectedGameId || allowed.size === 0) {
      state.selectedGameWinetricksPackages = [];
      renderDetailWinetricksPackages();
      return;
    }
    const storageKey = selectedGameWinetricksStorageKey(state.selectedGameId);
    let selected = [];
    try {
      const raw = localStorage.getItem(storageKey);
      if (raw) {
        const parsed = JSON.parse(raw);
        if (Array.isArray(parsed)) {
          selected = parsed
            .map((item) =>
              String(item || "")
                .trim()
                .toLowerCase(),
            )
            .filter((item) => allowed.has(item));
        }
      }
    } catch (_err) {
      selected = [];
    }
    if (!selected.length) {
      selected = currentDefaultWinetricksPackages().filter((item) =>
        allowed.has(item),
      );
    }
    state.selectedGameWinetricksPackages = [...new Set(selected)];
    renderDetailWinetricksPackages();
  }

  function persistSelectedGameWinetricksPackages() {
    if (!state.selectedGameId) {
      return;
    }
    localStorage.setItem(
      selectedGameWinetricksStorageKey(state.selectedGameId),
      JSON.stringify(state.selectedGameWinetricksPackages),
    );
  }

  function setSelectedGameWinetricksPackages(nextPackages) {
    const allowed = new Set(availableWinetricksPackageIds());
    state.selectedGameWinetricksPackages = Array.isArray(nextPackages)
      ? [
          ...new Set(
            nextPackages
              .map((item) =>
                String(item || "")
                  .trim()
                  .toLowerCase(),
              )
              .filter((item) => allowed.has(item)),
          ),
        ]
      : [];
    persistSelectedGameWinetricksPackages();
    renderDetailWinetricksPackages();
    updateDetailActionStates();
  }

  function renderDetailWinetricksPackages() {
    if (!el.detailWinetricksPackages) {
      return;
    }
    el.detailWinetricksPackages.innerHTML = "";
    const packages = Array.isArray(state.winetricksCatalog?.packages)
      ? state.winetricksCatalog.packages
      : [];
    for (const item of packages) {
      const packageId = String(item?.id || "")
        .trim()
        .toLowerCase();
      if (!packageId) {
        continue;
      }
      const label = document.createElement("label");
      label.className = "checkbox-inline";
      const checkbox = document.createElement("input");
      checkbox.type = "checkbox";
      checkbox.checked =
        state.selectedGameWinetricksPackages.includes(packageId);
      checkbox.addEventListener("change", () => {
        const next = checkbox.checked
          ? [...state.selectedGameWinetricksPackages, packageId]
          : state.selectedGameWinetricksPackages.filter(
              (entry) => entry !== packageId,
            );
        setSelectedGameWinetricksPackages(next);
      });
      const text = document.createElement("span");
      text.textContent = packageId;
      label.append(checkbox, text);
      el.detailWinetricksPackages.append(label);
    }
  }

  function formatSpeed(bps) {
    const kb = bps / 1024;
    if (kb < 1) return "0 KB/s";
    if (kb < 1024) return `${Math.round(kb)} KB/s`;
    return `${(kb / 1024).toFixed(2)} MB/s`;
  }

  function normalizeTrafficSample(raw) {
    const sample = raw || {};
    return {
      download_bps: Math.max(0, Number(sample.download_bps || 0)),
      upload_bps: Math.max(0, Number(sample.upload_bps || 0)),
      disk_read_bps: Math.max(0, Number(sample.disk_read_bps || 0)),
      disk_write_bps: Math.max(0, Number(sample.disk_write_bps || 0)),
      disk_total_bps: Math.max(
        0,
        Number(sample.disk_total_bps || sample.disk_activity_bps || 0),
      ),
    };
  }

  function trafficSummaryText(sample) {
    const value = normalizeTrafficSample(sample);
    return t(
      "topbar.traffic_summary",
      "DL {download} | UL {upload} | Disk {disk}",
    )
      .replace("{download}", formatSpeed(value.download_bps))
      .replace("{upload}", formatSpeed(value.upload_bps))
      .replace("{disk}", formatSpeed(value.disk_total_bps));
  }

  function trafficHintText() {
    return t("topbar.traffic_toggle_hint", "Click to switch chart type");
  }

  function trafficSeriesLegend() {
    return [
      {
        key: "download_bps",
        color: "var(--accent)",
        label: t("topbar.traffic_download", "Download"),
      },
      {
        key: "upload_bps",
        color: "var(--accent-2)",
        label: t("topbar.traffic_upload", "Upload"),
      },
      {
        key: "disk_read_bps",
        color: "#6fb7ff",
        label: t("topbar.traffic_disk_read", "Disk read"),
      },
      {
        key: "disk_write_bps",
        color: "#f4c15d",
        label: t("topbar.traffic_disk_write", "Disk write"),
      },
    ];
  }

  function updateTopbarUpdateState() {
    if (!document.body) {
      return;
    }
    document.body.classList.toggle(
      "topbar-update-available",
      Boolean(state.updateAvailable),
    );
    updateTopbarTrafficSizing();
  }

  function updateTopbarTrafficSizing() {
    if (!el.topTrafficToggle || !el.topActions) {
      return;
    }
    const topActionsWidth = Math.max(
      0,
      Math.floor(el.topActions.getBoundingClientRect().width || 0),
    );
    if (!topActionsWidth) {
      return;
    }
    const visibleChildren = Array.from(el.topActions.children).filter(
      (child) => child instanceof HTMLElement && !child.hidden,
    );
    const gapValue = Number.parseFloat(
      getComputedStyle(el.topActions).columnGap ||
        getComputedStyle(el.topActions).gap ||
        "0",
    );
    let reservedWidth = 0;
    for (const child of visibleChildren) {
      if (child === el.topTrafficToggle) {
        continue;
      }
      reservedWidth += Math.ceil(child.getBoundingClientRect().width || 0);
    }
    const gapWidth = Math.max(0, visibleChildren.length - 1) * Math.max(
      0,
      gapValue || 0,
    );
    // Wide enough for "1023 MB/s" in both columns, so the disk value stays inside (LLNG-635).
    const minWidth = state.updateAvailable ? 200 : 212;
    const maxWidth = state.updateAvailable ? 236 : 248;
    const availableWidth = Math.max(
      minWidth,
      topActionsWidth - reservedWidth - gapWidth - 2,
    );
    const basisWidth = Math.max(minWidth, Math.min(maxWidth, availableWidth));
    el.topTrafficToggle.style.setProperty(
      "--top-traffic-basis",
      `${basisWidth}px`,
    );
    el.topTrafficToggle.style.setProperty(
      "--top-traffic-min-width",
      `${minWidth}px`,
    );
    el.topTrafficToggle.style.setProperty(
      "--top-traffic-max-width",
      `${maxWidth}px`,
    );
  }

  function trafficValueRows(sample) {
    const value = normalizeTrafficSample(sample);
    return [
      {
        label: t("topbar.traffic_download", "Download"),
        value: formatSpeed(value.download_bps),
      },
      {
        label: t("topbar.traffic_upload", "Upload"),
        value: formatSpeed(value.upload_bps),
      },
      {
        label: t("topbar.traffic_disk_read", "Disk read"),
        value: formatSpeed(value.disk_read_bps),
      },
      {
        label: t("topbar.traffic_disk_write", "Disk write"),
        value: formatSpeed(value.disk_write_bps),
      },
    ];
  }

  function topTrafficHistoryMax(history) {
    const list = Array.isArray(history) ? history : [];
    const values = [];
    for (const entry of list) {
      const sample = normalizeTrafficSample(entry);
      values.push(
        sample.download_bps,
        sample.upload_bps,
        sample.disk_read_bps,
        sample.disk_write_bps,
        sample.disk_total_bps,
      );
    }
    return Math.max(1, ...values);
  }

  // Spacing of one sample in the backdrop chart; the newest sample sits at the right edge.
  const TOP_TRAFFIC_SAMPLE_PX = 6;

  // LLNG-398: the chart is a canvas. As an SVG it was rebuilt from up to 1,500 nodes
  // for every sample, behind a mask and under the bar's backdrop blur, and the whole
  // UI stalled for a moment each time. The size is measured on resize only (measuring
  // per sample forced a layout), and the series colours are read from the theme
  // every few seconds instead of per draw.
  const topTrafficView = { width: 0, height: 0, colors: null, colorsAt: 0 };
  // LLNG-404: between two samples the history scrolls on at an even pace
  // (traffic-motion.js), at most 30 pictures per second and only while there
  // is something to see.
  const TOP_TRAFFIC_FRAME_MS = 33;
  const topTrafficMotion = window.LLNGTrafficMotion.create();
  const topTrafficFrame = { pending: 0, at: 0, elapsed: 0 };
  const topTrafficReducedMotion = window.matchMedia ? window.matchMedia("(prefers-reduced-motion: reduce)") : null;

  function topTrafficStill() {
    return Boolean(state.settings?.ui_preferences?.reduced_motion || topTrafficReducedMotion?.matches);
  }

  function stepTopTrafficChart(now) {
    topTrafficFrame.pending = 0;
    const elapsed = topTrafficFrame.at ? now - topTrafficFrame.at : TOP_TRAFFIC_FRAME_MS;
    if (elapsed < TOP_TRAFFIC_FRAME_MS - 4) {
      topTrafficFrame.pending = window.requestAnimationFrame(stepTopTrafficChart);
      return;
    }
    topTrafficFrame.at = now;
    // A window that was in the background does not catch up in one leap.
    topTrafficFrame.elapsed = Math.min(elapsed, 250);
    window.LLNGTrafficMotion.advance(topTrafficMotion, topTrafficFrame.elapsed);
    drawTopTrafficChart(state.topTrafficMode === "bar" ? "bar" : "line");
  }

  function measureTopTrafficChart() {
    const bar = el.topTrafficChart?.parentElement;
    const rect = bar?.getBoundingClientRect?.() || {};
    topTrafficView.width = Math.max(240, Math.floor(rect.width || el.topTrafficChart?.clientWidth || 960));
    topTrafficView.height = Math.max(32, Math.floor(rect.height || el.topTrafficChart?.clientHeight || 58));
  }

  function topTrafficColors() {
    const now = Date.now();
    if (!topTrafficView.colors || now - topTrafficView.colorsAt > 5000) {
      const style = getComputedStyle(document.body);
      topTrafficView.colors = trafficSeriesLegend().map((series) => {
        const match = /^var\((--[\w-]+)\)$/.exec(series.color);
        return (match ? style.getPropertyValue(match[1]).trim() : series.color) || "#22e5ff";
      });
      topTrafficView.colorsAt = now;
    }
    return topTrafficView.colors;
  }

  function drawTopTrafficChart(mode) {
    const canvas = el.topTrafficChart;
    const elapsed = topTrafficFrame.elapsed;
    topTrafficFrame.elapsed = 0;
    if (!canvas?.getContext || document.hidden) {
      topTrafficMotion.lag = 0;
      return;
    }
    if (!topTrafficView.width) measureTopTrafficChart();
    const { width, height } = topTrafficView;
    const ratio = Math.min(2, window.devicePixelRatio || 1);
    const pixelWidth = Math.round(width * ratio), pixelHeight = Math.round(height * ratio);
    if (canvas.width !== pixelWidth || canvas.height !== pixelHeight) {
      canvas.width = pixelWidth;
      canvas.height = pixelHeight;
    }
    const g = canvas.getContext("2d");
    if (!g) return;
    // Three more than fit: one sliding in at the right, the others leaving at the left.
    const visibleCount = Math.max(12, Math.ceil(width / TOP_TRAFFIC_SAMPLE_PX) + 4);
    // Samples are normalized when they are stored; only the visible ones are touched.
    const visibleHistory = state.topTrafficHistory.slice(-visibleCount);
    const peak = topTrafficHistoryMax(visibleHistory);
    // Headroom so peaks do not touch the top edge.
    const targetMax = peak * 1.15;
    // Nothing moves visibly without traffic, so an idle launcher draws once per sample.
    if (topTrafficStill() || peak <= 1) window.LLNGTrafficMotion.settle(topTrafficMotion, targetMax);
    const maxValue = window.LLNGTrafficMotion.easeMax(topTrafficMotion, targetMax, elapsed);
    const lag = topTrafficMotion.lag;
    if ((lag > 0 || maxValue !== targetMax) && !topTrafficFrame.pending) {
      if (!elapsed) topTrafficFrame.at = performance.now();
      topTrafficFrame.pending = window.requestAnimationFrame(stepTopTrafficChart);
    }
    const top = 4;
    const bottom = height - 1;
    const innerHeight = bottom - top;
    const { step, x: xAt } = window.LLNGTrafficMotion.layout(visibleHistory.length, lag, width, TOP_TRAFFIC_SAMPLE_PX);
    const yAt = (value) => bottom - Math.min(1, Math.max(0, Number(value || 0)) / maxValue) * innerHeight;
    const colors = topTrafficColors();
    const keys = trafficSeriesLegend().map((series) => series.key);
    g.setTransform(ratio, 0, 0, ratio, 0, 0);
    g.clearRect(0, 0, width, height);
    g.lineWidth = 1;
    g.globalAlpha = 0.18;
    g.strokeStyle = colors[0];
    g.setLineDash([2, 6]);
    g.beginPath();
    for (const part of [0.25, 0.5, 0.75]) {
      const y = Math.round(top + innerHeight * part) + 0.5;
      g.moveTo(0, y);
      g.lineTo(width, y);
    }
    g.stroke();
    g.setLineDash([]);
    const fills = colors.map((color) => {
      const gradient = g.createLinearGradient(0, top, 0, bottom);
      gradient.addColorStop(0, color);
      gradient.addColorStop(1, "transparent");
      return gradient;
    });
    if (mode === "bar") {
      const barWidth = Math.max(1.5, Math.min(10, step - 2));
      visibleHistory.forEach((sample, index) => {
        const x = xAt(index) - barWidth / 2;
        // Series share one x position and are drawn largest first, so each stays visible.
        const lanes = keys.map((key, lane) => ({ lane, value: Math.max(0, Number(sample[key] || 0)) }))
          .filter((item) => item.value > 0).sort((a, b) => b.value - a.value);
        for (const { lane, value } of lanes) {
          const y = yAt(value);
          const barHeight = Math.max(1, bottom - y);
          g.globalAlpha = 0.7;
          g.fillStyle = fills[lane];
          g.fillRect(x, y, barWidth, barHeight);
          g.globalAlpha = 0.55;
          g.strokeStyle = colors[lane];
          g.strokeRect(x + 0.5, y + 0.5, Math.max(0, barWidth - 1), Math.max(0, barHeight - 1));
        }
      });
    } else if (visibleHistory.length > 1) {
      g.lineJoin = "round";
      g.lineCap = "round";
      keys.forEach((key, lane) => {
        const trace = () => {
          visibleHistory.forEach((sample, index) => (index ? g.lineTo(xAt(index), yAt(sample[key])) : g.moveTo(xAt(index), yAt(sample[key]))));
        };
        // Network traffic gets a filled area, disk activity a thin dashed line.
        if (lane < 2) {
          g.globalAlpha = 0.7;
          g.fillStyle = fills[lane];
          g.beginPath();
          trace();
          g.lineTo(xAt(visibleHistory.length - 1), bottom);
          g.lineTo(xAt(0), bottom);
          g.closePath();
          g.fill();
        }
        g.globalAlpha = lane < 2 ? 1 : 0.8;
        g.lineWidth = lane < 2 ? 2 : 1.6;
        g.setLineDash(lane < 2 ? [] : [4, 3]);
        g.strokeStyle = colors[lane];
        g.beginPath();
        trace();
        g.stroke();
      });
      g.setLineDash([]);
    }
    g.globalAlpha = 1;
  }

  function renderTopTrafficChart() {
    if (!el.topTrafficChart) {
      return;
    }
    const mode = state.topTrafficMode === "bar" ? "bar" : "line";
    const current = normalizeTrafficSample(state.topTrafficSample);
    drawTopTrafficChart(mode);
    if (el.topTrafficReadoutDown) el.topTrafficReadoutDown.textContent = formatSpeed(current.download_bps);
    if (el.topTrafficReadoutUp) el.topTrafficReadoutUp.textContent = formatSpeed(current.upload_bps);
    // The chart draws disk activity too: without its number those bars look like network traffic.
    if (el.topTrafficReadoutDisk) el.topTrafficReadoutDisk.textContent = formatSpeed(current.disk_total_bps);
    if (el.topTrafficToggle) {
      el.topTrafficToggle.dataset.mode = mode;
      el.topTrafficToggle.removeAttribute("title");
      el.topTrafficToggle.setAttribute("aria-label", trafficHintText());
    }
    if (el.topTrafficInfoHint) {
      el.topTrafficInfoHint.textContent = trafficHintText();
    }
    const rows = trafficValueRows(current);
    const rowBindings = [
      [el.topTrafficInfoDownloadLabel, el.topTrafficInfoDownloadValue],
      [el.topTrafficInfoUploadLabel, el.topTrafficInfoUploadValue],
      [el.topTrafficInfoDiskReadLabel, el.topTrafficInfoDiskReadValue],
      [el.topTrafficInfoDiskWriteLabel, el.topTrafficInfoDiskWriteValue],
    ];
    rowBindings.forEach(([labelEl, valueEl], index) => {
      if (!labelEl || !valueEl) return;
      labelEl.textContent = rows[index]?.label || "";
      valueEl.textContent = rows[index]?.value || "";
    });
    if (el.topTrafficInfo) {
      el.topTrafficInfo.setAttribute(
        "aria-label",
        [trafficHintText(), ...rows.map((row) => `${row.label} ${row.value}`)].join(". "),
      );
    }
  }

  function updateTopTrafficSample(sample) {
    state.topTrafficSample = normalizeTrafficSample(sample);
    fxEmit("traffic", { down: state.topTrafficSample.download_bps || 0, up: state.topTrafficSample.upload_bps || 0 });
    // Appended in place: copying up to 2,048 samples for every new one was wasted work.
    state.topTrafficHistory.push(state.topTrafficSample);
    if (state.topTrafficHistory.length > TOP_TRAFFIC_HISTORY_LIMIT + 256) {
      state.topTrafficHistory.splice(0, state.topTrafficHistory.length - TOP_TRAFFIC_HISTORY_LIMIT);
    }
    window.LLNGTrafficMotion.sample(topTrafficMotion, performance.now());
    renderTopTrafficChart();
  }

  function toggleTopTrafficMode() {
    state.topTrafficMode = state.topTrafficMode === "bar" ? "line" : "bar";
    localStorage.setItem("llng.top_traffic_mode", state.topTrafficMode);
    renderTopTrafficChart();
  }

  function applyTheme(theme) {
    topTrafficView.colors = null; // the series colours follow the theme
    document.body.setAttribute(
      "data-theme",
      theme === "light" ? "light" : "dark",
    );
  }

  // The version (picture's modification time, from the sync-status poll) is part of the URL so
  // that a cover which appears or changes later is fetched again (LLNG-543).
  function gameImageUrl(gameId, version) {
    const base = `/media/image/${encodeURIComponent(gameId)}`;
    return version ? `${base}?v=${encodeURIComponent(version)}` : base;
  }

  function listImageVersion(gameId) {
    return Number(state.listSyncStatus?.[String(gameId || "")]?.image_version || 0);
  }

  // Swaps the picture of an existing tile in place when a newer one is reported.
  function applyTileImage(li, item) {
    const image = li.querySelector(".game-card-image, .game-thumb");
    const version = listImageVersion(item?.id);
    if (!image || String(version) === (image.dataset.imageVersion || "0")) {
      return;
    }
    image.dataset.imageVersion = String(version);
    image.dataset.fallbackApplied = "0";
    image.src = gameImageUrl(item.id, version);
  }

  function placeholderImageUrl() {
    return "/assets/games/placeholder.svg";
  }

  function applyImageFallback(imageEl) {
    if (!imageEl) {
      return;
    }
    if (imageEl.dataset.fallbackBound === "1") {
      return;
    }
    imageEl.dataset.fallbackBound = "1";
    imageEl.addEventListener("error", () => {
      if (imageEl.dataset.fallbackApplied === "1") {
        return;
      }
      imageEl.dataset.fallbackApplied = "1";
      imageEl.src = placeholderImageUrl();
    });
    imageEl.addEventListener("load", () => {
      if (imageEl.src.includes("/assets/games/placeholder.svg")) {
        return;
      }
      imageEl.dataset.fallbackApplied = "0";
    });
  }

  function gameVideoUrl(gameId) {
    return `/media/video/${encodeURIComponent(gameId)}`;
  }

  function isInstalled(installState) {
    return String(installState || "").toLowerCase() === "installed";
  }

  function isInstalling(installState) {
    return String(installState || "").toLowerCase() === "installing";
  }

  function isDownloading(installState) {
    return String(installState || "").toLowerCase() === "downloading";
  }

  function isSyncing(syncState) {
    return String(syncState || "").toLowerCase() === "syncing";
  }

  function isReadyToInstall(syncState) {
    return String(syncState || "").toLowerCase() === "ready_to_install";
  }

  function selectedGameProviderType() {
    return String(state.selectedGame?.game_provider_type || "")
      .trim()
      .toLowerCase();
  }

  function selectedGameProviderLabel() {
    const providerType = selectedGameProviderType() || "resilio";
    if (providerType === "iroh") {
      return t("game.provider_iroh", "LLNG Share");
    }
    return t(
      providerType === "local"
          ? "game.provider_local"
          : "game.provider_resilio",
      providerType === "local"
          ? "Local"
          : "Resilio",
    );
  }

  function formatEta(seconds) {
    const value = Number(seconds || 0);
    if (!Number.isFinite(value) || value <= 0) {
      return "-";
    }
    if (value < 60) {
      return `${Math.round(value)}s`;
    }
    if (value < 3600) {
      return `${Math.round(value / 60)}m`;
    }
    return `${Math.round(value / 3600)}h`;
  }

  function formatLogTimestamp(raw) {
    const value = String(raw || "").trim();
    if (!value) {
      return "";
    }
    const dt = new Date(value);
    if (Number.isNaN(dt.getTime())) {
      return value;
    }
    const yyyy = dt.getFullYear();
    const mm = String(dt.getMonth() + 1).padStart(2, "0");
    const dd = String(dt.getDate()).padStart(2, "0");
    const hh = String(dt.getHours()).padStart(2, "0");
    const mi = String(dt.getMinutes()).padStart(2, "0");
    const ss = String(dt.getSeconds()).padStart(2, "0");
    return `${yyyy}/${mm}/${dd} ${hh}:${mi}:${ss}`;
  }

  function normalizeLogSource(raw) {
    const value = String(raw || "").trim().toLowerCase();
    if (
      value === "app" ||
      value === "lanlauncherng" ||
      value === "sync" ||
      value === "resilio" ||
      value === "iroh" ||
      value === "unknown"
    ) {
      if (value === "app") {
        return "lanlauncherng";
      }
      if (value === "sync") {
        return "resilio";
      }
      return value;
    }
    return "unknown";
  }

  function normalizeLogFilter(raw) {
    const value = String(raw || "").trim().toLowerCase();
    if (
      value === "all" ||
      value === "app" ||
      value === "lanlauncherng" ||
      value === "sync" ||
      value === "resilio" ||
      value === "iroh" ||
      value === "unknown"
    ) {
      if (value === "app") {
        return "lanlauncherng";
      }
      if (value === "sync") {
        return "resilio";
      }
      return value;
    }
    return "all";
  }

  function normalizeLogLimit(raw) {
    const value = String(raw || "").trim();
    return ["200", "500", "1000", "2000"].includes(value) ? value : "200";
  }

  function logSourceLabel(source) {
    switch (normalizeLogSource(source)) {
      case "lanlauncherng":
        return t("logs.source_lanlauncherng", "LANLauncherNG");
      case "resilio":
        return t("logs.source_resilio", "Resilio");
      case "iroh":
        return t("logs.source_iroh", "LLNG Share");
      default:
        return t("logs.source_unknown", "Unknown");
    }
  }

  function formatLogLine(entry) {
    const normalizedSource = normalizeLogSource(entry?.source || "");
    const ts = formatLogTimestamp(entry?.ts || "");
    const msg = String(
      entry?.msg || entry?.message || entry?.line || entry?.text || "",
    ).trim();
    const label = logSourceLabel(normalizedSource).toUpperCase();
    if (normalizedSource === "lanlauncherng") {
      const level = String(entry?.level || "").trim();
      return `${ts} [${label}] ${level} ${msg}`.trim();
    }
    return `${ts} [${label}] ${msg}`.trim();
  }

  function logEntryMatchesFilter(entry, filter) {
    const normalizedFilter = normalizeLogFilter(filter);
    if (normalizedFilter === "all") {
      return true;
    }
    return normalizeLogSource(entry?.source || "") === normalizedFilter;
  }

  function logEntrySortTime(entry) {
    const parsed = Date.parse(String(entry?.ts || "").trim());
    return Number.isFinite(parsed) ? parsed : Number.MAX_SAFE_INTEGER;
  }

  function buildLogEntries(payload) {
    const timeline = Array.isArray(payload?.entries) ? payload.entries : [];
    const entries = [];
    const seen = new Set();
    const pushEntry = (item) => {
      const entry = {
        source: normalizeLogSource(item?.source || "unknown"),
        ts: String(item?.ts || "").trim(),
        level: String(item?.level || "").trim(),
        msg: String(
          item?.msg || item?.message || item?.line || item?.text || "",
        ).trim(),
      };
      if (!entry.msg) {
        return;
      }
      const signature = `${entry.source}|${entry.ts}|${entry.level}|${entry.msg}`;
      if (seen.has(signature)) {
        return;
      }
      seen.add(signature);
      entries.push(entry);
    };

    for (const item of timeline) {
      pushEntry(item);
    }
    return entries;
  }

  function renderLogsFromCache() {
    const filter = normalizeLogFilter(state.logsSourceFilter);
    const filteredEntries = state.logsEntries.filter((entry) =>
      logEntryMatchesFilter(entry, filter),
    );
    if (!filteredEntries.length) {
      el.logsOutput.textContent = t(
        "logs.empty_filtered",
        "No logs match the selected filter.",
      );
      return;
    }
    const fragment = document.createDocumentFragment();
    for (const entry of filteredEntries) {
      const line = document.createElement("span");
      line.className = `logs-line logs-line-source-${entry.source}`;
      line.textContent = formatLogLine(entry);
      fragment.append(line, document.createTextNode("\n"));
    }
    el.logsOutput.replaceChildren(fragment);
    if (!state.logsPaused) {
      el.logsOutput.scrollTop = el.logsOutput.scrollHeight;
    }
  }

  function normalizeGridTileSize(value) {
    const key = String(value || "").toLowerCase();
    return Object.prototype.hasOwnProperty.call(GRID_TILE_SIZE_PRESETS, key)
      ? key
      : "medium";
  }

  function gridTileSizeConfig() {
    return GRID_TILE_SIZE_PRESETS[normalizeGridTileSize(state.gridTileSize)];
  }

  function parseCssPx(raw) {
    const value = Number.parseFloat(String(raw || "0"));
    return Number.isFinite(value) ? value : 0;
  }

  function updateCatalogGridSizing() {
    if (!el.gameList || state.viewMode !== "grid") {
      return;
    }
    const bounds = el.gameList.getBoundingClientRect();
    const width = Math.max(
      0,
      Math.floor(bounds.width || el.gameList.clientWidth || 0),
    );
    if (!width) {
      return;
    }
    const config = gridTileSizeConfig();
    const styles = getComputedStyle(el.gameList);
    const gap = Math.max(
      0,
      parseCssPx(styles.columnGap || styles.gap || "0"),
    );
    const trackWidth = (columns) => (width - gap * (columns - 1)) / columns;
    let columns = Math.max(
      1,
      Math.round((width + gap) / (config.preferredWidth + gap)),
    );
    let tileWidth = trackWidth(columns);
    while (columns > 1 && tileWidth < config.minWidth) {
      columns -= 1;
      tileWidth = trackWidth(columns);
    }
    while (tileWidth > config.maxWidth) {
      const nextColumns = columns + 1;
      const nextTileWidth = trackWidth(nextColumns);
      if (nextTileWidth >= tileWidth || nextTileWidth < config.minWidth) {
        break;
      }
      columns = nextColumns;
      tileWidth = nextTileWidth;
    }
    el.gameList.style.setProperty("--grid-cols", String(columns));
  }

  function applyViewMode() {
    const mode = state.viewMode === "grid" ? "grid" : "list";
    state.viewMode = mode;
    localStorage.setItem("llng.view_mode", mode);
    el.gameList.classList.toggle("grid-mode", mode === "grid");
    el.viewListBtn.classList.toggle("active", mode === "list");
    el.viewGridBtn.classList.toggle("active", mode === "grid");
    if (el.gridSizeSelect) {
      const sizeKey = normalizeGridTileSize(state.gridTileSize);
      state.gridTileSize = sizeKey;
      localStorage.setItem(GRID_TILE_SIZE_STORAGE_KEY, sizeKey);
      if (el.gridSizeSelect.value !== sizeKey) {
        el.gridSizeSelect.value = sizeKey;
      }
    }
    updateCatalogGridSizing();
  }

  function showDetailActionStatus(gameId, message) {
    if (!el.detailActionStatus) return;
    el.detailActionStatus.dataset.gameId = gameId;
    el.detailActionStatus.textContent = message;
    el.detailActionStatus.hidden = !message || gameId !== state.selectedGameId;
  }

  function isSafeLinkTarget(url) {
    const compact = String(url || "").replace(/[\u0000-\u0020]/g, "").toLowerCase();
    return Boolean(compact) && !/^(javascript|data|vbscript|file):/.test(compact);
  }

  function updateDetailActionStates() {
    if (el.detailActionStatus && el.detailActionStatus.dataset.gameId !== state.selectedGameId) {
      el.detailActionStatus.hidden = true;
    }
    const syncBlocked = !state.settings.library_path_initialized;
    const gameInstalled = isInstalled(state.selectedGame?.install_state);
    const gameInstalling = isInstalling(state.selectedGame?.install_state);
    const gameDownloading = isDownloading(state.selectedGame?.install_state);
    const gameBusy = gameInstalling || gameDownloading;
    const syncOnlyMode = Boolean(state.settings.sync_only_mode);
    const hasSelectedGame = Boolean(state.selectedGameId);
    const isLocalGame = selectedGameProviderType() === "local";
    const canUseGameActions =
      hasSelectedGame && !gameBusy && (gameInstalled || isLocalGame);
    const serverStartExists = Boolean(
      state.selectedGameStatus?.server_start_exists,
    );
    const gameSyncActive = Boolean(state.selectedGameSync?.active);
    const syncProgress = Math.max(
      0,
      Math.min(100, Number(state.selectedGameSync?.progress_percent || 0)),
    );
    // A complete download that is not installed: by choice in sync-only mode, or because an
    // earlier install failed. The complete content keeps syncing, so "Install Game" (which
    // starts a download) stays disabled and this button is the way to try again (LLNG-447).
    const manualInstallNeeded =
      hasSelectedGame &&
      !isLocalGame &&
      syncProgress >= 100 &&
      !gameBusy &&
      (!gameInstalled || (syncOnlyMode && Boolean(state.selectedGame?.needs_update)));
    const canStartSync =
      hasSelectedGame && !syncBlocked && !gameSyncActive && !gameBusy;
    const canStopSync =
      hasSelectedGame &&
      !syncBlocked &&
      (gameSyncActive || gameDownloading) &&
      !gameInstalling;
    const canEditLocalGame = isLocalGame && hasSelectedGame && !gameBusy;

    const effectiveRuntime = String(
      state.selectedGameLaunchSettings?.effective_linux_runtime ||
        state.settings.linux_windows_runtime ||
        "wine",
    ).toLowerCase();
    const showPrefixDeps =
      state.settings.platform === "linux" &&
      hasSelectedGame &&
      (gameInstalled || isLocalGame) &&
      (effectiveRuntime === "wine" ||
        effectiveRuntime === "proton" ||
        effectiveRuntime === "proton-ge");

    el.syncStart.hidden = isLocalGame;
    el.syncStop.hidden = isLocalGame;
    const isShareGame = selectedGameProviderType() === "iroh";
    if (el.syncRemoveData) {
      el.syncRemoveData.hidden = isLocalGame || !isShareGame || !state.selectedGameSync?.repository_present;
      el.syncRemoveData.disabled = !isShareGame || gameBusy;
    }
    // A "download only" game can be switched to installing while it downloads.
    const downloadOnly = Boolean(state.selectedGameSync?.download_only);
    const canSwitchToInstall =
      downloadOnly && hasSelectedGame && !syncBlocked && !gameInstalling;
    el.syncStart.disabled = !(canStartSync || canSwitchToInstall) || isLocalGame;
    el.syncStop.disabled = !canStopSync || isLocalGame;
    if (el.distributionPause) {
      const paused = Boolean(state.selectedGameSync?.distribution_paused);
      el.distributionPause.hidden =
        isLocalGame ||
        !hasSelectedGame ||
        !(paused || gameInstalled || gameSyncActive || state.selectedGameSync?.repository_present);
      el.distributionPause.disabled = gameInstalling;
      el.distributionPause.textContent = paused
        ? t("sync.distribution_resume", "Resume distribution")
        : t("sync.distribution_pause", "Pause distribution");
    }
    el.openGameFolder.disabled = !hasSelectedGame || gameBusy;
    if (el.installAnywayBtn) {
      el.installAnywayBtn.textContent = syncOnlyMode
        ? t("game.install_anyway", "Install Anyway")
        : t("game.install_again", "Install Now");
      el.syncStart.hidden = isLocalGame || (manualInstallNeeded && !syncOnlyMode);
      el.installAnywayBtn.hidden = !manualInstallNeeded;
      el.installAnywayBtn.disabled = !manualInstallNeeded;
    }
    if (el.syncOnly) {
      el.syncOnly.hidden =
        !hasSelectedGame || isLocalGame || gameInstalled || syncOnlyMode || downloadOnly || manualInstallNeeded;
      el.syncOnly.disabled = !canStartSync;
    }
    if (el.editLocalGameBtn) {
      el.editLocalGameBtn.hidden = !isLocalGame;
      el.editLocalGameBtn.disabled = !canEditLocalGame;
    }
    el.startGameBtn.disabled = !canUseGameActions;
    el.startServerBtn.hidden = !serverStartExists;
    el.startServerBtn.disabled = !canUseGameActions;
    // Anything on disk can be deleted, also after a failed install or during a download.
    const gameHasData =
      gameInstalled ||
      Boolean(state.selectedGameStatus?.game_dir_exists) ||
      syncProgress > 0 ||
      (selectedGameProviderType() === "iroh" && Boolean(state.selectedGameSync?.repository_present));
    el.deleteGameBtn.disabled = !hasSelectedGame || gameInstalling || !(isLocalGame || gameHasData);
    if (el.installProtonCommonDepsBtn) {
      el.installProtonCommonDepsBtn.hidden = !showPrefixDeps;
      el.installProtonCommonDepsBtn.disabled = !showPrefixDeps || gameBusy;
    }
    if (el.detailWinetricksPanel) {
      el.detailWinetricksPanel.hidden = !showPrefixDeps;
    }
    if (el.detailWinetricksInstallBtn) {
      el.detailWinetricksInstallBtn.disabled =
        !showPrefixDeps ||
        gameBusy ||
        state.selectedGameWinetricksPackages.length === 0;
    }
    if (el.detailWinetricksRemoveBtn) {
      el.detailWinetricksRemoveBtn.disabled = !showPrefixDeps || gameBusy;
    }
    if (el.detailWinetricksSaveBtn) {
      el.detailWinetricksSaveBtn.disabled = !showPrefixDeps || gameBusy;
    }
    if (el.detailLocalNote) {
      el.detailLocalNote.hidden = !isLocalGame;
    }
    if (el.detailWinetricksSelectCommon) {
      const hasRecommended =
        recommendedWinetricksPackagesFromMetadata().length > 0;
      el.detailWinetricksSelectCommon.disabled =
        !showPrefixDeps || !hasRecommended;
    }
    if (el.detailWinetricksSelectAll) {
      el.detailWinetricksSelectAll.disabled = !showPrefixDeps;
    }
    if (el.detailWinetricksSelectNone) {
      el.detailWinetricksSelectNone.disabled = !showPrefixDeps;
    }
    el.syncStart.textContent =
      gameInstalled || syncOnlyMode
        ? t("sync.start", "Start Sync")
        : t("sync.install_game", "Install Game");
    updateDetailLinuxRuntimeControl();
  }

  function updateDetailLinuxRuntimeControl() {
    if (!el.detailLinuxRuntimeSelect || !el.labelDetailLinuxRuntime) {
      return;
    }
    const show =
      state.settings.platform === "linux" &&
      Boolean(state.selectedGameId) &&
      !isInstalling(state.selectedGame?.install_state);
    el.labelDetailLinuxRuntime.hidden = !show;
    el.detailLinuxRuntimeSelect.hidden = !show;
    el.detailLinuxRuntimeSelect.disabled = !show;
    if (el.labelDetailLinuxLeaveTerminalOpen) {
      el.labelDetailLinuxLeaveTerminalOpen.hidden = !show;
    }
    if (el.detailLinuxLeaveTerminalOpenCheckbox) {
      el.detailLinuxLeaveTerminalOpenCheckbox.hidden = !show;
      el.detailLinuxLeaveTerminalOpenCheckbox.disabled = !show;
    }
    if (!show) {
      return;
    }
    const selectedOverride = String(
      state.selectedGameLaunchSettings?.linux_runtime_override || "",
    );
    el.detailLinuxRuntimeSelect.value = selectedOverride;
    if (el.detailLinuxLeaveTerminalOpenCheckbox) {
      el.detailLinuxLeaveTerminalOpenCheckbox.checked = Boolean(
        state.selectedGameLaunchSettings?.linux_leave_terminal_open,
      );
    }
    const effectiveRuntime = String(
      state.selectedGameLaunchSettings?.effective_linux_runtime ||
        state.settings.linux_windows_runtime ||
        "wine",
    ).toLowerCase();
    const labelTemplate = selectedOverride
      ? t(
          "game.detail_linux_runtime_effective",
          "Runtime for this game (effective: {runtime})",
        )
      : t(
          "game.detail_linux_runtime_global_fallback",
          "Runtime for this game (using global: {runtime})",
        );
    el.labelDetailLinuxRuntime.textContent = labelTemplate.replace(
      "{runtime}",
      runtimeLabel(effectiveRuntime),
    );
  }

  function runtimeLabel(runtime) {
    const value = String(runtime || "wine").toLowerCase();
    if (value === "native") {
      return t("settings.linux_runtime_native", "Native preferred");
    }
    if (value === "proton") {
      return t("settings.linux_runtime_proton", "Proton");
    }
    if (value === "proton-ge") {
      return t("settings.linux_runtime_proton_ge", "Proton GE");
    }
    return t("settings.linux_runtime_wine", "Wine");
  }

  function launchMethodLabel(method) {
    const value = String(method || "")
      .trim()
      .toLowerCase();
    if (value === "linux_native_script") {
      return t(
        "game.console_method_linux_native_script",
        "Linux native script",
      );
    }
    if (value === "linux_cmd_wrapper") {
      return t("game.console_method_linux_cmd_wrapper", "Linux CMD wrapper");
    }
    if (value === "windows_cmd") {
      return t("game.console_method_windows_cmd", "Windows CMD");
    }
    return value || t("ui.unknown", "unknown");
  }

  function renderDetailMeta() {
    if (!state.selectedGame) {
      return;
    }
    if (!el.detailMeta) {
      return;
    }
    const installedVersion = String(
      state.selectedGame.installed_version || "",
    ).trim();
    const latestVersion = String(state.selectedGame.version || "").trim();
    const badges = [];
    badges.push(
      `${t("ui.players", "Players")}: ${state.selectedGame.max_players || "-"}`,
    );
    badges.push(`${t("ui.size", "Size")}: ${state.selectedGame.size_gb} GB`);
    badges.push(
      `${t("ui.installed_version", "Installed")}: ${installedVersion || "-"}`,
    );
    if (latestVersion && latestVersion !== installedVersion) {
      badges.push(`${t("ui.latest_version", "Latest")}: ${latestVersion}`);
    }
    badges.push(
      `${t("sync.item_progress", "Sync progress")}: ${Math.max(0, Math.min(100, Number(state.selectedGameSync.progress_percent || 0)))}%`,
    );
    if (selectedGameProviderType() === "local") {
      badges.push(t("game.local_detail_badge", "Local entry"));
    }

    if (state.selectedGameSync.install_waiting) {
      badges.push(installWaitingLabel(state.selectedGameSync));
    } else if (isInstalling(state.selectedGameSync.install_state)) {
      badges.push(t("game.installing", "Installing"));
    }

    el.detailMeta.innerHTML = "";
    for (const text of badges) {
      const badge = document.createElement("span");
      badge.className = "meta-badge";
      badge.textContent = text;
      el.detailMeta.append(badge);
    }
  }

  function renderDetailLinks() {
    if (!el.detailLinks || !el.detailLinksList) {
      return;
    }
    const links = Array.isArray(state.selectedGame?.metadata?.links)
      ? state.selectedGame.metadata.links
      : [];
    el.detailLinksList.innerHTML = "";
    if (!links.length) {
      el.detailLinks.hidden = true;
      return;
    }
    if (el.detailLinksTitle) {
      el.detailLinksTitle.textContent = t("game.links", "Links");
    }
    for (const entry of links) {
      const url = String(entry?.url || "").trim();
      if (!isSafeLinkTarget(url)) {
        continue;
      }
      const label = localizedText(entry?.label, state.locale) || url;
      const anchor = document.createElement("a");
      anchor.className = "detail-link";
      anchor.href = url;
      anchor.target = "_blank";
      anchor.rel = "noopener noreferrer";
      anchor.textContent = label;
      el.detailLinksList.append(anchor);
    }
    el.detailLinks.hidden = el.detailLinksList.childElementCount === 0;
  }

  function updateDetailBadges() {
    if (!state.selectedGame) {
      updateDetailDownloadProgress(false);
      if (el.detailDownloadingBadge) {
        el.detailDownloadingBadge.hidden = true;
      }
      if (el.detailSyncingBadge) {
        el.detailSyncingBadge.hidden = true;
      }
      if (el.detailFullySyncedBadge) {
        el.detailFullySyncedBadge.hidden = true;
      }
      el.detailUpdateBadge.hidden = true;
      el.detailUpToDateBadge.hidden = true;
      if (el.detailProviderBadge) {
        el.detailProviderBadge.hidden = true;
      }
      if (el.detailInstallingBadge) {
        el.detailInstallingBadge.hidden = true;
      }
      return;
    }
    const installing = isInstalling(state.selectedGame.install_state);
    const downloading =
      isDownloading(state.selectedGame.install_state) ||
      String(state.selectedGameSync?.sync_state || "").toLowerCase() ===
        "downloading";
    const syncing = isSyncing(state.selectedGameSync?.sync_state);
    const readyToInstall = isReadyToInstall(state.selectedGameSync?.sync_state);
    const installed = isInstalled(state.selectedGame.install_state);
    const needsUpdate = Boolean(state.selectedGame.needs_update);
    updateDetailDownloadProgress(downloading || syncing, installing);
    if (el.detailDownloadingBadge) {
      el.detailDownloadingBadge.textContent = t(
        "game.downloading",
        "Downloading",
      );
      el.detailDownloadingBadge.hidden = !downloading;
    }
    if (el.detailSyncingBadge) {
      el.detailSyncingBadge.textContent = t("game.syncing", "Syncing");
      el.detailSyncingBadge.hidden = !syncing;
    }
    if (el.detailFullySyncedBadge) {
      el.detailFullySyncedBadge.textContent = t(
        "game.fully_synced",
        "Fully synced",
      );
      el.detailFullySyncedBadge.hidden = !readyToInstall;
    }
    if (el.detailInstallingBadge) {
      el.detailInstallingBadge.hidden = !installing;
      const label = el.detailInstallingBadge.querySelector(".installing-label");
      if (label) {
        label.textContent = t("game.installing", "Installing");
      }
    }
    el.detailUpdateBadge.textContent = t(
      "game.update_available",
      "Update available",
    );
    el.detailUpdateBadge.hidden =
      installing || downloading || syncing || readyToInstall || !needsUpdate;
    el.detailUpToDateBadge.textContent = t("game.up_to_date", "Up to date");
    el.detailUpToDateBadge.hidden =
      installing ||
      downloading ||
      syncing ||
      readyToInstall ||
      !installed ||
      needsUpdate;
    if (el.detailProviderBadge) {
      el.detailProviderBadge.textContent = t(
        "game.provider_detail_badge",
        "Provider: {provider}",
      ).replace("{provider}", selectedGameProviderLabel());
      el.detailProviderBadge.hidden = false;
    }
  }

  // What a running install shows (LLNG-463): no percentage while preparing or setting up.
  function installProgressState(sync) {
    const phase = String(sync?.install_phase || "");
    const raw = sync?.install_percent;
    const percent =
      phase === "extracting" && raw !== null && raw !== undefined
        ? Math.max(0, Math.min(100, Math.round(Number(raw) || 0)))
        : null;
    const label =
      phase === "extracting"
        ? t("game.install_progress", "Installation")
        : phase === "configuring"
          ? t("game.install_configuring", "Setting up")
          : t("game.install_preparing", "Preparing installation");
    return { percent, label };
  }

  function updateDetailDownloadProgress(showDownloading, installing = false) {
    if (
      !el.detailDownloadProgress ||
      !el.detailDownloadProgressLabel ||
      !el.detailDownloadProgressValue ||
      !el.detailDownloadProgressTrack ||
      !el.detailDownloadProgressFill
    ) {
      return;
    }
    const progress = Math.max(
      0,
      Math.min(
        100,
        Math.round(Number(state.selectedGameSync?.progress_percent || 0)),
      ),
    );
    el.detailDownloadProgress.hidden = !(showDownloading || installing);
    const install = installing ? installProgressState(state.selectedGameSync) : null;
    el.detailDownloadProgressTrack.classList.toggle(
      "is-indeterminate",
      Boolean(install) && install.percent === null,
    );
    if (install) {
      el.detailDownloadProgressLabel.textContent = install.label;
      el.detailDownloadProgressValue.textContent =
        install.percent === null ? "" : `${install.percent}%`;
      el.detailDownloadProgressFill.style.width =
        install.percent === null ? "" : `${install.percent}%`;
      el.detailDownloadProgressTrack.setAttribute("aria-label", install.label);
      if (install.percent === null) {
        el.detailDownloadProgressTrack.removeAttribute("aria-valuenow");
      } else {
        el.detailDownloadProgressTrack.setAttribute("aria-valuenow", String(install.percent));
      }
      return;
    }
    if (!showDownloading) {
      el.detailDownloadProgressValue.textContent = "0%";
      el.detailDownloadProgressFill.style.width = "0%";
      el.detailDownloadProgressTrack.setAttribute("aria-valuenow", "0");
      return;
    }
    const progressLabel = t("sync.item_progress", "Sync progress");
    el.detailDownloadProgressLabel.textContent = progressLabel;
    el.detailDownloadProgressValue.textContent = `${progress}%`;
    el.detailDownloadProgressFill.style.width = `${progress}%`;
    el.detailDownloadProgressTrack.setAttribute("aria-label", progressLabel);
    el.detailDownloadProgressTrack.setAttribute(
      "aria-valuenow",
      String(progress),
    );
  }

  function updateDetailArtworkState() {
    if (!el.detailImage) {
      return;
    }
    const visuallyInstalled =
      isInstalled(state.selectedGame?.install_state) ||
      isReadyToInstall(state.selectedGameSync?.sync_state);
    el.detailImage.classList.toggle("grayscale", !visuallyInstalled);
  }

  function updateInstallPrereqButtonState() {
    if (!el.installPrereqBtn) {
      return;
    }
    const isWindows = state.settings.platform === "windows";
    el.installPrereqBtn.disabled = !isWindows;
    if (el.installWineCommonDepsBtn) {
      const isLinux = state.settings.platform === "linux";
      el.installWineCommonDepsBtn.disabled = !isLinux;
      el.installWineCommonDepsBtn.hidden = !isLinux;
    }
  }

  function updateNetworkModeButtonState() {
    const syncBlocked = !state.settings.library_path_initialized;
    const supported =
      state.settings.platform === "windows" ||
      state.settings.platform === "linux";
    const disabled = syncBlocked || !supported;
    if (el.syncModeLanBtn) {
      el.syncModeLanBtn.disabled = disabled;
    }
    if (el.syncModeInternetBtn) {
      el.syncModeInternetBtn.disabled = disabled;
    }
    if (el.shareModeLanBtn) {
      el.shareModeLanBtn.disabled = disabled;
    }
    if (el.shareModeInternetBtn) {
      el.shareModeInternetBtn.disabled = disabled;
    }
    if (el.setNetworkPrivateBtn) {
      el.setNetworkPrivateBtn.disabled = state.settings.platform !== "windows";
    }
  }

  function setLaunchConsoleLines(lines = []) {
    if (!el.startGameConsole) {
      return;
    }
    el.startGameConsole.textContent = lines.join("\n").trim();
    // LLNG-472: the newest line stays in view.
    el.startGameConsole.scrollTop = el.startGameConsole.scrollHeight;
  }

  function setWizardConsoleLines(lines = []) {
    if (!el.wizardConsole) {
      return;
    }
    el.wizardConsole.textContent = lines.join("\n").trim();
  }

  function appendWizardConsoleLine(line) {
    if (!el.wizardConsole) {
      return;
    }
    const message = String(line || "").trim();
    if (!message) {
      return;
    }
    const existing = el.wizardConsole.textContent
      ? el.wizardConsole.textContent.split("\n")
      : [];
    existing.push(message);
    // Keep the wizard console short and focused on latest setup steps.
    const visible = existing.slice(-12);
    el.wizardConsole.textContent = visible.join("\n");
    el.wizardConsole.scrollTop = el.wizardConsole.scrollHeight;
  }

  function updateStartupScreen() {
    if (!el.startupScreen) {
      return;
    }
    if (!state.backendReady) el.startupScreen.hidden = false;
    else if (window.LLNGFx) window.LLNGFx.finishBoot(el.startupScreen);
    else el.startupScreen.hidden = true;
    if (el.startupTitle) {
      el.startupTitle.textContent = t(
        "startup.title",
        "Starting LANLauncherNG",
      );
    }
    if (el.startupText) {
      el.startupText.textContent = t(
        "startup.text",
        "Waiting for backend services...",
      );
    }
  }

  function setShutdownUpdateConsoleLines(lines = []) {
    state.shutdownUpdateLines = lines
      .map((line) => String(line || "").trim())
      .filter((line) => line.length > 0)
      .slice(-80);
    if (!el.shutdownUpdateConsole) {
      return;
    }
    el.shutdownUpdateConsole.textContent = state.shutdownUpdateLines.join("\n");
    el.shutdownUpdateConsole.scrollTop = el.shutdownUpdateConsole.scrollHeight;
  }

  function setShutdownUpdateModalVisible(visible) {
    if (!el.shutdownUpdateModal) {
      return;
    }
    el.shutdownUpdateModal.hidden = !visible;
  }

  function setShutdownUpdateConfirmVisible(visible) {
    if (!el.shutdownUpdateConfirmBtn) {
      return;
    }
    el.shutdownUpdateConfirmBtn.hidden = !visible;
    el.shutdownUpdateConfirmBtn.disabled = !visible;
  }

  function setShutdownUpdateRecoveryButtonsVisible(visible) {
    const show = Boolean(visible);
    if (el.shutdownUpdateResumeBtn) {
      el.shutdownUpdateResumeBtn.hidden = !show;
      el.shutdownUpdateResumeBtn.disabled = !show;
    }
    if (el.shutdownUpdateAbortBtn) {
      el.shutdownUpdateAbortBtn.hidden = !show;
      el.shutdownUpdateAbortBtn.disabled = !show;
    }
  }

  function stopShutdownUpdatePolling() {
    if (state.shutdownUpdatePollTimer) {
      window.clearInterval(state.shutdownUpdatePollTimer);
      state.shutdownUpdatePollTimer = 0;
    }
  }

  function stopShutdownUpdateAutoClose() {
    if (state.shutdownUpdateAutoCloseTimer) {
      window.clearInterval(state.shutdownUpdateAutoCloseTimer);
      state.shutdownUpdateAutoCloseTimer = 0;
    }
  }

  function formatTemplate(template, values = {}) {
    let text = String(template || "");
    for (const [key, value] of Object.entries(values)) {
      text = text.replaceAll(`{${key}}`, String(value));
    }
    return text;
  }

  function closeFrontendWindow() {
    attemptWindowClose();
    window.setTimeout(() => {
      attemptWindowClose();
    }, 120);
  }

  function sendShutdownKeepaliveOnWindowClose() {
    if (state.shutdownSignalSent) {
      return;
    }
    state.shutdownSignalSent = true;
    try {
      fetch("/app/shutdown?reason=unload", {
        method: "GET",
        cache: "no-store",
        keepalive: true,
      }).catch(() => {});
    } catch (_err) {
      // Best-effort unload signal only.
    }
  }

  function startShutdownUpdateAutoClose(seconds) {
    const totalSeconds = Math.max(1, Number(seconds) || 0);
    if (!totalSeconds) {
      return;
    }
    stopShutdownUpdatePolling();
    stopShutdownUpdateAutoClose();
    setShutdownUpdateConfirmVisible(false);
    setShutdownUpdateRecoveryButtonsVisible(false);
    let remaining = totalSeconds;
    if (el.shutdownUpdateText) {
      el.shutdownUpdateText.textContent = formatTemplate(
        t(
          "app.shutdown_update_handoff_countdown",
          "Updater launched in a separate window. This frontend will close in {seconds} seconds.",
        ),
        { seconds: remaining },
      );
    }
    state.shutdownUpdateAutoCloseTimer = window.setInterval(() => {
      remaining -= 1;
      if (remaining <= 0) {
        stopShutdownUpdateAutoClose();
        closeFrontendWindow();
        return;
      }
      if (el.shutdownUpdateText) {
        el.shutdownUpdateText.textContent = formatTemplate(
          t(
            "app.shutdown_update_handoff_countdown",
            "Updater launched in a separate window. This frontend will close in {seconds} seconds.",
          ),
          { seconds: remaining },
        );
      }
    }, 1000);
  }

  function formatShutdownUpdateStatus(shutdown) {
    const resultCode = String(shutdown?.updater_result_code || "")
      .trim()
      .toLowerCase();
    const phase = String(shutdown?.updater_phase || shutdown?.phase || "")
      .trim()
      .toLowerCase();
    const status = String(shutdown?.updater_status || "")
      .trim()
      .toLowerCase();
    const detail = String(shutdown?.updater_detail || "")
      .trim()
      .toLowerCase();
    const rollback = Boolean(shutdown?.rollback_performed);
    const exitCodeRaw = Number(shutdown?.updater_exit_code);
    const hasExitCode = Number.isFinite(exitCodeRaw) && exitCodeRaw !== -1;
    const exitCode = hasExitCode ? exitCodeRaw : null;
    const phaseText = t(
      `app.shutdown_update_phase_${phase || "unknown"}`,
      phase || t("app.shutdown_update_phase_unknown", "unknown"),
    );
    const statusText = status
      ? t(`app.shutdown_update_status_${status}`, status)
      : t("app.shutdown_update_status_unknown", "unknown");
    const detailText = detail
      ? t(`app.shutdown_update_detail_${detail}`, detail)
      : "";
    const rollbackText = rollback
      ? t("app.shutdown_update_rollback_yes", "Rollback: yes")
      : t("app.shutdown_update_rollback_no", "Rollback: no");
    const exitCodeText =
      exitCode === null
        ? ""
        : t("app.shutdown_update_exit_code", "Exit code: {code}").replace(
            "{code}",
            String(exitCode),
          );
    const resultText = resultCode
      ? t(`app.shutdown_update_result_${resultCode}`, resultCode)
      : "";
    return [
      resultText,
      phaseText,
      statusText,
      detailText,
      rollbackText,
      exitCodeText,
    ]
      .filter((entry) => String(entry || "").trim().length > 0)
      .join(" | ");
  }

  function setShutdownUpdateStatusText(shutdown) {
    if (!el.shutdownUpdateStatus) {
      return;
    }
    el.shutdownUpdateStatus.textContent = formatShutdownUpdateStatus(shutdown);
  }

  function isInitialSetupComplete() {
    const nickname = String(state.settings.nickname || "").trim();
    return (
      nickname.length > 0 && Boolean(state.settings.library_path_initialized)
    );
  }

  function shouldShowWelcomeWizard() {
    const nickname = String(state.settings.nickname || "").trim();
    return nickname.length === 0 || !state.settings.library_path_initialized;
  }

  function setSettingsCollapsed(collapsed, persist = true) {
    state.settingsCollapsed = Boolean(collapsed);
    if (persist) {
      localStorage.setItem(
        "llng.settings_collapsed",
        state.settingsCollapsed ? "1" : "0",
      );
    }
    if (el.settingsSection) {
      el.settingsSection.classList.toggle("collapsed", state.settingsCollapsed);
    }
    if (el.settingsToggleBtn) {
      el.settingsToggleBtn.textContent = state.settingsCollapsed
        ? t("settings.expand", "Expand")
        : t("settings.collapse", "Collapse");
    }
  }

  function setLogsCollapsed(collapsed, persist = true) {
    state.logsCollapsed = Boolean(collapsed);
    if (persist) {
      localStorage.setItem(
        "llng.logs_collapsed",
        state.logsCollapsed ? "1" : "0",
      );
    }
    if (el.logsOutput) {
      const logsSection = el.logsOutput.closest(
        'section[aria-labelledby="logs-title"]',
      );
      if (logsSection) {
        logsSection.classList.toggle("logs-collapsed", state.logsCollapsed);
      }
    }
    if (el.logsToggleBtn) {
      el.logsToggleBtn.textContent = state.logsCollapsed
        ? t("logs.expand", "Expand")
        : t("logs.collapse", "Collapse");
    }
  }

  // The Tools section (LLNG-501): shown when the catalog has a tool, or on a Linux server (netboot).
  function toolsForceVisible() {
    return (currentLanMode() === "server" || netbootRemote()) && !state.kids?.active;
  }

  // A client logged in as admin of a headless server controls the network boot of that server (LLNG-518).
  function netbootRemote() {
    return currentLanMode() === "client" && isPartyActive() && Boolean(state.partyRights?.headless) && Boolean(state.partyRights?.is_manager);
  }

  async function netbootApi(method, path, body) {
    if (!netbootRemote()) return method === "GET" ? apiGet(path) : apiPost(path, body);
    try {
      const result = await partyAction("netboot.call", { method, path: path.replace(/^\/netboot\//, ""), body: body || {} });
      return { result };
    } catch (error) {
      return { result: { ok: false, message: String(error?.message || error) } };
    }
  }

  // An admin login at a headless server runs that server from here (LLNG-587): same forms, other target.
  // Which server the server forms show: empty for this computer's own.
  function serverKey() {
    return netbootRemote() ? `remote:${state.party?.server || ""}` : "";
  }

  // Requests to a party server are limited to 256 KiB, so a large cover is scaled down first.
  async function fitCover(item) {
    let data = String(item.game_image_data_url || "");
    if (data.length <= 180000) return item;
    const bitmap = await createImageBitmap(await (await fetch(data)).blob());
    for (let side = 1000; side >= 250 && data.length > 180000; side -= 150) {
      const scale = Math.min(1, side / bitmap.width, side / bitmap.height);
      const canvas = document.createElement("canvas");
      canvas.width = Math.max(1, Math.round(bitmap.width * scale));
      canvas.height = Math.max(1, Math.round(bitmap.height * scale));
      canvas.getContext("2d").drawImage(bitmap, 0, 0, canvas.width, canvas.height);
      data = canvas.toDataURL("image/jpeg", 0.8);
    }
    return { ...item, game_image_data_url: data, game_image_name: "cover.jpg" };
  }

  async function serverApi(call, local, body) {
    if (!netbootRemote()) return local();
    return { result: await partyAction("server.call", { call, body: body || {} }) };
  }

  function lanPairingApi(body) {
    return serverApi("pairing", () => apiPost("/lan/games", body), body);
  }

  function renderPairingSection() {
    if (!el.lanPairServerSection) return;
    const hidden = currentLanMode() === "client" && !netbootRemote();
    const appears = el.lanPairServerSection.hidden && !hidden;
    el.lanPairServerSection.hidden = hidden;
    if (appears) loadLanPairOpen();
    renderLanModeHint();
  }

  const netbootUi = window.LLNGNetboot.create({
    remote: () => netbootRemote(),
    apiGet: (path) => netbootApi("GET", path),
    apiPost: (path, payload) => netbootApi("POST", path, payload),
    t: (key, fallback) => t(key, fallback),
  });

  const toolsUi = window.LLNGTools.create({
    apiGet: (path, options) => apiGet(path, options),
    t: (key, fallback) => t(key, fallback),
    locale: () => state.locale,
    onVisibility: (visible) => {
      // Not in kids mode: downloading and removing system images is for adults.
      const shown = visible && !state.kids?.active;
      if (el.tabToolsBtn) el.tabToolsBtn.hidden = !shown;
      if (!shown && state.activeTab === "tools") setActiveTab("home", false);
    },
  });

  function normalizeTabName(raw) {
    const value = String(raw || "").trim().toLowerCase();
    // LLNG-380 merged the former Status tab into Sync & providers.
    if (value === "status") return "providers";
    if (["home", "food", "files", "info", "tournament", "diag", "tools", "downloads", "jukebox", "minigames", "seats", "schedule", "providers", "settings", "logs"].includes(value)) {
      return value;
    }
    return "home";
  }

  function normalizeProviderTabName(raw) {
    const value = String(raw || "").trim().toLowerCase();
    return value === "resilio" ? value : "iroh";
  }

  function providerInterfaceList() {
    const items = Array.isArray(state.settings.provider_interfaces)
      ? state.settings.provider_interfaces
      : [];
    return items
      .map((item) => {
        const providerType = normalizeProviderTabName(item?.provider_type);
        return {
          provider_type: providerType,
          title: String(item?.title || "").trim(),
          iframe_url: String(item?.iframe_url || "").trim(),
          open_url: String(item?.open_url || "").trim(),
          running: Boolean(item?.running),
          available: Boolean(item?.available),
          installed: item?.installed !== false,
          state: String(item?.state || "").trim().toLowerCase(),
          pid:
            item?.pid === null || item?.pid === undefined
              ? null
              : Number(item.pid),
          last_error: String(item?.last_error || "").trim(),
        };
      })
      .filter((item) => item.provider_type);
  }

  function providerInterfaceForType(providerType) {
    const normalized = normalizeProviderTabName(providerType);
    return (
      providerInterfaceList().find(
        (item) => item.provider_type === normalized,
      ) || {
        provider_type: normalized,
        title: normalized === "iroh" ? "LLNG Share" : "Resilio",
        iframe_url: "",
        open_url: "",
        running: false,
        available: false,
        state: "stopped",
        pid: null,
        last_error: "",
      }
    );
  }

  function normalizeProviderState(raw) {
    const value = String(raw || "").trim().toLowerCase();
    if (
      [
        "running",
        "starting",
        "stopped",
        "stopping",
        "blocked",
        "failed",
        "disabled",
        "unknown",
      ].includes(value)
    ) {
      return value;
    }
    return "unknown";
  }

  function providerStateLabel(stateName) {
    const normalized = normalizeProviderState(stateName);
    if (normalized === "running") {
      return t("sync.provider_running", "running");
    }
    if (normalized === "starting") {
      return t("sync.provider_starting", "starting");
    }
    if (normalized === "stopping") {
      return t("sync.provider_stopping", "stopping");
    }
    if (normalized === "blocked") {
      return t("sync.provider_blocked", "blocked");
    }
    if (normalized === "failed") {
      return t("sync.provider_failed", "failed");
    }
    if (normalized === "disabled") {
      return t("sync.provider_disabled", "disabled");
    }
    if (normalized === "stopped") {
      return t("sync.provider_stopped", "stopped");
    }
    return t("sync.provider_unknown", "unknown");
  }

  function providerStateClass(stateName) {
    const normalized = normalizeProviderState(stateName);
    if (normalized === "running") {
      return "is-running";
    }
    if (normalized === "starting") {
      return "is-starting";
    }
    if (normalized === "stopping") {
      return "is-stopping";
    }
    if (normalized === "blocked") {
      return "is-blocked";
    }
    if (normalized === "failed") {
      return "is-failed";
    }
    if (normalized === "disabled") {
      return "is-disabled";
    }
    return "is-stopped";
  }

  function providerActionDisabled(provider, action) {
    const stateName = String(provider?.state || "").trim().toLowerCase();
    const running = Boolean(provider?.running);
    if (action === "start") {
      return running || stateName === "starting" || stateName === "stopping";
    }
    if (action === "stop") {
      return stateName === "stopping" || (!running && stateName !== "starting");
    }
    if (action === "restart") {
      return stateName === "stopping";
    }
    return true;
  }

  function setActiveStatusProvider(providerType, persist = true) {
    const normalized = normalizeProviderTabName(providerType);
    state.activeStatusProvider = normalized;
    if (persist) {
      localStorage.setItem("llng.active_status_provider", normalized);
      // Status and console share one tab since LLNG-380: focusing a provider
      // shows its console below the cards.
      if (state.activeProviderTab !== normalized) {
        setActiveProviderTab(normalized);
        if (state.activeTab === "providers") refreshProviderPanel(true);
      }
    }
    renderStatusPanel();
  }

  // HUD effects (LLNG-380): app logic only reports events; fx-ui.js reacts.
  function fxEmit(type, detail = {}) {
    try {
      window.LLNGFx?.emit(type, detail);
    } catch (err) {
      console.error(err);
    }
  }

  function visibleTabButtons() {
    return [...document.querySelectorAll(".hud-sidebar .app-tab")].filter((button) => !button.hidden);
  }

  function cycleTab(step) {
    const buttons = visibleTabButtons();
    if (!buttons.length) return;
    const index = buttons.findIndex((button) => button.dataset.tab === state.activeTab);
    const next = buttons[(index + step + buttons.length) % buttons.length];
    setActiveTab(next.dataset.tab);
    next.focus({ preventScroll: true });
  }

  function updateHudTitle() {
    const title = document.getElementById("hud-topbar-title");
    const label = document.querySelector(`.app-tab[data-tab="${state.activeTab}"] .app-tab-label`);
    if (title) title.textContent = label ? label.textContent.trim() : "";
  }

  function setTabLabel(button, text) {
    if (!button) return;
    const label = button.querySelector(".app-tab-label");
    if (label) label.textContent = text;
    else button.textContent = text;
    button.title = text;
  }

  function setActiveTab(tab, persist = true) {
    const normalized = normalizeTabName(tab);
    state.activeTab = normalized;
    if (normalized === "settings") window.setTimeout(() => refreshServerUpdate().catch(() => {}), 0);
    if (persist) {
      localStorage.setItem("llng.active_tab", normalized);
    }
    const buttons = [
      [el.tabHomeBtn, "home"],
      [el.tabFoodBtn, "food"],
      [el.tabFilesBtn, "files"],
      [el.tabInfoBtn, "info"],
      [el.tabTournamentBtn, "tournament"],
      [el.tabSeatsBtn, "seats"],
      [el.tabScheduleBtn, "schedule"],
      [el.tabMinigamesBtn, "minigames"],
      [el.tabJukeboxBtn, "jukebox"],
      [el.tabDownloadsBtn, "downloads"],
      [el.tabDiagBtn, "diag"],
      [el.tabToolsBtn, "tools"],
      [el.tabProvidersBtn, "providers"],
      [el.tabSettingsBtn, "settings"],
      [el.tabLogsBtn, "logs"],
    ];
    for (const [button, buttonTab] of buttons) {
      if (!button) {
        continue;
      }
      button.classList.toggle("is-active", buttonTab === normalized);
      button.setAttribute(
        "aria-selected",
        buttonTab === normalized ? "true" : "false",
      );
    }
    const panels = [
      [el.homePanel, "home"],
      [el.foodPanel, "food"],
      [el.filesPanel, "files"],
      [el.infoPanel, "info"],
      [el.tournamentPanel, "tournament"],
      [el.seatsPanel, "seats"],
      [el.schedulePanel, "schedule"],
      [el.minigamesPanel, "minigames"],
      [el.jukeboxPanel, "jukebox"],
      [el.downloadsPanel, "downloads"],
      [el.diagPanel, "diag"],
      [el.toolsPanel, "tools"],
      [el.providersPanel, "providers"],
      [el.settingsPanel, "settings"],
      [el.logsPanel, "logs"],
    ];
    for (const [panel, panelTab] of panels) {
      if (!panel) {
        continue;
      }
      panel.hidden = panelTab !== normalized;
    }
    if (normalized === "providers") {
      renderStatusPanel();
    }
    if (normalized === "tools") {
      toolsUi.load({ forceVisible: toolsForceVisible() }).catch(() => {});
      toolsUi.start();
      netbootUi.load().catch(() => {});
      netbootUi.start();
    } else {
      toolsUi.stop();
      netbootUi.stop();
    }
    fxEmit("tab", { tab: normalized, user: persist });
    updateHudTitle();
    if (normalized === "food") {
      loadFood().catch(() => {});
    }
    if (normalized === "files" || (normalized === "settings" && (currentLanMode() === "server" || isPartyAdmin()))) {
      loadFiles().catch(() => {});
    }
    if (normalized === "settings") {
      loadPartyDevices().catch(() => {});
      refreshLanServerAssets().catch(() => {});
    }
    if (normalized === "info") loadPages().catch(() => {});
    if (normalized === "tournament") loadTournaments().catch(() => {});
    if (normalized === "seats") loadSeats().catch(() => {});
    if (normalized === "schedule") loadSchedule().catch(() => {});
    if (normalized === "minigames") loadMinigames().catch(() => {});
    if (normalized === "jukebox") loadJukebox().catch(() => {});
    if (normalized === "downloads") loadDownloads().catch(() => {});
    if (normalized === "diag") loadDiag().catch(() => {});
    if (normalized === "logs") pollOnce("logs", loadLogs);
    if (
      normalized === "settings" &&
      String(state.settings.lan_mode || "").toLowerCase() ===
        "server"
    ) {
      loadLanGameInventory().catch(() => {});
    }
    if (normalized === "settings" && currentLanMode() === "client") {
      scanLanServers().catch(() => {});
    }
    if (normalized === "providers") {
      setActiveProviderTab(state.activeProviderTab, false);
      refreshProviderPanel(true);
    }
  }

  function setActiveProviderTab(providerTab, persist = true) {
    const normalized = normalizeProviderTabName(providerTab);
    state.activeProviderTab = normalized;
    if (persist) {
      localStorage.setItem("llng.active_provider_tab", normalized);
    }
    for (const [providerType, button] of Object.entries(el.providerTabs)) {
      if (!button) {
        continue;
      }
      button.classList.toggle("is-active", providerType === normalized);
      button.setAttribute(
        "aria-selected",
        providerType === normalized ? "true" : "false",
      );
    }
  }

  function formatBytes(value) {
    const units = ["B", "KB", "MB", "GB", "TB"];
    let amount = Math.max(0, Number(value || 0));
    let unit = 0;
    while (amount >= 1024 && unit < units.length - 1) {
      amount /= 1024;
      unit += 1;
    }
    return `${amount.toLocaleString(undefined, { maximumFractionDigits: unit ? 1 : 0 })} ${units[unit]}`;
  }

  const SHARE_PHASES = ["publishing", "complete", "downloading", "checking", "waiting"];

  function shareChannelState(channel) {
    if (channel.paused) return t("ui.share_phase_paused", "Paused");
    if (channel.error) return t(`status.error_${channel.error}`, channel.error);
    const phase = SHARE_PHASES.includes(channel.phase) ? channel.phase : "waiting";
    return t(`ui.share_phase_${phase}`, phase);
  }

  function sharePeerDetails(channel) {
    const row = document.createElement("tr");
    row.className = "share-peer-row";
    const cell = document.createElement("td");
    cell.colSpan = 7;
    row.append(cell);
    const peers = Array.isArray(channel.peer_list) ? channel.peer_list : [];
    if (!peers.length) {
      cell.textContent = t("ui.share_peers_empty", "No peer has exchanged data on this channel since LLNG Share started.");
      return row;
    }
    const table = document.createElement("table");
    table.className = "share-table share-peer-table";
    const head = table.createTHead().insertRow();
    for (const [column, fallback] of [["id", "Peer"], ["role", "Role"], ["connection", "Connection"], ["address", "Address"], ["latency", "Latency"], ["received", "Received"], ["sent", "Sent"]]) {
      const th = document.createElement("th");
      th.textContent = t(`ui.share_peer_${column}`, fallback);
      head.append(th);
    }
    const body = table.createTBody();
    for (const peer of peers) {
      const roles = [];
      if (peer.publisher) roles.push(t("ui.share_peer_publisher", "Publisher"));
      if (peer.local) roles.push(t("ui.share_peer_local", "Local network"));
      const connection = !peer.connected
        ? t("ui.share_peer_disconnected", "Not connected")
        : peer.direct
          ? t("ui.share_peer_direct", "Direct")
          : t("ui.share_peer_relay", "Via relay");
      const values = [
        String(peer.id || "").slice(0, 10),
        roles.join(", ") || "-",
        connection,
        String(peer.address || "-"),
        peer.connected && peer.rtt_ms !== null ? `${peer.rtt_ms} ms` : "-",
        formatBytes(peer.received),
        formatBytes(peer.sent),
      ];
      const line = body.insertRow();
      for (const value of values) line.insertCell().textContent = value;
      line.cells[0].title = String(peer.id || "");
    }
    cell.append(table);
    return row;
  }

  function toggleShareChannel(path) {
    if (!state.shareOpenChannels.delete(path)) state.shareOpenChannels.add(path);
    renderShareChannels(state.shareChannelsPayload);
  }

  function renderShareChannels(payload) {
    if (!el.shareStatus || !el.shareChannelList) return;
    state.shareChannelsPayload = payload;
    // The list is rebuilt every few seconds; keyboard users keep their place.
    const focused = document.activeElement?.dataset?.sharePath;
    const channels = Array.isArray(payload?.channels) ? payload.channels : [];
    el.shareStatus.textContent = !payload?.available
      ? t("ui.share_unavailable", "LLNG Share is not running.")
      : channels.length
        ? ""
        : t("ui.share_empty", "Nothing is being downloaded or offered yet.");
    el.shareChannelList.replaceChildren(
      ...channels.flatMap((channel) => {
        const path = String(channel.path || channel.name || "");
        const open = state.shareOpenChannels.has(path);
        const row = document.createElement("tr");
        row.className = "share-channel-row";
        row.addEventListener("click", () => toggleShareChannel(path));
        const total = Number(channel.total_bytes || 0);
        const done = Number(channel.done_bytes || 0);
        const values = [
          String(channel.name || ""),
          shareChannelState(channel),
          total ? `${Math.floor((Math.min(done, total) / total) * 100)} %` : "-",
          total ? formatBytes(total) : "-",
          String(Number(channel.peers || 0)),
          formatBytes(channel.downloaded),
          formatBytes(channel.uploaded),
        ];
        values.forEach((value, index) => {
          const cell = document.createElement("td");
          if (index === 0) {
            const toggle = document.createElement("button");
            toggle.type = "button";
            toggle.className = "share-toggle";
            toggle.dataset.sharePath = path;
            toggle.setAttribute("aria-expanded", open ? "true" : "false");
            toggle.textContent = value;
            cell.append(toggle);
          } else {
            cell.textContent = value;
          }
          row.append(cell);
        });
        return open ? [row, sharePeerDetails(channel)] : [row];
      }),
    );
    if (focused) {
      for (const toggle of el.shareChannelList.querySelectorAll(".share-toggle")) {
        if (toggle.dataset.sharePath === focused) toggle.focus({ preventScroll: true });
      }
    }
  }

  async function refreshShareChannels(force = false) {
    if (state.shareChannelsLoading) return;
    if (!force && Date.now() - state.shareChannelsLastRefresh < 2000) return;
    state.shareChannelsLoading = true;
    state.shareChannelsLastRefresh = Date.now();
    try {
      renderShareChannels(await apiGet("/sync/providers/iroh/channels"));
    } catch (_error) {
      renderShareChannels({ available: false });
    } finally {
      state.shareChannelsLoading = false;
    }
  }

  function refreshProviderPanel(navigateIframe = false) {
    if (!el.providerFrameStatus) {
      return;
    }
    const isShare = state.activeProviderTab === "iroh";
    if (el.sharePanel) {
      el.sharePanel.hidden = !isShare;
    }
    if (el.providerIframe) {
      el.providerIframe.hidden = isShare;
    }
    el.providerFrameStatus.hidden = isShare;
    if (isShare) {
      refreshShareChannels();
      if (el.providerOpenExternalBtn) {
        el.providerOpenExternalBtn.disabled = true;
        el.providerOpenExternalBtn.dataset.url = "";
      }
      return;
    }
    if (!el.providerIframe) {
      return;
    }
    const provider = providerInterfaceForType(state.activeProviderTab);
    const title = provider.title || "Resilio";
    const iframeUrl = provider.iframe_url || "";
    const openUrl = provider.open_url || iframeUrl;
    const runningText = providerStateLabel(provider.state);
    el.providerFrameStatus.textContent = `${title}: ${runningText}. ${t("ui.provider_embed_hint", "If the embedded view is blocked, open the provider externally.")}`;
    el.providerIframe.title = title;
    const currentProvider = el.providerIframe.dataset.providerType || "";
    const currentUrl = el.providerIframe.dataset.currentUrl || "";
    const shouldNavigate =
      navigateIframe ||
      currentProvider !== state.activeProviderTab ||
      (!currentUrl && Boolean(iframeUrl));
    if (shouldNavigate) {
      // Background status polling must never navigate the iframe: embedded
      // provider menus, scroll position, and expanded panels stay untouched.
      el.providerIframe.src = iframeUrl || "about:blank";
      el.providerIframe.dataset.currentUrl = iframeUrl || "";
      el.providerIframe.dataset.providerType = state.activeProviderTab;
    }
    if (el.providerOpenExternalBtn) {
      el.providerOpenExternalBtn.disabled = !openUrl;
      el.providerOpenExternalBtn.dataset.url = openUrl;
    }
  }

  function openActiveProviderExternally() {
    const provider = providerInterfaceForType(state.activeProviderTab);
    const url = provider.open_url || provider.iframe_url || "";
    if (url) {
      window.open(url, "_blank", "noopener,noreferrer");
    }
  }

  function openProvidersTab(providerType = state.activeProviderTab) {
    setActiveTab("providers");
    setActiveProviderTab(providerType);
    refreshProviderPanel(true);
  }

  async function loadLanGameInventory({
    serverRolePreview = false,
    showLoading = false,
  } = {}) {
    if (showLoading) {
      state.lanGameInventory = {
        ...state.lanGameInventory,
        folders: [],
        message: "loading",
      };
      renderLanGameSharePanel();
    }
    const remote = serverKey();
    try {
      const suffix = serverRolePreview ? "?role=server" : "";
      const payload = remote
        ? await partyAction("server.call", { call: "folders" })
        : await apiGet(`/lan/games${suffix}`);
      const inventory = payload?.lan || {};
      if (serverKey() !== remote) return; // another computer's list by now
      state.lanGameInventory = {
        remote,
        root_path: String(inventory.root_path || ""),
        folders: Array.isArray(inventory.folders) ? inventory.folders : [],
        message: String(inventory.message || ""),
      };
    } catch (_err) {
      if (serverKey() !== remote) return;
      state.lanGameInventory = {
        remote,
        root_path: "",
        folders: [],
      };
    }
    renderLanGameSharePanel();
  }

  function currentLanMode() {
    return String(
      el.lanModeSelect?.value ||
        state.settings.lan_mode ||
        "client",
    )
      .trim()
      .toLowerCase();
  }

  let lanDiscoveryGeneration = 0;
  let lanPairGeneration = 0;
  let lanServers = [];
  let lanPairExpiryTimer = 0;

  function renderLanDiscoveryVisibility() {
    if (!el.lanDiscoverySection) return;
    const client = currentLanMode() === "client";
    el.lanDiscoverySection.hidden = !client;
    el.lanPairServerSection.hidden = client && !netbootRemote();
    if (!el.lanPairServerSection.hidden) loadLanPairOpen();
    lanPairGeneration += 1;
    clearTimeout(lanPairExpiryTimer);
    el.lanPairServerStatus.textContent = "";
    el.lanPairBegin.disabled = false;
    el.lanPairRenew.disabled = false;
    el.lanPairConnect.disabled = !client || lanServers.length === 0;
    if (!client) {
      lanDiscoveryGeneration += 1;
      el.lanDiscoveryScan.disabled = false;
      el.lanPairCode.value = "";
      el.lanPairStatus.textContent = "";
    }
    renderLanServerSettingsVisibility();
    refreshLanPartyStatus().catch(() => {});
    loadFirewallStatus().catch(() => {});
  }

  // LAN party event channel (ADR-0004): the local core relays server events over
  // loopback SSE; features subscribe with onPartyEvent(type, handler). Minigame events
  // and party actions use the window's WebSocket (LLNG-415, party-socket.js), which does
  // not take one of the browser's six connections to the launcher; while it cannot be
  // opened, minigame events come on a second stream (/party/game-events) as before.
  const partyEventHandlers = new Map();
  const PARTY_STATUS_EVENTS = ["party.connection", "party.resync", "presence.joined", "presence.left", "identity.updated", "identity.revoked"];
  const PARTY_STREAM = "/party/events";
  const PARTY_GAME_STREAM = "/party/game-events";
  // Failed connection attempts in a row before minigame events take the stream instead.
  const PARTY_SOCKET_FALLBACK_AFTER = 3;
  let partyEventSources = [];
  let partyGameSource = null;
  let partyStatusTimer = 0;
  let partySocket = null;
  let partyGameEventId = "";

  // Created with the first party connection; null where the browser has no WebSocket.
  function ensurePartySocket() {
    if (partySocket || typeof WebSocket === "undefined") return partySocket;
    partySocket = window.LLNGPartySocket.create({
      url: `${window.location.protocol === "https:" ? "wss" : "ws"}://${window.location.host}/party/ws`,
      WebSocketImpl: WebSocket,
      onEvent: (type, data, id) => dispatchGameEvent(type, data, id),
      onState: (open, failures) => {
        if (open) closePartyGameStream();
        else if (failures >= PARTY_SOCKET_FALLBACK_AFTER && partyEventSources.length) openPartyGameStream();
      },
    });
    return partySocket;
  }

  function onPartyEvent(type, handler) {
    if (!partyEventHandlers.has(type)) {
      partyEventHandlers.set(type, []);
      for (const source of partyEventSources) attachPartyEventType(source, type);
      if (partyGameSource) attachPartyEventType(partyGameSource, type, true);
    }
    partyEventHandlers.get(type).push(handler);
  }

  function dispatchPartyEvent(type, data) {
    for (const handler of partyEventHandlers.get(type) || []) {
      try {
        handler(data, type);
      } catch (err) {
        console.error(err);
      }
    }
  }

  // Minigame events from the socket or the fallback stream; one seen on both counts once.
  function dispatchGameEvent(type, data, id) {
    if (id) {
      if (!window.LLNGPartySocket.isNewer(id, partyGameEventId)) return;
      partyGameEventId = id;
      partySocket?.seen(id);
    }
    dispatchPartyEvent(type, data);
  }

  function attachPartyEventType(source, type, games = false) {
    source.addEventListener(type, (event) => {
      let data = {};
      try {
        data = JSON.parse(event.data || "{}");
      } catch (_err) {
        return;
      }
      if (games) dispatchGameEvent(type, data, event.lastEventId || "");
      else dispatchPartyEvent(type, data);
    });
  }

  function openPartyGameStream() {
    if (partyGameSource || typeof EventSource === "undefined") return;
    partyGameSource = new EventSource(PARTY_GAME_STREAM);
    for (const type of partyEventHandlers.keys()) attachPartyEventType(partyGameSource, type, true);
  }

  function closePartyGameStream() {
    if (!partyGameSource) return;
    partyGameSource.close();
    partyGameSource = null;
  }

  function connectPartyEvents() {
    if (partyEventSources.length || typeof EventSource === "undefined") return;
    const source = new EventSource(PARTY_STREAM);
    for (const type of partyEventHandlers.keys()) attachPartyEventType(source, type);
    source.onerror = () => {
      // EventSource retries on its own; stop retrying only when the party is off.
      if (state.party.role === "off") disconnectPartyEvents();
    };
    partyEventSources = [source];
    if (ensurePartySocket()) partySocket.start();
    else openPartyGameStream();
  }

  function disconnectPartyEvents() {
    for (const source of partyEventSources) source.close();
    partyEventSources = [];
    partySocket?.stop();
    closePartyGameStream();
  }

  // One party action: over the window's socket while it is open, otherwise as a request.
  async function partyPost(type, payload) {
    if (partySocket?.isOpen()) {
      return { result: await partySocket.request(type, payload) };
    }
    return apiPost("/party/action", { type, payload });
  }

  let partyOffRetries = 0;

  function scheduleLanPartyStatusRefresh() {
    clearTimeout(partyStatusTimer);
    partyStatusTimer = window.setTimeout(() => refreshLanPartyStatus().catch(() => {}), 250);
  }

  async function refreshLanPartyStatus() {
    let payload = { role: "off" };
    try {
      payload = (await apiGet("/party/status")) || payload;
    } catch (_err) {
      payload = { role: "off" };
    }
    const wasActive = isPartyActive();
    // A name the server rejects would otherwise only show in the settings (LLNG-639).
    const nameError = String(payload.last_error || "");
    if (nameError.startsWith("party_nickname") && nameError !== state.party?.last_error) {
      fxEmit("toast", { title: t("settings.nickname", "Nickname"), text: providerErrorLabel(nameError), kind: "chat" });
    }
    state.party = payload;
    partyDebug.setEnabled(payload.role === "client" && payload.debug === true);
    renderLanPartyStatus();
    renderPartyDock();
    if (!isPartyActive()) {
      // Reload the full history after the next (re)connect.
      state.partyChat.loaded = false;
    } else if (!wasActive || !state.partyChat.loaded) {
      loadPartyChat().catch(() => {});
    }
    if (isPartyActive() && !wasActive && fxWantsJukebox()) {
      // The spectrum needs to know whether the jukebox plays, also on other tabs.
      partyAction("jukebox.state").then((data) => {
        state.jukebox = data;
        renderJukebox();
      }).catch(() => {});
    }
    if (isPartyActive() && !wasActive) refreshSharedStats(true);
    if (payload.role !== "off") {
      connectPartyEvents();
      partyOffRetries = 0;
    } else {
      disconnectPartyEvents();
      // A computer set to server or client mode whose core has not applied it yet (start-up): ask again shortly,
      // otherwise the party entries of the menu stay hidden until something else refreshes the status.
      if (currentLanMode() !== "off" && partyOffRetries < 20) {
        partyOffRetries += 1;
        scheduleLanPartyStatusRefresh();
      }
    }
  }

  function lanPartyStatusText(party) {
    const error = party.last_error ? providerErrorLabel(party.last_error) : "";
    const withError = (text) => (error ? `${text} (${error})` : text);
    if (party.role === "server") {
      if (party.state !== "serving") return withError(t("ui.lan_party_server_failed", "LAN party: the listener could not start."));
      const online = (Array.isArray(party.clients) ? party.clients : []).filter((item) => item.online).length;
      return t("ui.lan_party_server_serving", "LAN party: hosting on port {port}, {online} online.")
        .replace("{port}", String(party.port || ""))
        .replace("{online}", String(online));
    }
    if (party.role === "client") {
      const nickname = String(party.client?.nickname || "");
      if (party.state === "connected") {
        const text = t("ui.lan_party_client_connected", "LAN party: connected to {server} as {nickname}.")
          .replace("{server}", String(party.server || ""))
          .replace("{nickname}", nickname || "-");
        return withError(text);
      }
      if (party.state === "unauthorized") return t("ui.lan_party_client_unauthorized", "LAN party: access was blocked, revoked or has expired. Unless the server blocked this device, pair with it again.");
      if (party.state === "connecting") {
        return withError(t("ui.lan_party_client_connecting", "LAN party: connecting to {server}…").replace("{server}", String(party.server || "")));
      }
      return t("ui.lan_party_client_unpaired", "LAN party: not paired yet. Pair with a LAN server to join.");
    }
    return "";
  }

  function renderLanPartyStatus() {
    if (!el.lanPartyStatus) return;
    const text = lanPartyStatusText(state.party || {});
    el.lanPartyStatus.textContent = text;
    el.lanPartyStatus.hidden = !text;
  }

  // ---- Firewall rules (LLNG-355) ----
  let firewallBusy = false;
  let firewallBannerShown = false;

  function firewallElements() {
    for (const [key, id] of Object.entries({
      firewallStatusRow: "firewall-status-row", firewallStatus: "firewall-status", firewallRepair: "firewall-repair",
      firewallBanner: "firewall-banner", firewallBannerText: "firewall-banner-text",
      firewallBannerRepair: "firewall-banner-repair", firewallBannerDismiss: "firewall-banner-dismiss",
    })) {
      if (!el[key]) el[key] = document.getElementById(id);
    }
  }

  function firewallStatusText(status) {
    const ports = (status.missing?.length ? status.missing : status.required || []).join(", ");
    if (!status.supported) return "";
    if (!status.active) return t("ui.firewall_inactive", "Firewall: not active, no rules needed.");
    if (!status.verifiable) {
      return t("ui.firewall_unverifiable", "Firewall ({backend}) is active, but its rules cannot be read without administrator rights. LLNG needs: {ports}.")
        .replace("{backend}", String(status.backend || ""))
        .replace("{ports}", ports);
    }
    if (status.missing?.length) {
      return t("ui.firewall_missing", "Firewall: these ports are not open yet: {ports}.").replace("{ports}", ports);
    }
    if (status.programs?.length) {
      return t("ui.firewall_programs", "Firewall: these programs are not allowed yet, Windows will ask about them: {programs}.")
        .replace("{programs}", status.programs.join(", "));
    }
    return t("ui.firewall_ok", "Firewall: all ports LLNG needs are open ({ports}).").replace("{ports}", ports);
  }

  function firewallNeedsAction(status) {
    return Boolean(status.supported && status.active && (!status.verifiable || status.missing?.length || status.programs?.length));
  }

  function renderFirewall(status, { message = "" } = {}) {
    firewallElements();
    state.firewall = status;
    if (!el.firewallStatusRow) return;
    const text = firewallStatusText(status);
    el.firewallStatusRow.hidden = !text;
    el.firewallStatus.textContent = message ? `${text} ${message}` : text;
    el.firewallRepair.hidden = !firewallNeedsAction(status);
    el.firewallRepair.disabled = firewallBusy;
    // The banner only appears when rules are provably missing, once per start,
    // and not again for the same set of ports after "Later".
    const missingKey = (status.missing || []).join(",");
    const dismissed = localStorage.getItem("llng.firewall_banner_dismissed") === missingKey;
    const showBanner = Boolean(status.supported && status.active && status.verifiable && missingKey && !dismissed && !firewallBannerShown);
    if (showBanner) {
      firewallBannerShown = true;
      el.firewallBannerText.textContent = t("ui.firewall_banner", "Other LAN devices cannot reach LLNG on this computer: the firewall blocks {ports}.")
        .replace("{ports}", (status.missing || []).join(", "));
      el.firewallBanner.hidden = false;
    } else if (!missingKey && el.firewallBanner) {
      el.firewallBanner.hidden = true;
    }
    if (el.firewallBannerRepair) el.firewallBannerRepair.disabled = firewallBusy;
  }

  async function loadFirewallStatus() {
    try {
      renderFirewall(await apiGet("/platform/firewall"));
    } catch (_err) {
      // The status line simply stays hidden.
    }
  }

  async function repairFirewall() {
    if (firewallBusy) return;
    firewallBusy = true;
    renderFirewall(state.firewall || {}, { message: t("ui.firewall_waiting", "Waiting for administrator confirmation…") });
    let message = "";
    try {
      const response = await apiPost("/platform/firewall", { action: "repair" });
      const result = response?.result || {};
      message = t(`status.${result.message}`, "");
      if (result.status) state.firewall = result.status;
    } catch (error) {
      message = providerErrorLabel(String(error?.message || error));
    } finally {
      firewallBusy = false;
    }
    if (el.firewallBanner && !(state.firewall?.missing || []).length) el.firewallBanner.hidden = true;
    renderFirewall(state.firewall || {}, { message });
    loadFirewallStatus().catch(() => {});
  }

  function bindFirewallEvents() {
    firewallElements();
    el.firewallRepair?.addEventListener("click", repairFirewall);
    el.firewallBannerRepair?.addEventListener("click", repairFirewall);
    el.firewallBannerDismiss?.addEventListener("click", () => {
      localStorage.setItem("llng.firewall_banner_dismissed", (state.firewall?.missing || []).join(","));
      el.firewallBanner.hidden = true;
    });
  }

  function applyFirewallText() {
    firewallElements();
    for (const [node, key, fallback] of [
      [el.firewallRepair, "ui.firewall_repair", "Set up firewall rules"],
      [el.firewallBannerRepair, "ui.firewall_repair", "Set up firewall rules"],
      [el.firewallBannerDismiss, "ui.firewall_later", "Later"],
    ]) {
      if (node) node.textContent = t(key, fallback);
    }
    if (state.firewall) renderFirewall(state.firewall);
  }

  // ---- LAN party dock: lobby, chat and announcements (LLNG-339) ----
  let partyAnnouncementQueue = [];
  let partyLobbyTimer = 0;

  function isPartyActive() {
    const party = state.party || {};
    return party.role === "server" ? party.state === "serving" : party.role === "client" && party.state === "connected";
  }

  function isPartyServer() {
    return state.party?.role === "server";
  }

  // Management rights: the server machine, or a client with the admin password.
  function isPartyAdmin() {
    return isPartyServer() || Boolean(state.partyRights?.is_manager);
  }

  function partySelfId() {
    return String(state.party?.client?.client_id || "");
  }

  async function partyAction(type, payload = {}) {
    const started = performance.now();
    let ok = false;
    try {
      const response = await partyPost(type, payload);
      const result = response?.result || {};
      if (!result.ok) throw new Error(result.message || "party_action_failed");
      ok = true;
      return result;
    } finally {
      // Client debugging (LLNG-409): how long the page waited, the browser's queue included.
      if (!type.startsWith("local.debug_")) partyDebug.action(type, performance.now() - started, ok);
    }
  }

  function partyErrorText(error) {
    const key = String(error?.message || error || "party_action_failed");
    return providerErrorLabel(key) || key;
  }

  function formatPartyTime(ts) {
    const date = new Date(Number(ts) || 0);
    return Number.isNaN(date.getTime())
      ? ""
      : date.toLocaleTimeString(state.locale, { hour: "2-digit", minute: "2-digit" });
  }

  async function loadPartyChat() {
    const [history, presence, votes, rights] = await Promise.all([
      partyAction("chat.history"),
      partyAction("presence.list"),
      partyAction("vote.state").catch(() => ({})),
      partyAction("admin.state").catch(() => ({})),
    ]);
    applyPartyRights(rights);
    state.partyVote.poll = votes.poll || null;
    state.partyVote.ready = votes.ready || null;
    reportReadyInstallState();
    renderPartyVote();
    state.partyChat.messages = Array.isArray(history.messages) ? history.messages : [];
    state.partyChat.announcements = Array.isArray(history.announcements) ? history.announcements : [];
    state.partyChat.muted = Array.isArray(history.muted) ? history.muted : [];
    state.partyChat.selfMuted = Boolean(history.self_muted);
    state.partyChat.lobby = Array.isArray(presence.clients) ? presence.clients : [];
    state.partyChat.loaded = true;
    renderPartyLobby();
    renderPartyChat(true);
    renderPartyDock();
    if (state.activeTab === "food") loadFood().catch(() => {});
    if (state.activeTab === "files" || (state.activeTab === "settings" && isPartyAdmin())) {
      loadFiles().catch(() => {});
    }
    if (state.activeTab === "settings") loadPartyDevices().catch(() => {});
    // Also tells whether pages changed while this device was away.
    loadPages().catch(() => {});
    loadTournaments().catch(() => {});
    loadSchedule().catch(() => {});
  }

  function scheduleLobbyRefresh() {
    clearTimeout(partyLobbyTimer);
    partyLobbyTimer = window.setTimeout(async () => {
      if (!isPartyActive()) return;
      try {
        const presence = await partyAction("presence.list");
        state.partyChat.lobby = Array.isArray(presence.clients) ? presence.clients : [];
        renderPartyLobby();
        renderPartyDock();
      } catch (_err) {
        // The next presence event or reconnect retries.
      }
    }, 200);
  }

  function setPartyDockOpen(open) {
    state.partyDockOpen = Boolean(open);
    localStorage.setItem("llng.party_dock_open", state.partyDockOpen ? "1" : "0");
    if (state.partyDockOpen) state.partyChat.unread = 0;
    renderPartyDock();
    if (state.partyDockOpen) renderPartyChat(true);
  }

  function renderPartyDock() {
    if (!el.partyDock) return;
    const active = isPartyActive();
    el.partyDock.hidden = !active;
    if (!active) {
      updatePlayingGames();
      fxEmit("party", { online: 0, playing: 0 });
      fxEmit("network", { nodes: [] });
      fxEmit("jukebox", { playing: false });
      fxEmit("shared", { gb: 0 });
    }
    if (el.tabFoodBtn) {
      el.tabFoodBtn.hidden = !active;
      if (!active && state.activeTab === "food") setActiveTab("home", false);
    }
    renderPartyAdminBox();
    if (el.tabDiagBtn) {
      el.tabDiagBtn.hidden = !active;
      if (!active && state.activeTab === "diag") setActiveTab("home", false);
    }
    if (el.tabDownloadsBtn) {
      el.tabDownloadsBtn.hidden = !active || Boolean(state.kids?.active);
      if (el.tabDownloadsBtn.hidden && state.activeTab === "downloads") setActiveTab("home", false);
    }
    if (el.tabJukeboxBtn) {
      el.tabJukeboxBtn.hidden = !active;
      if (!active && state.activeTab === "jukebox") setActiveTab("home", false);
    }
    if (el.tabMinigamesBtn) {
      el.tabMinigamesBtn.hidden = !active;
      if (!active && state.activeTab === "minigames") setActiveTab("home", false);
    }
    if (el.tabSeatsBtn) {
      el.tabSeatsBtn.hidden = !active;
      if (!active && state.activeTab === "seats") setActiveTab("home", false);
    }
    if (el.tabScheduleBtn) {
      el.tabScheduleBtn.hidden = !active;
      if (!active && state.activeTab === "schedule") setActiveTab("home", false);
    }
    if (!active && state.schedule) clearSchedule();
    if (el.tabTournamentBtn) {
      el.tabTournamentBtn.hidden = !active;
      if (!active && state.activeTab === "tournament") setActiveTab("home", false);
    }
    if (el.tabInfoBtn) {
      el.tabInfoBtn.hidden = !active;
      if (!active && state.activeTab === "info") setActiveTab("home", false);
    }
    if (el.tabFilesBtn) {
      el.tabFilesBtn.hidden = !active || Boolean(state.kids?.active);
      if (el.tabFilesBtn.hidden && state.activeTab === "files") setActiveTab("home", false);
    }
    if (!active) {
      if (el.partyAnnouncementPopup) el.partyAnnouncementPopup.hidden = true;
      fxEmit("nav-changed", { tab: state.activeTab });
      return;
    }
    fxEmit("nav-changed", { tab: state.activeTab });
    const online = state.partyChat.lobby.filter((item) => item.online).length;
    el.partyDockOnline.textContent = t("ui.party_online_count", "{count} online").replace("{count}", String(online));
    el.partyDockToggle.setAttribute("aria-expanded", state.partyDockOpen ? "true" : "false");
    el.partyDockBody.hidden = !state.partyDockOpen;
    el.partyDockUnread.hidden = state.partyDockOpen || state.partyChat.unread === 0;
    el.partyDockUnread.textContent = String(Math.min(99, state.partyChat.unread));
    el.partyAnnounceSection.hidden = !isPartyAdmin();
    if (el.partyShareActivity) el.partyShareActivity.checked = state.party?.share_activity !== false;
    renderPartyHosting();
    const muted = state.partyChat.selfMuted && !isPartyAdmin();
    el.partyChatInput.disabled = muted;
    el.partyChatSend.disabled = muted;
    if (muted) el.partyChatStatus.textContent = t("ui.party_chat_self_muted", "The server has muted you in the chat.");
  }

  // Who is playing what right now, from the lobby of the LAN party (LLNG-595); minigames are not library games.
  function playingGames(lobby) {
    const games = new Map();
    for (const member of lobby) {
      const activity = member.online ? member.activity : null;
      if (!activity?.game_id || activity.minigame) continue;
      const id = String(activity.game_id).toLowerCase();
      games.set(id, [...(games.get(id) || []), String(member.nickname || "")]);
    }
    return games;
  }

  function playersOf(gameId) {
    return state.playing.get(String(gameId || "").toLowerCase()) || [];
  }

  function updatePlayingGames() {
    const active = isPartyActive();
    const games = active ? playingGames(state.partyChat.lobby) : new Map();
    const changed = JSON.stringify([...games]) !== JSON.stringify([...state.playing]);
    state.playing = games;
    if (!active) state.playingOnly = false;
    const button = document.getElementById("playing-filter-btn");
    if (button) {
      button.hidden = !active;
      button.textContent = t("ui.playing_filter", "Being played ({n})").replace("{n}", String(games.size));
      button.classList.toggle("is-active", state.playingOnly);
      button.classList.toggle("has-players", games.size > 0);
      button.setAttribute("aria-pressed", state.playingOnly ? "true" : "false");
    }
    if (changed && state.catalogLoaded) renderGameList(catalogItemsForRender());
  }

  function renderPartyLobby() {
    updatePlayingGames();
    if (!el.partyLobbyList) return;
    const selfId = partySelfId();
    const muted = new Set(state.partyChat.muted);
    const online = state.partyChat.lobby
      .filter((item) => item.online)
      .sort((a, b) => Number(b.admin) - Number(a.admin) || String(a.nickname).localeCompare(String(b.nickname), state.locale));
    el.partyLobbyList.replaceChildren();
    fxEmit("party", { online: online.length, playing: online.filter((member) => member.activity && member.activity.game_id).length });
    const nodes = online.map((member) => ({
      id: member.client_id,
      label: String(member.nickname || ""),
      self: member.client_id === selfId,
      hub: Boolean(member.admin),
      playing: Boolean(member.activity && member.activity.game_id),
    }));
    // All connections run to the party server. A headless one is no member, so it gets its own node.
    if (nodes.length && !isPartyServer() && !nodes.some((node) => node.hub)) {
      nodes.unshift({ id: "party-server", label: t("ui.diag_server", "Server"), self: false, hub: true, playing: false });
    }
    fxEmit("network", { nodes });
    for (const member of online) {
      const item = document.createElement("li");
      item.className = "party-lobby-item";
      if (member.client_id === selfId) item.classList.add("is-self");
      const name = document.createElement("span");
      name.textContent = String(member.nickname || "");
      item.append(name);
      if (member.admin) {
        const badge = document.createElement("span");
        badge.className = "party-badge";
        badge.textContent = t("ui.party_badge_server", "Server");
        item.append(badge);
      } else if (member.manager) {
        const badge = document.createElement("span");
        badge.className = "party-badge";
        badge.textContent = t("ui.party_badge_admin", "Admin");
        item.append(badge);
      }
      if (muted.has(member.client_id)) {
        const badge = document.createElement("span");
        badge.className = "party-badge";
        badge.textContent = t("ui.party_badge_muted", "muted");
        item.append(badge);
      }
      const activity = member.activity && member.activity.game_id ? member.activity : null;
      if (activity) {
        const playing = document.createElement("span");
        playing.className = "party-activity";
        playing.textContent = t("ui.party_activity_playing", "plays {title} since {time}")
          .replace("{title}", String(activity.title || activity.game_id))
          .replace("{time}", formatPartyTime(activity.since));
        item.append(playing);
        // Minigames are joined in their own lobby, not by starting a game.
        if (member.client_id !== selfId && !activity.minigame && kidsAllows(activity.game_id)) {
          const join = document.createElement("button");
          join.type = "button";
          join.textContent = t("ui.party_join", "Play too");
          join.title = t("ui.party_join_hint", "Start this game; connects to the player's game if the game supports it.");
          join.addEventListener("click", () => joinPartyMember(member, activity, join));
          item.append(join);
        }
      }
      // Admin logins cannot mute each other; the server can.
      if (isPartyAdmin() && !member.admin && (isPartyServer() || !member.manager)) {
        const isMuted = muted.has(member.client_id);
        const button = document.createElement("button");
        button.type = "button";
        button.textContent = isMuted ? t("ui.party_unmute", "Unmute") : t("ui.party_mute", "Mute");
        button.addEventListener("click", () => {
          partyAction("chat.mute", { client_id: member.client_id, muted: !isMuted }).catch((error) => {
            el.partyChatStatus.textContent = partyErrorText(error);
          });
        });
        item.append(button);
      }
      el.partyLobbyList.append(item);
    }
  }

  async function joinPartyMember(member, activity, button) {
    if (button) button.disabled = true;
    const title = String(activity.title || activity.game_id);
    el.partyLobbyStatus.textContent = t("ui.party_join_starting", "Starting {title}…").replace("{title}", title);
    try {
      const result = await partyAction("local.join", { client_id: member.client_id });
      el.partyLobbyStatus.textContent = result.join_mode === "connect"
        ? t("ui.party_join_connecting", "{title} started and connects to {address}.").replace("{title}", title).replace("{address}", String(result.address || ""))
        : t("ui.party_join_started", "{title} started. Join the game from its own menu.").replace("{title}", title);
    } catch (error) {
      el.partyLobbyStatus.textContent = partyErrorText(error);
    } finally {
      if (button) button.disabled = false;
    }
  }

  function onPartyActivityUpdated(data) {
    const member = state.partyChat.lobby.find((item) => item.client_id === data?.client_id);
    if (!member) {
      scheduleLobbyRefresh();
      return;
    }
    member.activity = data.activity && typeof data.activity === "object" ? data.activity : {};
    renderPartyLobby();
  }

  // Minigames this machine hosts (ADR-0005): only clients host, the server runs its games anyway.
  function partyHostingText(hosting) {
    if (!hosting) return "";
    const parts = [];
    if (hosting.state === "hosting") {
      parts.push(t("ui.party_host_games_hosting", "Your games run on this computer ({count} open).").replace("{count}", String(hosting.rooms || 0)));
    } else if (hosting.state === "unreachable") {
      parts.push(t("ui.party_host_games_unreachable", "The server cannot reach this computer (TCP 28385); your games run on the server."));
    } else if (hosting.state === "port_busy") {
      parts.push(t("ui.party_host_games_port_busy", "Port 28385 is in use; your games run on the server."));
    }
    if (hosting.direct) parts.push(t("ui.party_host_games_direct", "Direct to {count} host(s).").replace("{count}", String(hosting.direct)));
    if (hosting.via_server) parts.push(t("ui.party_host_games_via_server", "{count} host(s) through the server.").replace("{count}", String(hosting.via_server)));
    return parts.join(" ");
  }

  function renderPartyHosting() {
    if (!el.partyHostGamesRow) return;
    const client = state.party?.role === "client";
    el.partyHostGamesRow.hidden = !client;
    el.partyHostGames.checked = state.party?.host_games !== false;
    const text = client ? partyHostingText(state.party?.hosting) : "";
    el.partyHostGamesState.hidden = !text;
    el.partyHostGamesState.textContent = text;
  }

  async function setPartyHostGames(enabled) {
    try {
      await partyAction("local.host_games", { enabled });
      state.party.host_games = enabled;
    } catch (error) {
      el.partyLobbyStatus.textContent = partyErrorText(error);
      el.partyHostGames.checked = !enabled;
    }
  }

  async function setPartyShareActivity(enabled) {
    try {
      await partyAction("local.share_activity", { enabled });
      state.party.share_activity = enabled;
    } catch (error) {
      el.partyLobbyStatus.textContent = partyErrorText(error);
      if (el.partyShareActivity) el.partyShareActivity.checked = !enabled;
    }
  }

  function renderPartyChat(scrollToEnd = false) {
    if (!el.partyChatList) return;
    const list = el.partyChatList;
    const nearEnd = list.scrollHeight - list.scrollTop - list.clientHeight < 40;
    list.replaceChildren();
    for (const message of state.partyChat.messages) {
      const item = document.createElement("li");
      item.className = "party-chat-item";
      if (message.admin) item.classList.add("is-admin");
      const meta = document.createElement("span");
      meta.className = "party-chat-meta";
      meta.textContent = formatPartyTime(message.ts);
      const author = document.createElement("span");
      author.className = "party-chat-author";
      author.textContent = String(message.nickname || "");
      const text = document.createElement("span");
      text.className = "party-chat-text";
      text.textContent = String(message.text || "");
      item.append(meta, author, text);
      if (isPartyAdmin()) {
        const remove = document.createElement("button");
        remove.type = "button";
        remove.textContent = "×";
        remove.setAttribute("aria-label", t("ui.party_chat_delete", "Delete message"));
        remove.title = t("ui.party_chat_delete", "Delete message");
        remove.addEventListener("click", () => {
          partyAction("chat.delete", { message_id: message.id }).catch((error) => {
            el.partyChatStatus.textContent = partyErrorText(error);
          });
        });
        item.append(" ", remove);
      }
      list.append(item);
    }
    if (scrollToEnd || nearEnd) list.scrollTop = list.scrollHeight;
  }

  function showNextPartyAnnouncement() {
    if (!el.partyAnnouncementPopup || !el.partyAnnouncementPopup.hidden) return;
    const next = partyAnnouncementQueue.shift();
    if (!next) return;
    el.partyAnnouncementTitle.textContent = next.title || (next.level === "important"
      ? t("ui.party_announcement_important", "Important announcement")
      : t("ui.party_announcement", "Announcement"));
    el.partyAnnouncementMeta.textContent = `${String(next.nickname || "")} · ${formatPartyTime(next.ts)}`;
    el.partyAnnouncementText.textContent = String(next.text || "");
    el.partyAnnouncementPopup.classList.toggle("is-important", next.level === "important");
    el.partyAnnouncementPopup.hidden = false;
    el.partyAnnouncementClose.focus();
    fxEmit("announcement", { level: next.level });
  }

  function closePartyAnnouncement() {
    if (!el.partyAnnouncementPopup) return;
    el.partyAnnouncementPopup.hidden = true;
    showNextPartyAnnouncement();
  }

  function onPartyChatMessage(message) {
    if (!message?.id || state.partyChat.messages.some((item) => item.id === message.id)) return;
    state.partyChat.messages.push(message);
    state.partyChat.messages = state.partyChat.messages.slice(-200);
    if (!state.partyDockOpen && message.client_id !== partySelfId()) {
      state.partyChat.unread += 1;
      fxEmit("toast", { title: String(message.nickname || ""), text: String(message.text || "").slice(0, 140), kind: "chat" });
    }
    renderPartyChat(message.client_id === partySelfId());
    renderPartyDock();
  }

  function onPartyChatDeleted(data) {
    state.partyChat.messages = state.partyChat.messages.filter((item) => item.id !== data?.id);
    renderPartyChat();
  }

  function onPartyChatMuted(data) {
    const muted = new Set(state.partyChat.muted);
    if (data?.muted) muted.add(data.client_id);
    else muted.delete(data?.client_id);
    state.partyChat.muted = [...muted];
    if (data?.client_id === partySelfId()) {
      state.partyChat.selfMuted = Boolean(data.muted);
      if (!data.muted) el.partyChatStatus.textContent = "";
    }
    renderPartyLobby();
    renderPartyDock();
  }

  function onPartyAnnouncement(announcement) {
    if (!announcement?.id || state.partyChat.announcements.some((item) => item.id === announcement.id)) return;
    state.partyChat.announcements.push(announcement);
    partyAnnouncementQueue.push(announcement);
    showNextPartyAnnouncement();
  }

  async function submitPartyChat(event) {
    event?.preventDefault();
    const text = String(el.partyChatInput.value || "").trim();
    if (!text) return;
    el.partyChatSend.disabled = true;
    try {
      const result = await partyAction("chat.send", { text });
      el.partyChatInput.value = "";
      el.partyChatStatus.textContent = "";
      onPartyChatMessage(result.chat_message);
    } catch (error) {
      el.partyChatStatus.textContent = partyErrorText(error);
    } finally {
      el.partyChatSend.disabled = state.partyChat.selfMuted && !isPartyAdmin();
      el.partyChatInput.focus();
    }
  }

  async function submitPartyAnnouncement(event) {
    event?.preventDefault();
    const text = String(el.partyAnnounceInput.value || "").trim();
    if (!text) return;
    el.partyAnnounceSend.disabled = true;
    try {
      await partyAction("announcement.send", { text, level: el.partyAnnounceLevel.value });
      el.partyAnnounceInput.value = "";
      el.partyAnnounceStatus.textContent = t("ui.party_announce_sent", "Announcement sent.");
    } catch (error) {
      el.partyAnnounceStatus.textContent = partyErrorText(error);
    } finally {
      el.partyAnnounceSend.disabled = false;
    }
  }

  // ---- Game vote and ready check (LLNG-345) ----
  let partyVoteTicker = 0;

  function partyCanManage(record) {
    return Boolean(record) && (isPartyAdmin() || record.creator_id === partySelfId());
  }

  function makePartyButton(text, onClick) {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = text;
    button.addEventListener("click", onClick);
    return button;
  }

  async function runVoteAction(type, payload) {
    try {
      await partyAction(type, payload);
      el.partyVoteStatus.textContent = "";
    } catch (error) {
      el.partyVoteStatus.textContent = partyErrorText(error);
    }
  }

  function secondsLeft(timestampMs) {
    return Math.max(0, Math.round((Number(timestampMs) - Date.now()) / 1000));
  }

  function renderPartyPoll(container, poll) {
    const myVote = poll.votes ? poll.votes[partySelfId()] : "";
    const total = poll.options.reduce((sum, option) => sum + Number(option.votes || 0), 0);
    const list = document.createElement("ul");
    list.className = "party-vote-results";
    for (const option of poll.options) {
      const item = document.createElement("li");
      item.className = "party-vote-result";
      if (option.game_id === myVote) item.classList.add("is-mine");
      if (poll.winner && poll.winner.game_id === option.game_id) item.classList.add("is-winner");
      const label = document.createElement("span");
      label.className = "party-vote-label";
      label.textContent = `${String(option.title || option.game_id)} (${Number(option.votes || 0)})`;
      const bar = document.createElement("span");
      bar.className = "party-vote-bar";
      bar.style.width = `${total ? Math.round((100 * Number(option.votes || 0)) / total) : 0}%`;
      item.append(label, bar);
      if (poll.status === "open") {
        item.append(makePartyButton(
          option.game_id === myVote ? t("ui.party_vote_voted", "Your vote") : t("ui.party_vote_cast", "Vote"),
          () => runVoteAction("vote.cast", { poll_id: poll.id, game_id: option.game_id }),
        ));
      }
      list.append(item);
    }
    const meta = document.createElement("p");
    meta.className = "party-vote-meta";
    if (poll.status === "open") {
      meta.dataset.closesAt = String(poll.closes_at);
      meta.textContent = t("ui.party_vote_open_meta", "Vote by {creator} · {seconds} s left")
        .replace("{creator}", String(poll.creator || ""))
        .replace("{seconds}", String(secondsLeft(poll.closes_at)));
    } else if (poll.status === "closed") {
      meta.textContent = poll.winner
        ? t("ui.party_vote_winner", "Winner: {title}").replace("{title}", String(poll.winner.title || poll.winner.game_id))
        : t("ui.party_vote_no_winner", "The vote ended without votes.");
    } else {
      meta.textContent = t("ui.party_vote_cancelled", "The vote was cancelled.");
    }
    container.append(meta, list);
    const actions = document.createElement("div");
    actions.className = "party-vote-actions";
    if (poll.status === "open" && partyCanManage(poll)) {
      actions.append(
        makePartyButton(t("ui.party_vote_close", "End vote"), () => runVoteAction("vote.close", { poll_id: poll.id })),
        makePartyButton(t("ui.party_vote_cancel", "Cancel vote"), () => runVoteAction("vote.cancel", { poll_id: poll.id })),
      );
    }
    const readyOpen = state.partyVote.ready && state.partyVote.ready.status === "open";
    if (poll.status === "closed" && poll.winner && !readyOpen) {
      actions.append(makePartyButton(t("ui.party_ready_start", "Start ready check"), () => (
        runVoteAction("ready.start", { game_id: poll.winner.game_id, title: poll.winner.title })
      )));
    }
    if (actions.children.length) container.append(actions);
  }

  function readyStatusText(participant) {
    if (!participant.online) return t("ui.party_ready_offline", "offline");
    if (participant.ready === true) return t("ui.party_ready_yes", "ready");
    if (participant.ready === false) return t("ui.party_ready_no", "not ready");
    return t("ui.party_ready_waiting", "waiting");
  }

  function installStatusText(install) {
    const labels = {
      installed: t("ui.party_install_installed", "installed"),
      update: t("ui.party_install_update", "update needed"),
      missing: t("ui.party_install_missing", "not installed"),
    };
    return labels[install] || t("ui.party_install_unknown", "install state unknown");
  }

  function renderPartyReady(container, ready) {
    const heading = document.createElement("p");
    heading.className = "party-vote-meta";
    const titles = {
      open: t("ui.party_ready_open", "Ready check for {title} · {seconds} s left"),
      complete: t("ui.party_ready_complete", "Everyone is ready for {title}. Have fun!"),
      expired: t("ui.party_ready_expired", "The ready check for {title} timed out."),
      cancelled: t("ui.party_ready_cancelled", "The ready check for {title} was cancelled."),
    };
    if (ready.status === "open") heading.dataset.closesAt = String(ready.expires_at);
    heading.textContent = (titles[ready.status] || titles.open)
      .replace("{title}", String(ready.title || ready.game_id))
      .replace("{seconds}", String(secondsLeft(ready.expires_at)));
    const list = document.createElement("ul");
    list.className = "party-ready-list";
    for (const participant of ready.participants || []) {
      const item = document.createElement("li");
      item.className = `party-ready-item is-${participant.ready === true ? "ready" : participant.ready === false ? "not-ready" : "waiting"}`;
      if (!participant.online) item.classList.add("is-offline");
      item.textContent = `${String(participant.nickname || "")}: ${readyStatusText(participant)}, ${installStatusText(participant.install)}`;
      list.append(item);
    }
    container.append(heading, list);
    const actions = document.createElement("div");
    actions.className = "party-vote-actions";
    const mine = (ready.participants || []).find((item) => item.client_id === partySelfId());
    if (ready.status === "open" && mine) {
      actions.append(
        makePartyButton(t("ui.party_ready_button_yes", "I'm ready"), () => respondReady(true)),
        makePartyButton(t("ui.party_ready_button_no", "Not ready"), () => respondReady(false)),
      );
    }
    if (ready.status === "open" && partyCanManage(ready)) {
      actions.append(makePartyButton(t("ui.party_ready_cancel", "Cancel check"), () => runVoteAction("ready.cancel", { check_id: ready.id })));
    }
    if (actions.children.length) container.append(actions);
  }

  function renderPartyVote() {
    if (!el.partyVoteBody) return;
    const { poll, ready } = state.partyVote;
    el.partyVoteBody.replaceChildren();
    if (ready) renderPartyReady(el.partyVoteBody, ready);
    if (poll) renderPartyPoll(el.partyVoteBody, poll);
    const pollOpen = poll && poll.status === "open";
    el.partyVoteNew.hidden = Boolean(pollOpen) || state.partyVote.formOpen;
    el.partyVoteForm.hidden = !state.partyVote.formOpen || Boolean(pollOpen);
    renderPartyVoteForm();
    const ticking = (poll && poll.status === "open") || (ready && ready.status === "open");
    if (ticking && !partyVoteTicker) {
      partyVoteTicker = window.setInterval(tickPartyVote, 1000);
    } else if (!ticking && partyVoteTicker) {
      window.clearInterval(partyVoteTicker);
      partyVoteTicker = 0;
    }
  }

  function tickPartyVote() {
    const { poll, ready } = state.partyVote;
    if (poll && poll.status === "open" || ready && ready.status === "open") renderPartyVote();
  }

  function renderPartyVoteForm() {
    if (!el.partyVoteOptions) return;
    el.partyVoteOptions.replaceChildren();
    for (const option of state.partyVote.formOptions) {
      const item = document.createElement("li");
      item.textContent = String(option.title);
      item.append(" ", makePartyButton("×", () => {
        state.partyVote.formOptions = state.partyVote.formOptions.filter((entry) => entry.game_id !== option.game_id);
        renderPartyVoteForm();
      }));
      el.partyVoteOptions.append(item);
    }
    el.partyVoteSubmit.disabled = state.partyVote.formOptions.length < 2;
    el.partyVoteAdd.disabled = state.partyVote.formOptions.length >= 8;
  }

  async function openPartyVoteForm() {
    state.partyVote.formOpen = true;
    state.partyVote.formOptions = [];
    try {
      const params = new URLSearchParams({ locale: state.locale, page_size: "0", sort: "title", order: "asc" });
      const payload = await apiGet(`/catalog/games?${params}`);
      state.partyVote.games = (Array.isArray(payload?.items) ? payload.items : [])
        .map((item) => ({ game_id: String(item.id || ""), title: String(item.title || item.id || "") }))
        .filter((item) => item.game_id);
    } catch (_err) {
      state.partyVote.games = [];
    }
    el.partyVoteGame.replaceChildren();
    for (const game of state.partyVote.games) {
      const option = document.createElement("option");
      option.value = game.game_id;
      option.textContent = game.title;
      el.partyVoteGame.append(option);
    }
    renderPartyVote();
  }

  function addPartyVoteOption() {
    const game = state.partyVote.games.find((item) => item.game_id === el.partyVoteGame.value);
    if (!game || state.partyVote.formOptions.some((item) => item.game_id === game.game_id)) return;
    if (state.partyVote.formOptions.length >= 8) return;
    state.partyVote.formOptions.push(game);
    renderPartyVoteForm();
  }

  async function submitPartyVote(event) {
    event?.preventDefault();
    try {
      await partyAction("vote.start", {
        options: state.partyVote.formOptions,
        duration_seconds: Number(el.partyVoteDuration.value) || 120,
      });
      state.partyVote.formOpen = false;
      state.partyVote.formOptions = [];
      el.partyVoteStatus.textContent = "";
    } catch (error) {
      el.partyVoteStatus.textContent = partyErrorText(error);
    }
    renderPartyVote();
  }

  async function respondReady(ready) {
    const check = state.partyVote.ready;
    if (!check) return;
    try {
      await partyAction("local.ready_respond", { check_id: check.id, game_id: check.game_id, ready });
      el.partyVoteStatus.textContent = "";
    } catch (error) {
      el.partyVoteStatus.textContent = partyErrorText(error);
    }
  }

  function reportReadyInstallState() {
    // Without a click, still tell the others whether the game is installed here.
    const check = state.partyVote.ready;
    if (!check || check.status !== "open") return;
    const mine = (check.participants || []).find((item) => item.client_id === partySelfId());
    if (!mine || mine.install !== "unknown") return;
    partyAction("local.ready_respond", { check_id: check.id, game_id: check.game_id, ready: mine.ready }).catch(() => {});
  }

  function onPartyVoteEvent(data, type) {
    state.partyVote.poll = data?.poll || null;
    if (type === "vote.started" && data?.poll?.creator_id !== partySelfId() && !state.partyDockOpen) setPartyDockOpen(true);
    renderPartyVote();
  }

  function onPartyReadyEvent(data, type) {
    state.partyVote.ready = data?.ready || null;
    if (type === "ready.started") {
      if (!state.partyDockOpen) setPartyDockOpen(true);
      reportReadyInstallState();
    }
    renderPartyVote();
  }

  // ---- LAN party food orders (LLNG-340) ----
  const FOOD_FLYER_MAX_BYTES = 8 * 1024 * 1024;
  const FOOD_ELEMENT_IDS = {
    foodStatusBadge: "food-status-badge", foodNotice: "food-notice", foodFlyersEmpty: "food-flyers-empty",
    foodFlyerStage: "food-flyer-stage", foodFlyerImage: "food-flyer-image", foodCropBox: "food-crop-box",
    foodFlyerThumbs: "food-flyer-thumbs", foodFlyerTools: "food-flyer-tools", foodFlyerUpload: "food-flyer-upload",
    foodFlyerLeft: "food-flyer-left", foodFlyerRight: "food-flyer-right", foodFlyerRotateLeft: "food-flyer-rotate-left",
    foodFlyerRotateRight: "food-flyer-rotate-right", foodFlyerCrop: "food-flyer-crop", foodFlyerCropApply: "food-flyer-crop-apply",
    foodFlyerCropCancel: "food-flyer-crop-cancel", foodFlyerDelete: "food-flyer-delete", foodFlyerStatus: "food-flyer-status",
    foodOrderForm: "food-order-form", foodOrderEditing: "food-order-editing", foodFieldName: "food-field-name",
    foodFieldNumber: "food-field-number", foodFieldQuantity: "food-field-quantity", foodFieldSize: "food-field-size",
    foodFieldWishes: "food-field-wishes", foodFieldPrice: "food-field-price", foodOrderSubmit: "food-order-submit",
    foodOrderCancelEdit: "food-order-cancel-edit", foodOrderStatus: "food-order-status", foodMyOrdersBody: "food-my-orders-body",
    foodMyTotal: "food-my-total", foodLoginForm: "food-login-form", foodLoginPassword: "food-login-password",
    foodAdminTools: "food-admin-tools", foodToggleOpen: "food-toggle-open", foodLogout: "food-logout",
    foodNoticeForm: "food-notice-form", foodNoticeText: "food-notice-text", foodNoticeFee: "food-notice-fee",
    foodAdminOrdersBody: "food-admin-orders-body", foodPeopleList: "food-people-list", foodPhoneList: "food-phone-list",
    foodGrandTotal: "food-grand-total", foodResetFlyers: "food-reset-flyers", foodReset: "food-reset",
    foodAdminStatus: "food-admin-status", lanPartyFoodPassword: "lan-party-food-password",
    lanPartyFoodPasswordSave: "lan-party-food-password-save", lanPartyFoodPasswordStatus: "lan-party-food-password-status",
    tallyName: "tally-name", tallyItems: "tally-items", tallyEmpty: "tally-empty", tallyStatus: "tally-status",
    tallyMyAccounts: "tally-my-accounts", tallyMyEntries: "tally-my-entries", tallyAdmin: "tally-admin",
    tallyItemsBody: "tally-items-body", tallyItemForm: "tally-item-form", tallyItemName: "tally-item-name",
    tallyItemPrice: "tally-item-price", tallyAccountsBody: "tally-accounts-body", tallyPaymentsList: "tally-payments-list",
    tallyAllEntries: "tally-all-entries", tallyGrandTotal: "tally-grand-total", tallyExport: "tally-export",
    tallyResetItems: "tally-reset-items", tallyReset: "tally-reset", tallyAdminStatus: "tally-admin-status",
    partyPersons: "party-persons", tallyPersonHint: "tally-person-hint", tallyPersonsList: "tally-persons-list",
    tallyPersonForm: "tally-person-form", tallyPersonName: "tally-person-name", tallyPersonSubmit: "tally-person-submit",
    tallyPersonCancel: "tally-person-cancel", tallyPaymentForm: "tally-payment-form", tallyPaymentName: "tally-payment-name",
    tallyPaymentAmount: "tally-payment-amount", tallyPaymentNote: "tally-payment-note", tallyPaymentSubmit: "tally-payment-submit",
    tallyPaymentCancel: "tally-payment-cancel", tallyEntryForm: "tally-entry-form", tallyEntryName: "tally-entry-name",
    tallyEntryItem: "tally-entry-item", tallyEntryQuantity: "tally-entry-quantity", tallyEntryPrice: "tally-entry-price",
    tallyEntryCancel: "tally-entry-cancel", tallyEntryFilter: "tally-entry-filter", tallyEntryAll: "tally-entry-all",
    tallyResetExpenses: "tally-reset-expenses", tallyResetEntries: "tally-reset-entries", tallyResetPayments: "tally-reset-payments",
    tallyQuantity: "tally-quantity", tallyQuantityRow: "tally-quantity-row",expensesEmpty: "expenses-empty", expensesTable: "expenses-table",
    expensesBody: "expenses-body", expensesTotal: "expenses-total", expensesAdmin: "expenses-admin",
    expenseForm: "expense-form", expenseTitle: "expense-title", expenseAmount: "expense-amount", expenseNote: "expense-note",
    expenseSubmit: "expense-submit", expenseCancel: "expense-cancel", feeForm: "fee-form", feeParticipants: "fee-participants",
    feeShare: "fee-share", feeApply: "fee-apply", feePrice: "fee-price", feeHint: "fee-hint", expensesStatus: "expenses-status",
  };
  let foodElementsBound = false;

  function ensureFoodElements() {
    if (foodElementsBound) return;
    foodElementsBound = true;
    for (const [key, id] of Object.entries(FOOD_ELEMENT_IDS)) {
      if (!el[key]) el[key] = document.getElementById(id);
    }
  }
  let foodReloadTimer = 0;
  let foodCrop = null;

  function formatCents(cents) {
    return new Intl.NumberFormat(state.locale, { style: "currency", currency: "EUR" }).format((Number(cents) || 0) / 100);
  }

  function parseCents(raw) {
    const text = String(raw ?? "").replace(/€/g, "").replace(/\s/g, "").replace(",", ".");
    if (!/^\d{1,6}(\.\d{1,2})?$/.test(text)) return null;
    return Math.round(Number(text) * 100);
  }

  async function loadFood() {
    if (!isPartyActive()) return;
    const [food, tally] = await Promise.allSettled([partyAction("food.state"), partyAction("tally.state")]);
    if (food.status === "fulfilled") {
      state.food = food.value.food || null;
    } else if (el.foodOrderStatus) {
      el.foodOrderStatus.textContent = partyErrorText(food.reason);
    }
    if (tally.status === "fulfilled" && tally.value.tally) {
      state.tally = tally.value.tally;
      // Undo windows are judged on the server clock.
      state.tallyClockOffset = Number(state.tally.now || Date.now()) - Date.now();
    }
    renderFood();
  }

  function scheduleFoodReload() {
    clearTimeout(foodReloadTimer);
    foodReloadTimer = window.setTimeout(() => loadFood().catch(() => {}), 150);
  }

  function foodFlyers() {
    return Array.isArray(state.food?.flyers) ? state.food.flyers : [];
  }

  function selectedFoodFlyerId() {
    const flyers = foodFlyers();
    if (!flyers.some((item) => item.id === state.foodFlyerId)) state.foodFlyerId = flyers[0]?.id || "";
    return state.foodFlyerId;
  }

  function flyerUrl(id) {
    return `/party/files/flyers/${encodeURIComponent(id)}`;
  }

  function foodOrderTotal(order) {
    return Number(order.quantity || 0) * Number(order.price_cents || 0);
  }

  function makeFoodCell(text) {
    const cell = document.createElement("td");
    cell.textContent = String(text ?? "");
    return cell;
  }

  function renderFood() {
    ensureFoodElements();
    if (!el.foodPanel || !el.foodStatusBadge) return;
    const food = state.food || {};
    const admin = Boolean(food.is_food_admin);
    const open = food.status === "open";
    el.foodStatusBadge.textContent = open
      ? t("ui.food_status_open", "Ordering is open")
      : t("ui.food_status_closed", "Ordering is closed");
    el.foodStatusBadge.classList.toggle("is-open", open);
    const fee = Number(food.fee_cents || 0);
    const notice = [
      String(food.notice || ""),
      fee > 0 ? t("ui.food_fee_notice", "Plus {fee} delivery fee per entry.").replace("{fee}", formatCents(fee)) : "",
    ].filter(Boolean).join(" ");
    el.foodNotice.textContent = notice;
    el.foodNotice.hidden = !notice;
    renderFoodFlyers(admin);
    const editing = Boolean(state.foodEditId);
    el.foodOrderSubmit.disabled = !(open || admin);
    el.foodOrderSubmit.textContent = editing ? t("ui.food_order_save", "Save changes") : t("ui.food_order_add", "Add to order");
    el.foodOrderCancelEdit.hidden = !editing;
    el.foodOrderEditing.hidden = !editing;
    if (!el.foodFieldName.value && !editing) el.foodFieldName.value = String(state.settings?.nickname || "");
    renderFoodMyOrders(open, admin, fee);
    el.foodLoginForm.hidden = admin;
    // With the global admin password there is no separate food login to end.
    el.foodLogout.hidden = isPartyAdmin();
    el.foodAdminTools.hidden = !admin;
    el.foodToggleOpen.textContent = open
      ? t("ui.food_close_ordering", "Close ordering")
      : t("ui.food_open_ordering", "Open ordering");
    if (admin) renderFoodAdmin(fee);
    renderTally();
  }

  // ---- Drinks and cash tally (LLNG-341) ----
  function tallyAccounts(entries, payments) {
    const accounts = new Map();
    const account = (name) => {
      const key = String(name).toLocaleLowerCase(state.locale);
      if (!accounts.has(key)) accounts.set(key, { name, consumed: 0, paid: 0 });
      return accounts.get(key);
    };
    for (const entry of entries) account(entry.name).consumed += Number(entry.price_cents) * Number(entry.quantity);
    for (const payment of payments) account(payment.name).paid += Number(payment.amount_cents);
    return [...accounts.values()].sort((a, b) => String(a.name).localeCompare(String(b.name), state.locale));
  }

  const TALLY_FEE_ITEM = "lanfee";

  // The LAN fee is built into the server; its name follows the interface language.
  function tallyItemTitle(entry) {
    return (entry.item_id || entry.id) === TALLY_FEE_ITEM
      ? t("ui.tally_fee_item", "LAN room rent & co")
      : String(entry.item_name || entry.name);
  }

  // What can be tallied: the LAN fee once it has a price, then the food admin's articles.
  function tallyArticles(tally) {
    const price = Number(tally.fee?.price_cents || 0);
    const fee = price > 0 ? [{ id: TALLY_FEE_ITEM, name: TALLY_FEE_ITEM, price_cents: price, active: true }] : [];
    return [...fee, ...tally.items];
  }

  // Who a food admin means by a name: a launcher user, or "" for somebody added by hand.
  // Without the rights there is nothing to send, the server takes the sender.
  function partyPersonId(name) {
    if (!state.tally?.is_admin || !Array.isArray(state.tally.persons)) return {};
    // Own name means oneself, even if an older device of the same name is still known.
    if (partySelfId() && isOwnPartyName(name)) return { client_id: partySelfId() };
    const wanted = String(name).trim().toLocaleLowerCase(state.locale);
    const person = state.tally.persons.find((entry) => String(entry.name).toLocaleLowerCase(state.locale) === wanted);
    return { client_id: person ? person.client_id : "" };
  }

  function isOwnPartyName(name) {
    const own = String(state.party?.client?.nickname || state.settings?.nickname || "").trim().toLocaleLowerCase(state.locale);
    return Boolean(own) && String(name).trim().toLocaleLowerCase(state.locale) === own;
  }

  function formatAmountInput(cents) {
    return (Number(cents) / 100).toFixed(2).replace(".", state.locale === "de" ? "," : ".");
  }

  function tallyEntryText(entry) {
    return t("ui.tally_entry_line", "{time} {quantity}× {item} for {name} ({total})")
      .replace("{time}", formatPartyTime(entry.ts))
      .replace("{quantity}", String(entry.quantity))
      .replace("{item}", tallyItemTitle(entry))
      .replace("{name}", String(entry.name))
      .replace("{total}", formatCents(Number(entry.price_cents) * Number(entry.quantity)));
  }

  function tallyAccountText(account) {
    return t("ui.tally_account_line", "{name}: consumed {consumed}, paid {paid}, open {open}")
      .replace("{name}", account.name)
      .replace("{consumed}", formatCents(account.consumed))
      .replace("{paid}", formatCents(account.paid))
      .replace("{open}", formatCents(account.consumed - account.paid));
  }

  function renderTally() {
    if (!el.tallyItems) return;
    const tally = state.tally || { items: [], entries: [], payments: [], is_admin: false, undo_seconds: 600 };
    if (!el.tallyName.value && document.activeElement !== el.tallyName) el.tallyName.value = String(state.settings?.nickname || "");
    const active = tallyArticles(tally).filter((item) => item.active);
    el.tallyItems.replaceChildren();
    for (const item of active) {
      el.tallyItems.append(makePartyButton(`${tallyItemTitle(item)} · ${formatCents(item.price_cents)}`, () => addTally(item)));
    }
    el.partyPersons.replaceChildren();
    for (const person of tally.persons || []) {
      const option = document.createElement("option");
      option.value = person.name;
      el.partyPersons.append(option);
    }
    el.tallyPersonHint.hidden = !tally.is_admin;
    el.tallyQuantityRow.hidden = !tally.is_admin;
    el.tallyEmpty.hidden = active.length > 0;
    const selfId = partySelfId();
    // A food admin sees all entries: those under the own name are theirs too (LLNG-630).
    const mine = tally.entries.filter((entry) => entry.client_id === selfId || (tally.is_admin && isOwnPartyName(entry.name)));
    const myNames = new Set(mine.map((entry) => String(entry.name).toLocaleLowerCase(state.locale)));
    el.tallyMyAccounts.replaceChildren();
    for (const account of tallyAccounts(mine, tally.payments.filter((p) => myNames.has(String(p.name).toLocaleLowerCase(state.locale))))) {
      const item = document.createElement("li");
      item.textContent = tallyAccountText(account);
      el.tallyMyAccounts.append(item);
    }
    const now = Date.now() + state.tallyClockOffset;
    el.tallyMyEntries.replaceChildren();
    for (const entry of [...mine].reverse().slice(0, 20)) {
      const item = document.createElement("li");
      item.textContent = tallyEntryText(entry);
      if (tally.is_admin) item.append(" ", makePartyButton(t("ui.food_edit", "Edit"), () => editTallyEntry(entry)));
      if (tally.is_admin || now - Number(entry.ts) < Number(tally.undo_seconds) * 1000) {
        item.append(" ", makePartyButton(t("ui.tally_undo", "Undo"), () => runTallyAction("tally.entry_delete", { id: entry.id }, el.tallyStatus)));
      }
      el.tallyMyEntries.append(item);
    }
    el.tallyAdmin.hidden = !tally.is_admin;
    if (tally.is_admin) renderTallyAdmin(tally);
    renderExpenses(tally);
  }

  function renderExpenses(tally) {
    const expenses = tally.expenses || [];
    el.expensesEmpty.hidden = expenses.length > 0;
    el.expensesTable.hidden = expenses.length === 0;
    el.expensesBody.replaceChildren();
    for (const expense of expenses) {
      const row = document.createElement("tr");
      const actions = document.createElement("td");
      if (tally.is_admin) {
        actions.append(
          makePartyButton(t("ui.food_edit", "Edit"), () => editExpense(expense)),
          makePartyButton(t("ui.food_delete", "Delete"), () => deleteTallyRecord("tally.expense_delete", { id: expense.id }, expense.title, el.expensesStatus)),
        );
      }
      row.append(makeFoodCell(expense.title), makeFoodCell(formatCents(expense.amount_cents)), makeFoodCell(expense.note), actions);
      el.expensesBody.append(row);
    }
    const total = expenses.reduce((sum, expense) => sum + Number(expense.amount_cents), 0);
    const booked = Number(tally.fee_booked_cents || 0);
    el.expensesTotal.textContent = t("ui.expenses_total", "Total costs {total} · LAN fees tallied {booked} · difference {open}")
      .replace("{total}", formatCents(total))
      .replace("{booked}", formatCents(booked))
      .replace("{open}", formatCents(total - booked));
    el.expensesAdmin.hidden = !tally.is_admin;
    // Fields someone is changing keep what was typed when other players book something.
    if (!el.feeForm.dataset.dirty) {
      el.feeParticipants.value = tally.fee?.participants ? String(tally.fee.participants) : "";
      el.feePrice.value = tally.fee?.price_cents ? formatAmountInput(tally.fee.price_cents) : "";
    }
    renderFeeShare();
  }

  // Rounded up to whole cents, so the costs are covered.
  function feeShareCents() {
    const participants = Number.parseInt(el.feeParticipants.value, 10) || 0;
    const total = (state.tally?.expenses || []).reduce((sum, expense) => sum + Number(expense.amount_cents), 0);
    return participants > 0 && total > 0 ? Math.ceil(total / participants) : 0;
  }

  function renderFeeShare() {
    const share = feeShareCents();
    el.feeShare.textContent = share ? t("ui.fee_share", "Share: {share}").replace("{share}", formatCents(share)) : "";
    el.feeApply.disabled = !share;
  }

  function editExpense(expense) {
    state.expenseEditId = expense.id;
    el.expenseTitle.value = expense.title;
    el.expenseAmount.value = formatAmountInput(expense.amount_cents);
    el.expenseNote.value = expense.note;
    renderTallyFormButtons();
    el.expenseTitle.focus();
  }

  function editTallyEntry(entry) {
    state.tallyEntryEdit = entry;
    const articles = tallyArticles(state.tally);
    // An article that was removed since keeps its place in the list.
    if (!articles.some((item) => item.id === entry.item_id)) {
      articles.push({ id: entry.item_id, name: entry.item_name, price_cents: entry.price_cents });
    }
    el.tallyEntryItem.replaceChildren();
    for (const item of articles) {
      const option = document.createElement("option");
      option.value = item.id;
      option.textContent = tallyItemTitle(item);
      option.dataset.price = String(item.price_cents);
      el.tallyEntryItem.append(option);
    }
    el.tallyEntryItem.value = entry.item_id;
    el.tallyEntryName.value = entry.name;
    el.tallyEntryQuantity.value = String(entry.quantity);
    el.tallyEntryPrice.value = formatAmountInput(entry.price_cents);
    el.tallyEntryForm.hidden = false;
    el.tallyEntryName.focus();
  }

  function editTallyPayment(payment) {
    state.tallyPaymentEditId = payment.id;
    el.tallyPaymentName.value = payment.name;
    el.tallyPaymentAmount.value = formatAmountInput(payment.amount_cents);
    el.tallyPaymentNote.value = payment.note || "";
    renderTallyFormButtons();
    el.tallyPaymentAmount.focus();
  }

  function editTallyPerson(name) {
    state.tallyPersonEdit = name;
    el.tallyPersonName.value = name;
    renderTallyFormButtons();
    el.tallyPersonName.focus();
  }

  // The submit button of each form says whether it adds or changes.
  function renderTallyFormButtons() {
    const save = t("ui.tally_save", "Save");
    el.expenseSubmit.textContent = state.expenseEditId ? save : t("ui.expense_add", "Add expense");
    el.expenseCancel.hidden = !state.expenseEditId;
    el.tallyPaymentSubmit.textContent = state.tallyPaymentEditId ? save : t("ui.tally_book", "Book");
    el.tallyPaymentCancel.hidden = !state.tallyPaymentEditId;
    el.tallyPersonSubmit.textContent = state.tallyPersonEdit ? save : t("ui.tally_person_add", "Add person");
    el.tallyPersonCancel.hidden = !state.tallyPersonEdit;
  }

  async function deleteTallyRecord(type, payload, label, statusElement = el.tallyAdminStatus) {
    const question = t("ui.tally_delete_confirm", "Delete \"{entry}\"?").replace("{entry}", label);
    if (!await askConfirm(question, { danger: true })) return;
    await runTallyAction(type, payload, statusElement);
  }

  function renderTallyAdmin(tally) {
    // Bookings of others redraw this view; a table being typed in is left alone until the next one.
    const typing = (node) => Boolean(node.contains?.(document.activeElement)) && document.activeElement.matches("input");
    const keepItems = typing(el.tallyItemsBody);
    if (!keepItems) el.tallyItemsBody.replaceChildren();
    for (const item of keepItems ? [] : tally.items) {
      const row = document.createElement("tr");
      const name = document.createElement("input");
      name.type = "text";
      name.maxLength = 40;
      name.value = item.name;
      name.setAttribute("aria-label", t("ui.tally_item", "Item"));
      const price = document.createElement("input");
      price.type = "text";
      price.inputMode = "decimal";
      price.value = (Number(item.price_cents) / 100).toFixed(2).replace(".", state.locale === "de" ? "," : ".");
      price.setAttribute("aria-label", t("ui.food_price", "Price"));
      const active = document.createElement("input");
      active.type = "checkbox";
      active.checked = Boolean(item.active);
      active.setAttribute("aria-label", t("ui.tally_active", "Active"));
      const cells = [name, price, active].map((control) => {
        const cell = document.createElement("td");
        cell.append(control);
        return cell;
      });
      const actions = document.createElement("td");
      actions.append(
        makePartyButton(t("ui.tally_save", "Save"), () => saveTallyItem(item.id, name.value, price.value, active.checked)),
        makePartyButton(t("ui.food_delete", "Delete"), () => deleteTallyRecord("tally.item_delete", { id: item.id }, item.name)),
      );
      row.append(...cells, actions);
      el.tallyItemsBody.append(row);
    }
    const accounts = tallyAccounts(tally.entries, tally.payments);
    const keepAccounts = typing(el.tallyAccountsBody);
    if (!keepAccounts) el.tallyAccountsBody.replaceChildren();
    for (const account of keepAccounts ? [] : accounts) {
      const row = document.createElement("tr");
      const open = account.consumed - account.paid;
      const amount = document.createElement("input");
      amount.type = "text";
      amount.inputMode = "decimal";
      amount.size = 7;
      amount.value = open > 0 ? (open / 100).toFixed(2).replace(".", state.locale === "de" ? "," : ".") : "";
      amount.setAttribute("aria-label", t("ui.tally_payment_amount", "Amount"));
      const payCell = document.createElement("td");
      payCell.append(amount, " ", makePartyButton(t("ui.tally_book", "Book"), () => {
        const cents = parseSignedCents(amount.value);
        if (cents === null || cents === 0) {
          el.tallyAdminStatus.textContent = t("ui.food_price_invalid", "Enter the price like 8.50.");
          return;
        }
        runTallyAction("tally.payment_add", { name: account.name, amount_cents: cents, note: "" });
      }));
      row.append(
        makeFoodCell(account.name), makeFoodCell(formatCents(account.consumed)), makeFoodCell(formatCents(account.paid)),
        makeFoodCell(formatCents(open)), payCell,
      );
      if (open <= 0) row.classList.add("is-settled");
      el.tallyAccountsBody.append(row);
    }
    el.tallyPaymentsList.replaceChildren();
    for (const payment of [...tally.payments].reverse()) {
      const item = document.createElement("li");
      item.textContent = t("ui.tally_payment_line", "{time} {name}: {amount} (booked by {by})")
        .replace("{time}", formatPartyTime(payment.ts))
        .replace("{name}", payment.name)
        .replace("{amount}", formatCents(payment.amount_cents))
        .replace("{by}", payment.by || "-");
      if (payment.note) item.append(` – ${payment.note}`);
      item.append(
        " ", makePartyButton(t("ui.food_edit", "Edit"), () => editTallyPayment(payment)),
        " ", makePartyButton(t("ui.food_delete", "Delete"), () => deleteTallyRecord("tally.payment_delete", { id: payment.id }, `${payment.name} ${formatCents(payment.amount_cents)}`)),
      );
      el.tallyPaymentsList.append(item);
    }
    el.tallyAllEntries.replaceChildren();
    const filter = String(el.tallyEntryFilter.value || "").trim().toLocaleLowerCase(state.locale);
    const matching = [...tally.entries].reverse()
      .filter((entry) => !filter || String(entry.name).toLocaleLowerCase(state.locale).includes(filter));
    for (const entry of el.tallyEntryAll.checked || filter ? matching : matching.slice(0, 50)) {
      const item = document.createElement("li");
      item.textContent = tallyEntryText(entry);
      item.append(
        " ", makePartyButton(t("ui.food_edit", "Edit"), () => editTallyEntry(entry)),
        " ", makePartyButton(t("ui.food_delete", "Delete"), () => deleteTallyRecord("tally.entry_delete", { id: entry.id }, tallyEntryText(entry))),
      );
      el.tallyAllEntries.append(item);
    }
    el.tallyPersonsList.replaceChildren();
    for (const person of (tally.persons || []).filter((entry) => entry.manual)) {
      const item = document.createElement("li");
      item.textContent = person.name;
      item.append(
        " ", makePartyButton(t("ui.food_edit", "Edit"), () => editTallyPerson(person.name)),
        " ", makePartyButton(t("ui.food_delete", "Delete"), () => deleteTallyRecord("tally.person_delete", { name: person.name }, person.name)),
      );
      el.tallyPersonsList.append(item);
    }
    renderTallyFormButtons();
    const consumed = accounts.reduce((sum, account) => sum + account.consumed, 0);
    const paid = accounts.reduce((sum, account) => sum + account.paid, 0);
    el.tallyGrandTotal.textContent = t("ui.tally_grand_total", "Consumed {consumed} · paid {paid} · open {open}")
      .replace("{consumed}", formatCents(consumed))
      .replace("{paid}", formatCents(paid))
      .replace("{open}", formatCents(consumed - paid));
  }

  function parseSignedCents(raw) {
    const text = String(raw ?? "").trim();
    const negative = text.startsWith("-");
    const cents = parseCents(negative ? text.slice(1) : text);
    return cents === null ? null : negative ? -cents : cents;
  }

  async function runTallyAction(type, payload, statusElement = el.tallyAdminStatus) {
    // A clicked button does not take the focus everywhere; release the row so it is redrawn.
    const focused = document.activeElement;
    if (el.tallyItemsBody?.contains?.(focused) || el.tallyAccountsBody?.contains?.(focused)) focused.blur();
    try {
      const result = await partyAction(type, payload);
      if (statusElement) statusElement.textContent = "";
      scheduleFoodReload();
      return result;
    } catch (error) {
      if (statusElement) statusElement.textContent = partyErrorText(error);
      return null;
    }
  }

  async function addTally(item) {
    const name = String(el.tallyName.value || "").trim();
    // Only the food admin books several at once; the field goes back to one afterwards.
    const quantity = state.tally?.is_admin ? Number.parseInt(el.tallyQuantity.value, 10) || 0 : 1;
    const result = await runTallyAction("tally.add", { name, item_id: item.id, quantity, ...partyPersonId(name) }, el.tallyStatus);
    if (result?.entry) el.tallyQuantity.value = "1";
    if (result?.entry) {
      el.tallyStatus.textContent = t("ui.tally_added", "{quantity}× {item} for {name} added.")
        .replace("{quantity}", String(result.entry.quantity))
        .replace("{item}", tallyItemTitle(item))
        .replace("{name}", result.entry.name);
    }
  }

  function saveTallyItem(id, name, priceText, active) {
    const price = parseCents(priceText);
    if (price === null) {
      el.tallyAdminStatus.textContent = t("ui.food_price_invalid", "Enter the price like 8.50.");
      return Promise.resolve(null);
    }
    return runTallyAction("tally.item_save", { ...(id ? { id } : {}), name: String(name || "").trim(), price_cents: price, active });
  }

  // Cells starting with these characters are formulas in spreadsheet apps.
  function csvCellBase(value, { text = true, separator = "," } = {}) {
    let cell = String(value ?? "");
    if (text && /^[=+\-@\t\r]/.test(cell)) cell = `'${cell}`;
    const needsQuotes = cell.includes(separator) || /["\n\r]/.test(cell);
    return needsQuotes ? `"${cell.replace(/"/g, '""')}"` : cell;
  }

  function buildTallyCsv(tally) {
    const separator = state.locale === "de" ? ";" : ",";
    const csvCell = (value, options = {}) => csvCellBase(value, { ...options, separator });
    const decimal = (cents) => (Number(cents) / 100).toFixed(2).replace(".", state.locale === "de" ? "," : ".");
    const time = (ts) => new Date(Number(ts) || 0).toISOString();
    const rows = [[
      t("ui.tally_csv_type", "Type"), t("ui.food_field_name", "Name"), t("ui.tally_item", "Item"),
      t("ui.food_field_quantity", "Quantity"), t("ui.tally_csv_unit_price", "Unit price"),
      t("ui.tally_csv_amount", "Amount"), t("ui.tally_csv_time", "Time"), t("ui.tally_csv_note", "Note"),
    ].map((cell) => csvCell(cell))];
    for (const entry of tally.entries) {
      rows.push([
        csvCell(t("ui.tally_csv_consumption", "consumption")), csvCell(entry.name), csvCell(tallyItemTitle(entry)),
        csvCell(entry.quantity, { text: false }), csvCell(decimal(entry.price_cents), { text: false }),
        csvCell(decimal(Number(entry.price_cents) * Number(entry.quantity)), { text: false }),
        csvCell(time(entry.ts), { text: false }), "",
      ]);
    }
    for (const payment of tally.payments) {
      rows.push([
        csvCell(t("ui.tally_csv_payment", "payment")), csvCell(payment.name), "", "", "",
        csvCell(decimal(-Number(payment.amount_cents)), { text: false }), csvCell(time(payment.ts), { text: false }),
        csvCell(payment.note),
      ]);
    }
    for (const expense of tally.expenses || []) {
      rows.push([
        csvCell(t("ui.tally_csv_expense", "expense")), "", csvCell(expense.title), "", "",
        csvCell(decimal(expense.amount_cents), { text: false }), csvCell(time(expense.ts), { text: false }),
        csvCell(expense.note),
      ]);
    }
    rows.push([]);
    rows.push([t("ui.food_field_name", "Name"), t("ui.tally_col_consumed", "Consumed"), t("ui.tally_col_paid", "Paid"), t("ui.tally_col_balance", "Open")].map((cell) => csvCell(cell)));
    for (const account of tallyAccounts(tally.entries, tally.payments)) {
      rows.push([
        csvCell(account.name), csvCell(decimal(account.consumed), { text: false }),
        csvCell(decimal(account.paid), { text: false }), csvCell(decimal(account.consumed - account.paid), { text: false }),
      ]);
    }
    // The BOM makes spreadsheet apps read the file as UTF-8.
    return `\ufeff${rows.map((row) => row.join(separator)).join("\r\n")}\r\n`;
  }

  function exportTallyCsv() {
    if (!state.tally) return;
    const blob = new Blob([buildTallyCsv(state.tally)], { type: "text/csv;charset=utf-8" });
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = `lan-party-tally-${new Date().toISOString().slice(0, 10)}.csv`;
    document.body.append(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  }

  function bindTallyEvents() {
    onPartyEvent("tally.changed", scheduleFoodReload);
    el.tallyItemForm?.addEventListener("submit", async (event) => {
      event.preventDefault();
      const result = await saveTallyItem("", el.tallyItemName.value, el.tallyItemPrice.value, true);
      if (result) {
        el.tallyItemName.value = "";
        el.tallyItemPrice.value = "";
      }
    });
    el.tallyExport?.addEventListener("click", exportTallyCsv);
    el.tallyReset?.addEventListener("click", async () => {
      const choice = {
        entries: Boolean(el.tallyResetEntries.checked), payments: Boolean(el.tallyResetPayments.checked),
        items: Boolean(el.tallyResetItems.checked), expenses: Boolean(el.tallyResetExpenses.checked),
      };
      const picked = [...el.tallyReset.parentElement.querySelectorAll("input:checked")].map((box) => box.parentElement.textContent.trim());
      if (!picked.length) return;
      const question = t("ui.tally_reset_confirm", "Delete now: {parts}?").replace("{parts}", picked.join(", "));
      if (!await askConfirm(question, { danger: true })) return;
      runTallyAction("tally.reset", choice);
    });
    bindCashboxForms();
  }

  function bindCashboxForms() {
    const priceMissing = (status) => {
      status.textContent = t("ui.food_price_invalid", "Enter the price like 8.50.");
    };
    const endEntryEdit = () => {
      state.tallyEntryEdit = null;
      el.tallyEntryForm.hidden = true;
    };
    el.tallyEntryCancel?.addEventListener("click", endEntryEdit);
    el.tallyEntryItem?.addEventListener("change", () => {
      el.tallyEntryPrice.value = formatAmountInput(el.tallyEntryItem.selectedOptions[0]?.dataset.price || 0);
    });
    el.tallyEntryForm?.addEventListener("submit", async (event) => {
      event.preventDefault();
      const entry = state.tallyEntryEdit;
      const price = parseCents(el.tallyEntryPrice.value);
      if (!entry) return;
      if (price === null) return priceMissing(el.tallyAdminStatus);
      const name = String(el.tallyEntryName.value || "").trim();
      const result = await runTallyAction("tally.entry_update", {
        id: entry.id, name, item_id: el.tallyEntryItem.value, price_cents: price,
        quantity: Number.parseInt(el.tallyEntryQuantity.value, 10) || 0,
        // The owner only changes together with the name.
        ...(name === entry.name ? {} : partyPersonId(name)),
      });
      if (result) endEntryEdit();
    });
    el.tallyEntryFilter?.addEventListener("input", renderTally);
    el.tallyEntryAll?.addEventListener("change", renderTally);

    const endPaymentEdit = () => {
      state.tallyPaymentEditId = "";
      el.tallyPaymentForm.reset();
      renderTallyFormButtons();
    };
    el.tallyPaymentCancel?.addEventListener("click", endPaymentEdit);
    el.tallyPaymentForm?.addEventListener("submit", async (event) => {
      event.preventDefault();
      const cents = parseSignedCents(el.tallyPaymentAmount.value);
      if (!cents) return priceMissing(el.tallyAdminStatus);
      const id = state.tallyPaymentEditId;
      const result = await runTallyAction(id ? "tally.payment_update" : "tally.payment_add", {
        ...(id ? { id } : {}), name: String(el.tallyPaymentName.value || "").trim(), amount_cents: cents,
        note: String(el.tallyPaymentNote.value || "").trim(),
      });
      if (result) endPaymentEdit();
    });

    const endPersonEdit = () => {
      state.tallyPersonEdit = "";
      el.tallyPersonForm.reset();
      renderTallyFormButtons();
    };
    el.tallyPersonCancel?.addEventListener("click", endPersonEdit);
    el.tallyPersonForm?.addEventListener("submit", async (event) => {
      event.preventDefault();
      const result = await runTallyAction("tally.person_save", {
        name: String(el.tallyPersonName.value || "").trim(), previous: state.tallyPersonEdit || "",
      });
      if (result) endPersonEdit();
    });

    const endExpenseEdit = () => {
      state.expenseEditId = "";
      el.expenseForm.reset();
      renderTallyFormButtons();
    };
    el.expenseCancel?.addEventListener("click", endExpenseEdit);
    el.expenseForm?.addEventListener("submit", async (event) => {
      event.preventDefault();
      const cents = parseSignedCents(el.expenseAmount.value);
      if (!cents) return priceMissing(el.expensesStatus);
      const id = state.expenseEditId;
      const result = await runTallyAction("tally.expense_save", {
        ...(id ? { id } : {}), title: String(el.expenseTitle.value || "").trim(), amount_cents: cents,
        note: String(el.expenseNote.value || "").trim(),
      }, el.expensesStatus);
      if (result) endExpenseEdit();
    });

    el.feeForm?.addEventListener("input", () => {
      el.feeForm.dataset.dirty = "1";
      renderFeeShare();
    });
    el.feeApply?.addEventListener("click", () => {
      el.feePrice.value = formatAmountInput(feeShareCents());
      el.feeForm.dataset.dirty = "1";
    });
    el.feeForm?.addEventListener("submit", async (event) => {
      event.preventDefault();
      const price = String(el.feePrice.value || "").trim() ? parseCents(el.feePrice.value) : 0;
      if (price === null) return priceMissing(el.expensesStatus);
      const result = await runTallyAction("tally.fee_save", {
        price_cents: price, participants: Number.parseInt(el.feeParticipants.value, 10) || 0,
      }, el.expensesStatus);
      if (result) delete el.feeForm.dataset.dirty;
    });
  }

  function renderFoodFlyers(admin) {
    const flyers = foodFlyers();
    const selected = selectedFoodFlyerId();
    el.foodFlyersEmpty.hidden = flyers.length > 0;
    el.foodFlyerStage.hidden = !selected;
    if (selected && el.foodFlyerImage.dataset.flyerId !== selected) {
      el.foodFlyerImage.src = flyerUrl(selected);
      el.foodFlyerImage.dataset.flyerId = selected;
      el.foodFlyerImage.alt = t("ui.food_flyer_alt", "Flyer {index}").replace("{index}", String(flyers.findIndex((f) => f.id === selected) + 1));
    }
    el.foodFlyerThumbs.replaceChildren();
    flyers.forEach((flyer, index) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "food-flyer-thumb";
      if (flyer.id === selected) button.classList.add("is-selected");
      button.setAttribute("aria-label", t("ui.food_flyer_alt", "Flyer {index}").replace("{index}", String(index + 1)));
      const image = document.createElement("img");
      image.src = flyerUrl(flyer.id);
      image.alt = "";
      image.loading = "lazy";
      button.append(image);
      button.addEventListener("click", () => {
        state.foodFlyerId = flyer.id;
        cancelFoodCrop();
        renderFood();
      });
      el.foodFlyerThumbs.append(button);
    });
    el.foodFlyerTools.hidden = !admin;
    const index = flyers.findIndex((item) => item.id === selected);
    el.foodFlyerLeft.disabled = index <= 0;
    el.foodFlyerRight.disabled = index < 0 || index >= flyers.length - 1;
    for (const button of [el.foodFlyerRotateLeft, el.foodFlyerRotateRight, el.foodFlyerCrop, el.foodFlyerDelete]) {
      button.disabled = !selected;
    }
    el.foodFlyerCrop.hidden = Boolean(foodCrop);
    el.foodFlyerCropApply.hidden = !foodCrop;
    el.foodFlyerCropCancel.hidden = !foodCrop;
  }

  function renderFoodMyOrders(open, admin, fee) {
    const selfId = partySelfId();
    const mine = (state.food?.orders || []).filter((order) => order.client_id === selfId || (admin && isOwnPartyName(order.name)));
    el.foodMyOrdersBody.replaceChildren();
    for (const order of mine) {
      const row = document.createElement("tr");
      row.append(
        makeFoodCell(order.name), makeFoodCell(order.number), makeFoodCell(order.quantity),
        makeFoodCell(order.size), makeFoodCell(order.wishes), makeFoodCell(formatCents(foodOrderTotal(order))),
      );
      const actions = document.createElement("td");
      if (open || admin) {
        actions.append(
          makePartyButton(t("ui.food_edit", "Edit"), () => editFoodOrder(order)),
          makePartyButton(t("ui.food_delete", "Delete"), () => deleteFoodOrder(order)),
        );
      }
      row.append(actions);
      el.foodMyOrdersBody.append(row);
    }
    const subtotal = mine.reduce((sum, order) => sum + foodOrderTotal(order), 0);
    el.foodMyTotal.textContent = mine.length
      ? t("ui.food_my_total", "Your total: {total} (incl. {fee} fees)")
        .replace("{total}", formatCents(subtotal + fee * mine.length))
        .replace("{fee}", formatCents(fee * mine.length))
      : t("ui.food_no_orders", "You have not ordered anything yet.");
  }

  function renderFoodAdmin(fee) {
    const orders = [...(state.food?.orders || [])].sort((a, b) => String(a.name).localeCompare(String(b.name), state.locale));
    el.foodAdminOrdersBody.replaceChildren();
    for (const order of orders) {
      const row = document.createElement("tr");
      const paidCell = document.createElement("td");
      const paid = document.createElement("input");
      paid.type = "checkbox";
      paid.checked = Boolean(order.paid);
      paid.setAttribute("aria-label", t("ui.food_paid", "Paid"));
      paid.addEventListener("change", (event) => runFoodAction("food.order_paid", { id: order.id, paid: Boolean(event.currentTarget.checked) }));
      paidCell.append(paid);
      const actions = document.createElement("td");
      actions.append(
        makePartyButton(t("ui.food_edit", "Edit"), () => editFoodOrder(order)),
        makePartyButton(t("ui.food_delete", "Delete"), () => deleteFoodOrder(order)),
      );
      row.append(
        paidCell, makeFoodCell(order.name), makeFoodCell(order.number), makeFoodCell(order.quantity),
        makeFoodCell(order.size), makeFoodCell(order.wishes), makeFoodCell(formatCents(order.price_cents)),
        makeFoodCell(formatCents(foodOrderTotal(order))), actions,
      );
      el.foodAdminOrdersBody.append(row);
    }
    const people = new Map();
    for (const order of orders) {
      const key = String(order.name).toLocaleLowerCase(state.locale);
      const person = people.get(key) || { name: order.name, ids: [], subtotal: 0, paid: true };
      person.ids.push(order.id);
      person.subtotal += foodOrderTotal(order);
      person.paid = person.paid && Boolean(order.paid);
      people.set(key, person);
    }
    el.foodPeopleList.replaceChildren();
    for (const person of people.values()) {
      const item = document.createElement("li");
      if (person.paid) item.classList.add("is-paid");
      item.textContent = t("ui.food_person_line", "{name}: {count} entries, {total} incl. fees")
        .replace("{name}", person.name)
        .replace("{count}", String(person.ids.length))
        .replace("{total}", formatCents(person.subtotal + fee * person.ids.length));
      item.append(" ", makePartyButton(
        person.paid ? t("ui.food_mark_unpaid", "Mark unpaid") : t("ui.food_mark_paid", "Mark all paid"),
        () => runFoodAction("food.order_paid", { ids: person.ids, paid: !person.paid }),
      ));
      el.foodPeopleList.append(item);
    }
    const phone = new Map();
    for (const order of orders) {
      const key = [order.number, order.size, order.wishes].map((part) => String(part).toLocaleLowerCase(state.locale)).join("\u0000");
      const line = phone.get(key) || { number: order.number, size: order.size, wishes: order.wishes, quantity: 0 };
      line.quantity += Number(order.quantity || 0);
      phone.set(key, line);
    }
    el.foodPhoneList.replaceChildren();
    for (const line of [...phone.values()].sort((a, b) => String(a.number).localeCompare(String(b.number), state.locale, { numeric: true }))) {
      const item = document.createElement("li");
      item.textContent = [
        `${line.quantity}× ${t("ui.food_number_short", "No.")} ${line.number}`,
        line.size ? `(${line.size})` : "",
        line.wishes ? `– ${line.wishes}` : "",
      ].filter(Boolean).join(" ");
      el.foodPhoneList.append(item);
    }
    const items = orders.reduce((sum, order) => sum + foodOrderTotal(order), 0);
    const paidSum = orders.filter((order) => order.paid).reduce((sum, order) => sum + foodOrderTotal(order) + fee, 0);
    el.foodGrandTotal.textContent = t("ui.food_grand_total", "{count} entries · food {items} · fees {fees} · total {total} · paid {paid}")
      .replace("{count}", String(orders.length))
      .replace("{items}", formatCents(items))
      .replace("{fees}", formatCents(fee * orders.length))
      .replace("{total}", formatCents(items + fee * orders.length))
      .replace("{paid}", formatCents(paidSum));
  }

  async function runFoodAction(type, payload, statusElement = el.foodAdminStatus) {
    try {
      const result = await partyAction(type, payload);
      if (statusElement) statusElement.textContent = "";
      scheduleFoodReload();
      return result;
    } catch (error) {
      if (statusElement) statusElement.textContent = partyErrorText(error);
      return null;
    }
  }

  function resetFoodForm() {
    state.foodEditId = "";
    el.foodFieldNumber.value = "";
    el.foodFieldQuantity.value = "1";
    el.foodFieldSize.value = "";
    el.foodFieldWishes.value = "";
    el.foodFieldPrice.value = "";
    el.foodFieldName.value = String(state.settings?.nickname || "");
  }

  function editFoodOrder(order) {
    state.foodEditId = order.id;
    el.foodFieldName.value = order.name;
    el.foodFieldNumber.value = order.number;
    el.foodFieldQuantity.value = String(order.quantity);
    el.foodFieldSize.value = order.size;
    el.foodFieldWishes.value = order.wishes;
    el.foodFieldPrice.value = (Number(order.price_cents) / 100).toFixed(2).replace(".", state.locale === "de" ? "," : ".");
    el.foodOrderEditing.textContent = t("ui.food_editing", "Editing the entry of {name}.").replace("{name}", order.name);
    renderFood();
    el.foodFieldNumber.focus();
  }

  async function deleteFoodOrder(order) {
    const question = t("ui.food_delete_confirm", "Delete the entry \"{number}\" of {name}?")
      .replace("{number}", order.number).replace("{name}", order.name);
    if (!await askConfirm(question, { danger: true })) return;
    if (state.foodEditId === order.id) resetFoodForm();
    await runFoodAction("food.order_delete", { id: order.id }, el.foodOrderStatus);
  }

  async function submitFoodOrder(event) {
    event?.preventDefault();
    const price = parseCents(el.foodFieldPrice.value);
    if (price === null) {
      el.foodOrderStatus.textContent = t("ui.food_price_invalid", "Enter the price like 8.50.");
      return;
    }
    const payload = {
      name: String(el.foodFieldName.value || "").trim(),
      number: String(el.foodFieldNumber.value || "").trim(),
      quantity: Number.parseInt(el.foodFieldQuantity.value, 10) || 0,
      size: String(el.foodFieldSize.value || "").trim(),
      wishes: String(el.foodFieldWishes.value || "").trim(),
      price_cents: price,
    };
    const editing = state.foodEditId;
    const before = (state.food?.orders || []).find((order) => order.id === editing);
    // The food admin also orders for others; the owner only changes together with the name.
    if (!before || before.name !== payload.name) Object.assign(payload, partyPersonId(payload.name));
    const result = await runFoodAction(
      editing ? "food.order_update" : "food.order_add",
      editing ? { ...payload, id: editing } : payload,
      el.foodOrderStatus,
    );
    if (result) {
      resetFoodForm();
      el.foodOrderStatus.textContent = editing ? t("ui.food_order_saved", "Entry saved.") : t("ui.food_order_added", "Entry added.");
      renderFood();
    }
  }

  async function uploadFoodFlyer(blob, replace = "") {
    if (blob.size > FOOD_FLYER_MAX_BYTES) throw new Error("party_food_flyer_too_large");
    const query = replace ? `?replace=${encodeURIComponent(replace)}` : "";
    const response = await fetch(`/party/upload/flyers${query}`, { method: "POST", cache: "no-store", body: blob });
    const body = await response.json().catch(() => ({}));
    const result = body?.result || {};
    if (!result.ok) throw new Error(result.message || `HTTP ${response.status}`);
    return result.flyer?.id || "";
  }

  async function uploadFoodFlyerFiles(files) {
    for (const file of files) {
      try {
        el.foodFlyerStatus.textContent = t("ui.food_flyer_uploading", "Uploading {name}…").replace("{name}", file.name);
        state.foodFlyerId = await uploadFoodFlyer(file);
        el.foodFlyerStatus.textContent = "";
      } catch (error) {
        el.foodFlyerStatus.textContent = partyErrorText(error);
        break;
      }
    }
    if (el.foodFlyerUpload) el.foodFlyerUpload.value = "";
    scheduleFoodReload();
  }

  async function loadFlyerImage(id) {
    const image = new Image();
    image.src = flyerUrl(id);
    await image.decode();
    return image;
  }

  // Rotation and cropping happen in the browser (canvas) and replace the image,
  // so the server needs no image library. Output is JPEG on a white background.
  async function transformFoodFlyer(operation) {
    const id = selectedFoodFlyerId();
    if (!id) return;
    try {
      el.foodFlyerStatus.textContent = t("ui.food_flyer_processing", "Processing image…");
      const image = await loadFlyerImage(id);
      const canvas = document.createElement("canvas");
      const context = canvas.getContext("2d");
      if (operation.rotate) {
        canvas.width = image.naturalHeight;
        canvas.height = image.naturalWidth;
        context.fillStyle = "#fff";
        context.fillRect(0, 0, canvas.width, canvas.height);
        context.translate(canvas.width / 2, canvas.height / 2);
        context.rotate((operation.rotate * Math.PI) / 180);
        context.drawImage(image, -image.naturalWidth / 2, -image.naturalHeight / 2);
      } else {
        const { x, y, width, height } = operation.crop;
        canvas.width = width;
        canvas.height = height;
        context.fillStyle = "#fff";
        context.fillRect(0, 0, width, height);
        context.drawImage(image, x, y, width, height, 0, 0, width, height);
      }
      const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.92));
      if (!blob) throw new Error("party_food_flyer_type_invalid");
      state.foodFlyerId = await uploadFoodFlyer(blob, id);
      el.foodFlyerStatus.textContent = "";
    } catch (error) {
      el.foodFlyerStatus.textContent = partyErrorText(error);
    }
    cancelFoodCrop();
    scheduleFoodReload();
  }

  function startFoodCrop() {
    foodCrop = { dragging: false, x: 0, y: 0, width: 0, height: 0 };
    el.foodFlyerStage.classList.add("is-cropping");
    el.foodFlyerStatus.textContent = t("ui.food_crop_hint", "Drag a rectangle over the image, then apply.");
    renderFood();
  }

  function cancelFoodCrop() {
    foodCrop = null;
    if (el.foodCropBox) el.foodCropBox.hidden = true;
    el.foodFlyerStage?.classList.remove("is-cropping");
  }

  function foodCropPoint(event) {
    const rect = el.foodFlyerImage.getBoundingClientRect();
    return {
      x: Math.min(Math.max(event.clientX - rect.left, 0), rect.width),
      y: Math.min(Math.max(event.clientY - rect.top, 0), rect.height),
    };
  }

  function drawFoodCropBox() {
    const box = el.foodCropBox;
    box.hidden = !(foodCrop && foodCrop.width > 2 && foodCrop.height > 2);
    if (box.hidden) return;
    const offsetX = el.foodFlyerImage.offsetLeft;
    const offsetY = el.foodFlyerImage.offsetTop;
    box.style.left = `${offsetX + foodCrop.x}px`;
    box.style.top = `${offsetY + foodCrop.y}px`;
    box.style.width = `${foodCrop.width}px`;
    box.style.height = `${foodCrop.height}px`;
  }

  function applyFoodCrop() {
    const image = el.foodFlyerImage;
    if (!foodCrop || foodCrop.width < 10 || foodCrop.height < 10 || !image.clientWidth) {
      el.foodFlyerStatus.textContent = t("ui.food_crop_hint", "Drag a rectangle over the image, then apply.");
      return;
    }
    const scale = image.naturalWidth / image.clientWidth;
    transformFoodFlyer({
      crop: {
        x: Math.round(foodCrop.x * scale),
        y: Math.round(foodCrop.y * scale),
        width: Math.max(1, Math.round(foodCrop.width * scale)),
        height: Math.max(1, Math.round(foodCrop.height * scale)),
      },
    });
  }

  function onFoodPartyNotice(data) {
    const fee = Number(data?.fee_cents || 0);
    const text = [
      String(data?.notice || ""),
      fee > 0 ? t("ui.food_fee_notice", "Plus {fee} delivery fee per entry.").replace("{fee}", formatCents(fee)) : "",
    ].filter(Boolean).join(" ");
    if (!text) return;
    partyAnnouncementQueue.push({
      id: `food-${Date.now()}`, nickname: data?.by || "", text, level: "important", ts: Date.now(),
      title: t("ui.food_notice_title", "Note on the food order"),
    });
    showNextPartyAnnouncement();
  }

  function onFoodStatus(data) {
    const open = data?.status === "open";
    partyAnnouncementQueue.push({
      id: `food-status-${Date.now()}`, nickname: data?.by || "", level: "info", ts: Date.now(),
      title: t("ui.food_tab", "Food & drinks"),
      text: open
        ? t("ui.food_opened_popup", "Food ordering is open. Order in the Food tab.")
        : t("ui.food_closed_popup", "Food ordering is closed."),
    });
    showNextPartyAnnouncement();
  }

  function bindFoodEvents() {
    ensureFoodElements();
    bindTallyEvents();
    onPartyEvent("food.changed", scheduleFoodReload);
    onPartyEvent("food.notice", onFoodPartyNotice);
    onPartyEvent("food.status", onFoodStatus);
    el.foodOrderForm?.addEventListener("submit", submitFoodOrder);
    el.foodOrderCancelEdit?.addEventListener("click", () => {
      resetFoodForm();
      renderFood();
    });
    el.foodLoginForm?.addEventListener("submit", async (event) => {
      event.preventDefault();
      const result = await runFoodAction("food.login", { password: String(el.foodLoginPassword.value || "") });
      el.foodLoginPassword.value = "";
      if (result?.food) {
        state.food = result.food;
        renderFood();
      }
    });
    el.foodLogout?.addEventListener("click", () => runFoodAction("food.logout", {}));
    el.foodToggleOpen?.addEventListener("click", () => runFoodAction(state.food?.status === "open" ? "food.close" : "food.open", {}));
    el.foodNoticeForm?.addEventListener("submit", (event) => {
      event.preventDefault();
      const fee = String(el.foodNoticeFee.value || "").trim() ? parseCents(el.foodNoticeFee.value) : 0;
      if (fee === null) {
        el.foodAdminStatus.textContent = t("ui.food_price_invalid", "Enter the price like 8.50.");
        return;
      }
      runFoodAction("food.set_notice", { notice: String(el.foodNoticeText.value || "").trim(), fee_cents: fee });
    });
    el.foodReset?.addEventListener("click", async () => {
      const flyers = Boolean(el.foodResetFlyers.checked);
      if (!await askConfirm(t("ui.food_reset_confirm", "Delete all orders and reset the food order?"), { danger: true })) return;
      runFoodAction("food.reset", { flyers });
    });
    el.foodFlyerUpload?.addEventListener("change", (event) => uploadFoodFlyerFiles([...(event.currentTarget.files || [])]));
    el.foodFlyerLeft?.addEventListener("click", () => runFoodAction("food.flyer_move", { id: selectedFoodFlyerId(), direction: -1 }, el.foodFlyerStatus));
    el.foodFlyerRight?.addEventListener("click", () => runFoodAction("food.flyer_move", { id: selectedFoodFlyerId(), direction: 1 }, el.foodFlyerStatus));
    el.foodFlyerRotateLeft?.addEventListener("click", () => transformFoodFlyer({ rotate: -90 }));
    el.foodFlyerRotateRight?.addEventListener("click", () => transformFoodFlyer({ rotate: 90 }));
    el.foodFlyerDelete?.addEventListener("click", async () => {
      const id = selectedFoodFlyerId();
      if (!await askConfirm(t("ui.food_flyer_delete_confirm", "Delete this flyer image?"), { danger: true })) return;
      runFoodAction("food.flyer_delete", { id }, el.foodFlyerStatus);
    });
    el.foodFlyerCrop?.addEventListener("click", startFoodCrop);
    el.foodFlyerCropCancel?.addEventListener("click", () => {
      cancelFoodCrop();
      el.foodFlyerStatus.textContent = "";
      renderFood();
    });
    el.foodFlyerCropApply?.addEventListener("click", applyFoodCrop);
    el.foodFlyerStage?.addEventListener("pointerdown", (event) => {
      if (!foodCrop) return;
      event.preventDefault();
      const point = foodCropPoint(event);
      Object.assign(foodCrop, { dragging: true, startX: point.x, startY: point.y, x: point.x, y: point.y, width: 0, height: 0 });
      el.foodFlyerStage.setPointerCapture?.(event.pointerId);
    });
    el.foodFlyerStage?.addEventListener("pointermove", (event) => {
      if (!foodCrop?.dragging) return;
      const point = foodCropPoint(event);
      foodCrop.x = Math.min(point.x, foodCrop.startX);
      foodCrop.y = Math.min(point.y, foodCrop.startY);
      foodCrop.width = Math.abs(point.x - foodCrop.startX);
      foodCrop.height = Math.abs(point.y - foodCrop.startY);
      drawFoodCropBox();
    });
    el.foodFlyerStage?.addEventListener("pointerup", () => {
      if (foodCrop) foodCrop.dragging = false;
    });
    el.lanPartyFoodPasswordSave?.addEventListener("click", async () => {
      const password = String(el.lanPartyFoodPassword.value || "");
      try {
        await partyAction("food.set_password", { password });
        el.lanPartyFoodPassword.value = "";
        el.lanPartyFoodPasswordStatus.textContent = t("ui.food_password_saved", "Food admin password changed. All food admins must log in again.");
      } catch (error) {
        el.lanPartyFoodPasswordStatus.textContent = partyErrorText(error);
      }
    });
  }

  const FOOD_STATIC_TEXT = [
    ["tab-food-label", "ui.food_tab", "Food & drinks"], ["food-title", "ui.food_title", "Food order"],
    ["food-flyers-title", "ui.food_flyers_title", "Flyer"], ["food-flyers-empty", "ui.food_flyers_empty", "No flyer uploaded yet."],
    ["food-flyer-upload-text", "ui.food_flyer_upload", "Upload images"], ["food-flyer-left", "ui.food_flyer_left", "Move left"],
    ["food-flyer-right", "ui.food_flyer_right", "Move right"], ["food-flyer-rotate-left", "ui.food_flyer_rotate_left", "Rotate left"],
    ["food-flyer-rotate-right", "ui.food_flyer_rotate_right", "Rotate right"], ["food-flyer-crop", "ui.food_flyer_crop", "Crop"],
    ["food-flyer-crop-apply", "ui.food_flyer_crop_apply", "Apply crop"], ["food-flyer-crop-cancel", "ui.food_flyer_crop_cancel", "Cancel crop"],
    ["food-flyer-delete", "ui.food_flyer_delete", "Delete image"], ["food-order-title", "ui.food_order_title", "Your order"],
    ["food-field-name-label", "ui.food_field_name", "Name"], ["food-field-number-label", "ui.food_field_number", "No. on flyer"],
    ["food-field-quantity-label", "ui.food_field_quantity", "Quantity"], ["food-field-size-label", "ui.food_field_size", "Size"],
    ["food-field-wishes-label", "ui.food_field_wishes", "Wishes"], ["food-field-price-label", "ui.food_field_price", "Price per item"],
    ["food-order-cancel-edit", "ui.food_order_cancel_edit", "Cancel editing"], ["food-col-name", "ui.food_field_name", "Name"],
    ["food-col-number", "ui.food_number_short", "No."], ["food-col-quantity", "ui.food_quantity_short", "Qty"],
    ["food-col-size", "ui.food_field_size", "Size"], ["food-col-wishes", "ui.food_field_wishes", "Wishes"],
    ["food-col-total", "ui.food_total", "Total"], ["food-admin-title", "ui.food_admin_title", "Food admin"],
    ["food-login-password-label", "ui.food_login_password", "Food admin password"], ["food-login-submit", "ui.food_login", "Log in"],
    ["food-logout", "ui.food_logout", "Log out"], ["food-notice-text-label", "ui.food_notice_text", "Notice to everyone"],
    ["food-notice-fee-label", "ui.food_notice_fee", "Fee per entry"], ["food-notice-submit", "ui.food_notice_submit", "Show notice"],
    ["food-overview-title", "ui.food_overview_title", "All orders"], ["food-admin-col-paid", "ui.food_paid", "Paid"],
    ["food-admin-col-name", "ui.food_field_name", "Name"], ["food-admin-col-number", "ui.food_number_short", "No."],
    ["food-admin-col-quantity", "ui.food_quantity_short", "Qty"], ["food-admin-col-size", "ui.food_field_size", "Size"],
    ["food-admin-col-wishes", "ui.food_field_wishes", "Wishes"], ["food-admin-col-price", "ui.food_price", "Price"],
    ["food-admin-col-total", "ui.food_total", "Total"], ["food-people-title", "ui.food_people_title", "Per person"],
    ["food-phone-title", "ui.food_phone_title", "For the phone call"], ["food-reset-flyers-label", "ui.food_reset_flyers", "Also delete flyers"],
    ["food-reset", "ui.food_reset", "Reset food order"],
    ["tally-quantity-label", "ui.food_field_quantity", "Quantity"],
    ["tally-reset-entries-label", "ui.tally_reset_entries", "Tallies"], ["tally-reset-payments-label", "ui.tally_reset_payments", "Payments"], ["lan-party-settings-title", "ui.lan_party_settings_title", "LAN party"],
    ["lan-party-food-password-label", "ui.food_new_password", "New food admin password"],
    ["lan-party-food-password-save", "ui.food_password_save", "Change food admin password"],
    ["tally-title", "ui.tally_title", "Drinks & tab"], ["tally-name-label", "ui.tally_name", "Tally for"],
    ["tally-empty", "ui.tally_empty", "The food admin has not added any drinks yet."],
    ["tally-items-title", "ui.tally_items_title", "Items and prices"], ["tally-col-item", "ui.tally_item", "Item"],
    ["tally-col-price", "ui.food_price", "Price"], ["tally-col-active", "ui.tally_active", "Active"],
    ["tally-item-add", "ui.tally_item_add", "Add item"], ["tally-accounts-title", "ui.tally_accounts_title", "Accounts"],
    ["tally-col-name", "ui.food_field_name", "Name"], ["tally-col-consumed", "ui.tally_col_consumed", "Consumed"],
    ["tally-col-paid", "ui.tally_col_paid", "Paid"], ["tally-col-balance", "ui.tally_col_balance", "Open"],
    ["tally-col-payment", "ui.tally_col_payment", "Book payment"], ["tally-payments-title", "ui.tally_payments_title", "Payments"],
    ["tally-all-entries-title", "ui.tally_all_entries_title", "Latest tallies"], ["tally-export", "ui.tally_export", "Export CSV"],
    ["tally-reset-items-label", "ui.tally_reset_items", "Also delete items"], ["tally-reset", "ui.tally_reset", "Reset tally"],
    ["tally-reset-expenses-label", "ui.tally_reset_expenses", "Also delete expenses, people and the LAN fee"],
    ["tally-person-hint", "ui.tally_person_hint", "As food admin you pick a person here or type a new name."],
    ["tally-persons-title", "ui.tally_persons_title", "People without a launcher"],
    ["tally-person-cancel", "ui.food_order_cancel_edit", "Cancel editing"],
    ["tally-payment-cancel", "ui.food_order_cancel_edit", "Cancel editing"],
    ["tally-entry-cancel", "ui.food_order_cancel_edit", "Cancel editing"], ["tally-entry-submit", "ui.tally_save", "Save"],
    ["tally-entry-all-label", "ui.tally_show_all", "Show all"],
    ["expenses-title", "ui.expenses_title", "LAN expenses"], ["expenses-empty", "ui.expenses_empty", "No expenses entered yet."],
    ["expenses-col-title", "ui.expense_name", "Expense"], ["expenses-col-amount", "ui.tally_payment_amount", "Amount"],
    ["expenses-col-note", "ui.tally_csv_note", "Note"], ["expense-cancel", "ui.food_order_cancel_edit", "Cancel editing"],
    ["fee-title", "ui.fee_title", "LAN fee per person"], ["fee-participants-label", "ui.fee_participants", "Participants (planned or present)"],
    ["fee-apply", "ui.fee_apply", "Use this share"], ["fee-price-label", "ui.fee_price", "Fee per person"],
    ["fee-submit", "ui.fee_save", "Save fee"],
    ["fee-hint", "ui.fee_hint", "Once a fee is saved, everyone can tally \"LAN room rent & co\". Tallies already made keep their price."],
  ];

  function applyFoodText() {
    ensureFoodElements();
    for (const [id, key, fallback] of FOOD_STATIC_TEXT) {
      const node = document.getElementById(id);
      if (node) node.textContent = t(key, fallback);
    }
    if (el.foodFieldPrice) el.foodFieldPrice.placeholder = t("ui.food_price_placeholder", "8.50");
    if (el.foodFieldWishes) el.foodFieldWishes.placeholder = t("ui.food_wishes_placeholder", "e.g. garlic, herbs, no pineapple");
    if (el.foodNoticeText) el.foodNoticeText.placeholder = t("ui.food_notice_placeholder", "e.g. Order by 8:45 pm, pay cash at pickup");
    if (el.foodNoticeFee) el.foodNoticeFee.placeholder = t("ui.food_fee_placeholder", "2.00");
    if (el.tallyItemName) el.tallyItemName.placeholder = t("ui.tally_item_placeholder", "e.g. Cola 0.5 l");
    if (el.tallyItemPrice) el.tallyItemPrice.placeholder = t("ui.food_price_placeholder", "8.50");
    const placeholders = [
      [el.tallyPersonName, "ui.food_field_name", "Name"], [el.tallyPaymentName, "ui.food_field_name", "Name"],
      [el.tallyPaymentAmount, "ui.tally_payment_amount", "Amount"], [el.tallyPaymentNote, "ui.tally_csv_note", "Note"],
      [el.tallyEntryName, "ui.food_field_name", "Name"], [el.tallyEntryQuantity, "ui.food_field_quantity", "Quantity"],
      [el.tallyEntryPrice, "ui.tally_csv_unit_price", "Unit price"], [el.tallyEntryFilter, "ui.tally_filter", "Search by name"],
      [el.expenseTitle, "ui.expense_placeholder", "e.g. room rent, power"],
      [el.expenseAmount, "ui.tally_payment_amount", "Amount"], [el.expenseNote, "ui.tally_csv_note", "Note"],
    ];
    for (const [input, key, fallback] of placeholders) {
      if (!input) continue;
      input.placeholder = t(key, fallback);
      input.setAttribute("aria-label", t(key, fallback));
    }
    el.tallyEntryItem?.setAttribute("aria-label", t("ui.tally_item", "Item"));
    if (state.food) renderFood();
  }

  // The two game lists (available games, kids list) sit side by side; the section shows when one of them does.
  function syncGameListsSection() {
    const section = document.getElementById("game-lists-section");
    if (!section) return;
    const blocks = [...section.querySelectorAll(".game-list-block")];
    section.hidden = blocks.every((block) => block.hidden);
    if (!section.hidden && !el.settingsSearch?.value) applySettingsFilter();
  }

  // ---- global LAN party admin password (LLNG-368) ----
  function renderPartyAdminBox() {
    const box = document.getElementById("party-admin-box");
    if (!box) return;
    // Shown in every LAN party mode (behind "More"); without a connection it says what to do first.
    const role = state.party?.role;
    box.hidden = role !== "client" && role !== "server";
    const active = isPartyActive();
    // The server machine always has the rights and keeps its file settings elsewhere.
    const server = isPartyServer();
    document.getElementById("party-manage").hidden = !active || !isPartyAdmin();
    const kidsBlock = document.getElementById("kids-games");
    if (kidsBlock) kidsBlock.hidden = !active || !isPartyAdmin();
    syncGameListsSection();
    document.getElementById("party-limits").hidden = server;
    // LLNG Headless (LLNG-510): the server has no window, its settings are changed from here.
    const remote = document.getElementById("server-remote");
    if (remote) {
      const show = active && !server && Boolean(state.partyRights?.headless) && Boolean(state.partyRights?.is_manager);
      const wasHidden = remote.hidden;
      remote.hidden = !show;
      if (show && wasHidden) {
        loadServerRemote().catch(() => {});
        refreshServerUpdate().catch(() => {});
      }
    }
    document.getElementById("party-admin-state").hidden = server;
    document.getElementById("party-admin-food-note").hidden = server;
    const manager = Boolean(state.partyRights?.is_manager);
    const passwordSet = Boolean(state.partyRights?.password_set);
    document.getElementById("party-admin-login").hidden = !active || server || manager || !passwordSet;
    document.getElementById("party-admin-logout").hidden = !active || server || !manager;
    document.getElementById("party-admin-state").textContent = !active
      ? t("ui.party_admin_offline", "Connect to the LAN server first, then enter the admin password here.")
      : manager
        ? t("ui.party_admin_active", "This device has admin rights.")
        : passwordSet
          ? t("ui.party_admin_inactive", "Enter the admin password to manage the LAN party.")
          : t("ui.party_admin_unset", "The server has not set an admin password.");
  }

  // ---- kids mode (LLNG-475) ----
  function kidsAllows(gameId) {
    return !state.kids?.active || state.kids.games.has(String(gameId || "").trim().toLowerCase());
  }

  // What this device may show; decided by the server and kept in a file for offline use.
  async function loadKidsMode() {
    let mode;
    try {
      mode = (await apiGet("/kids-mode"))?.kids_mode;
    } catch (_error) {
      return false;
    }
    if (!mode) return false;
    const games = new Set((mode.games || []).map(String));
    const changed = Boolean(mode.active) !== state.kids.active || games.size !== state.kids.games.size
      || [...games].some((id) => !state.kids.games.has(id));
    state.kids = { active: Boolean(mode.active), games };
    document.body.classList.toggle("kids-mode", state.kids.active);
    const badge = document.getElementById("kids-mode-badge");
    if (badge) badge.hidden = !state.kids.active;
    return changed;
  }

  async function refreshKidsMode() {
    if (!(await loadKidsMode())) return;
    applyMinigamesText();
    renderPartyDock();
    renderPartyLobby();
    await loadCatalog();
    if (state.activeTab === "minigames") await loadMinigames();
  }

  async function loadKidsAdmin() {
    if (!isPartyActive() || !isPartyAdmin()) return;
    try {
      const result = await partyAction("kids.state");
      state.kidsAdmin.children = new Set(result.children || []);
      // Keep unsaved ticks while others change something.
      if (!state.kidsAdmin.dirty) state.kidsAdmin.games = new Set(result.games || []);
      const params = new URLSearchParams({ locale: state.locale, page_size: "0", sort: "title", order: "asc" });
      const catalog = await apiGet(`/catalog/games?${params}`);
      state.kidsAdmin.catalog = (catalog?.items || []).map((item) => [String(item.id || ""), String(item.title || item.id || "")]);
    } catch (_error) {
      return;
    }
    renderKidsGames();
    renderPartyDevices();
  }

  function renderKidsGames() {
    const list = document.getElementById("kids-games-list");
    if (!list) return;
    list.replaceChildren();
    const filter = String(document.getElementById("kids-games-search").value || "").trim().toLowerCase();
    for (const [id, title] of state.kidsAdmin.catalog) {
      if (filter && !title.toLowerCase().includes(filter)) continue;
      const item = document.createElement("li");
      const label = document.createElement("label");
      const box = document.createElement("input");
      box.type = "checkbox";
      box.checked = state.kidsAdmin.games.has(id.toLowerCase());
      box.addEventListener("change", () => {
        state.kidsAdmin.games[box.checked ? "add" : "delete"](id.toLowerCase());
        state.kidsAdmin.dirty = true;
      });
      const name = document.createElement("span");
      name.textContent = title;
      label.append(box, name);
      item.append(label);
      list.append(item);
    }
  }

  async function saveKidsGames() {
    const status = document.getElementById("kids-games-status");
    try {
      const result = await partyAction("kids.set_games", { games: [...state.kidsAdmin.games] });
      state.kidsAdmin.games = new Set(result.games || []);
      state.kidsAdmin.dirty = false;
      status.textContent = t("ui.kids_games_saved", "Kids list saved.");
    } catch (error) {
      status.textContent = partyErrorText(error);
    }
  }

  async function setPartyDeviceChild(device, child) {
    if (child && !await askConfirm(
      t("ui.kids_confirm", "Set {name} as a child? That device then shows only the games of the kids list.").replace("{name}", device.nickname),
    )) return;
    const status = document.getElementById("party-devices-status");
    try {
      const result = await partyAction("kids.set_child", { client_id: device.client_id, child });
      state.kidsAdmin.children = new Set(result.children || []);
      status.textContent = "";
    } catch (error) {
      status.textContent = partyErrorText(error);
    }
    await loadPartyDevices();
  }

  // Every place that learns the rights applies all of them: what a headless server's admin sees follows from it.
  function applyPartyRights(rights) {
    state.partyRights = {
      is_manager: Boolean(rights.is_manager),
      password_set: Boolean(rights.password_set),
      headless: Boolean(rights.headless),
    };
    // The Tools tab (network boot of a headless server) follows the admin login.
    toolsUi.load({ forceVisible: toolsForceVisible() }).catch(() => {});
    renderPartyAdminBox();
    renderPairingSection();
    renderLanServerSettingsVisibility();
    if (!el.settingsSearch?.value) applySettingsFilter();
  }

  async function refreshPartyRights() {
    if (!isPartyActive()) return;
    try {
      applyPartyRights(await partyAction("admin.state"));
    } catch (_error) {
      return;
    }
    renderPartyDock();
    renderPartyLobby();
    renderPartyChat();
    renderPartyVote();
    scheduleFilesReload();
    scheduleFoodReload();
    scheduleLobbyRefresh();
    loadPartyDevices().catch(() => {});
    loadPages().catch(() => {});
    loadTournaments().catch(() => {});
  }

  async function loadPartyDevices() {
    if (!isPartyActive() || !isPartyAdmin()) {
      state.partyDevices = [];
    } else {
      try {
        const result = await partyAction("identity.devices");
        state.partyDevices = Array.isArray(result.devices) ? result.devices : [];
      } catch (_error) {
        return;
      }
    }
    renderPartyDevices();
    await loadKidsAdmin();
  }

  function renderPartyDevices() {
    const list = document.getElementById("party-devices");
    if (!list) return;
    list.replaceChildren();
    const selfId = partySelfId();
    for (const device of state.partyDevices) {
      const item = document.createElement("li");
      item.className = "files-upload";
      const name = document.createElement("span");
      name.textContent = String(device.nickname || "");
      item.append(name);
      const status = document.createElement("span");
      status.className = "party-badge";
      status.textContent = device.blocked
        ? t("ui.party_device_blocked", "blocked")
        : device.online ? t("ui.party_device_online", "online") : t("ui.party_device_offline", "offline");
      item.append(status);
      if (device.manager) {
        const badge = document.createElement("span");
        badge.className = "party-badge";
        badge.textContent = t("ui.party_badge_admin", "Admin");
        item.append(badge);
      }
      const child = state.kidsAdmin.children.has(device.client_id);
      if (child) {
        const badge = document.createElement("span");
        badge.className = "party-badge";
        badge.textContent = t("ui.kids_badge", "Child");
        item.append(badge);
      }
      if (device.client_id !== selfId && (isPartyServer() || !device.manager)) {
        item.append(makePartyButton(
          child ? t("ui.kids_set_adult", "Set as adult") : t("ui.kids_set_child", "Set as child"),
          () => setPartyDeviceChild(device, !child),
        ));
      }
      // Admin logins cannot block each other or themselves; the server can block anyone.
      if (device.client_id !== selfId && (isPartyServer() || !device.manager)) {
        item.append(makePartyButton(
          device.blocked ? t("ui.party_device_unblock", "Unblock") : t("ui.party_device_block", "Block"),
          () => setPartyDeviceBlocked(device, !device.blocked),
        ));
      }
      list.append(item);
    }
  }

  async function setPartyDeviceBlocked(device, blocked) {
    if (blocked && !await askConfirm(
      t("ui.party_device_block_confirm", "Block {name} from the LAN party until unblocked?").replace("{name}", device.nickname),
      { danger: true },
    )) return;
    const status = document.getElementById("party-devices-status");
    try {
      await partyAction("identity.block", { client_id: device.client_id, blocked });
      status.textContent = "";
    } catch (error) {
      status.textContent = partyErrorText(error);
    }
    await loadPartyDevices();
  }

  // Where the big screen view of the server is reached (LLNG-597).
  function beamerAddressText(beamer) {
    if (beamer?.state === "failed") return t("ui.beamer_failed", "The big screen view could not start: port 28387 is in use.");
    return beamer?.url ? `${t("ui.beamer_url", "Open in the browser of the screen:")} ${beamer.url}` : "";
  }

  // The two fields of the big screen view apply at once, so that its address appears right away.
  async function saveBeamerSettings() {
    const status = document.getElementById("beamer-url");
    try {
      const { result } = await apiPost("/settings", {
        beamer_view: document.getElementById("beamer-view-checkbox").checked,
        beamer_language: document.getElementById("beamer-language").value,
      });
      if (!result?.ok) throw new Error(result?.message);
      state.settings = result.settings;
      status.textContent = beamerAddressText(result.settings.beamer);
    } catch (error) {
      status.textContent = partyErrorText(error);
    }
  }

  async function loadServerRemote() {
    const status = document.getElementById("server-remote-status");
    try {
      const { settings } = await partyAction("server.settings_get");
      document.getElementById("server-remote-nickname").value = settings.nickname || "";
      document.getElementById("server-remote-library").value = settings.linux_install_path || "";
      document.getElementById("server-remote-autosync").checked = settings.auto_start_sync !== false;
      document.getElementById("server-remote-stats").checked = settings.send_lan_statistics !== false;
      document.getElementById("server-remote-synconly").checked = settings.sync_only_mode === true;
      document.getElementById("server-remote-pause").checked = settings.pause_sync_while_playing === true;
      // An older server knows nothing of the big screen view and would refuse the whole form.
      state.serverRemoteBeamer = settings.beamer_view !== undefined;
      document.getElementById("server-remote-beamer-box").hidden = !state.serverRemoteBeamer;
      document.getElementById("server-remote-beamer").checked = settings.beamer_view === true;
      document.getElementById("server-remote-beamer-language").value = settings.beamer_language || "";
      document.getElementById("server-remote-beamer-url").textContent = beamerAddressText(settings.beamer);
      state.serverRemoteVersion = settings.version || "";
      renderServerUpdate();
      status.textContent = "";
    } catch (error) {
      status.textContent = partyErrorText(error);
    }
  }

  // Version, update and network services of a headless server (LLNG-599); asked for now and then, also with
  // the settings closed, so that the icon appears by itself.
  let serverUpdateTimer = 0;
  async function refreshServerUpdate() {
    clearTimeout(serverUpdateTimer);
    if (netbootRemote()) {
      try {
        const { update } = await partyAction("server.call", { call: "update_state" });
        state.serverUpdate = update;
      } catch (_error) {
        // The server restarts during an update; an older one does not know the call.
      }
      if (state.activeTab === "settings") {
        const netboot = await netbootApi("GET", "/netboot/state");
        state.serverServices = netboot?.result?.ok ? netboot.result.state : null;
      }
    } else if (state.serverUpdate?.progress !== "installing") {
      state.serverUpdate = null;
      state.serverServices = null;
    }
    renderServerUpdate();
    serverUpdateTimer = setTimeout(refreshServerUpdate, state.serverUpdate?.progress === "installing" || state.activeTab === "settings" ? 5000 : 60000);
  }

  function renderServerUpdate() {
    const update = netbootRemote() ? state.serverUpdate : null;
    const version = update?.version || state.serverRemoteVersion || "";
    const versionLine = document.getElementById("server-remote-version");
    versionLine.textContent = version ? t("ui.server_version", "Version of the server: {version}").replace("{version}", version) : "";
    const available = update?.available || "";
    const installing = update?.progress === "installing";
    document.getElementById("server-update-box").hidden = !available;
    const offer = t("ui.server_update_available", "New update for the server: {version}").replace("{version}", available);
    document.getElementById("server-update-text").textContent = installing
      ? t("ui.server_update_installing", "The server installs version {version} and restarts. This takes a minute or two.").replace("{version}", available)
      : offer;
    const button = document.getElementById("server-update-install");
    button.textContent = t("ui.server_update_install", "Install update on the server now");
    button.hidden = !update?.installer;
    button.disabled = installing;
    document.getElementById("server-update-hint").textContent = !update?.installer
      ? t("ui.server_update_manual", "The button needs a one-time step on the server: sudo /opt/lanlauncherng/app/tools/scripts/install-headless.sh --update-button")
      : update.progress === "failed"
        ? t("ui.server_update_failed", "The last update did not work; the server kept its version. Details: journalctl -u llng-headless-update")
        : "";
    for (const [id, base] of [["settings-nav-server", ""], ["tab-settings-btn", document.getElementById("tab-settings-label")?.textContent || ""]]) {
      const node = document.getElementById(id);
      node.classList.toggle("has-update", Boolean(available));
      node.title = available ? offer : base;
    }
    const services = document.getElementById("server-remote-services");
    services.replaceChildren();
    if (netbootRemote() && state.serverServices?.supported) services.append(window.LLNGNetboot.serviceList(state.serverServices, t));
  }

  async function installServerUpdate() {
    const question = t("ui.server_update_confirm", "Install the update on the server now? The server restarts; downloads and the party pause for a moment.");
    if (!await askConfirm(question)) return;
    try {
      const { update } = await partyAction("server.call", { call: "update_install" });
      state.serverUpdate = update;
      refreshServerUpdate().catch(() => {});
    } catch (error) {
      document.getElementById("server-update-hint").textContent = t(`ui.${error.message}`, partyErrorText(error));
    }
  }

  async function saveServerRemote() {
    const status = document.getElementById("server-remote-status");
    try {
      const saved = await partyAction("server.settings_set", {
        settings: {
          nickname: document.getElementById("server-remote-nickname").value.trim(),
          linux_install_path: document.getElementById("server-remote-library").value.trim(),
          auto_start_sync: document.getElementById("server-remote-autosync").checked,
          send_lan_statistics: document.getElementById("server-remote-stats").checked,
          sync_only_mode: document.getElementById("server-remote-synconly").checked,
          pause_sync_while_playing: document.getElementById("server-remote-pause").checked,
          ...(state.serverRemoteBeamer ? {
            beamer_view: document.getElementById("server-remote-beamer").checked,
            beamer_language: document.getElementById("server-remote-beamer-language").value,
          } : {}),
        },
      });
      document.getElementById("server-remote-beamer-url").textContent = beamerAddressText(saved.settings?.beamer);
      status.textContent = t("ui.server_remote_saved", "Server settings saved.");
    } catch (error) {
      status.textContent = partyErrorText(error);
    }
  }

  // What the server holds of the catalog; a headless server downloads nothing by itself.
  let serverGamesTimer = 0;
  async function loadServerGames() {
    clearTimeout(serverGamesTimer);
    const list = document.getElementById("server-games");
    const status = document.getElementById("server-games-status");
    if (!netbootRemote()) {
      list.replaceChildren();
      return;
    }
    try {
      const { games } = await partyAction("server.call", { call: "games" });
      list.replaceChildren(...games.map(serverGameRow));
      status.textContent = "";
      if (games.some((game) => game.active && game.progress < 100)) serverGamesTimer = setTimeout(loadServerGames, 5000);
    } catch (error) {
      status.textContent = partyErrorText(error);
    }
  }

  function serverGameRow(game) {
    const row = document.createElement("li");
    const done = game.progress >= 100 || ["installed", "ready_to_install"].includes(game.state);
    const label = document.createElement("span");
    const what = game.active && !done ? `${game.progress} %` : done
      ? t("ui.server_games_complete", "complete")
      : t("ui.server_games_missing", "not downloaded");
    label.textContent = `${game.title} – ${what}`;
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = game.active ? t("ui.server_games_stop", "Stop") : t("ui.server_games_download", "Download");
    button.addEventListener("click", async () => {
      button.disabled = true;
      try {
        await partyAction("server.call", { call: game.active ? "game_stop" : "game_download", body: { id: game.id } });
        await loadServerGames();
      } catch (error) {
        document.getElementById("server-games-status").textContent = partyErrorText(error);
        button.disabled = false;
      }
    });
    row.append(label, button);
    return row;
  }

  async function savePartyLimits() {
    const status = document.getElementById("party-limits-status");
    try {
      const result = await partyAction("files.set_settings", {
        quota_bytes: gibInputBytes(document.getElementById("party-limits-quota")),
        max_file_bytes: gibInputBytes(document.getElementById("party-limits-max")),
      });
      state.files = result.files || state.files;
      status.textContent = t("ui.files_settings_saved", "File sharing settings saved.");
      renderFiles();
      renderFilesSettings();
    } catch (error) {
      status.textContent = partyErrorText(error);
    }
  }

  async function loginPartyAdmin() {
    const input = document.getElementById("party-admin-password");
    const status = document.getElementById("party-admin-status");
    try {
      await partyAction("admin.login", { password: String(input.value || "") });
      input.value = "";
      status.textContent = "";
    } catch (error) {
      status.textContent = partyErrorText(error);
    }
    await refreshPartyRights();
  }

  async function logoutPartyAdmin() {
    const status = document.getElementById("party-admin-status");
    try {
      await partyAction("admin.logout");
      status.textContent = "";
    } catch (error) {
      status.textContent = partyErrorText(error);
    }
    await refreshPartyRights();
  }

  async function saveGlobalAdminPassword(password) {
    const input = document.getElementById("lan-party-admin-password");
    const status = document.getElementById("lan-party-admin-status");
    try {
      await partyAction("admin.set_password", { password });
      input.value = "";
      status.textContent = password
        ? t("ui.party_admin_password_saved", "Admin password set. All admins must log in again.")
        : t("ui.party_admin_password_removed", "Admin password removed. Clients no longer have admin rights.");
    } catch (error) {
      status.textContent = partyErrorText(error);
    }
  }

  function bindPartyAdminEvents() {
    onPartyEvent("admin.changed", () => refreshPartyRights().catch(() => {}));
    onPartyEvent("party.resync", () => refreshPartyRights().catch(() => {}));
    for (const type of ["identity.blocked", "identity.revoked", "identity.updated", "presence.joined", "presence.left"]) {
      onPartyEvent(type, () => {
        scheduleLobbyRefresh();
        if (state.activeTab === "settings") loadPartyDevices().catch(() => {});
      });
    }
    onPartyEvent("kids.changed", () => { if (state.activeTab === "settings") loadKidsAdmin().catch(() => {}); });
    // Published by the own core once the server's answer is stored.
    for (const type of ["server.catalog_changed", "party.resync"]) onPartyEvent(type, () => refreshLanServerAssets().catch(() => {}));
    onPartyEvent("kids.local_changed", () => refreshKidsMode().catch(() => {}));
    onPartyEvent("party.resync", () => refreshKidsMode().catch(() => {}));
    document.getElementById("kids-games-save")?.addEventListener("click", saveKidsGames);
    document.getElementById("kids-games-search")?.addEventListener("input", renderKidsGames);
    document.getElementById("party-limits-save")?.addEventListener("click", savePartyLimits);
    document.getElementById("server-remote-save")?.addEventListener("click", saveServerRemote);
    document.getElementById("server-update-install")?.addEventListener("click", installServerUpdate);
    refreshServerUpdate().catch(() => {});
    document.getElementById("server-games-refresh")?.addEventListener("click", loadServerGames);
    document.getElementById("party-admin-submit")?.addEventListener("click", loginPartyAdmin);
    document.getElementById("party-admin-password")?.addEventListener("keydown", (event) => {
      if (event.key !== "Enter") return;
      event.preventDefault();
      loginPartyAdmin();
    });
    document.getElementById("party-admin-logout")?.addEventListener("click", logoutPartyAdmin);
    document.getElementById("lan-party-admin-save")?.addEventListener("click", () => {
      const password = String(document.getElementById("lan-party-admin-password").value || "");
      // An empty field must not silently remove the password; there is a button for that.
      if (password) saveGlobalAdminPassword(password);
    });
    document.getElementById("lan-party-admin-remove")?.addEventListener("click", () => saveGlobalAdminPassword(""));
  }

  // ---- seat plan (LLNG-349) ----
  const SEATS_STATIC_TEXT = [
    ["tab-seats-label", "ui.seats_tab", "Seats"], ["seats-edit-label", "ui.seats_edit", "Draw the plan"],
    ["seats-person-label", "ui.seats_person", "Seat a player"], ["seats-columns-label", "ui.seats_columns", "Columns"], ["seats-rows-label", "ui.seats_rows", "Rows"],
  ];

  function applySeatsText() {
    applyStaticTextList(SEATS_STATIC_TEXT);
    renderSeats();
  }

  async function loadSeats() {
    if (!isPartyActive()) return;
    try {
      state.seats = await partyAction("seats.state");
    } catch (error) {
      document.getElementById("seats-status").textContent = partyErrorText(error);
      return;
    }
    renderSeats();
  }

  async function runSeatsAction(type, payload) {
    const status = document.getElementById("seats-status");
    try {
      await partyAction(type, payload);
      status.textContent = "";
    } catch (error) {
      status.textContent = partyErrorText(error);
    }
    await loadSeats();
  }

  // The plan after drawing: new size, one cell added or removed, nothing outside.
  function seatLayout(data, columns, rows, toggled) {
    const cells = new Map(data.seats.map((seat) => [`${seat.x},${seat.y}`, [seat.x, seat.y]]));
    if (toggled) {
      const key = `${toggled[0]},${toggled[1]}`;
      if (!cells.delete(key)) cells.set(key, toggled);
    }
    return { columns, rows, seats: [...cells.values()].filter(([x, y]) => x < columns && y < rows) };
  }

  function seatsEditing() {
    return Boolean(state.seats?.can_manage && document.getElementById("seats-edit").checked);
  }

  function renderSeatDetail(data, editing) {
    const box = document.getElementById("seats-detail");
    const seat = data.seats.find((item) => `${item.x},${item.y}` === state.seatsSelected);
    box.replaceChildren();
    if (editing || !seat?.client_id) return;
    const mine = seat.client_id === data.client_id;
    box.append(textElement("span", [seat.nickname, seat.address,
      seat.online ? t("ui.seats_online", "online") : t("ui.seats_offline", "offline")].filter(Boolean).join(" · ")));
    if (!mine && seat.online) {
      box.append(makePartyButton(t("ui.seats_test", "Test connection"), () => {
        setActiveTab("diag");
        startDiagTest(seat.client_id, "");
      }));
    }
    if (mine || data.can_manage) {
      box.append(makePartyButton(mine ? t("ui.seats_leave", "Leave seat") : t("ui.seats_free", "Free seat"),
        () => runSeatsAction("seats.release", { x: seat.x, y: seat.y })));
    }
  }

  function renderSeats() {
    const grid = document.getElementById("seats-grid");
    const data = state.seats;
    if (!grid || !data) return;
    document.getElementById("seats-manage").hidden = !data.can_manage;
    const editing = seatsEditing();
    // An admin can pick a player and click a seat to seat them there (LLNG-515).
    const person = document.getElementById("seats-person");
    if (person) {
      const wanted = person.value;
      const options = [["", t("ui.seats_person_me", "Myself")], ...(data.people || []).map((item) => [item.client_id, item.nickname])];
      person.replaceChildren(...options.map(([value, label]) => {
        const option = document.createElement("option");
        option.value = value;
        option.textContent = label;
        return option;
      }));
      person.value = options.some(([value]) => value === wanted) ? wanted : "";
      person.disabled = editing;
    }
    const seating = () => (data.can_manage && !editing ? document.getElementById("seats-person")?.value || "" : "");
    for (const [id, value] of [["seats-columns", data.columns], ["seats-rows", data.rows]]) {
      const input = document.getElementById(id);
      input.disabled = !editing;
      if (document.activeElement !== input) input.value = String(value);
    }
    document.getElementById("seats-hint").textContent = editing
      ? t("ui.seats_hint_edit", "Click a field to add or remove a seat.")
      : data.seats.length
        ? t("ui.seats_hint", "Click a free seat to sit there. Click a taken one for details.")
        : t("ui.seats_empty", "No seat plan yet. An admin draws it here.");
    grid.style.gridTemplateColumns = `repeat(${data.columns}, 7.5rem)`;
    const bySpot = new Map(data.seats.map((seat, index) => [`${seat.x},${seat.y}`, { ...seat, number: index + 1 }]));
    const cells = [];
    for (let y = 0; y < data.rows; y += 1) {
      for (let x = 0; x < data.columns; x += 1) {
        const key = `${x},${y}`;
        const seat = bySpot.get(key);
        if (!seat && !editing) {
          cells.push(textElement("span", ""));
          continue;
        }
        const button = document.createElement("button");
        button.type = "button";
        button.className = ["seat", seat ? "" : "seat-none", seat?.client_id ? "seat-taken" : "",
          seat?.client_id === data.client_id ? "seat-mine" : "", seat?.client_id && !seat.online ? "seat-offline" : "",
          key === state.seatsSelected ? "seat-selected" : ""].filter(Boolean).join(" ");
        if (!seat) button.append(textElement("span", "+"));
        else if (!seat.client_id) button.append(textElement("strong", String(seat.number)), textElement("small", t("ui.seats_vacant", "free")));
        else {
          button.append(textElement("strong", `${seat.number} · ${seat.nickname}`), textElement("small", seat.address || "–"),
            textElement("small", seat.online ? t("ui.seats_online", "online") : t("ui.seats_offline", "offline")));
        }
        button.addEventListener("click", () => {
          if (seatsEditing()) runSeatsAction("seats.layout", seatLayout(state.seats, state.seats.columns, state.seats.rows, [x, y]));
          else if (seat && seating()) runSeatsAction("seats.assign", { x, y, client_id: seating() });
          else if (!seat.client_id) runSeatsAction("seats.claim", { x, y });
          else {
            state.seatsSelected = key;
            renderSeats();
          }
        });
        cells.push(button);
      }
    }
    grid.replaceChildren(...cells);
    renderSeatDetail(data, editing);
  }

  function bindSeatsEvents() {
    const refresh = () => { if (state.activeTab === "seats") loadSeats().catch(() => {}); };
    for (const type of ["seats.changed", "presence.joined", "presence.left", "identity.updated", "party.resync"]) onPartyEvent(type, refresh);
    document.getElementById("seats-edit")?.addEventListener("change", renderSeats);
    for (const id of ["seats-columns", "seats-rows"]) {
      document.getElementById(id)?.addEventListener("change", () => {
        const size = (name) => Math.min(20, Math.max(1, Math.round(Number(document.getElementById(name).value)) || 1));
        runSeatsAction("seats.layout", seatLayout(state.seats, size("seats-columns"), size("seats-rows")));
      });
    }
  }

  // ---- schedule (LLNG-425 .. LLNG-428) ----
  // Calendar maths without any DOM access, so the tests run it on its own.
  // schedule-maths-begin
  const SCHEDULE_SOON_MS = 30 * 60000;

  // Round to the grid, which starts at the plan's own start (same rule as the server).
  function scheduleSnap(ms, settings) {
    const step = settings.grid_minutes * 60000;
    return settings.start_ms + Math.floor((ms - settings.start_ms + step / 2) / step) * step;
  }

  // One column per local calendar day, clipped to the plan.
  function scheduleDays(settings) {
    const days = [];
    let from = settings.start_ms;
    while (from < settings.end_ms && days.length < 9) {
      const midnight = new Date(from);
      midnight.setHours(24, 0, 0, 0);
      const to = Math.min(midnight.getTime(), settings.end_ms);
      days.push({ from, to });
      from = to;
    }
    return days;
  }

  // The parts of an entry that fall into each day column (an entry may cross midnight).
  function scheduleSegments(entry, days) {
    const segments = [];
    days.forEach((day, index) => {
      const from = Math.max(entry.start_ms, day.from);
      const to = Math.min(entry.end_ms, day.to);
      if (from < to) segments.push({ day: index, from, to });
    });
    return segments;
  }

  // Overlapping entries share the width: each gets a lane inside its group of overlaps.
  function scheduleLanes(entries) {
    const sorted = [...entries].sort((a, b) => a.start_ms - b.start_ms || a.end_ms - b.end_ms || (a.id < b.id ? -1 : 1));
    const result = new Map();
    let group = [];
    let laneEnds = [];
    let groupEnd = -Infinity;
    const flush = () => {
      for (const item of group) result.set(item.id, { lane: item.lane, lanes: laneEnds.length });
      group = [];
      laneEnds = [];
      groupEnd = -Infinity;
    };
    for (const entry of sorted) {
      if (group.length && entry.start_ms >= groupEnd) flush();
      let lane = laneEnds.findIndex((end) => end <= entry.start_ms);
      if (lane < 0) {
        lane = laneEnds.length;
        laneEnds.push(0);
      }
      laneEnds[lane] = entry.end_ms;
      group.push({ id: entry.id, lane });
      groupEnd = Math.max(groupEnd, entry.end_ms);
    }
    flush();
    return result;
  }

  // Dragging an entry: same length, start on the grid, never outside the plan.
  function scheduleMoved(entry, delta, settings) {
    const length = entry.end_ms - entry.start_ms;
    const start = scheduleSnap(entry.start_ms + delta, settings);
    const clamped = Math.max(settings.start_ms, Math.min(start, settings.end_ms - length));
    return { start_ms: clamped, end_ms: clamped + length };
  }

  // Dragging the lower edge: at least one grid step long, never past the plan's end.
  function scheduleResized(entry, newEnd, settings) {
    const step = settings.grid_minutes * 60000;
    const end = Math.max(entry.start_ms + step, Math.min(scheduleSnap(newEnd, settings), settings.end_ms));
    return { start_ms: entry.start_ms, end_ms: end };
  }

  // Games that are in the plan right now ("now") or start within half an hour ("soon").
  function scheduleMarks(entries, now) {
    const marks = new Map();
    for (const entry of entries) {
      if (entry.kind !== "game" || !entry.game_id) continue;
      if (entry.start_ms <= now && now < entry.end_ms) marks.set(entry.game_id, "now");
      else if (entry.start_ms > now && entry.start_ms - now <= SCHEDULE_SOON_MS && marks.get(entry.game_id) !== "now") {
        marks.set(entry.game_id, "soon");
      }
    }
    return marks;
  }

  // Value of a datetime-local input (local time) and back.
  function scheduleInputValue(ms) {
    const date = new Date(ms);
    const two = (value) => String(value).padStart(2, "0");
    return `${date.getFullYear()}-${two(date.getMonth() + 1)}-${two(date.getDate())}T${two(date.getHours())}:${two(date.getMinutes())}`;
  }

  function scheduleInputMs(value) {
    const ms = new Date(value).getTime();
    return Number.isFinite(ms) ? ms : null;
  }
  // schedule-maths-end

  const SCHEDULE_KINDS = ["game", "break", "food", "ceremony", "other"];
  const SCHEDULE_GRIDS = [120, 60, 30, 15];
  const SCHEDULE_REMINDS = [0, 5, 10, 15, 30];
  const SCHEDULE_COLORS = [
    ["", "default"], ["#e5484d", "red"], ["#f5a524", "orange"], ["#3fb950", "green"],
    ["#2f81f7", "blue"], ["#a371f7", "purple"], ["#db61a2", "pink"],
  ];
  const SCHEDULE_STATIC_TEXT = [
    ["tab-schedule-label", "ui.schedule_tab", "Schedule"], ["schedule-start-label", "ui.schedule_start", "Start"],
    ["schedule-end-label", "ui.schedule_end", "End"], ["schedule-grid-label", "ui.schedule_grid", "Grid"],
    ["schedule-remind-label", "ui.schedule_remind", "Reminder"],
    ["schedule-auto-ready-label", "ui.schedule_auto_ready", "Ready check at the start of a game"],
    ["schedule-add", "ui.schedule_add", "New entry"], ["schedule-shift-label", "ui.schedule_shift_label", "Plan is late:"],
    ["schedule-export", "ui.schedule_export", "Export (.ics)"], ["schedule-print-btn", "ui.schedule_print", "Print"],
    ["schedule-field-kind-label", "ui.schedule_field_kind", "Type"], ["schedule-field-game-label", "ui.schedule_field_game", "Game"],
    ["schedule-field-title-label", "ui.schedule_field_title", "Title"], ["schedule-field-start-label", "ui.schedule_start", "Start"],
    ["schedule-field-end-label", "ui.schedule_end", "End"], ["schedule-field-tournament-label", "ui.schedule_field_tournament", "Tournament"],
    ["schedule-field-color-label", "ui.schedule_field_color", "Color"], ["schedule-field-note-label", "ui.schedule_field_note", "Note"],
    ["schedule-save", "ui.schedule_save", "Save"], ["schedule-delete", "ui.schedule_delete", "Delete"],
    ["schedule-cancel", "ui.schedule_cancel", "Cancel"],
  ];
  let scheduleInstallTimer = 0;

  function scheduleNode(id) {
    return document.getElementById(id);
  }

  // The server's clock, so a client with a wrong clock still shows the right "now".
  function scheduleNow() {
    return Date.now() + state.scheduleOffset;
  }

  function scheduleCanManage() {
    return Boolean(state.schedule?.can_manage);
  }

  function schedulePxPerMinute(settings) {
    return Math.max(1.2, 26 / settings.grid_minutes);
  }

  function scheduleTime(ms) {
    return new Date(ms).toLocaleTimeString(state.locale, { hour: "2-digit", minute: "2-digit" });
  }

  function scheduleDayLabel(ms) {
    return new Date(ms).toLocaleDateString(state.locale, { weekday: "short", day: "numeric", month: "numeric" });
  }

  function scheduleKindLabel(kind) {
    return t(`ui.schedule_kind_${kind}`, kind);
  }

  function scheduleGameMark(gameId) {
    return state.scheduleMarks.get(String(gameId || "")) || "";
  }

  function scheduleStatus(text) {
    const node = scheduleNode("schedule-status");
    if (node) node.textContent = text;
  }

  function applyScheduleText() {
    applyStaticTextList(SCHEDULE_STATIC_TEXT);
    const grid = scheduleNode("schedule-grid");
    const remind = scheduleNode("schedule-remind");
    if (grid) {
      grid.replaceChildren(...SCHEDULE_GRIDS.map((minutes) => {
        const option = textElement("option", t(`ui.schedule_grid_${minutes}`, `${minutes} min`));
        option.value = String(minutes);
        return option;
      }));
    }
    if (remind) {
      remind.replaceChildren(...SCHEDULE_REMINDS.map((minutes) => {
        const option = textElement("option", minutes
          ? t("ui.schedule_remind_minutes", "{minutes} min before").replace("{minutes}", String(minutes))
          : t("ui.schedule_remind_off", "No reminder"));
        option.value = String(minutes);
        return option;
      }));
    }
    for (const button of document.querySelectorAll?.("[data-minutes]") || []) {
      const minutes = Number(button.dataset.minutes);
      button.textContent = (minutes > 0
        ? t("ui.schedule_shift_later", "Delay by {minutes} min")
        : t("ui.schedule_shift_earlier", "Earlier by {minutes} min")).replace("{minutes}", String(Math.abs(minutes)));
    }
    renderSchedule();
  }

  async function loadSchedule() {
    if (!isPartyActive()) return;
    let data;
    try {
      data = await partyAction("schedule.state");
    } catch (error) {
      scheduleStatus(partyErrorText(error));
      return;
    }
    state.scheduleOffset = Number(data.now_ms) - Date.now();
    state.schedule = data;
    if (state.scheduleEdit && state.scheduleEdit.id && !data.entries.some((entry) => entry.id === state.scheduleEdit.id)) {
      closeScheduleEditor();
    }
    renderSchedule();
    refreshScheduleDerived();
    refreshScheduleInstall().catch(() => {});
  }

  // What the rest of the app shows about the plan: the tab badge and the marks in the game list.
  function refreshScheduleDerived() {
    const entries = state.schedule?.entries || [];
    const now = scheduleNow();
    const marks = scheduleMarks(entries, now);
    const badge = scheduleNode("tab-schedule-badge");
    if (badge) {
      const running = entries.some((entry) => entry.start_ms <= now && now < entry.end_ms);
      badge.hidden = !running;
      badge.textContent = running ? t("ui.schedule_badge_now", "now") : "";
      // Collapsed menu shows only a dot; the tooltip carries the word.
      badge.title = running ? t("ui.schedule_badge_now", "now") : "";
    }
    const signature = [...marks].map(([id, mark]) => `${id}:${mark}`).sort().join("|");
    if (signature === state.scheduleMarkSignature) return;
    state.scheduleMarkSignature = signature;
    state.scheduleMarks = marks;
    renderGameList(catalogItemsForRender());
  }

  // Tells the server which planned games this device has, and learns the same for itself.
  async function refreshScheduleInstall() {
    const ids = [...new Set((state.schedule?.entries || []).filter((entry) => entry.game_id).map((entry) => entry.game_id))].slice(0, 100);
    const next = ids.length ? (await partyAction("local.schedule_install", { game_ids: ids })).states || {} : {};
    if (JSON.stringify(next) === JSON.stringify(state.scheduleInstall)) return;
    state.scheduleInstall = next;
    renderSchedule();
  }

  function clearSchedule() {
    const hadMarks = state.scheduleMarks.size > 0;
    state.schedule = null;
    state.scheduleInstall = {};
    state.scheduleMarks = new Map();
    state.scheduleMarkSignature = "";
    state.scheduleSelected = "";
    closeScheduleEditor();
    if (hadMarks) renderGameList(catalogItemsForRender());
  }

  function scheduleTick() {
    if (!state.schedule) return Promise.resolve();
    refreshScheduleDerived();
    if (state.activeTab === "schedule") renderSchedule();
    return refreshScheduleInstall().catch(() => {});
  }

  async function runScheduleAction(type, payload) {
    try {
      await partyAction(type, payload);
      scheduleStatus("");
      return true;
    } catch (error) {
      scheduleStatus(partyErrorText(error));
      return false;
    } finally {
      await loadSchedule();
    }
  }

  function scheduleEntryById(id) {
    return (state.schedule?.entries || []).find((entry) => entry.id === id) || null;
  }

  function scheduleGames() {
    return (Array.isArray(state.catalogItems) ? state.catalogItems : [])
      .map((item) => ({ game_id: String(item.id || ""), title: String(item.title || item.id || "") }))
      .filter((item) => item.game_id)
      .sort((a, b) => a.title.localeCompare(b.title, state.locale));
  }

  // ---- rendering ----
  function renderSchedule() {
    const calendar = scheduleNode("schedule-calendar");
    const data = state.schedule;
    if (!calendar || !data) return;
    const manage = Boolean(data.can_manage);
    scheduleNode("schedule-manage").hidden = !manage;
    // Export and print are admin tools (server machine or admin login).
    scheduleNode("schedule-share").hidden = !manage;
    const settings = data.settings;
    const fields = [
      ["schedule-start", scheduleInputValue(settings.start_ms)], ["schedule-end", scheduleInputValue(settings.end_ms)],
      ["schedule-grid", String(settings.grid_minutes)], ["schedule-remind", String(settings.remind_minutes)],
    ];
    for (const [id, value] of fields) {
      const input = scheduleNode(id);
      if (input && document.activeElement !== input) input.value = value;
    }
    const autoReady = scheduleNode("schedule-auto-ready");
    if (autoReady) autoReady.checked = Boolean(settings.auto_ready);
    scheduleNode("schedule-hint").textContent = manage
      ? t("ui.schedule_hint_edit", "Drag an entry to move it, drag its lower edge to change the length, click an empty slot to add one.")
      : data.entries.length
        ? t("ui.schedule_hint", "The plan for this party. Click an entry for details.")
        : t("ui.schedule_empty", "No plan yet. An admin builds it here.");
    renderScheduleNow(data);
    renderScheduleCalendar(calendar, data);
  }

  function scheduleInstallBadge(entry, data) {
    const own = state.scheduleInstall[entry.game_id];
    const parts = [];
    if (own === "missing") parts.push(t("ui.schedule_install_missing", "Not installed on this device"));
    else if (own === "update") parts.push(t("ui.schedule_install_update", "Update available"));
    const counts = data.can_manage ? data.install?.[entry.game_id] : null;
    if (counts && counts.total) {
      parts.push(t("ui.schedule_installed_count", "{installed}/{total} ready")
        .replace("{installed}", String(counts.installed)).replace("{total}", String(counts.total)));
    }
    return parts;
  }

  function scheduleEntryElement(entry, segment, day, lane, data, ppm, now) {
    const editable = Boolean(data.can_manage);
    const node = document.createElement("div");
    node.className = ["schedule-entry", `schedule-kind-${entry.kind}`,
      entry.start_ms <= now && now < entry.end_ms ? "is-now" : "", editable ? "is-editable" : "",
      state.scheduleSelected === entry.id ? "is-selected" : ""].filter(Boolean).join(" ");
    node.dataset.id = entry.id;
    node.tabIndex = 0;
    node.setAttribute("role", "button");
    node.style.top = `${(segment.from - day.from) / 60000 * ppm}px`;
    node.style.height = `${Math.max(14, (segment.to - segment.from) / 60000 * ppm - 2)}px`;
    node.style.left = `calc(${lane.lane / lane.lanes * 100}% + 2px)`;
    node.style.width = `calc(${100 / lane.lanes}% - 4px)`;
    if (entry.color) node.style.setProperty("--entry-color", entry.color);
    const notes = entry.game_id ? scheduleInstallBadge(entry, data) : [];
    node.setAttribute("aria-label", [entry.title, `${scheduleTime(entry.start_ms)}–${scheduleTime(entry.end_ms)}`, ...notes].join(", "));
    node.append(textElement("strong", entry.title), textElement("small", `${scheduleTime(entry.start_ms)}–${scheduleTime(entry.end_ms)}`));
    if (notes.length) node.append(textElement("small", notes.join(" · "), "schedule-entry-note"));
    if (editable && segment.to === entry.end_ms) node.append(textElement("span", "", "schedule-resize"));
    return node;
  }

  function renderScheduleCalendar(calendar, data) {
    const settings = data.settings;
    const ppm = schedulePxPerMinute(settings);
    state.schedulePpm = ppm;
    const drag = state.scheduleDrag;
    const entries = data.entries.map((entry) => (drag && drag.id === entry.id ? { ...entry, start_ms: drag.start_ms, end_ms: drag.end_ms } : entry));
    const lanes = scheduleLanes(entries);
    const days = scheduleDays(settings);
    const now = scheduleNow();
    const step = settings.grid_minutes * 60000;
    const columns = days.map((day, index) => {
      const body = document.createElement("div");
      body.className = "schedule-day-body";
      body.dataset.from = String(day.from);
      body.dataset.to = String(day.to);
      body.style.height = `${(day.to - day.from) / 60000 * ppm}px`;
      const first = settings.start_ms + Math.ceil((day.from - settings.start_ms) / step) * step;
      for (let at = first; at < day.to; at += step) {
        const line = document.createElement("div");
        line.className = "schedule-line";
        line.dataset.label = scheduleTime(at);
        line.style.top = `${(at - day.from) / 60000 * ppm}px`;
        body.append(line);
      }
      for (const entry of entries) {
        const segment = scheduleSegments(entry, [day])[0];
        if (!segment) continue;
        body.append(scheduleEntryElement(entry, { ...segment, day: index }, day, lanes.get(entry.id), data, ppm, now));
      }
      if (now >= day.from && now < day.to) {
        const marker = document.createElement("div");
        marker.className = "schedule-now-line";
        marker.style.top = `${(now - day.from) / 60000 * ppm}px`;
        body.append(marker);
      }
      const column = document.createElement("div");
      column.className = "schedule-day";
      column.append(textElement("div", scheduleDayLabel(day.from), "schedule-day-head"), body);
      return column;
    });
    calendar.replaceChildren(...columns);
  }

  // The lobby member who already plays this game (the one to join), if any.
  function scheduleHostFor(gameId) {
    const selfId = partySelfId();
    return state.partyChat.lobby.find((member) => member.online && member.client_id !== selfId
      && member.activity && member.activity.game_id === gameId && !member.activity.minigame) || null;
  }

  function openScheduleGame(gameId) {
    setActiveTab("home");
    loadGameDetail(gameId).catch(() => {});
  }

  async function startScheduleGame(entry, button) {
    if (button) button.disabled = true;
    try {
      const payload = await apiGet(`/catalog/games/${encodeURIComponent(entry.game_id)}/start?locale=${encodeURIComponent(state.locale)}`);
      scheduleStatus(payload?.result?.ok
        ? t("ui.schedule_started_ok", "{title} started.").replace("{title}", entry.title)
        : t("ui.schedule_start_failed", "The game could not be started."));
    } catch (_error) {
      scheduleStatus(t("ui.schedule_start_failed", "The game could not be started."));
    } finally {
      if (button) button.disabled = false;
    }
  }

  // Buttons of one entry: join a running game, start it, or fetch it first.
  function scheduleActions(entry) {
    const actions = [];
    if (entry.kind === "game" && entry.game_id) {
      const install = state.scheduleInstall[entry.game_id];
      const host = scheduleHostFor(entry.game_id);
      if (install === "missing" || install === "update") {
        actions.push(makePartyButton(install === "missing"
          ? t("ui.schedule_install_missing", "Not installed on this device") + " – " + t("ui.schedule_open_game", "Open game page")
          : t("ui.schedule_install_update", "Update available") + " – " + t("ui.schedule_open_game", "Open game page"),
        () => openScheduleGame(entry.game_id)));
      } else if (host) {
        const button = makePartyButton(t("ui.schedule_join", "Play too ({nickname})").replace("{nickname}", String(host.nickname || "")), () => {
          joinPartyMember(host, host.activity, button);
        });
        actions.push(button);
      } else {
        const button = makePartyButton(t("ui.schedule_start_game", "Start game"), () => startScheduleGame(entry, button));
        actions.push(button);
      }
      if (install !== "missing" && install !== "update") {
        actions.push(makePartyButton(t("ui.schedule_open_game", "Open game page"), () => openScheduleGame(entry.game_id)));
      }
    }
    if (entry.kind === "game" && MINIGAME_CHOICES.some(([key]) => key === entry.minigame)) {
      actions.push(makePartyButton(t("ui.schedule_open_minigame", "Open minigame"), () => openMinigame(entry.minigame)));
    }
    if (entry.tournament_id) {
      actions.push(makePartyButton(t("ui.schedule_open_tournament", "Open tournament"), () => {
        state.tournamentId = entry.tournament_id;
        setActiveTab("tournament");
      }));
    }
    return actions;
  }

  function scheduleCard(entry, label, data) {
    const card = document.createElement("div");
    card.className = `schedule-card schedule-kind-${entry.kind}`;
    if (entry.color) card.style.setProperty("--entry-color", entry.color);
    card.append(textElement("span", label, "party-badge"), textElement("strong", entry.title),
      textElement("small", `${scheduleDayLabel(entry.start_ms)} ${scheduleTime(entry.start_ms)}–${scheduleTime(entry.end_ms)}`));
    if (entry.note) card.append(textElement("p", entry.note, "schedule-card-note"));
    const notes = entry.game_id ? scheduleInstallBadge(entry, data) : [];
    if (notes.length) card.append(textElement("small", notes.join(" · ")));
    const actions = scheduleActions(entry);
    if (actions.length) card.append(textElement("div", "", "party-toolbar"));
    if (actions.length) card.lastChild.append(...actions);
    return card;
  }

  // "Now", "Next" and the entry that was clicked: with the buttons to take part.
  function renderScheduleNow(data) {
    const box = scheduleNode("schedule-now");
    if (!box) return;
    const cards = [];
    const shown = new Set();
    const add = (id, label) => {
      const entry = scheduleEntryById(id);
      if (!entry || shown.has(id)) return;
      shown.add(id);
      cards.push(scheduleCard(entry, label, data));
    };
    const now = scheduleNow();
    const current = data.entries.filter((entry) => entry.start_ms <= now && now < entry.end_ms);
    const next = data.entries.find((entry) => entry.start_ms > now);
    for (const entry of current) add(entry.id, t("ui.schedule_now", "Now"));
    if (next) add(next.id, t("ui.schedule_next", "Next"));
    if (state.scheduleSelected) add(state.scheduleSelected, t("ui.schedule_selected", "Selected"));
    if (!cards.length && data.entries.length) cards.push(textElement("p", t("ui.schedule_nothing_now", "Nothing planned right now."), "settings-hint"));
    box.replaceChildren(...cards);
  }

  // ---- editor ----
  function closeScheduleEditor() {
    state.scheduleEdit = null;
    const form = scheduleNode("schedule-editor");
    if (form) form.hidden = true;
  }

  function fillScheduleSelect(select, options, value) {
    select.replaceChildren(...options.map(([optionValue, text]) => {
      const option = textElement("option", text);
      option.value = optionValue;
      return option;
    }));
    select.value = value;
  }

  // Minigames and library games in one list; "minigame:" cannot clash, game ids hold no colon.
  function fillScheduleGameSelect(select, games, values) {
    const minigames = MINIGAME_CHOICES.map(([key]) => [`minigame:${key}`, minigameLabel(key)]);
    const value = values.minigame ? `minigame:${values.minigame}` : values.game_id || "";
    if (values.minigame && !minigames.some(([option]) => option === value)) minigames.push([value, values.title]);
    select.replaceChildren(
      selectOption("", t("ui.schedule_no_game", "No game (free entry)")),
      selectGroup(t("ui.minigames_tab", "Minigames"), minigames),
      selectGroup(t("ui.schedule_library_games", "Games"), games.map((game) => [game.game_id, game.title])),
    );
    select.value = value;
  }

  function openScheduleEditor(entryId, preset) {
    const data = state.schedule;
    if (!data?.can_manage) return;
    const entry = entryId ? scheduleEntryById(entryId) : null;
    const values = entry || { kind: "game", game_id: "", title: "", note: "", color: "", tournament_id: "", ...preset };
    state.scheduleEdit = { id: entry ? entry.id : "" };
    scheduleNode("schedule-editor-title").textContent = entry
      ? t("ui.schedule_edit_title", "Edit entry")
      : t("ui.schedule_new_title", "New entry");
    fillScheduleSelect(scheduleNode("schedule-field-kind"), SCHEDULE_KINDS.map((kind) => [kind, scheduleKindLabel(kind)]), values.kind);
    const games = scheduleGames();
    if (values.game_id && !games.some((game) => game.game_id === values.game_id)) games.push({ game_id: values.game_id, title: values.title });
    // The game is optional: "no game" leaves out start, join, install and ready check and the list highlight.
    fillScheduleGameSelect(scheduleNode("schedule-field-game"), games, values);
    fillScheduleSelect(scheduleNode("schedule-field-tournament"),
      [["", t("ui.schedule_no_tournament", "No tournament")], ...state.tournaments.map((item) => [String(item.id), String(item.title || item.id)])],
      values.tournament_id);
    fillScheduleSelect(scheduleNode("schedule-field-color"),
      SCHEDULE_COLORS.map(([hex, name]) => [hex, t(`ui.schedule_color_${name}`, name)]), values.color);
    scheduleNode("schedule-field-title").value = values.title;
    scheduleNode("schedule-field-note").value = values.note;
    scheduleNode("schedule-field-start").value = scheduleInputValue(values.start_ms);
    scheduleNode("schedule-field-end").value = scheduleInputValue(values.end_ms);
    scheduleNode("schedule-delete").hidden = !entry;
    syncScheduleEditorKind();
    const form = scheduleNode("schedule-editor");
    form.hidden = false;
    form.scrollIntoView?.({ block: "nearest" });
    scheduleNode("schedule-field-title").focus?.();
    loadTournaments().then(() => {
      // The list may have arrived after the form opened.
      const select = scheduleNode("schedule-field-tournament");
      if (!state.scheduleEdit || !select || select.children.length > 1) return;
      fillScheduleSelect(select, [["", t("ui.schedule_no_tournament", "No tournament")],
        ...state.tournaments.map((item) => [String(item.id), String(item.title || item.id)])], values.tournament_id);
    }).catch(() => {});
  }

  function syncScheduleEditorKind() {
    const isGame = scheduleNode("schedule-field-kind").value === "game";
    scheduleNode("schedule-field-game-row").hidden = !isGame;
  }

  async function submitScheduleEditor(event) {
    event.preventDefault();
    const kind = scheduleNode("schedule-field-kind").value;
    const start = scheduleInputMs(scheduleNode("schedule-field-start").value);
    const end = scheduleInputMs(scheduleNode("schedule-field-end").value);
    if (start === null || end === null || end <= start) {
      scheduleStatus(partyErrorText("party_schedule_invalid"));
      return;
    }
    const payload = {
      kind, start_ms: start, end_ms: end, title: scheduleNode("schedule-field-title").value.trim(),
      note: scheduleNode("schedule-field-note").value, color: scheduleNode("schedule-field-color").value,
      tournament_id: scheduleNode("schedule-field-tournament").value,
    };
    if (kind === "game") {
      const select = scheduleNode("schedule-field-game");
      const minigame = select.value.startsWith("minigame:") ? select.value.slice("minigame:".length) : "";
      payload.minigame = minigame;
      payload.game_id = minigame ? "" : select.value;
      // Left empty, the entry carries the game's own title; without a game the title is required.
      if (!payload.title && minigame) payload.title = minigameLabel(minigame);
      if (!payload.title && payload.game_id) payload.title = scheduleGames().find((game) => game.game_id === payload.game_id)?.title || payload.game_id;
    }
    const id = state.scheduleEdit?.id;
    if (await runScheduleAction(id ? "schedule.update" : "schedule.add", id ? { id, ...payload } : payload)) closeScheduleEditor();
  }

  async function deleteScheduleEntry() {
    const id = state.scheduleEdit?.id;
    if (!id) return;
    if (!await askConfirm(t("ui.schedule_delete_confirm", "Delete this entry?"), { danger: true })) return;
    if (await runScheduleAction("schedule.remove", { id })) closeScheduleEditor();
  }

  // ---- drag and drop ----
  // The moment under the pointer: the day column nearest to it, then the height inside that column.
  function scheduleTimeAt(event) {
    const calendar = scheduleNode("schedule-calendar");
    let best = null;
    let bestDistance = Infinity;
    for (const body of calendar.querySelectorAll(".schedule-day-body")) {
      const rect = body.getBoundingClientRect();
      const distance = event.clientX < rect.left ? rect.left - event.clientX : event.clientX > rect.right ? event.clientX - rect.right : 0;
      if (distance < bestDistance) {
        bestDistance = distance;
        best = { body, rect };
      }
    }
    if (!best) return null;
    const from = Number(best.body.dataset.from);
    const to = Number(best.body.dataset.to);
    return Math.max(from, Math.min(to, from + (event.clientY - best.rect.top) / state.schedulePpm * 60000));
  }

  function onSchedulePointerDown(event) {
    const data = state.schedule;
    if (!data || event.button > 0) return;
    const node = event.target.closest?.(".schedule-entry");
    const at = scheduleTimeAt(event);
    if (at === null) return;
    if (node && data.can_manage) {
      const entry = scheduleEntryById(node.dataset.id);
      if (!entry) return;
      state.scheduleDrag = null;
      state.schedulePointer = {
        id: entry.id, mode: event.target.closest(".schedule-resize") ? "resize" : "move", at, x: event.clientX, y: event.clientY,
        moved: false, entry, pointerId: event.pointerId,
      };
      try {
        scheduleNode("schedule-calendar").setPointerCapture?.(event.pointerId);
      } catch (_error) {
        // A pointer that is already gone: the drag simply ends at the next event.
      }
    } else if (node) {
      state.schedulePointer = { id: node.dataset.id, mode: "select", moved: false, pointerId: event.pointerId };
    } else if (data.can_manage && event.target.closest?.(".schedule-day-body")) {
      state.schedulePointer = { id: "", mode: "new", at, moved: false, pointerId: event.pointerId };
    }
  }

  function onSchedulePointerMove(event) {
    const pointer = state.schedulePointer;
    if (!pointer || !state.schedule || (pointer.mode !== "move" && pointer.mode !== "resize")) return;
    if (!pointer.moved && Math.hypot(event.clientX - pointer.x, event.clientY - pointer.y) < 5) return;
    pointer.moved = true;
    const at = scheduleTimeAt(event);
    if (at === null) return;
    const settings = state.schedule.settings;
    const preview = pointer.mode === "move"
      ? scheduleMoved(pointer.entry, at - pointer.at, settings)
      : scheduleResized(pointer.entry, at, settings);
    const current = state.scheduleDrag;
    if (current && current.start_ms === preview.start_ms && current.end_ms === preview.end_ms) return;
    state.scheduleDrag = { id: pointer.id, ...preview };
    renderScheduleCalendar(scheduleNode("schedule-calendar"), state.schedule);
  }

  function cancelScheduleDrag() {
    state.schedulePointer = null;
    if (state.scheduleDrag) {
      state.scheduleDrag = null;
      if (state.schedule) renderScheduleCalendar(scheduleNode("schedule-calendar"), state.schedule);
    }
  }

  function activateScheduleEntry(id) {
    state.scheduleSelected = id;
    if (scheduleCanManage()) openScheduleEditor(id);
    renderSchedule();
  }

  async function onSchedulePointerUp(event) {
    const pointer = state.schedulePointer;
    state.schedulePointer = null;
    try {
      scheduleNode("schedule-calendar").releasePointerCapture?.(pointer?.pointerId ?? event.pointerId);
    } catch (_error) {
      // Never captured (a plain click on a read-only plan).
    }
    if (!pointer || !state.schedule) return;
    const drag = state.scheduleDrag;
    if (pointer.moved && drag) {
      const changed = drag.start_ms !== pointer.entry.start_ms || drag.end_ms !== pointer.entry.end_ms;
      // The preview stays until the server's answer is in, so the entry does not jump back.
      if (changed) await runScheduleAction("schedule.update", { id: drag.id, start_ms: drag.start_ms, end_ms: drag.end_ms });
      state.scheduleDrag = null;
      renderSchedule();
    } else if (pointer.mode === "new") {
      const settings = state.schedule.settings;
      const start = scheduleSnap(pointer.at, settings);
      const length = Math.max(60, settings.grid_minutes) * 60000;
      openScheduleEditor("", { start_ms: start, end_ms: Math.min(start + length, settings.end_ms) });
    } else if (pointer.id) {
      activateScheduleEntry(pointer.id);
    }
  }

  // Keyboard: Enter opens, arrows move by one grid step, Shift+arrows change the length.
  function onScheduleKeyDown(event) {
    const node = event.target.closest?.(".schedule-entry");
    const entry = node ? scheduleEntryById(node.dataset.id) : null;
    if (!entry) return;
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      activateScheduleEntry(entry.id);
      return;
    }
    if (!scheduleCanManage() || (event.key !== "ArrowUp" && event.key !== "ArrowDown")) return;
    event.preventDefault();
    const settings = state.schedule.settings;
    const step = settings.grid_minutes * 60000 * (event.key === "ArrowUp" ? -1 : 1);
    const next = event.shiftKey ? scheduleResized(entry, entry.end_ms + step, settings) : scheduleMoved(entry, step, settings);
    runScheduleAction("schedule.update", { id: entry.id, ...next }).then(() => {
      document.querySelector?.(`.schedule-entry[data-id="${entry.id}"]`)?.focus?.();
    });
  }

  // ---- print ----
  function printSchedule() {
    const data = state.schedule;
    const area = scheduleNode("schedule-print");
    if (!data || !area) return;
    const nodes = [textElement("h1", t("ui.schedule_print_title", "LAN party schedule"))];
    let day = "";
    let table = null;
    for (const entry of data.entries) {
      const label = scheduleDayLabel(entry.start_ms);
      if (label !== day) {
        day = label;
        nodes.push(textElement("h2", label));
        table = document.createElement("table");
        nodes.push(table);
      }
      const row = document.createElement("tr");
      row.append(textElement("td", `${scheduleTime(entry.start_ms)}–${scheduleTime(entry.end_ms)}`),
        textElement("td", entry.title), textElement("td", entry.note || ""));
      table.append(row);
    }
    area.replaceChildren(...nodes);
    document.body.classList.add("is-printing-schedule");
    const done = () => document.body.classList.remove("is-printing-schedule");
    window.addEventListener?.("afterprint", done, { once: true });
    window.print();
  }

  // ---- events ----
  function onScheduleReminder(data) {
    const entry = data?.entry;
    if (!entry) return;
    fxEmit("toast", {
      title: t("ui.schedule_toast_title", "Schedule"),
      text: t("ui.schedule_toast_reminder", "{title} starts in {minutes} min")
        .replace("{title}", String(entry.title)).replace("{minutes}", String(data.minutes || "")),
      kind: "info",
    });
    loadSchedule().catch(() => {});
  }

  function onScheduleStarted(data) {
    const entry = data?.entry;
    if (!entry) return;
    fxEmit("toast", {
      title: t("ui.schedule_toast_title", "Schedule"),
      text: t("ui.schedule_toast_started", "Now: {title}").replace("{title}", String(entry.title)),
      kind: "success",
    });
    loadSchedule().catch(() => {});
  }

  function bindScheduleEvents() {
    const refresh = () => loadSchedule().catch(() => {});
    for (const type of ["schedule.changed", "party.resync"]) onPartyEvent(type, refresh);
    onPartyEvent("schedule.reminder", onScheduleReminder);
    onPartyEvent("schedule.started", onScheduleStarted);
    // Install counts change whenever a device reports; only an admin sees them, and not more often than needed.
    onPartyEvent("schedule.install", () => {
      if (!scheduleCanManage() || state.activeTab !== "schedule") return;
      window.clearTimeout(scheduleInstallTimer);
      scheduleInstallTimer = window.setTimeout(refresh, 800);
    });
    onPartyEvent("activity.updated", () => { if (state.activeTab === "schedule") window.setTimeout(renderSchedule, 0); });
    const calendar = scheduleNode("schedule-calendar");
    if (calendar) {
      calendar.addEventListener("pointerdown", onSchedulePointerDown);
      calendar.addEventListener("pointermove", onSchedulePointerMove);
      calendar.addEventListener("pointerup", onSchedulePointerUp);
      calendar.addEventListener("pointercancel", cancelScheduleDrag);
      calendar.addEventListener("keydown", onScheduleKeyDown);
    }
    scheduleNode("schedule-editor")?.addEventListener("submit", submitScheduleEditor);
    scheduleNode("schedule-field-kind")?.addEventListener("change", syncScheduleEditorKind);
    scheduleNode("schedule-cancel")?.addEventListener("click", closeScheduleEditor);
    scheduleNode("schedule-delete")?.addEventListener("click", deleteScheduleEntry);
    scheduleNode("schedule-print-btn")?.addEventListener("click", printSchedule);
    scheduleNode("schedule-add")?.addEventListener("click", () => {
      const settings = state.schedule?.settings;
      if (!settings) return;
      const now = scheduleSnap(Math.max(settings.start_ms, Math.min(scheduleNow(), settings.end_ms)), settings);
      const start = Math.min(now, settings.end_ms - settings.grid_minutes * 60000);
      openScheduleEditor("", { start_ms: start, end_ms: Math.min(start + 3600000, settings.end_ms) });
    });
    const settingsFrom = (id, key, read) => scheduleNode(id)?.addEventListener("change", () => {
      const value = read(scheduleNode(id));
      if (value !== null) runScheduleAction("schedule.settings", { [key]: value });
    });
    settingsFrom("schedule-start", "start_ms", (input) => scheduleInputMs(input.value));
    settingsFrom("schedule-end", "end_ms", (input) => scheduleInputMs(input.value));
    settingsFrom("schedule-grid", "grid_minutes", (input) => Number(input.value));
    settingsFrom("schedule-remind", "remind_minutes", (input) => Number(input.value));
    settingsFrom("schedule-auto-ready", "auto_ready", (input) => input.checked);
    for (const button of document.querySelectorAll?.("[data-minutes]") || []) {
      // Everything that has not started yet moves; a game that runs keeps its start.
      button.addEventListener("click", () => runScheduleAction("schedule.shift", { from_ms: scheduleNow(), minutes: Number(button.dataset.minutes) }));
    }
  }

  // ---- minigames (LLNG-379) ----
  // Each entry brings its own window code; add further games here and in index.html.
  let minigames = null;

  // The game controller plays the minigames (LLNG-522); the menu navigation stays quiet while a round runs.
  const gamepadBridge = window.MinigameGamepad
    ? window.MinigameGamepad.create({ isEnabled: () => Boolean(window.LLNGFxCore?.preferences(state.settings?.ui_preferences).gamepad) })
    : null;
  window.LLNGGamepadBridge = gamepadBridge;

  const minigameBadges = {};

  // Each minigame shows one game (room) of its list at a time (LLNG-392): every
  // action names that room, and events of other rooms do not reach the game.
  function minigameContext(name) {
    const room = { id: "", roomListeners: [], listListeners: [] };
    const setRoom = (id) => {
      const next = typeof id === "string" ? id : "";
      if (next === room.id) return;
      room.id = next;
      for (const listener of room.roomListeners) listener(next);
    };
    return {
      t, partyErrorText,
      // Kids mode (LLNG-475): games draw water instead of weapons.
      kids: () => state.kids.active,
      partyAction: async (type, payload = {}) => {
        const result = await partyAction(type, { ...payload, room: room.id });
        if (typeof result.room === "string" && !type.endsWith(".rooms")) setRoom(result.room);
        return result;
      },
      onPartyEvent: (type, handler) => onPartyEvent(type, (data) => {
        if (data && typeof data.room === "string" && data.room !== room.id) return;
        handler(data);
      }),
      room: () => room.id,
      setRoom,
      onRoomChanged: (listener) => room.roomListeners.push(listener),
      onRoomsChanged: (listener) => onPartyEvent("games.rooms", (data) => { if (data?.game === name) listener(); }),
      isActive: () => state.activeTab === "minigames" && state.minigame === name,
      // The game tells when a round runs: only then the game controller plays it (LLNG-522).
      registerPlaying: (playing) => gamepadBridge?.register(name, () => state.activeTab === "minigames" && state.minigame === name, playing),
      // A game's own lobby count; the tab shows it only while no game list was read yet.
      setBadge: (text) => {
        minigameBadges[name] = text;
        renderMinigameBadges();
      },
      chatMessages: () => state.partyChat.messages,
      chatPosted: onPartyChatMessage,
    };
  }

  // Badges on the minigame tabs (LLNG-403): how many games of each kind are open or
  // running, and their sum on the Minigames tab, so nobody has to click through
  // every game to find one. The counts follow the server's "games.rooms" events.
  const minigameOpen = {};
  const minigameRunning = {};   // the running games of each kind, for the live marks (LLNG-625)
  const minigameBadgeTimers = {};

  function renderMinigameBadges() {
    let total = 0;
    for (const button of document.querySelectorAll("[data-minigame]")) {
      const count = minigameOpen[button.dataset.minigame] || 0;
      total += count;
      let badge = button.querySelector(".minigame-tab-badge");
      if (!badge) {
        badge = document.createElement("span");
        badge.className = "minigame-tab-badge";
        button.append(badge);
      }
      badge.hidden = !count;
      badge.textContent = String(count);
      badge.title = window.MinigameRooms?.badgeTitle(t, count) || "";
      button.classList.toggle("is-being-played", Boolean(minigameRunning[button.dataset.minigame]?.length));
    }
    renderRunningMinigames();
    const badge = document.getElementById("tab-minigames-badge");
    if (!badge) return;
    const shown = total ? String(total) : Object.values(minigameBadges).find(Boolean) || "";
    badge.hidden = !shown;
    badge.textContent = shown;
  }

  function setMinigameRooms(name, rooms) {
    minigameOpen[name] = window.MinigameRooms?.openCount(rooms) || 0;
    minigameRunning[name] = (rooms || []).filter((room) => room.status === "running");
    renderMinigameBadges();
  }

  // On the start page: every running minigame as a glowing button, like the games being played.
  function renderRunningMinigames() {
    const box = document.getElementById("home-minigames");
    if (!box) return;
    const entries = [...document.querySelectorAll("[data-minigame]")]
      .map((tab) => ({ name: tab.dataset.minigame, title: tab.firstChild?.textContent || tab.dataset.minigame, rooms: minigameRunning[tab.dataset.minigame] || [] }))
      .filter((entry) => entry.rooms.length);
    // Rebuilt only on a change, so a button does not vanish under the pointer.
    const signature = JSON.stringify([state.locale, entries.map((entry) => [entry.name, entry.title, entry.rooms.map((room) => room.host)])]);
    if (box.dataset.signature === signature) return;
    box.dataset.signature = signature;
    box.hidden = !entries.length;
    const label = document.createElement("strong");
    label.textContent = t("ui.minigames_running", "Running minigames");
    box.replaceChildren(label, ...entries.map((entry) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "home-minigame is-being-played";
      button.textContent = `${entry.title} · ${entry.rooms.map((room) => room.host).join(", ")}`;
      button.addEventListener("click", () => { setActiveTab("minigames"); selectMinigame(entry.name); });
      return button;
    }));
  }

  async function refreshMinigameBadge(name) {
    if (!isPartyActive()) {
      setMinigameRooms(name, []);
      return;
    }
    try {
      setMinigameRooms(name, (await partyAction(`${name}.rooms`, {})).rooms || []);
    } catch (_error) {
      setMinigameRooms(name, []);
    }
  }

  // Round events come in bursts (every join, start and end): one request per game and burst.
  function scheduleMinigameBadge(name) {
    if (!Object.hasOwn(minigameList(), name)) return;
    window.clearTimeout(minigameBadgeTimers[name]);
    minigameBadgeTimers[name] = window.setTimeout(() => refreshMinigameBadge(name).catch(() => {}), 400);
  }

  function refreshMinigameBadges() {
    for (const name of Object.keys(minigameList())) scheduleMinigameBadge(name);
  }

  function minigameList() {
    if (!minigames) {
      minigames = {};
      const add = (name, factory) => {
        const ctx = minigameContext(name);
        const game = factory(ctx);
        // The game list above each game; showing a game of another card game switches the card tab.
        const rooms = window.MinigameRooms?.create({
          game: name, ctx, onRooms: (list) => setMinigameRooms(name, list), onSelect: (room) => { if (room.variant && game.showVariant) game.showVariant(room.variant); else game.load().catch(() => {}); },
        });
        minigames[name] = {
          ...game,
          applyText: () => { game.applyText(); rooms?.applyText(); },
          load: async () => { rooms?.refresh().catch(() => {}); await game.load(); },
        };
      };
      if (window.RowstormUI) add("rowstorm", (ctx) => window.RowstormUI.create(ctx));
      if (window.GlowtrailUI && window.GlowtrailGL) add("glowtrail", (ctx) => window.GlowtrailUI.create(ctx));
      if (window.PulseballUI && window.PulseballPhysics) add("pulseball", (ctx) => window.PulseballUI.create(ctx));
      if (window.SkidfireUI && window.SkidfirePhysics) add("skidfire", (ctx) => window.SkidfireUI.create(ctx));
      if (window.TurflineUI) add("turfline", (ctx) => window.TurflineUI.create(ctx));
      if (window.ArcfallUI) add("arcfall", (ctx) => window.ArcfallUI.create(ctx));
      if (window.BulwarkUI && window.BulwarkCore && window.BulwarkRender && window.GlowtrailGL) add("bulwark", (ctx) => window.BulwarkUI.create(ctx));
      if (window.ColonyUI && window.ColonyCore && window.GlowtrailGL) add("colony", (ctx) => window.ColonyUI.create(ctx));
      if (window.SwarmwatchUI && window.SwarmwatchCore) add("swarmwatch", (ctx) => window.SwarmwatchUI.create(ctx));
      for (const name of window.CoopGames?.names || []) add(name, (ctx) => window.CoopGames.create(name, ctx));
      if (window.CardsUI) add("cards", (ctx) => window.CardsUI.create(ctx));
    }
    return minigames;
  }

  function applyMinigamesText() {
    applyStaticTextList([["tab-minigames-label", "ui.minigames_tab", "Minigames"], ["minigame-tab-bulwark", "ui.bulwark_tab", "Bulwark"], ["minigame-tab-swarmwatch", "ui.swarmwatch_tab", "Swarm Watch"], ["minigame-tab-colony", "ui.colony_tab", "Space Engineer"]]);
    window.MinigameFullscreen?.applyText(t);
    for (const game of Object.values(minigameList())) game.applyText();
    renderMinigameBadges();
  }

  async function loadMinigames() {
    if (!isPartyActive()) return;
    refreshMinigameBadges();
    await minigameList()[state.minigame]?.load();
  }

  function selectMinigame(name) {
    state.minigame = name;
    for (const button of document.querySelectorAll("[data-minigame]")) {
      button.classList.toggle("active", button.dataset.minigame === name);
      button.setAttribute("aria-selected", String(button.dataset.minigame === name));
    }
    for (const panel of document.querySelectorAll("[data-minigame-panel]")) panel.hidden = panel.dataset.minigamePanel !== name;
    loadMinigames().catch(() => {});
  }

  function bindMinigamesEvents() {
    for (const game of Object.values(minigameList())) game.bind();
    window.MinigameFullscreen?.bind(t);
    for (const button of document.querySelectorAll("[data-minigame]")) {
      button.addEventListener("click", () => selectMinigame(button.dataset.minigame));
    }
    onPartyEvent("games.rooms", (data) => { if (typeof data?.game === "string") scheduleMinigameBadge(data.game); });
    for (const type of ["party.resync", "games.resync", "party.connection"]) onPartyEvent(type, refreshMinigameBadges);
    refreshMinigameBadges();
  }

  // ---- jukebox (LLNG-351) ----
  const JUKEBOX_STATIC_TEXT = [
    ["tab-jukebox-label", "ui.jukebox_tab", "Jukebox"], ["jukebox-now-title", "ui.jukebox_now", "Now playing"],
    ["jukebox-skip", "ui.jukebox_skip", "Next song"], ["jukebox-volume-label", "ui.jukebox_volume", "Volume"],
    ["jukebox-player-hint", "ui.jukebox_player_hint", "Music plays on the chosen device as long as its launcher window stays open."],
    ["jukebox-player-pick-label", "ui.jukebox_player_pick", "Play on"],
    ["jukebox-file-label", "ui.jukebox_file", "Audio file from Files"],
    ["jukebox-random-label", "ui.jukebox_random", "Endless random mode"],
    ["jukebox-add", "ui.jukebox_add", "Request"], ["jukebox-search-label", "ui.jukebox_search", "Search songs"],
  ];
  const JUKEBOX_AUDIO = /\.(mp3|ogg|oga|opus|m4a|aac|flac|wav)$/i;

  // jukebox-search-begin
  // Songs (audio files of the shared storage) whose name contains every word of the query, ignoring case,
  // accents and the file extension; best matches first (name starts with the first word, then shorter names).
  const JUKEBOX_RESULT_LIMIT = 50;

  function jukeboxFold(text) {
    return String(text || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
  }

  function jukeboxMatches(files, query) {
    const words = jukeboxFold(query).split(/\s+/).filter(Boolean);
    if (!words.length) return [];
    return files
      .map((file) => ({ file, name: jukeboxFold(String(file.name).replace(/\.[^.]+$/, "")) }))
      .filter((item) => words.every((word) => item.name.includes(word)))
      .sort((a, b) => (b.name.startsWith(words[0]) - a.name.startsWith(words[0])) || a.name.length - b.name.length || a.name.localeCompare(b.name))
      .map((item) => item.file);
  }
  // jukebox-search-end

  function applyJukeboxText() {
    applyStaticTextList(JUKEBOX_STATIC_TEXT);
    renderJukebox();
  }

  async function loadJukebox() {
    if (!isPartyActive()) return;
    try {
      state.jukebox = await partyAction("jukebox.state");
      // A manager can send the music to any online device (streaming mode, LLNG-520).
      state.jukeboxDevices = state.jukebox.can_manage
        ? [...((await partyAction("presence.list")).clients || []).filter((item) => item.online), ...(state.jukebox.displays || [])]
        : [];
      // Offer the audio files that are in the shared storage right now.
      const files = (await partyAction("files.state")).files?.files || [];
      state.jukeboxSongs = files.filter((file) => JUKEBOX_AUDIO.test(file.name));
      const select = document.getElementById("jukebox-file");
      const chosen = select.value;
      const none = textElement("option", t("ui.jukebox_no_file", "– none –"));
      none.value = "";
      select.replaceChildren(none, ...files.filter((file) => JUKEBOX_AUDIO.test(file.name)).map((file) => {
        const option = textElement("option", file.name);
        option.value = file.id;
        return option;
      }));
      select.value = chosen;
      if (select.selectedIndex < 0) select.value = "";
    } catch (error) {
      document.getElementById("jukebox-status").textContent = partyErrorText(error);
      return;
    }
    renderJukebox();
    renderJukeboxSearch();
    syncJukeboxPlayer();
  }

  // The search box lists matching songs with a button each; typing never asks the server.
  function renderJukeboxSearch() {
    const input = document.getElementById("jukebox-search");
    const box = document.getElementById("jukebox-results");
    const hint = document.getElementById("jukebox-results-hint");
    const table = document.getElementById("jukebox-results-table");
    if (!input || !box) return;
    const query = input.value.trim();
    box.hidden = !query;
    if (!query) {
      hint.textContent = "";
      table.replaceChildren();
      return;
    }
    const found = jukeboxMatches(state.jukeboxSongs || [], query);
    const shown = found.slice(0, JUKEBOX_RESULT_LIMIT);
    box.hidden = shown.length === 0;
    hint.textContent = !found.length
      ? t("ui.jukebox_search_none", "No song found. Only audio files in Files can be requested.")
      : found.length > shown.length
        ? t("ui.jukebox_search_more", "{shown} of {count} songs shown. Type more to narrow it down.").replace("{shown}", String(shown.length)).replace("{count}", String(found.length))
        : t("ui.jukebox_search_count", "{count} songs found.").replace("{count}", String(found.length));
    table.replaceChildren(...shown.map((file) => tableRow([
      `♪ ${file.name}`,
      makePartyButton(t("ui.jukebox_add", "Request"), () => runJukeboxAction("jukebox.add", { file_id: file.id })),
    ])));
  }

  async function runJukeboxAction(type, payload) {
    const status = document.getElementById("jukebox-status");
    let ok = false;
    try {
      await partyAction(type, payload);
      status.textContent = "";
      ok = true;
    } catch (error) {
      status.textContent = partyErrorText(error);
    }
    await loadJukebox();
    return ok;
  }

  function fxWantsJukebox() {
    const prefs = state.settings.ui_preferences || {};
    return prefs.spectrum !== false && prefs.effects !== "off";
  }

  // What the player has to do so that it matches the server's state.
  function jukeboxPlayerStep(data, playHere, loadedId) {
    if (!playHere || !data) return { type: "stop" };
    if (!data.current) {
      return data.queue.length || (data.random_ready && !data.paused) ? { type: "next", after: "" } : { type: "stop" };
    }
    return { type: data.current.id === loadedId ? "keep" : "load", song: data.current, paused: data.paused };
  }

  function syncJukeboxPlayer() {
    const audio = document.getElementById("jukebox-audio");
    if (!audio) return;
    const data = state.jukebox;
    const step = jukeboxPlayerStep(data, Boolean(data?.player_is_me) && !state.jukeboxLocalOff, state.jukeboxLoadedId);
    if (data) audio.volume = data.volume / 100;
    if (step.type === "load") {
      state.jukeboxLoadedId = step.song.id;
      // The message about the song before does not concern this one.
      document.getElementById("jukebox-status").textContent = "";
      audio.src = `/party/shared/${encodeURIComponent(step.song.file_id)}`;
    }
    if (step.type === "load" || step.type === "keep") {
      if (step.paused) audio.pause();
      else if (audio.paused && !audio.ended) {
        audio.play().catch(() => {
          document.getElementById("jukebox-status").textContent = t("ui.jukebox_play_failed", "This file cannot be played here.");
        });
      }
      return;
    }
    state.jukeboxLoadedId = "";
    audio.pause();
    audio.removeAttribute("src");
    if (step.type === "next") partyAction("jukebox.next", { after: step.after }).catch(() => {});
  }

  function renderJukebox() {
    const table = document.getElementById("jukebox-queue");
    const data = state.jukebox;
    if (data) fxEmit("jukebox", { playing: Boolean(data.current && !data.paused), title: data.current ? data.current.title : "" });
    if (!table || !data) return;
    const manage = Boolean(data.can_manage);
    document.getElementById("jukebox-current").textContent = data.current
      ? `${data.current.title} (${data.current.random ? t("ui.jukebox_random_pick", "random") : data.current.requester})`
      : t("ui.jukebox_nothing", "Nothing is playing.");
    document.getElementById("jukebox-controls").hidden = !manage;
    document.getElementById("jukebox-pause").textContent = data.paused ? t("ui.jukebox_resume", "Resume") : t("ui.jukebox_pause", "Pause");
    document.getElementById("jukebox-random").checked = Boolean(data.random);
    const volume = document.getElementById("jukebox-volume");
    if (document.activeElement !== volume) volume.value = String(data.volume);
    const playingHere = Boolean(data.player_is_me) && !state.jukeboxLocalOff;
    document.getElementById("jukebox-player").hidden = !isPartyActive();
    document.getElementById("jukebox-play-here").textContent = playingHere
      ? t("ui.jukebox_stop_here", "Stop playing on this device") : t("ui.jukebox_play_here", "Play on this device");
    document.getElementById("jukebox-player-now").textContent = !data.player_id
      ? t("ui.jukebox_player_nobody", "Nobody plays the music yet.")
      : `${t("ui.jukebox_player_on", "Music plays on").replace(/:?$/, ":")} ${data.player_name}${data.player_online ? "" : ` (${t("ui.jukebox_player_offline", "offline")})`}`;
    const pick = document.getElementById("jukebox-player-pick");
    pick.hidden = !manage;
    if (manage) {
      const select = document.getElementById("jukebox-player-select");
      const none = textElement("option", t("ui.jukebox_player_none", "– nobody –"));
      none.value = "";
      select.replaceChildren(none, ...(state.jukeboxDevices || []).map((device) => {
        const option = textElement("option", device.nickname);
        option.value = device.client_id;
        return option;
      }));
      select.value = data.player_id || "";
      if (select.selectedIndex < 0) select.value = "";
    }
    table.replaceChildren(...(data.queue.length ? [tableRow([
      t("ui.jukebox_votes", "Votes"), t("ui.jukebox_song", "Song"), t("ui.jukebox_requester", "Requested by"), "",
    ], "th")] : []), ...data.queue.map((song) => {
      const vote = makePartyButton(`${song.voted ? "★" : "☆"} ${song.votes}`, () => runJukeboxAction("jukebox.vote", { id: song.id }));
      vote.setAttribute("aria-pressed", String(song.voted));
      vote.title = t("ui.jukebox_vote", "Vote");
      const remove = manage || song.mine
        ? makePartyButton(t("ui.jukebox_remove", "Remove"), () => runJukeboxAction("jukebox.remove", { id: song.id }))
        : "";
      return tableRow([vote, `${song.file_id ? "♪ " : ""}${song.title}`, song.requester, remove || " "]);
    }));
    document.getElementById("jukebox-history").textContent = data.history.length
      ? `${t("ui.jukebox_history", "Played before")}: ${data.history.slice(0, 8).join(" · ")}` : "";
  }

  function bindJukeboxEvents() {
    // The server's player follows changes even while another tab is open.
    // Always reload: another device may just have been chosen to play, whatever tab is open.
    onPartyEvent("jukebox.changed", () => { loadJukebox().catch(() => {}); });
    onPartyEvent("party.resync", () => { if (state.activeTab === "jukebox") loadJukebox().catch(() => {}); });
    const audio = document.getElementById("jukebox-audio");
    const songEnded = () => {
      if (state.jukeboxLoadedId) partyAction("jukebox.next", { after: state.jukeboxLoadedId }).catch(() => {});
    };
    audio?.addEventListener("ended", songEnded);
    audio?.addEventListener("error", () => {
      if (!audio.getAttribute("src")) return;
      document.getElementById("jukebox-status").textContent = t("ui.jukebox_play_failed", "This file cannot be played here.");
      // A broken file must not stop endless playback; wait a little in case all of them are broken.
      const id = state.jukeboxLoadedId;
      if (state.jukebox?.current?.random && state.jukebox.current.id === id) {
        window.setTimeout(() => { if (state.jukeboxLoadedId === id) songEnded(); }, 3000);
      }
    });
    document.getElementById("jukebox-random")?.addEventListener("change", (event) => runJukeboxAction("jukebox.random", { enabled: Boolean(event.target.checked) }));
    document.getElementById("jukebox-play-here")?.addEventListener("click", async () => {
      const data = state.jukebox;
      state.jukeboxLoadedId = "";
      if (data?.player_is_me && !state.jukeboxLocalOff) {
        // Give the job up; the server keeps no player until another device takes it.
        state.jukeboxLocalOff = true;
        await runJukeboxAction("jukebox.set_player", { client_id: "" });
        return;
      }
      state.jukeboxLocalOff = false;
      // The click is also the user gesture the browser wants before it plays sound.
      await runJukeboxAction("jukebox.set_player", { client_id: data?.me || "" });
    });
    document.getElementById("jukebox-player-select")?.addEventListener("change", (event) => {
      runJukeboxAction("jukebox.set_player", { client_id: String(event.target.value || "") });
    });
    document.getElementById("jukebox-skip")?.addEventListener("click", () => runJukeboxAction("jukebox.next"));
    document.getElementById("jukebox-pause")?.addEventListener("click", () => runJukeboxAction("jukebox.pause", { paused: !state.jukebox?.paused }));
    document.getElementById("jukebox-volume")?.addEventListener("change", (event) => runJukeboxAction("jukebox.volume", { volume: Number(event.target.value) }));
    document.getElementById("jukebox-search")?.addEventListener("input", renderJukeboxSearch);
    document.getElementById("jukebox-search")?.addEventListener("keydown", (event) => {
      // Enter requests the best match.
      if (event.key !== "Enter") return;
      event.preventDefault();
      const best = jukeboxMatches(state.jukeboxSongs || [], event.target.value)[0];
      if (best) runJukeboxAction("jukebox.add", { file_id: best.id });
    });
    document.getElementById("jukebox-add-form")?.addEventListener("submit", async (event) => {
      event.preventDefault();
      const file = document.getElementById("jukebox-file");
      if (file.value && await runJukeboxAction("jukebox.add", { file_id: file.value })) file.value = "";
    });
  }

  // ---- who has which game (LLNG-348) ----
  const DOWNLOADS_STATIC_TEXT = [
    ["tab-downloads-label", "ui.downloads_tab", "Who has what"], ["downloads-search-label", "ui.downloads_search", "Search"],
    ["downloads-everyone-label", "ui.downloads_everyone", "Only games everyone has"],
  ];

  function applyDownloadsText() {
    applyStaticTextList(DOWNLOADS_STATIC_TEXT);
    renderDownloads();
  }

  async function loadDownloads() {
    if (!isPartyActive()) return;
    try {
      state.downloads = await partyAction("downloads.state");
      fxEmit("shared", { gb: Number(state.downloads.shared_gb) || 0 });
    } catch (error) {
      document.getElementById("downloads-summary").textContent = partyErrorText(error);
      return;
    }
    renderDownloads();
  }

  // "Everyone" means every device that told what it has.
  function filterDownloadGames(games, players, query, everyoneOnly) {
    const words = query.toLocaleLowerCase().split(/\s+/).filter(Boolean);
    return games.filter((game) => {
      const title = game.title.toLocaleLowerCase();
      return words.every((word) => title.includes(word)) && (!everyoneOnly || game.installed.length >= players.length);
    });
  }

  // The HUD widget shows the shared size on every tab. Reports change with every
  // download percent, so outside the Downloads tab this asks at most every 10 s.
  let sharedStatsTimer = 0;
  function refreshSharedStats(now = false) {
    if (!isPartyActive()) return;
    if (now) {
      loadDownloads().catch(() => {});
      return;
    }
    if (sharedStatsTimer) return;
    sharedStatsTimer = window.setTimeout(() => {
      sharedStatsTimer = 0;
      loadDownloads().catch(() => {});
    }, 10000);
  }

  function renderDownloads() {
    const table = document.getElementById("downloads-table");
    const data = state.downloads;
    if (!table || !data) return;
    const games = filterDownloadGames(data.games, data.players,
      document.getElementById("downloads-search").value, document.getElementById("downloads-everyone").checked);
    let summary = t("ui.downloads_summary", "{games} games on {players} devices").replace("{games}", String(games.length)).replace("{players}", String(data.players.length));
    if (data.unknown.length) summary += ` · ${t("ui.downloads_unknown", "No information from: {names}").replace("{names}", data.unknown.join(", "))}`;
    document.getElementById("downloads-summary").textContent = summary;
    table.replaceChildren(tableRow([
      t("ui.downloads_game", "Game"), t("ui.downloads_ready", "Ready"), t("ui.downloads_who", "Installed"),
      t("ui.downloads_outdated", "Needs update"), t("ui.downloads_loading", "Downloading"),
    ], "th"), ...games.map((game) => tableRow([
      game.title, `${game.installed.length}/${data.players.length}`, game.installed.join(", "), game.update.join(", "),
      game.downloading.map((entry) => `${entry.name} ${entry.progress} %`).join(", "),
    ])));
  }

  function bindDownloadsEvents() {
    onPartyEvent("downloads.changed", () => { if (state.activeTab === "downloads") loadDownloads().catch(() => {}); else refreshSharedStats(); });
    onPartyEvent("party.resync", () => { if (state.activeTab === "downloads") loadDownloads().catch(() => {}); });
    document.getElementById("downloads-search")?.addEventListener("input", renderDownloads);
    document.getElementById("downloads-everyone")?.addEventListener("change", renderDownloads);
  }

  // ---- LAN diagnostics (LLNG-347) ----
  const DIAG_STATIC_TEXT = [
    ["tab-diag-label", "ui.diag_tab", "Network"], ["diag-check", "ui.diag_check", "Check this device"],
    ["diag-collect", "ui.diag_collect", "Check all devices"],
    ["diag-debug-label", "ui.diag_debug_label", "Client debugging: connected launchers send extended logs to this server"],
    ["diag-debug-active", "ui.diag_debug_active", "The server has switched on client debugging: this launcher sends extended logs about its party connection to the server. They name actions, never their contents."],
    ["diag-devices-title", "ui.diag_devices", "Devices"],
    ["diag-test-title", "ui.diag_test", "Connection test"], ["diag-source-label", "ui.diag_from", "From"],
    ["diag-target-label", "ui.diag_to", "To"], ["diag-throughput-label", "ui.diag_throughput", "Measure throughput"],
    ["diag-start", "ui.diag_start", "Start test"],
    ["diag-test-hint", "ui.diag_test_hint", "A throughput test fills the connection for a few seconds."],
  ];

  function applyStaticTextList(list) {
    for (const [id, key, fallback] of list) {
      const node = document.getElementById(id);
      if (node) node.textContent = t(key, fallback);
    }
  }

  function applyDiagText() {
    applyStaticTextList(DIAG_STATIC_TEXT);
    renderDiag();
  }

  function textElement(tag, text, className) {
    const node = document.createElement(tag);
    if (text !== undefined) node.textContent = text;
    if (className) node.className = className;
    return node;
  }

  function tableRow(cells, tag = "td") {
    const row = document.createElement("tr");
    row.append(...cells.map((value) => {
      if (value instanceof Node) {
        const cell = document.createElement(tag);
        cell.append(value);
        return cell;
      }
      return textElement(tag, value === null || value === undefined || value === "" ? "–" : String(value));
    }));
    return row;
  }

  async function loadDiag() {
    if (!isPartyActive()) return;
    try {
      state.diag = await partyAction("diag.state");
      // An older server has no client debugging; then the switch stays hidden.
      state.partyDebugState = await partyAction("debug.state").catch(() => null);
    } catch (error) {
      document.getElementById("diag-status").textContent = partyErrorText(error);
      return;
    }
    renderDiag();
  }

  async function runDiagAction(type, payload) {
    const status = document.getElementById("diag-status");
    try {
      await partyAction(type, payload);
      status.textContent = "";
    } catch (error) {
      status.textContent = partyErrorText(error);
    }
    await loadDiag();
  }

  function diagHintText(hint) {
    const names = hint.names.join(", ");
    if (hint.type === "duplicate_ip") {
      return t("ui.diag_hint_duplicate_ip", "Several devices use the address {address}: {names}")
        .replace("{address}", hint.address).replace("{names}", names);
    }
    return t("ui.diag_hint_low_mtu", "{names}: reduced packet size (MTU {mtu}), often caused by a VPN or a wrong adapter setting.")
      .replace("{names}", names).replace("{mtu}", String(hint.mtu));
  }

  function diagResultText(result) {
    if (result.ok) return t("ui.diag_result_ok", "OK");
    if (result.reason === "listen_failed") return t("ui.diag_result_listen_failed", "The other device could not open the test port.");
    if (result.reason === "connect_failed") return t("ui.diag_result_connect_failed", "No connection: check the firewall (TCP 28385).");
    return t("ui.diag_result_timeout", "No answer from one of the devices.");
  }

  function fillDeviceSelect(select, devices, preferred) {
    const chosen = select.value || preferred;
    select.replaceChildren(...devices.map((device) => {
      const option = textElement("option", device.server ? `${device.nickname} (${t("ui.diag_server", "Server")})` : device.nickname);
      option.value = device.client_id;
      return option;
    }));
    if (devices.some((device) => device.client_id === chosen)) select.value = chosen;
  }

  function renderDiag() {
    const table = document.getElementById("diag-devices");
    const data = state.diag;
    if (!table || !data) return;
    const manage = Boolean(data.can_manage);
    document.getElementById("diag-collect").hidden = !manage;
    renderPartyDebugSwitch();
    document.getElementById("diag-source-wrap").hidden = !manage;
    document.getElementById("diag-hints").replaceChildren(...data.hints.map((hint) => textElement("li", diagHintText(hint))));
    const shown = data.devices.filter((device) => manage || device.client_id === data.client_id);
    table.replaceChildren(tableRow([
      t("ui.diag_name", "Name"), t("ui.diag_online", "Online"), t("ui.diag_address", "IP address"),
      t("ui.diag_latency", "To server (ms)"), t("ui.diag_mtu", "MTU"),
    ], "th"), ...shown.map((device) => tableRow([
      device.nickname, device.online ? t("ui.yes", "Yes") : t("ui.no", "No"),
      device.address || device.local_address, device.server ? t("ui.diag_server", "Server") : device.server_ms, device.mtu,
    ])));
    const online = data.devices.filter((device) => device.online);
    fillDeviceSelect(document.getElementById("diag-source"), online, data.client_id);
    const source = manage ? document.getElementById("diag-source").value : data.client_id;
    fillDeviceSelect(document.getElementById("diag-target"), online.filter((device) => device.client_id !== source), "");
    const start = document.getElementById("diag-start");
    start.disabled = Boolean(data.running) || document.getElementById("diag-target").options.length === 0;
    start.textContent = data.running ? t("ui.diag_running", "Test running…") : t("ui.diag_start", "Start test");
    document.getElementById("diag-results").replaceChildren(...(data.results.length ? [tableRow([
      t("ui.diag_time", "Time"), t("ui.diag_from", "From"), t("ui.diag_to", "To"), t("ui.diag_ping", "Latency (ms)"),
      t("ui.diag_up", "Sending (Mbit/s)"), t("ui.diag_down", "Receiving (Mbit/s)"), t("ui.diag_outcome", "Result"),
    ], "th")] : []), ...data.results.map((result) => tableRow([
      new Date(result.time).toLocaleTimeString(state.locale), result.source_name, result.target_name, result.latency_ms,
      result.ok && result.throughput ? result.up_mbit : "", result.ok && result.throughput ? result.down_mbit : "",
      diagResultText(result),
    ])));
  }

  function startDiagTest(target, source) {
    return runDiagAction("diag.test", {
      target, ...(source ? { source } : {}), throughput: document.getElementById("diag-throughput").checked,
    });
  }

  function renderPartyDebugSwitch() {
    const box = document.getElementById("diag-debug");
    const debug = state.partyDebugState;
    if (!box) return;
    document.getElementById("diag-debug-active").hidden = !partyDebug.isEnabled();
    box.hidden = !debug?.can_manage;
    if (box.hidden) return;
    document.getElementById("diag-debug-toggle").checked = Boolean(debug.enabled);
    const files = debug.files || [];
    const lines = [t("ui.diag_debug_hint", "Every connected launcher then collects extended log lines about its party connection (how long actions take and which way they go, its event streams, a timed probe to this server, what its window measures) and sends them here. They name actions, never their contents. Switch it off again after the test.")];
    if (debug.folder) {
      lines.push(t("ui.diag_debug_folder", "The lines are written to one file per device in: {folder}").replace("{folder}", debug.folder));
      if (files.length) {
        lines.push(files.map((file) => `${file.name} (${formatBytes(file.bytes)})`).join(", "));
      }
    }
    document.getElementById("diag-debug-info").replaceChildren(...lines.map((line) => textElement("p", line, "settings-hint")));
  }

  function bindDiagEvents() {
    onPartyEvent("debug.state", () => {
      refreshLanPartyStatus().catch(() => {});
      if (state.activeTab === "diag") loadDiag().catch(() => {});
    });
    onPartyEvent("debug.local_echo", (data) => partyDebug.echoed(data?.nonce));
    document.getElementById("diag-debug-toggle")?.addEventListener("change", (event) => {
      runDiagAction("debug.set", { enabled: event.target.checked });
    });
    onPartyEvent("diag.changed", () => { if (state.activeTab === "diag") loadDiag().catch(() => {}); });
    onPartyEvent("party.resync", () => { if (state.activeTab === "diag") loadDiag().catch(() => {}); });
    document.getElementById("diag-check")?.addEventListener("click", () => runDiagAction("local.diag_check"));
    document.getElementById("diag-collect")?.addEventListener("click", () => runDiagAction("diag.collect"));
    document.getElementById("diag-source")?.addEventListener("change", renderDiag);
    document.getElementById("diag-test-form")?.addEventListener("submit", (event) => {
      event.preventDefault();
      startDiagTest(document.getElementById("diag-target").value,
        state.diag?.can_manage ? document.getElementById("diag-source").value : "");
    });
  }

  // Questions in the look of LLNG (LLNG-616); the answer has to be awaited.
  function askConfirm(message, options) {
    return window.LLNGDialog.confirm(message, options);
  }

  function showNotice(message) {
    return window.LLNGDialog.alert(message);
  }

  // ---- minigames that can be planned (LLNG-613) ----
  // Key and the name the server uses: a tournament stores that name, so duels of the
  // minigame are entered into its matches. Card games open their own tab.
  const MINIGAME_CHOICES = [
    ["rowstorm", "Rowstorm"], ["glowtrail", "Glowtrail"], ["turfline", "Turfline"], ["pulseball", "Pulseball"], ["skidfire", "Skidfire"],
    ["arcfall", "Arcfall"], ["bulwark", "Bulwark"], ["colony", "Space Engineer"], ["swarmwatch", "Swarm Watch"],
    ["metrolink", "Metro Link"], ["cards:maumau", "Mau-Mau"], ["cards:skat", "Skat"], ["cards:romme", "Rommé"],
  ];
  const MINIGAME_LABEL_KEYS = { bulwark: "ui.bulwark_tab", colony: "ui.colony_tab", swarmwatch: "ui.swarmwatch_tab", metrolink: "ui.coop_metrolink" };

  function minigameLabel(key) {
    const title = MINIGAME_CHOICES.find(([name]) => name === key)?.[1] || key;
    return MINIGAME_LABEL_KEYS[key] ? t(MINIGAME_LABEL_KEYS[key], title) : title;
  }

  function openMinigame(key) {
    const [name, variant] = String(key).split(":");
    setActiveTab("minigames");
    selectMinigame(name);
    if (variant) minigameList()[name]?.showVariant?.(variant);
  }

  function selectOption(value, text) {
    const option = document.createElement("option");
    option.value = value;
    option.textContent = text;
    return option;
  }

  function selectGroup(label, options) {
    const group = document.createElement("optgroup");
    group.label = label;
    group.append(...options.map(([value, text]) => selectOption(value, text)));
    return group;
  }

  // "Free text" or one of the minigames; the text field is only there for free text.
  function fillTournamentGameChoice() {
    const select = tournamentNode("tournament-game-choice");
    if (!select) return;
    const chosen = select.value;
    select.replaceChildren(
      selectOption("", t("ui.tournament_game_free", "Free text")),
      selectGroup(t("ui.minigames_tab", "Minigames"), MINIGAME_CHOICES.map(([key]) => [key, minigameLabel(key)])),
    );
    select.value = chosen || "";
    syncTournamentGameChoice();
  }

  function syncTournamentGameChoice() {
    const row = tournamentNode("tournament-game-free");
    if (row) row.hidden = Boolean(tournamentNode("tournament-game-choice")?.value);
  }

  // ---- LAN party tournaments (LLNG-346) ----
  const TOURNAMENT_STATIC_TEXT = [
    ["tab-tournament-label", "ui.tournament_tab", "Tournaments"], ["tournament-empty", "ui.tournament_empty", "No tournament yet."],
    ["tournament-new-title", "ui.tournament_new", "New tournament"], ["tournament-title-label", "ui.tournament_title_label", "Name"],
    ["tournament-game-label", "ui.tournament_game", "Game"], ["tournament-game-free-label", "ui.tournament_game_name", "Name of the game"], ["tournament-format-label", "ui.tournament_format", "Mode"],
    ["tournament-team-size-label", "ui.tournament_team_size", "Players per team"],
    ["tournament-create", "ui.tournament_create", "Create"],
  ];
  const TOURNAMENT_FORMATS = [
    ["single", "ui.tournament_format_single", "Single elimination"],
    ["double", "ui.tournament_format_double", "Double elimination"],
    ["round_robin", "ui.tournament_format_round_robin", "Round robin"],
  ];

  function tournamentNode(id) {
    return document.getElementById(id);
  }

  function tournamentElement(tag, text, className) {
    const node = document.createElement(tag);
    if (text !== undefined) node.textContent = text;
    if (className) node.className = className;
    return node;
  }

  function tournamentFormatText(format) {
    const entry = TOURNAMENT_FORMATS.find(([id]) => id === format);
    return entry ? t(entry[1], entry[2]) : format;
  }

  function tournamentStatusText(status) {
    if (status === "signup") return t("ui.tournament_status_signup", "Sign-up open");
    if (status === "running") return t("ui.tournament_status_running", "Running");
    return t("ui.tournament_status_finished", "Finished");
  }

  function applyTournamentText() {
    for (const [id, key, fallback] of TOURNAMENT_STATIC_TEXT) {
      const node = tournamentNode(id);
      if (node) node.textContent = t(key, fallback);
    }
    const format = tournamentNode("tournament-format");
    if (format) {
      const chosen = format.value;
      format.replaceChildren(...TOURNAMENT_FORMATS.map(([id]) => {
        const option = tournamentElement("option", tournamentFormatText(id));
        option.value = id;
        return option;
      }));
      format.value = chosen || "single";
    }
    fillTournamentGameChoice();
    renderTournaments();
  }

  async function loadTournaments() {
    if (!isPartyActive()) return;
    try {
      const result = await partyAction("tournament.state");
      state.tournaments = Array.isArray(result.tournaments) ? result.tournaments : [];
    } catch (error) {
      const status = tournamentNode("tournament-status");
      if (status) status.textContent = partyErrorText(error);
      return;
    }
    renderTournaments();
  }

  async function runTournamentAction(type, payload) {
    const status = tournamentNode("tournament-status");
    let result = null;
    try {
      result = await partyAction(type, payload);
      status.textContent = "";
    } catch (error) {
      // A corrected winner may invalidate later matches; ask before dropping those.
      if (error?.message === "party_tournament_later_results" && !payload.discard_later) {
        if (await askConfirm(t("ui.tournament_discard_later_confirm", "Later results build on this match and will be deleted. Continue?"), { danger: true })) {
          return runTournamentAction(type, { ...payload, discard_later: true });
        }
      } else {
        status.textContent = partyErrorText(error);
      }
    }
    await loadTournaments();
    return result;
  }

  // Matches grouped the way a bracket is drawn: one column per round and part.
  function bracketSections(matches) {
    const sections = [];
    for (const match of matches) {
      // Byes and an unneeded second final are not worth a box.
      if (match.status === "bye" || match.status === "skipped") continue;
      let section = sections.find((item) => item.bracket === match.bracket);
      if (!section) sections.push(section = { bracket: match.bracket, rounds: [] });
      let round = section.rounds.find((item) => item.number === match.round);
      if (!round) section.rounds.push(round = { number: match.round, matches: [] });
      round.matches.push(match);
    }
    return sections;
  }

  function tournamentSectionTitle(format, bracket) {
    if (format === "round_robin") return t("ui.tournament_schedule", "Schedule");
    if (format === "single") return t("ui.tournament_bracket", "Bracket");
    if (bracket === "w") return t("ui.tournament_winners", "Winners bracket");
    if (bracket === "l") return t("ui.tournament_losers", "Losers bracket");
    return t("ui.tournament_final", "Grand final");
  }

  function renderTournamentBadge() {
    const badge = tournamentNode("tab-tournament-badge");
    if (!badge) return;
    // Matches of this player that wait to be played.
    const due = state.tournaments.reduce((sum, item) =>
      sum + item.matches.filter((match) => match.mine && match.status === "ready").length, 0);
    badge.hidden = due === 0;
    badge.textContent = String(due);
  }

  function selectedTournament() {
    const list = state.tournaments;
    if (!list.some((item) => item.id === state.tournamentId)) {
      state.tournamentId = (list.find((item) => item.status !== "finished") || list[0])?.id || "";
    }
    return list.find((item) => item.id === state.tournamentId) || null;
  }

  function renderTournaments() {
    const list = tournamentNode("tournament-list");
    if (!list) return;
    renderTournamentBadge();
    tournamentNode("tournament-form").hidden = !isPartyAdmin();
    const selected = selectedTournament();
    list.replaceChildren();
    for (const item of state.tournaments) {
      const button = makePartyButton(item.title, () => {
        state.tournamentId = item.id;
        renderTournaments();
      });
      button.append(tournamentElement("span", tournamentStatusText(item.status), "files-path-hint"));
      button.classList.toggle("is-active", item.id === state.tournamentId);
      const entry = document.createElement("li");
      entry.append(button);
      list.append(entry);
    }
    tournamentNode("tournament-empty").hidden = Boolean(selected);
    const view = tournamentNode("tournament-view");
    // A redraw caused by someone else must not take the cursor out of a field.
    const focused = view.contains(document.activeElement) ? document.activeElement.dataset.draft : "";
    view.replaceChildren();
    if (!selected) return;
    renderTournament(view, selected);
    if (focused) view.querySelector(`[data-draft="${focused}"]`)?.focus();
  }

  function tournamentInput(key, attributes) {
    const input = document.createElement("input");
    Object.assign(input, attributes);
    input.dataset.draft = key;
    input.value = state.tournamentDrafts[key] ?? "";
    input.addEventListener("input", () => { state.tournamentDrafts[key] = input.value; });
    return input;
  }

  function renderTournament(view, item) {
    const manage = isPartyAdmin();
    const names = new Map(item.entrants.map((entrant) => [entrant.id, entrant.name]));
    const meta = [item.game, tournamentFormatText(item.format), tournamentStatusText(item.status)];
    if (item.team_size > 1) meta.push(t("ui.tournament_teams_of", "Teams of {count}").replace("{count}", String(item.team_size)));
    view.append(tournamentElement("h2", item.title), tournamentElement("p", meta.filter(Boolean).join(" · "), "settings-hint"));
    if (manage) renderTournamentEditor(view, item);
    if (item.status === "finished") {
      const winners = item.standings.filter((row) => row.rank === 1).map((row) => names.get(row.entrant));
      view.append(tournamentElement("p", t("ui.tournament_winner", "Winner: {name}").replace("{name}", winners.join(", ")), "tournament-winner"));
    }
    if (item.status === "signup") renderTournamentSignup(view, item, manage);
    else {
      renderTournamentBracket(view, item, names, manage);
      renderTournamentStandings(view, item, names);
    }
    if (manage) {
      const remove = makePartyButton(t("ui.tournament_delete", "Delete tournament"), async () => {
        if (await askConfirm(t("ui.tournament_delete_confirm", "Delete the tournament \"{title}\" with all results?").replace("{title}", item.title), { danger: true })) {
          runTournamentAction("tournament.delete", { id: item.id });
        }
      });
      view.append(remove);
    }
  }

  // Change a tournament afterwards (LLNG-633): name and game always, the rest during sign-up.
  function renderTournamentEditor(view, item) {
    const keys = ["title", "game", "format", "team_size"].map((name) => `${item.id}:edit-${name}`);
    const close = () => {
      state.tournamentMetaEdit = "";
      for (const key of keys) delete state.tournamentDrafts[key];
    };
    const bar = tournamentElement("div", undefined, "files-toolbar");
    view.append(bar);
    if (state.tournamentMetaEdit !== item.id) {
      bar.append(makePartyButton(t("ui.tournament_edit_settings", "Edit tournament"), () => {
        close();
        state.tournamentMetaEdit = item.id;
        keys.forEach((key, index) => { state.tournamentDrafts[key] = String([item.title, item.game || "", item.format, item.team_size][index]); });
        renderTournaments();
      }));
      if (item.status !== "signup") {
        bar.append(makePartyButton(t("ui.tournament_reopen", "Reopen sign-up"), async () => {
          if (await askConfirm(t("ui.tournament_reopen_confirm", "Reopen sign-up? The draw and all results are deleted."), { danger: true })) {
            runTournamentAction("tournament.reopen", { id: item.id });
          }
        }));
      }
      return;
    }
    const title = tournamentInput(keys[0], { type: "text", maxLength: 60, required: true });
    title.setAttribute("aria-label", t("ui.tournament_title_label", "Name"));
    const game = tournamentInput(keys[1], { type: "text", maxLength: 60 });
    game.setAttribute("aria-label", t("ui.tournament_game_name", "Name of the game"));
    game.placeholder = t("ui.tournament_game_name", "Name of the game");
    const format = document.createElement("select");
    format.dataset.draft = keys[2];
    format.setAttribute("aria-label", t("ui.tournament_format", "Mode"));
    for (const [id] of TOURNAMENT_FORMATS) {
      const option = tournamentElement("option", tournamentFormatText(id));
      option.value = id;
      format.append(option);
    }
    format.value = state.tournamentDrafts[keys[2]];
    format.addEventListener("change", () => { state.tournamentDrafts[keys[2]] = format.value; });
    const size = tournamentInput(keys[3], { type: "number", min: "1", max: "16" });
    size.setAttribute("aria-label", t("ui.tournament_team_size", "Players per team"));
    format.disabled = size.disabled = item.status !== "signup";
    const form = tournamentElement("form", undefined, "files-toolbar");
    const save = tournamentElement("button", t("ui.tally_save", "Save"));
    save.type = "submit";
    form.append(title, game, format, size, save, makePartyButton(t("ui.pages_cancel", "Cancel"), () => { close(); renderTournaments(); }));
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const result = await runTournamentAction("tournament.update", {
        id: item.id, title: title.value, game: game.value, format: format.value, team_size: Number(size.value) || 1,
      });
      if (result) {
        close();
        renderTournaments();
      }
    });
    bar.append(form);
  }

  function renderTournamentSignup(view, item, manage) {
    const joined = item.entrants.some((entrant) => entrant.mine);
    const join = document.createElement("form");
    join.className = "files-toolbar";
    if (joined) {
      join.append(makePartyButton(t("ui.tournament_leave", "Withdraw"), () => runTournamentAction("tournament.leave", { id: item.id })));
    } else {
      let team = null;
      if (item.team_size > 1) {
        team = tournamentInput(`${item.id}:team`, { type: "text", maxLength: 32 });
        team.placeholder = t("ui.tournament_team_name", "Team name (new or existing)");
        join.append(team);
      }
      const button = tournamentElement("button", t("ui.tournament_join", "Join"));
      button.type = "submit";
      join.append(button);
      join.addEventListener("submit", (event) => {
        event.preventDefault();
        runTournamentAction("tournament.join", { id: item.id, ...(team ? { team: team.value } : {}) });
      });
    }
    view.append(join, tournamentElement("h3", t("ui.tournament_entrants", "Entrants ({count})").replace("{count}", String(item.entrants.length))));
    const entrants = document.createElement("ul");
    for (const entrant of item.entrants) {
      const members = item.team_size > 1 && entrant.members.length ? ` (${entrant.members.join(", ")})` : "";
      const row = tournamentElement("li", `${entrant.name}${members}`);
      if (manage) {
        row.append(" ", makePartyButton(t("ui.tournament_remove", "Remove"), () =>
          runTournamentAction("tournament.remove_entrant", { id: item.id, entrant: entrant.id })));
      }
      entrants.append(row);
    }
    view.append(entrants);
    if (!manage) return;
    const add = document.createElement("form");
    add.className = "files-toolbar";
    const name = tournamentInput(`${item.id}:guest`, { type: "text", maxLength: 32 });
    name.placeholder = t("ui.tournament_guest_name", "Guest without launcher");
    add.append(name);
    let team = null;
    if (item.team_size > 1) {
      team = tournamentInput(`${item.id}:guest-team`, { type: "text", maxLength: 32 });
      team.placeholder = t("ui.tournament_guest_team", "Into team (optional)");
      add.append(team);
    }
    const button = tournamentElement("button", t("ui.tournament_add", "Add guest"));
    button.type = "submit";
    add.append(button);
    add.addEventListener("submit", async (event) => {
      event.preventDefault();
      const result = await runTournamentAction("tournament.add_entrant", { id: item.id, name: name.value, ...(team ? { team: team.value } : {}) });
      // A refused name stays in the field.
      if (result) {
        delete state.tournamentDrafts[`${item.id}:guest`];
        renderTournaments();
      }
    });
    view.append(add, makePartyButton(t("ui.tournament_start", "Draw and start"), () =>
      runTournamentAction("tournament.start", { id: item.id })));
  }

  function renderTournamentBracket(view, item, names, manage) {
    for (const section of bracketSections(item.matches)) {
      view.append(tournamentElement("h3", tournamentSectionTitle(item.format, section.bracket)));
      const columns = tournamentElement("div", undefined, "tournament-rounds");
      // Numbered by what is shown: a round made of byes only has no column.
      for (const [index, round] of section.rounds.entries()) {
        const column = tournamentElement("div", undefined, "tournament-round");
        column.append(tournamentElement("strong", t("ui.tournament_round", "Round {number}").replace("{number}", String(index + 1))));
        for (const match of round.matches) column.append(makeTournamentMatch(item, match, names, manage));
        columns.append(column);
      }
      view.append(columns);
    }
  }

  function makeTournamentMatch(item, match, names, manage) {
    const box = tournamentElement("form", undefined, `tournament-match is-${match.status}${match.mine ? " is-mine" : ""}`);
    const key = `${item.id}:${match.id}`;
    const editing = manage && match.status === "done" && state.tournamentEdit === key;
    // Admins enter results; everyone else sees them.
    const entering = manage && (match.status === "ready" || editing);
    const inputs = [];
    for (const side of ["a", "b"]) {
      const row = tournamentElement("div", undefined, "tournament-side");
      const entrant = match[side];
      const name = tournamentElement("span", entrant ? names.get(entrant) : t("ui.tournament_open_slot", "open"));
      if (entrant && match.winner === entrant) name.className = "is-winner";
      row.append(name);
      if (entering) {
        const input = tournamentInput(`${key}:${side}`, { type: "number", min: "0", max: "9999", step: "1" });
        input.required = true;
        input.setAttribute("aria-label", t("ui.tournament_score_of", "Score of {name}").replace("{name}", names.get(entrant)));
        inputs.push(input);
        row.append(input);
      } else if (match.status === "done") {
        row.append(tournamentElement("strong", String(side === "a" ? match.score_a : match.score_b)));
      }
      box.append(row);
    }
    const closeEditor = () => {
      state.tournamentEdit = "";
      delete state.tournamentDrafts[`${key}:a`];
      delete state.tournamentDrafts[`${key}:b`];
    };
    if (entering) {
      const button = tournamentElement("button", editing ? t("ui.tournament_save", "Save result") : t("ui.tournament_enter", "Enter result"));
      button.type = "submit";
      box.append(button);
    }
    if (editing) {
      box.append(
        makePartyButton(t("ui.pages_cancel", "Cancel"), () => { closeEditor(); renderTournaments(); }),
        makePartyButton(t("ui.tournament_clear", "Delete result"), async () => {
          closeEditor();
          await runTournamentAction("tournament.clear_result", { id: item.id, match: match.id });
        }),
      );
    } else if (manage && match.status === "done") {
      box.append(makePartyButton(t("ui.tournament_edit", "Edit"), () => {
        state.tournamentEdit = key;
        state.tournamentDrafts[`${key}:a`] = String(match.score_a);
        state.tournamentDrafts[`${key}:b`] = String(match.score_b);
        renderTournaments();
      }));
    }
    box.addEventListener("submit", async (event) => {
      event.preventDefault();
      if (inputs.length !== 2) return;
      const payload = { id: item.id, match: match.id, score_a: Number(inputs[0].value), score_b: Number(inputs[1].value) };
      if (await runTournamentAction("tournament.set_result", payload)) {
        closeEditor();
        renderTournaments();
      }
    });
    return box;
  }

  function renderTournamentStandings(view, item, names) {
    const robin = item.format === "round_robin";
    view.append(tournamentElement("h3", t("ui.tournament_standings", "Standings")));
    const table = tournamentElement("table", undefined, "food-table");
    const head = [
      t("ui.tournament_rank", "Rank"), t("ui.tournament_entrant", "Name"), t("ui.tournament_played", "Played"),
      t("ui.tournament_wins", "Won"), ...(robin ? [t("ui.tournament_draws", "Drawn")] : []), t("ui.tournament_losses", "Lost"),
      t("ui.tournament_score", "Score"), ...(robin ? [t("ui.tournament_points", "Points")] : []),
    ];
    const header = document.createElement("tr");
    header.append(...head.map((text) => tournamentElement("th", text)));
    table.append(header);
    for (const row of item.standings) {
      const line = document.createElement("tr");
      const cells = [
        row.rank, names.get(row.entrant), row.played, row.wins, ...(robin ? [row.draws] : []), row.losses,
        `${row.scored}:${row.conceded}`, ...(robin ? [row.points] : []),
      ];
      line.append(...cells.map((value) => tournamentElement("td", String(value))));
      table.append(line);
    }
    view.append(table);
  }

  async function createTournament(event) {
    event.preventDefault();
    const result = await runTournamentAction("tournament.create", {
      title: tournamentNode("tournament-title-input").value,
      game: MINIGAME_CHOICES.find(([key]) => key === tournamentNode("tournament-game-choice").value)?.[1]
        || tournamentNode("tournament-game").value,
      format: tournamentNode("tournament-format").value,
      team_size: Number(tournamentNode("tournament-team-size").value) || 1,
    });
    if (result?.id) {
      state.tournamentId = result.id;
      tournamentNode("tournament-title-input").value = "";
      renderTournaments();
    }
  }

  function bindTournamentEvents() {
    onPartyEvent("tournament.changed", () => loadTournaments().catch(() => {}));
    onPartyEvent("party.resync", () => loadTournaments().catch(() => {}));
    tournamentNode("tournament-form")?.addEventListener("submit", createTournament);
    tournamentNode("tournament-game-choice")?.addEventListener("change", syncTournamentGameChoice);
  }

  // ---- LAN party info pages (LLNG-343) ----
  // A deliberately small Markdown subset. It creates elements and text nodes only:
  // HTML in a page is shown as text, never parsed.
  const MARKDOWN_INLINE = /(`[^`\n]+`)|(\*\*[^*\n]+\*\*)|(\*[^*\s][^*\n]*\*)|(\[[^\]\n]+\]\([^)\s]+\))|(https?:\/\/[^\s<>()\[\]]+)/g;

  function markdownLink(label, url) {
    // Other schemes, such as javascript: or file:, stay plain text.
    if (!/^https?:\/\//i.test(url)) return document.createTextNode(`${label} (${url})`);
    const link = document.createElement("a");
    link.href = url;
    // Navigating the launcher window itself would leave the app.
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    link.textContent = label;
    return link;
  }

  function appendInline(parent, text) {
    let last = 0;
    for (const match of text.matchAll(MARKDOWN_INLINE)) {
      if (match.index > last) parent.append(document.createTextNode(text.slice(last, match.index)));
      const [whole, code, bold, italic, link, url] = match;
      if (code) {
        const node = document.createElement("code");
        node.textContent = code.slice(1, -1);
        parent.append(node);
      } else if (bold || italic) {
        const node = document.createElement(bold ? "strong" : "em");
        appendInline(node, bold ? bold.slice(2, -2) : italic.slice(1, -1));
        parent.append(node);
      } else if (link) {
        const split = link.indexOf("](");
        parent.append(markdownLink(link.slice(1, split), link.slice(split + 2, -1)));
      } else {
        // Sentence punctuation behind a bare address is not part of it.
        const address = url.replace(/[.,;:!?]+$/, "");
        parent.append(markdownLink(address, address));
        if (address.length < url.length) parent.append(document.createTextNode(url.slice(address.length)));
      }
      last = match.index + whole.length;
    }
    if (last < text.length) parent.append(document.createTextNode(text.slice(last)));
  }

  function markdownCells(line) {
    return line.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((cell) => cell.trim());
  }

  function renderMarkdown(container, source) {
    container.replaceChildren();
    const lines = String(source || "").split("\n");
    const isTableRule = (line) => /^\s*\|?[\s:|-]*-[\s:|-]*$/.test(line || "") && String(line).includes("|");
    const startsBlock = (index) => /^(```|#{1,4}\s|>|\s*[-*+]\s|\s*\d{1,3}[.)]\s|---+\s*$)/.test(lines[index])
      || (lines[index].includes("|") && isTableRule(lines[index + 1]));
    const block = (tag, text) => {
      const node = document.createElement(tag);
      if (text !== undefined) appendInline(node, text);
      container.append(node);
      return node;
    };
    let index = 0;
    while (index < lines.length) {
      const line = lines[index];
      const heading = /^(#{1,4})\s+(.*)$/.exec(line);
      const bullet = /^\s*([-*+]|\d{1,3}[.)])\s+(.*)$/.exec(line);
      if (!line.trim()) {
        index += 1;
      } else if (line.startsWith("```")) {
        const code = [];
        for (index += 1; index < lines.length && !lines[index].startsWith("```"); index += 1) code.push(lines[index]);
        index += 1;
        const pre = block("pre");
        pre.textContent = code.join("\n");
      } else if (heading) {
        // The page title is the h2 above, so Markdown headings start at h3.
        block(`h${heading[1].length + 2}`, heading[2]);
        index += 1;
      } else if (/^---+\s*$/.test(line)) {
        block("hr");
        index += 1;
      } else if (line.includes("|") && isTableRule(lines[index + 1])) {
        const table = block("table");
        table.className = "food-table";
        const addRow = (cells, tag) => {
          const row = document.createElement("tr");
          for (const cell of cells) {
            const node = document.createElement(tag);
            appendInline(node, cell);
            row.append(node);
          }
          table.append(row);
        };
        addRow(markdownCells(line), "th");
        for (index += 2; index < lines.length && lines[index].includes("|"); index += 1) addRow(markdownCells(lines[index]), "td");
      } else if (bullet) {
        const ordered = /\d/.test(bullet[1]);
        const list = block(ordered ? "ol" : "ul");
        for (; index < lines.length; index += 1) {
          const item = /^\s*([-*+]|\d{1,3}[.)])\s+(.*)$/.exec(lines[index]);
          if (!item || /\d/.test(item[1]) !== ordered) break;
          const entry = document.createElement("li");
          appendInline(entry, item[2]);
          list.append(entry);
        }
      } else {
        const quote = line.startsWith(">");
        const node = block(quote ? "blockquote" : "p");
        // Line breaks are kept: info pages are often lists of values.
        let first = true;
        while (index < lines.length && lines[index].trim()
          && (quote ? lines[index].startsWith(">") : first || !startsBlock(index))) {
          if (!first) node.append(document.createElement("br"));
          appendInline(node, quote ? lines[index].replace(/^>\s?/, "") : lines[index]);
          first = false;
          index += 1;
        }
      }
    }
  }

  const PAGES_STATIC_TEXT = [
    ["tab-info-label", "ui.pages_tab", "Info"], ["info-empty", "ui.pages_empty", "No info page yet."],
    ["info-new", "ui.pages_new", "New page"], ["info-edit", "ui.pages_edit", "Edit"],
    ["info-up", "ui.pages_move_up", "Move up"], ["info-down", "ui.pages_move_down", "Move down"],
    ["info-delete", "ui.pages_delete", "Delete page"], ["info-title-label", "ui.pages_title_label", "Title"],
    ["info-content-label", "ui.pages_content_label", "Content (Markdown)"],
    ["info-preview-title", "ui.pages_preview", "Preview"], ["info-save", "ui.pages_save", "Save page"],
    ["info-cancel", "ui.pages_cancel", "Cancel"],
    ["info-help", "ui.pages_help", "# Heading · **bold** · *italic* · - list · 1. list · | table | · [text](https://…) · `code`"],
  ];

  function pageNode(id) {
    return document.getElementById(id);
  }

  function applyPagesText() {
    for (const [id, key, fallback] of PAGES_STATIC_TEXT) {
      const node = pageNode(id);
      if (node) node.textContent = t(key, fallback);
    }
    renderPages();
  }

  async function loadPages() {
    if (!isPartyActive()) return;
    let result;
    try {
      result = await partyAction("pages.state");
    } catch (error) {
      const status = pageNode("info-status");
      if (status) status.textContent = partyErrorText(error);
      return;
    }
    state.pages = { list: Array.isArray(result.pages) ? result.pages : [], revision: Number(result.revision) || 0 };
    renderPages();
    updatePagesBadge();
  }

  function updatePagesBadge() {
    const badge = pageNode("tab-info-badge");
    if (!badge) return;
    if (state.activeTab === "info") localStorage.setItem("llng.pages_seen", String(state.pages.revision));
    // Compared for inequality: a different server starts counting again.
    const seen = Number(localStorage.getItem("llng.pages_seen") || 0);
    badge.hidden = state.pages.list.length === 0 || seen === state.pages.revision;
  }

  function selectedPage() {
    const pages = state.pages.list;
    if (!pages.some((page) => page.id === state.pageId)) state.pageId = pages[0]?.id || "";
    return pages.find((page) => page.id === state.pageId) || null;
  }

  function renderPages() {
    const list = pageNode("info-list");
    if (!list) return;
    const canEdit = isPartyAdmin();
    // Losing the admin rights closes the editor.
    if (!canEdit) state.pageDraft = null;
    const page = selectedPage();
    const draft = state.pageDraft;
    list.replaceChildren();
    for (const entry of state.pages.list) {
      const button = makePartyButton(entry.title, () => {
        state.pageId = entry.id;
        state.pageDraft = null;
        renderPages();
      });
      button.classList.toggle("is-active", entry.id === state.pageId);
      const item = document.createElement("li");
      item.append(button);
      list.append(item);
    }
    pageNode("info-new").hidden = !canEdit;
    pageNode("info-empty").hidden = Boolean(page) || Boolean(draft);
    pageNode("info-view").hidden = !page || Boolean(draft);
    pageNode("info-editor").hidden = !draft;
    pageNode("info-tools").hidden = !canEdit;
    if (page && !draft) {
      pageNode("info-heading").textContent = page.title;
      pageNode("info-meta").textContent = t("ui.pages_meta", "Last changed by {name} on {date}")
        .replace("{name}", page.editor)
        .replace("{date}", new Date(page.updated).toLocaleString(state.locale, { dateStyle: "short", timeStyle: "short" }));
      renderMarkdown(pageNode("info-content"), page.content);
      const position = state.pages.list.indexOf(page);
      pageNode("info-up").disabled = position <= 0;
      pageNode("info-down").disabled = position >= state.pages.list.length - 1;
    }
  }

  function editPage(page) {
    state.pageDraft = { id: page?.id || "", base_revision: page?.revision || 0 };
    pageNode("info-title").value = page?.title || "";
    pageNode("info-source").value = page?.content || "";
    pageNode("info-status").textContent = "";
    renderMarkdown(pageNode("info-preview"), page?.content || "");
    renderPages();
  }

  async function savePage(event) {
    event.preventDefault();
    const draft = state.pageDraft;
    if (!draft) return;
    try {
      const result = await partyAction("pages.save", {
        ...(draft.id ? { id: draft.id, base_revision: draft.base_revision } : {}),
        title: pageNode("info-title").value,
        content: pageNode("info-source").value,
      });
      state.pageDraft = null;
      state.pageId = result.page?.id || state.pageId;
      pageNode("info-status").textContent = "";
    } catch (error) {
      // The editor stays open so no typed text is lost.
      pageNode("info-status").textContent = partyErrorText(error);
      return;
    }
    await loadPages();
  }

  async function runPageAction(type, payload) {
    try {
      await partyAction(type, payload);
      pageNode("info-status").textContent = "";
    } catch (error) {
      pageNode("info-status").textContent = partyErrorText(error);
    }
    await loadPages();
  }

  function bindPagesEvents() {
    onPartyEvent("pages.changed", () => loadPages().catch(() => {}));
    onPartyEvent("party.resync", () => loadPages().catch(() => {}));
    pageNode("info-new")?.addEventListener("click", () => editPage(null));
    pageNode("info-edit")?.addEventListener("click", () => editPage(selectedPage()));
    pageNode("info-up")?.addEventListener("click", () => runPageAction("pages.move", { id: state.pageId, step: -1 }));
    pageNode("info-down")?.addEventListener("click", () => runPageAction("pages.move", { id: state.pageId, step: 1 }));
    pageNode("info-delete")?.addEventListener("click", async () => {
      const page = selectedPage();
      if (!page) return;
      if (!await askConfirm(t("ui.pages_delete_confirm", "Delete the page \"{title}\" for everyone?").replace("{title}", page.title), { danger: true })) return;
      runPageAction("pages.delete", { id: page.id });
    });
    pageNode("info-editor")?.addEventListener("submit", savePage);
    pageNode("info-source")?.addEventListener("input", () => renderMarkdown(pageNode("info-preview"), pageNode("info-source").value));
    pageNode("info-cancel")?.addEventListener("click", () => {
      state.pageDraft = null;
      pageNode("info-status").textContent = "";
      renderPages();
    });
  }

  // ---- LAN party shared files (LLNG-342) ----
  const FILES_DELETE_BATCH = 500;
  const FILES_GIB = 1024 ** 3;
  const FILES_ELEMENT_IDS = {
    filesUsage: "files-usage", filesDropZone: "files-drop-zone", filesInput: "files-input",
    filesUploadList: "files-upload-list", filesStatus: "files-status", filesEmpty: "files-empty",
    filesTable: "files-table", filesBody: "files-body", filesSelectAll: "files-select-all",
    filesDeleteSelected: "files-delete-selected", filesSettings: "lan-party-files-settings",
    filesSettingsDir: "lan-party-files-dir", filesSettingsQuota: "lan-party-files-quota",
    filesSettingsMax: "lan-party-files-max", filesSettingsSave: "lan-party-files-save",
    filesSettingsStatus: "lan-party-files-status",
    filesFilterUploader: "files-filter-uploader", filesFilterName: "files-filter-name",
    filesPath: "files-path", filesFolderForm: "files-folder-form", filesFolderName: "files-folder-name",
    filesMoveTarget: "files-move-target", filesMoveSelected: "files-move-selected",
    filesPreviewBox: "files-preview", filesPreviewName: "files-preview-name", filesPreviewMeta: "files-preview-meta",
    filesPreviewNote: "files-preview-note", filesPreviewBody: "files-preview-body",
    filesPreviewClose: "files-preview-close", filesPreviewDownload: "files-preview-download",
  };
  const FILES_STATIC_TEXT = [
    ["tab-files-label", "ui.files_tab", "Files"], ["files-title", "ui.files_title", "Shared files"],
    ["files-drop-title", "ui.files_drop_title", "Drop files here"], ["files-drop-hint", "ui.files_drop_hint", "or click to choose files"],
    ["files-select-all-label", "ui.files_select_all", "Select all"],
    ["files-filter-uploader-label", "ui.files_filter_uploader", "Uploaded by"],
    ["files-filter-name-label", "ui.files_search", "Search"], ["files-col-name", "ui.files_col_name", "File"],
    ["files-col-size", "ui.files_col_size", "Size"], ["files-col-uploader", "ui.files_col_uploader", "Uploaded by"],
    ["files-col-date", "ui.files_col_date", "Uploaded"],
    ["files-folder-create", "ui.files_folder_create", "New folder"], ["files-move-label", "ui.files_move_to", "Move to"],
    ["files-move-selected", "ui.files_move", "Move"], ["files-preview-close", "ui.files_preview_close", "Close"],
    ["files-preview-download", "ui.files_download", "Download"],
    ["lan-party-files-dir-label", "ui.files_storage_dir", "Folder for shared files"],
    ["lan-party-files-quota-label", "ui.files_quota", "Total space (GB)"],
    ["lan-party-files-max-label", "ui.files_max_file", "Largest single file (GB)"],
    ["lan-party-files-save", "ui.files_settings_save", "Save file sharing settings"],
  ];
  const PARTY_ADMIN_STATIC_TEXT = [
    ["party-admin-title", "ui.party_admin_title", "LAN party admin"],
    ["party-admin-food-note", "ui.party_admin_food_note", "This is not the food admin password; that one is entered under Food admin in the Food tab."],
    ["party-admin-password-label", "ui.party_admin_password", "Admin password"],
    ["party-admin-submit", "ui.food_login", "Log in"], ["party-admin-logout", "ui.food_logout", "Log out"],
    ["lan-party-admin-password-label", "ui.party_admin_new_password", "New admin password (at least 6 characters)"],
    ["lan-party-admin-save", "ui.party_admin_password_save", "Set admin password"],
    ["lan-party-admin-remove", "ui.party_admin_password_remove", "Remove admin password"],
    ["party-limits-title", "ui.party_limits_title", "Shared file limits"],
    ["party-limits-quota-label", "ui.files_quota", "Total space (GB)"],
    ["party-limits-max-label", "ui.files_max_file", "Largest single file (GB)"],
    ["party-limits-save", "ui.files_settings_save", "Save file sharing settings"],
    ["server-remote-title", "ui.server_remote_title", "Server settings"],
    ["server-remote-hint", "ui.server_remote_hint", "This server runs without a window (LLNG Headless). Its settings are changed here."],
    ["server-remote-nickname-label", "ui.server_remote_nickname", "Name of the server"],
    ["server-remote-library-label", "ui.server_remote_library", "Library folder on the server"],
    ["server-remote-autosync-label", "ui.server_remote_autosync", "Start sync automatically"],
    ["server-remote-stats-label", "ui.server_remote_stats", "Send LAN statistics"],
    ["server-remote-save", "ui.server_remote_save", "Save server settings"],
    ["server-remote-synconly-label", "ui.server_remote_sync_only", "Only download, never install"],
    ["server-remote-pause-label", "ui.server_remote_pause", "Pause sync while playing"],
    ["server-remote-beamer-label", "ui.beamer_view", "Big screen view (projector, TV)"],
    ["server-remote-beamer-hint", "ui.beamer_view_hint", "A web page without login: everyone in the LAN can see the chat, nicknames and the current song there."],
    ["server-remote-beamer-language-label", "ui.beamer_language", "Language of the big screen view"],
    ["beamer-view-label", "ui.beamer_view", "Big screen view (projector, TV)"],
    ["beamer-view-hint", "ui.beamer_view_hint", "A web page without login: everyone in the LAN can see the chat, nicknames and the current song there."],
    ["beamer-language-label", "ui.beamer_language", "Language of the big screen view"],
    ["server-games-title", "ui.server_games_title", "Games on the server"],
    ["server-games-refresh", "ui.server_games_show", "Show or refresh the list"],
    ["party-devices-title", "ui.party_devices_title", "Devices"],
    ["kids-games-title", "ui.kids_games_title", "Kids list"],
    ["kids-games-hint", "ui.kids_games_hint", "Devices set as a child only see these games. New games stay hidden until ticked here."],
    ["kids-games-search-label", "ui.downloads_search", "Search"],
    ["kids-games-save", "ui.kids_games_save", "Save kids list"],
    ["game-lists-title", "ui.game_lists_title", "Game lists"],
    ["lan-server-assets-search-label", "ui.downloads_search", "Search"],
    ["lan-server-assets-save", "settings.lan_server_save", "Save server settings"],
    ["kids-mode-badge", "ui.kids_mode", "Kids mode"],
  ];
  let filesElementsBound = false;
  let filesReloadTimer = 0;
  let filesUploadRunning = false;

  function ensureFilesElements() {
    if (filesElementsBound) return;
    filesElementsBound = true;
    for (const [key, id] of Object.entries(FILES_ELEMENT_IDS)) {
      if (!el[key]) el[key] = document.getElementById(id);
    }
  }

  function applyFilesText() {
    ensureFilesElements();
    for (const [id, key, fallback] of FILES_STATIC_TEXT) {
      const node = document.getElementById(id);
      if (node) node.textContent = t(key, fallback);
    }
    el.filesFolderName?.setAttribute("placeholder", t("ui.files_folder_name", "Folder name"));
    renderFiles();
    renderFileUploads();
  }

  function applyPartyAdminText() {
    for (const [id, key, fallback] of PARTY_ADMIN_STATIC_TEXT) {
      const node = document.getElementById(id);
      if (node) node.textContent = t(key, fallback);
    }
    renderPartyAdminBox();
    renderPartyDevices();
  }

  async function loadFiles() {
    if (!isPartyActive()) return;
    ensureFilesElements();
    try {
      const result = await partyAction("files.state");
      state.files = result.files || null;
    } catch (error) {
      if (el.filesStatus) el.filesStatus.textContent = partyErrorText(error);
      return;
    }
    renderFiles();
    renderFilesSettings();
  }

  function scheduleFilesReload() {
    clearTimeout(filesReloadTimer);
    filesReloadTimer = window.setTimeout(() => loadFiles().catch(() => {}), 150);
  }

  function sharedFiles() {
    const files = Array.isArray(state.files?.files) ? state.files.files : [];
    return [...files].sort((a, b) => Number(b.created) - Number(a.created));
  }

  function sharedFolders() {
    const folders = Array.isArray(state.files?.folders) ? state.files.folders : [];
    return [...folders].sort((a, b) => String(a.name).localeCompare(String(b.name), state.locale, { numeric: true }));
  }

  function folderPath(id) {
    const byId = new Map(sharedFolders().map((folder) => [folder.id, folder]));
    const path = [];
    // The length guard also ends a loop that damaged data could contain.
    for (let folder = byId.get(id); folder && path.length < 10; folder = byId.get(folder.parent)) path.unshift(folder);
    return path;
  }

  function folderLabel(id) {
    return folderPath(id).map((folder) => folder.name).join(" / ") || t("ui.files_root", "All files");
  }

  function filesSearching() {
    return Boolean(state.filesFilter.uploader || state.filesFilter.name.trim());
  }

  function searchMatches(name) {
    // Every word must occur, in any order.
    const text = String(name).toLocaleLowerCase();
    return state.filesFilter.name.toLocaleLowerCase().split(/\s+/).filter(Boolean).every((word) => text.includes(word));
  }

  function visibleFiles() {
    const { uploader } = state.filesFilter;
    // Searching covers all folders; otherwise only the open one is listed.
    return sharedFiles().filter((file) => (filesSearching()
      ? (!uploader || file.uploader_id === uploader) && searchMatches(file.name)
      : (file.folder || "") === state.filesFolder));
  }

  function visibleFolders() {
    if (!filesSearching()) return sharedFolders().filter((folder) => (folder.parent || "") === state.filesFolder);
    if (state.filesFilter.uploader) return [];
    return sharedFolders().filter((folder) => searchMatches(folder.name));
  }

  function openFilesFolder(id) {
    state.filesFolder = id;
    state.filesFilter = { uploader: "", name: "" };
    if (el.filesFilterName) el.filesFilterName.value = "";
    state.filesSelected.clear();
    renderFiles();
  }

  function renderFilesPath() {
    el.filesPath.replaceChildren();
    if (filesSearching()) {
      el.filesPath.textContent = t("ui.files_search_results", "Search results from all folders");
    } else {
      el.filesPath.append(makePartyButton(t("ui.files_root", "All files"), () => openFilesFolder("")));
      for (const folder of folderPath(state.filesFolder)) {
        el.filesPath.append(" / ", makePartyButton(folder.name, () => openFilesFolder(folder.id)));
      }
    }
    el.filesFolderForm.hidden = filesSearching();
    const chosen = el.filesMoveTarget.value;
    const options = [{ id: "" }, ...sharedFolders()].map((folder) => {
      const option = document.createElement("option");
      option.value = folder.id;
      option.textContent = folderLabel(folder.id);
      return option;
    });
    options.sort((a, b) => (a.value === "" ? -1 : b.value === "" ? 1 : a.textContent.localeCompare(b.textContent, state.locale)));
    el.filesMoveTarget.replaceChildren(...options);
    el.filesMoveTarget.value = options.some((option) => option.value === chosen) ? chosen : "";
  }

  function makeFolderRow(folder) {
    const row = document.createElement("tr");
    row.className = "files-folder-row";
    const nameCell = document.createElement("td");
    const open = makePartyButton(`📁 ${folder.name}`, () => openFilesFolder(folder.id));
    open.className = "files-link";
    nameCell.append(open);
    if (filesSearching() && folder.parent) nameCell.append(makeFileHint(folderLabel(folder.parent)));
    const inside = sharedFiles().filter((file) => folderPath(file.folder).some((entry) => entry.id === folder.id));
    const actions = document.createElement("td");
    if (folder.can_edit) {
      actions.append(
        makePartyButton(t("ui.files_folder_rename", "Rename"), () => renameSharedFolder(folder)),
        makePartyButton(t("ui.food_delete", "Delete"), () => deleteSharedFolder(folder)),
      );
    }
    row.append(
      document.createElement("td"), nameCell,
      makeFoodCell(inside.length ? formatBytes(inside.reduce((sum, file) => sum + (Number(file.size) || 0), 0)) : "–"),
      makeFoodCell(folder.creator), makeFoodCell(""), actions,
    );
    return row;
  }

  function makeFileHint(text) {
    const hint = document.createElement("span");
    hint.className = "files-path-hint";
    hint.textContent = text;
    return hint;
  }

  async function runFolderAction(type, payload) {
    try {
      await partyAction(type, payload);
      el.filesStatus.textContent = "";
      return true;
    } catch (error) {
      el.filesStatus.textContent = partyErrorText(error);
      return false;
    } finally {
      await loadFiles();
    }
  }

  async function createSharedFolder(event) {
    event.preventDefault();
    const name = el.filesFolderName.value.trim();
    if (!name) return;
    if (await runFolderAction("files.folder_create", { name, parent: state.filesFolder })) el.filesFolderName.value = "";
  }

  async function renameSharedFolder(folder) {
    const name = await window.LLNGDialog.prompt(t("ui.files_folder_rename_prompt", "New name for the folder"), folder.name);
    if (name && name.trim() && name !== folder.name) runFolderAction("files.folder_rename", { id: folder.id, name });
  }

  async function deleteSharedFolder(folder) {
    if (!await askConfirm(t("ui.files_folder_delete_confirm", "Delete the folder \"{name}\"?").replace("{name}", folder.name), { danger: true })) return;
    runFolderAction("files.folder_delete", { id: folder.id });
  }

  async function moveSharedFiles() {
    const ids = [...state.filesSelected];
    if (!ids.length) return;
    if (await runFolderAction("files.move", { ids: ids.slice(0, FILES_DELETE_BATCH), folder: el.filesMoveTarget.value })) {
      state.filesSelected.clear();
      renderFiles();
    }
  }

  // ---- preview of text, table and image files (LLNG-375) ----
  const PREVIEW_IMAGE_TYPES = { png: "image/png", jpg: "image/jpeg", jpeg: "image/jpeg", gif: "image/gif", webp: "image/webp", bmp: "image/bmp" };
  const PREVIEW_TEXT_BYTES = 256 * 1024;
  const PREVIEW_IMAGE_BYTES = 25 * 1024 * 1024;
  const PREVIEW_CSV_ROWS = 200;
  const PREVIEW_CSV_COLUMNS = 30;
  // Characters 128-255 of the DOS code page that .nfo art is drawn with.
  const CP437_HIGH = "ÇüéâäàåçêëèïîìÄÅÉæÆôöòûùÿÖÜ¢£¥₧ƒáíóúñÑªº¿⌐¬½¼¡«»░▒▓│┤╡╢╖╕╣║╗╝╜╛┐└┴┬├─┼╞╟╚╔╩╦╠═╬╧╨╤╥╙╘╒╓╫╪┘┌█▄▌▐▀αßΓπΣσµτΦΘΩδ∞φε∩≡±≥≤⌠⌡÷≈°∙·√ⁿ²■\u00a0";
  let filesPreviewRequest = null;
  let filesPreviewUrl = "";

  function previewKind(name) {
    const extension = /\.([a-z0-9]+)$/i.exec(String(name))?.[1].toLowerCase() || "";
    if (Object.prototype.hasOwnProperty.call(PREVIEW_IMAGE_TYPES, extension)) return { kind: "image", extension };
    if (extension === "csv") return { kind: "csv", extension };
    if (["txt", "nfo", "info"].includes(extension)) return { kind: "text", extension };
    return null;
  }

  function decodePreviewText(bytes, extension, truncated) {
    if (bytes[0] === 0xff && bytes[1] === 0xfe) return new TextDecoder("utf-16le").decode(bytes);
    if (bytes[0] === 0xfe && bytes[1] === 0xff) return new TextDecoder("utf-16be").decode(bytes);
    try {
      // "stream" tolerates a character cut in half by the size limit.
      return new TextDecoder("utf-8", { fatal: true }).decode(bytes, { stream: truncated });
    } catch (_err) {
      if (extension !== "nfo" && extension !== "info") return new TextDecoder("windows-1252").decode(bytes);
      return Array.from(bytes, (byte) => (byte < 128 ? String.fromCharCode(byte) : CP437_HIGH[byte - 128])).join("");
    }
  }

  function parseCsv(text) {
    const firstLine = text.slice(0, text.indexOf("\n") + 1 || text.length);
    // German spreadsheets write semicolons, so take whichever occurs most.
    const delimiter = [";", ",", "\t"].reduce((best, candidate) =>
      (firstLine.split(candidate).length > firstLine.split(best).length ? candidate : best));
    const rows = [];
    let row = [];
    let cell = "";
    let quoted = false;
    for (let index = 0; index < text.length && rows.length < PREVIEW_CSV_ROWS; index += 1) {
      const char = text[index];
      if (quoted) {
        if (char !== "\"") cell += char;
        else if (text[index + 1] === "\"") { cell += "\""; index += 1; } else quoted = false;
      } else if (char === "\"" && cell === "") {
        quoted = true;
      } else if (char === delimiter) {
        row.push(cell);
        cell = "";
      } else if (char === "\n") {
        rows.push([...row, cell]);
        row = [];
        cell = "";
      } else if (char !== "\r") {
        cell += char;
      }
    }
    if ((cell || row.length) && rows.length < PREVIEW_CSV_ROWS) rows.push([...row, cell]);
    return rows.map((cells) => cells.slice(0, PREVIEW_CSV_COLUMNS));
  }

  async function readPreviewBytes(response, limit) {
    // Stops after the limit instead of loading a huge file into the page.
    const reader = response.body.getReader();
    const chunks = [];
    let length = 0;
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      chunks.push(value);
      length += value.length;
      if (length > limit) {
        reader.cancel().catch(() => {});
        break;
      }
    }
    const bytes = new Uint8Array(length);
    chunks.reduce((offset, chunk) => { bytes.set(chunk, offset); return offset + chunk.length; }, 0);
    return { bytes: bytes.subarray(0, limit), truncated: length > limit };
  }

  function clearFilesPreview() {
    filesPreviewRequest?.abort();
    filesPreviewRequest = null;
    if (filesPreviewUrl) URL.revokeObjectURL(filesPreviewUrl);
    filesPreviewUrl = "";
    el.filesPreviewBody.replaceChildren();
    el.filesPreviewNote.textContent = "";
  }

  function closeFilesPreview() {
    if (!state.filesPreview) return;
    state.filesPreview = "";
    clearFilesPreview();
    el.filesPreviewBox.hidden = true;
    for (const row of el.filesBody.querySelectorAll("tr.is-previewed")) row.classList.remove("is-previewed");
  }

  async function openFilesPreview(file) {
    const type = previewKind(file.name);
    if (!type) {
      closeFilesPreview();
      return;
    }
    clearFilesPreview();
    state.filesPreview = file.id;
    renderFiles();
    el.filesPreviewBox.hidden = false;
    el.filesPreviewName.textContent = file.name;
    el.filesPreviewMeta.textContent = `${formatBytes(file.size)} · ${file.uploader} · ${folderLabel(file.folder)}`;
    if (type.kind === "image" && Number(file.size) > PREVIEW_IMAGE_BYTES) {
      el.filesPreviewNote.textContent = t("ui.files_preview_too_large", "This image is too large for the preview. Download it instead.");
      return;
    }
    const request = new AbortController();
    filesPreviewRequest = request;
    el.filesPreviewNote.textContent = t("ui.files_preview_loading", "Loading preview…");
    try {
      const response = await fetch(`/party/shared/${encodeURIComponent(file.id)}`, { cache: "no-store", signal: request.signal });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const limit = type.kind === "image" ? PREVIEW_IMAGE_BYTES : PREVIEW_TEXT_BYTES;
      const { bytes, truncated } = await readPreviewBytes(response, limit);
      // Another file may have been clicked meanwhile.
      if (filesPreviewRequest !== request) return;
      showPreviewContent(type, bytes, truncated);
    } catch (_error) {
      if (filesPreviewRequest !== request) return;
      el.filesPreviewNote.textContent = t("ui.files_preview_failed", "The preview could not be loaded.");
    }
  }

  function showPreviewContent(type, bytes, truncated) {
    el.filesPreviewNote.textContent = truncated ? t("ui.files_preview_truncated", "Only the beginning is shown.") : "";
    if (type.kind === "image") {
      const image = document.createElement("img");
      filesPreviewUrl = URL.createObjectURL(new Blob([bytes], { type: PREVIEW_IMAGE_TYPES[type.extension] }));
      image.addEventListener("error", () => {
        el.filesPreviewNote.textContent = t("ui.files_preview_failed", "The preview could not be loaded.");
        image.remove();
      });
      image.src = filesPreviewUrl;
      image.alt = el.filesPreviewName.textContent;
      el.filesPreviewBody.replaceChildren(image);
      return;
    }
    const text = decodePreviewText(bytes, type.extension, truncated).replace(/\r\n?/g, "\n");
    if (type.kind === "csv") {
      const table = document.createElement("table");
      table.className = "food-table";
      const rows = parseCsv(text);
      rows.forEach((cells, index) => {
        const row = document.createElement("tr");
        for (const value of cells) {
          const cell = document.createElement(index === 0 ? "th" : "td");
          cell.textContent = value;
          row.append(cell);
        }
        table.append(row);
      });
      if (rows.length === PREVIEW_CSV_ROWS) el.filesPreviewNote.textContent = t("ui.files_preview_truncated", "Only the beginning is shown.");
      el.filesPreviewBody.replaceChildren(table);
      return;
    }
    const pre = document.createElement("pre");
    // ASCII art only lines up without wrapping.
    pre.className = type.extension === "nfo" || type.extension === "info" ? "is-art" : "";
    pre.textContent = text;
    el.filesPreviewBody.replaceChildren(pre);
  }

  function renderFileFilter() {
    if (!el.filesFilterUploader) return;
    const uploaders = new Map();
    for (const file of sharedFiles()) {
      const entry = uploaders.get(file.uploader_id) || { name: file.uploader, count: 0, size: 0 };
      entry.count += 1;
      entry.size += Number(file.size) || 0;
      uploaders.set(file.uploader_id, entry);
    }
    if (!uploaders.has(state.filesFilter.uploader)) state.filesFilter.uploader = "";
    const all = document.createElement("option");
    all.value = "";
    all.textContent = t("ui.files_filter_everyone", "Everyone");
    el.filesFilterUploader.replaceChildren(all);
    for (const [id, entry] of [...uploaders].sort((a, b) => a[1].name.localeCompare(b[1].name, state.locale))) {
      const option = document.createElement("option");
      option.value = id;
      option.textContent = t("ui.files_filter_option", "{name} ({count} · {size})")
        .replace("{name}", entry.name).replace("{count}", String(entry.count)).replace("{size}", formatBytes(entry.size));
      el.filesFilterUploader.append(option);
    }
    el.filesFilterUploader.value = state.filesFilter.uploader;
  }

  function renderFiles() {
    if (!el.filesBody) return;
    renderFileFilter();
    // Someone else may have deleted the open folder or the previewed file.
    if (state.filesFolder && !sharedFolders().some((folder) => folder.id === state.filesFolder)) state.filesFolder = "";
    if (state.filesPreview && !sharedFiles().some((file) => file.id === state.filesPreview)) closeFilesPreview();
    renderFilesPath();
    const files = visibleFiles();
    const folders = visibleFolders();
    const deletable = files.filter((file) => file.can_delete);
    // Drop selections that vanished, are filtered out or may not be deleted anymore.
    const allowed = new Set(deletable.map((file) => file.id));
    for (const id of [...state.filesSelected]) {
      if (!allowed.has(id)) state.filesSelected.delete(id);
    }
    el.filesUsage.textContent = state.files
      ? t("ui.files_usage", "{used} of {quota} used · up to {max} per file")
        .replace("{used}", formatBytes(state.files.used_bytes))
        .replace("{quota}", formatBytes(state.files.quota_bytes))
        .replace("{max}", formatBytes(state.files.max_file_bytes))
      : "";
    el.filesEmpty.textContent = filesSearching()
      ? t("ui.files_filter_empty", "No file matches the filter.")
      : state.filesFolder
        ? t("ui.files_folder_empty", "This folder is empty.")
        : t("ui.files_empty", "Nobody has shared a file yet.");
    el.filesEmpty.hidden = files.length + folders.length > 0;
    el.filesTable.hidden = files.length + folders.length === 0;
    el.filesBody.replaceChildren();
    for (const folder of folders) el.filesBody.append(makeFolderRow(folder));
    for (const file of files) el.filesBody.append(makeFileRow(file));
    renderFileSelection(deletable.length);
  }

  function renderFileSelection(deletableCount = visibleFiles().filter((file) => file.can_delete).length) {
    const selected = state.filesSelected.size;
    el.filesSelectAll.disabled = deletableCount === 0;
    el.filesSelectAll.checked = deletableCount > 0 && selected === deletableCount;
    el.filesSelectAll.indeterminate = selected > 0 && selected < deletableCount;
    el.filesDeleteSelected.disabled = selected === 0;
    el.filesDeleteSelected.textContent = t("ui.files_delete_selected", "Delete selected ({count})").replace("{count}", String(selected));
    el.filesMoveSelected.disabled = selected === 0;
  }

  function makeFileRow(file) {
    const row = document.createElement("tr");
    const selectCell = document.createElement("td");
    const select = document.createElement("input");
    select.type = "checkbox";
    select.disabled = !file.can_delete;
    select.checked = state.filesSelected.has(file.id);
    select.setAttribute("aria-label", t("ui.files_select_one", "Select {name}").replace("{name}", file.name));
    select.addEventListener("change", () => {
      if (select.checked) state.filesSelected.add(file.id);
      else state.filesSelected.delete(file.id);
      renderFileSelection();
    });
    selectCell.append(select);
    let nameCell = makeFoodCell(file.name);
    if (previewKind(file.name)) {
      // A button, so the preview also opens by keyboard.
      nameCell = document.createElement("td");
      const open = makePartyButton(file.name, () => openFilesPreview(file));
      open.className = "files-link";
      nameCell.append(open);
    }
    row.classList.toggle("is-previewed", state.filesPreview === file.id);
    row.addEventListener("click", (event) => {
      if (!event.target.closest("button, input, a, select")) openFilesPreview(file);
    });
    if (file.executable) {
      const badge = document.createElement("span");
      badge.className = "files-exec-badge";
      badge.textContent = t("ui.files_executable", "Program");
      nameCell.append(" ", badge);
    }
    if (filesSearching()) nameCell.append(makeFileHint(folderLabel(file.folder)));
    const created = new Date(Number(file.created) || 0);
    const uploader = file.mine ? t("ui.files_uploader_you", "{name} (you)").replace("{name}", file.uploader) : file.uploader;
    const actions = document.createElement("td");
    actions.append(makePartyButton(t("ui.files_download", "Download"), () => downloadSharedFile(file)));
    if (file.can_delete) {
      actions.append(makePartyButton(t("ui.food_delete", "Delete"), () => deleteSharedFiles([file.id], file.name)));
    }
    row.append(
      selectCell, nameCell, makeFoodCell(formatBytes(file.size)), makeFoodCell(uploader),
      makeFoodCell(created.toLocaleString(state.locale, { dateStyle: "short", timeStyle: "short" })), actions,
    );
    return row;
  }

  async function downloadSharedFile(file) {
    if (file.executable && !await askConfirm(
      t("ui.files_executable_confirm", "\"{name}\" is a program or script from {uploader}. It can harm this computer. Download it only if you trust this person. Continue?")
        .replace("{name}", file.name).replace("{uploader}", file.uploader),
      { danger: true },
    )) return;
    const link = document.createElement("a");
    link.href = `/party/shared/${encodeURIComponent(file.id)}`;
    link.download = file.name;
    document.body.append(link);
    link.click();
    link.remove();
    el.filesStatus.textContent = t("ui.files_download_started", "Download of {name} started. It is saved in your browser's download folder.").replace("{name}", file.name);
  }

  async function deleteSharedFiles(ids, name = "") {
    if (!ids.length) return;
    const question = name
      ? t("ui.files_delete_one_confirm", "Delete \"{name}\" for everyone?").replace("{name}", name)
      : t("ui.files_delete_many_confirm", "Delete {count} files for everyone?").replace("{count}", String(ids.length));
    if (!await askConfirm(question, { danger: true })) return;
    let deleted = 0;
    try {
      for (let start = 0; start < ids.length; start += FILES_DELETE_BATCH) {
        const result = await partyAction("files.delete", { ids: ids.slice(start, start + FILES_DELETE_BATCH) });
        deleted += Number(result.deleted || 0);
      }
      el.filesStatus.textContent = deleted < ids.length
        ? t("ui.files_deleted_partly", "{deleted} of {count} files deleted.")
          .replace("{deleted}", String(deleted)).replace("{count}", String(ids.length))
        : "";
    } catch (error) {
      el.filesStatus.textContent = partyErrorText(error);
    }
    scheduleFilesReload();
  }

  function queueSharedUploads(files, skippedFolders = 0) {
    // The folder that was open at the time of the drop.
    const folder = state.filesFolder;
    // Finished entries from earlier batches are cleared; failed ones stay readable until then.
    state.filesUploads = state.filesUploads.filter((entry) => entry.status === "waiting" || entry.status === "uploading");
    for (const file of files) {
      state.filesUploads.push({ file, folder, name: file.name, status: "waiting", progress: 0, message: "", request: null });
    }
    el.filesStatus.textContent = skippedFolders
      ? t("ui.files_folders_skipped", "Folders cannot be uploaded. Pack them into an archive first.")
      : "";
    renderFileUploads();
    runSharedUploads().catch(() => {});
  }

  async function checkSharedUpload(entry) {
    // A large batch of small files can hit the server's request limit; wait and ask again.
    for (let attempt = 1; ; attempt += 1) {
      try {
        await partyAction("files.check", { name: entry.name, size: entry.file.size, folder: entry.folder });
        return;
      } catch (error) {
        if (error?.message !== "party_rate_limited" || attempt >= 10) throw error;
        await new Promise((resolve) => window.setTimeout(resolve, 500));
      }
    }
  }

  async function runSharedUploads() {
    if (filesUploadRunning) return;
    filesUploadRunning = true;
    try {
      let entry = state.filesUploads.find((item) => item.status === "waiting");
      while (entry) {
        entry.status = "uploading";
        renderFileUploads();
        try {
          // Ask first, so a refused file is never sent over the LAN.
          await checkSharedUpload(entry);
          if (entry.status !== "cancelled") await sendSharedFile(entry);
          if (entry.status !== "cancelled") entry.status = "done";
        } catch (error) {
          if (entry.status !== "cancelled") {
            entry.status = "failed";
            entry.message = partyErrorText(error);
          }
        }
        entry.request = null;
        renderFileUploads();
        scheduleFilesReload();
        entry = state.filesUploads.find((item) => item.status === "waiting");
      }
    } finally {
      filesUploadRunning = false;
    }
  }

  function sendSharedFile(entry) {
    // XMLHttpRequest because fetch() reports no upload progress.
    return new Promise((resolve, reject) => {
      const request = new XMLHttpRequest();
      entry.request = request;
      request.open("POST", `/party/shared?name=${encodeURIComponent(entry.name)}&folder=${encodeURIComponent(entry.folder || "")}`);
      request.setRequestHeader("X-LLNG-Upload", "1");
      request.setRequestHeader("Content-Type", "application/octet-stream");
      request.upload.addEventListener("progress", (event) => {
        if (!event.lengthComputable) return;
        entry.progress = Math.floor((event.loaded / event.total) * 100);
        renderFileUploads();
      });
      request.addEventListener("load", () => {
        let result = {};
        try {
          result = JSON.parse(request.responseText).result || {};
        } catch (_err) {
          result = {};
        }
        if (result.ok) resolve();
        else reject(new Error(result.message || "party_action_failed"));
      });
      request.addEventListener("error", () => reject(new Error("party_files_upload_incomplete")));
      request.addEventListener("abort", () => reject(new Error("party_files_upload_incomplete")));
      request.send(entry.file);
    });
  }

  function cancelSharedUpload(entry) {
    entry.status = "cancelled";
    entry.request?.abort();
    state.filesUploads = state.filesUploads.filter((item) => item !== entry);
    renderFileUploads();
  }

  function fileUploadText(entry) {
    if (entry.status === "done") return t("ui.files_upload_done", "Uploaded");
    if (entry.status === "failed") return entry.message;
    if (entry.status === "waiting") return t("ui.files_upload_waiting", "Waiting");
    return `${entry.progress} %`;
  }

  function renderFileUploads() {
    if (!el.filesUploadList) return;
    el.filesUploadList.replaceChildren();
    for (const entry of state.filesUploads) {
      const item = document.createElement("li");
      item.className = `files-upload is-${entry.status}`;
      const name = document.createElement("span");
      name.textContent = entry.name;
      const progress = document.createElement("progress");
      progress.max = 100;
      progress.value = entry.status === "done" ? 100 : entry.progress;
      const status = document.createElement("span");
      status.textContent = fileUploadText(entry);
      item.append(name, progress, status);
      if (entry.status === "waiting" || entry.status === "uploading") {
        item.append(makePartyButton(t("ui.files_upload_cancel", "Cancel"), () => cancelSharedUpload(entry)));
      }
      el.filesUploadList.append(item);
    }
  }

  function dragCarriesFiles(event) {
    return Array.from(event.dataTransfer?.types || []).includes("Files");
  }

  function onFilesDropped(event) {
    if (!dragCarriesFiles(event)) return;
    event.preventDefault();
    el.filesDropZone.classList.toggle("is-dragover", false);
    // Entries must be read synchronously; they are gone after the event handler.
    const items = Array.from(event.dataTransfer.items || []).filter((item) => item.kind === "file");
    const folders = new Set();
    items.forEach((item, index) => {
      if (item.webkitGetAsEntry?.()?.isDirectory) folders.add(index);
    });
    const files = Array.from(event.dataTransfer.files || []).filter((_file, index) => !folders.has(index));
    queueSharedUploads(files, folders.size);
  }

  function renderFilesSettings() {
    if (!el.filesSettings || !state.files) return;
    const fill = (node, value) => {
      if (node && document.activeElement !== node) node.value = value;
    };
    const gib = (bytes) => String(Math.round((bytes / FILES_GIB) * 100) / 100);
    fill(document.getElementById("party-limits-quota"), gib(state.files.quota_bytes));
    fill(document.getElementById("party-limits-max"), gib(state.files.max_file_bytes));
    if (!state.files.is_admin) return;
    fill(el.filesSettingsDir, String(state.files.storage_dir || ""));
    fill(el.filesSettingsQuota, gib(state.files.quota_bytes));
    fill(el.filesSettingsMax, gib(state.files.max_file_bytes));
  }

  function gibInputBytes(node) {
    return Math.round(Number(String(node.value).replace(",", ".")) * FILES_GIB) || 0;
  }

  async function saveFilesSettings() {
    try {
      const result = await partyAction("files.set_settings", {
        storage_dir: String(el.filesSettingsDir.value || ""),
        quota_bytes: gibInputBytes(el.filesSettingsQuota),
        max_file_bytes: gibInputBytes(el.filesSettingsMax),
      });
      state.files = result.files || state.files;
      el.filesSettingsStatus.textContent = t("ui.files_settings_saved", "File sharing settings saved.");
      renderFiles();
      renderFilesSettings();
    } catch (error) {
      el.filesSettingsStatus.textContent = partyErrorText(error);
    }
  }

  function bindFilesEvents() {
    ensureFilesElements();
    onPartyEvent("files.changed", scheduleFilesReload);
    onPartyEvent("party.resync", scheduleFilesReload);
    el.filesInput?.addEventListener("change", () => {
      queueSharedUploads(Array.from(el.filesInput.files || []));
      el.filesInput.value = "";
    });
    el.filesDropZone?.addEventListener("dragover", (event) => {
      if (!dragCarriesFiles(event)) return;
      event.preventDefault();
      el.filesDropZone.classList.toggle("is-dragover", true);
    });
    el.filesDropZone?.addEventListener("dragleave", () => el.filesDropZone.classList.toggle("is-dragover", false));
    el.filesDropZone?.addEventListener("drop", onFilesDropped);
    // A file dropped beside the zone must not replace the launcher with that file.
    for (const type of ["dragover", "drop"]) {
      window.addEventListener(type, (event) => {
        if (dragCarriesFiles(event)) event.preventDefault();
      });
    }
    el.filesSelectAll?.addEventListener("change", () => {
      state.filesSelected = new Set(
        el.filesSelectAll.checked ? visibleFiles().filter((file) => file.can_delete).map((file) => file.id) : [],
      );
      renderFiles();
    });
    el.filesFolderForm?.addEventListener("submit", createSharedFolder);
    el.filesMoveSelected?.addEventListener("click", moveSharedFiles);
    el.filesPreviewClose?.addEventListener("click", closeFilesPreview);
    el.filesPreviewDownload?.addEventListener("click", () => {
      const file = sharedFiles().find((item) => item.id === state.filesPreview);
      if (file) downloadSharedFile(file);
    });
    el.filesFilterUploader?.addEventListener("change", () => {
      state.filesFilter.uploader = el.filesFilterUploader.value;
      renderFiles();
    });
    el.filesFilterName?.addEventListener("input", () => {
      state.filesFilter.name = el.filesFilterName.value;
      renderFiles();
    });
    el.filesDeleteSelected?.addEventListener("click", () => deleteSharedFiles([...state.filesSelected]));
    el.filesSettingsSave?.addEventListener("click", saveFilesSettings);
  }

  function applyPartyDockText() {
    const set = (node, key, fallback) => {
      if (node) node.textContent = t(key, fallback);
    };
    applyFoodText();
    applyFilesText();
    applyPartyAdminText();
    applyPagesText();
    applyTournamentText();
    applySeatsText();
    applyScheduleText();
    applyMinigamesText();
    applyJukeboxText();
    applyDownloadsText();
    applyDiagText();
    applyFirewallText();
    set(el.partyDockTitle, "ui.party_dock_title", "LAN party");
    set(el.partyLobbyTitle, "ui.party_lobby_title", "Lobby");
    set(el.partyVoteTitle, "ui.party_vote_title", "Next game");
    set(el.partyVoteAdd, "ui.party_vote_add", "Add");
    set(el.partyVoteDurationLabel, "ui.party_vote_duration", "Duration");
    set(el.partyVoteSubmit, "ui.party_vote_submit", "Start vote");
    set(el.partyVoteFormCancel, "ui.party_vote_form_cancel", "Cancel");
    set(el.partyVoteNew, "ui.party_vote_new", "Start a vote");
    if (el.partyVoteDuration) {
      for (const option of el.partyVoteDuration.options || []) {
        option.textContent = t("ui.party_vote_minutes", "{count} min").replace("{count}", String(Number(option.value) / 60));
      }
    }
    set(el.partyShareActivityLabel, "ui.party_share_activity", "Show what I am playing");
    set(el.partyHostGamesLabel, "ui.party_host_games", "Host my minigames on this computer");
    if (el.partyHostGamesRow) el.partyHostGamesRow.title = t("ui.party_host_games_hint", "Games you open run on this computer and the others connect to it directly; the server stays the fallback.");
    set(el.partyChatTitle, "ui.party_chat_title", "Chat");
    set(el.partyChatSend, "ui.party_chat_send", "Send");
    set(el.partyAnnounceTitle, "ui.party_announce_title", "Announcement to everyone");
    set(el.partyAnnounceSend, "ui.party_announce_send", "Announce");
    set(document.getElementById("party-announce-level-info"), "ui.party_announce_level_info", "Info");
    set(document.getElementById("party-announce-level-important"), "ui.party_announce_level_important", "Important");
    set(el.partyAnnouncementClose, "ui.party_announcement_close", "OK");
    if (el.partyChatInput) el.partyChatInput.placeholder = t("ui.party_chat_placeholder", "Message (Enter sends, Shift+Enter for a new line)");
    if (el.partyAnnounceLevel) el.partyAnnounceLevel.setAttribute("aria-label", t("ui.party_announce_level", "Announcement level"));
    if (el.partyDock) {
      renderPartyDock();
      renderPartyLobby();
      renderPartyChat();
    }
  }

  function bindPartyDockEvents() {
    el.partyDockToggle?.addEventListener("click", () => setPartyDockOpen(!state.partyDockOpen));
    el.partyChatForm?.addEventListener("submit", submitPartyChat);
    el.partyChatInput?.addEventListener("keydown", (event) => {
      if (event.key === "Enter" && !event.shiftKey && !event.isComposing) submitPartyChat(event);
    });
    el.partyAnnounceForm?.addEventListener("submit", submitPartyAnnouncement);
    el.partyAnnouncementClose?.addEventListener("click", closePartyAnnouncement);
    el.partyAnnouncementPopup?.addEventListener("keydown", (event) => {
      if (event.key === "Escape") closePartyAnnouncement();
    });
    onPartyEvent("chat.message", onPartyChatMessage);
    onPartyEvent("chat.deleted", onPartyChatDeleted);
    onPartyEvent("chat.muted", onPartyChatMuted);
    onPartyEvent("announcement.posted", onPartyAnnouncement);
    onPartyEvent("activity.updated", onPartyActivityUpdated);
    bindFoodEvents();
    bindFilesEvents();
    bindPartyAdminEvents();
    bindPagesEvents();
    bindTournamentEvents();
    bindSeatsEvents();
    bindScheduleEvents();
    bindMinigamesEvents();
    bindJukeboxEvents();
    bindDownloadsEvents();
    bindDiagEvents();
    for (const type of ["vote.started", "vote.updated", "vote.closed", "vote.cancelled"]) onPartyEvent(type, onPartyVoteEvent);
    for (const type of ["ready.started", "ready.updated", "ready.finished"]) onPartyEvent(type, onPartyReadyEvent);
    el.partyVoteNew?.addEventListener("click", () => openPartyVoteForm());
    el.partyVoteAdd?.addEventListener("click", addPartyVoteOption);
    el.partyVoteForm?.addEventListener("submit", submitPartyVote);
    el.partyVoteFormCancel?.addEventListener("click", () => {
      state.partyVote.formOpen = false;
      renderPartyVote();
    });
    el.partyShareActivity?.addEventListener("change", (event) => setPartyShareActivity(Boolean(event.currentTarget.checked)));
    el.partyHostGames?.addEventListener("change", (event) => setPartyHostGames(Boolean(event.currentTarget.checked)));
    for (const type of ["presence.joined", "presence.left", "identity.updated", "identity.revoked"]) {
      onPartyEvent(type, scheduleLobbyRefresh);
    }
    // After a server restart or a long outage, reload the whole state.
    onPartyEvent("party.resync", () => {
      state.partyChat.loaded = false;
      if (isPartyActive()) loadPartyChat().catch(() => {});
    });
  }

  function renderLanServerSettingsVisibility() {
    if (!el.lanServerSettingsSection) return;
    const remote = netbootRemote();
    const key = serverKey();
    const visible = currentLanMode() === "server" || remote;
    el.lanServerSettingsSection.hidden = !visible;
    // This machine's own switch: a remote admin has the server's one in the server form.
    const beamer = document.getElementById("beamer-settings");
    if (beamer) beamer.hidden = remote;
    // Never keep one server's values in the form of another.
    if (state.lanServerSettings.settings && state.lanServerSettings.remote !== key) {
      state.lanServerSettings = { settings: null, assets: [] };
    }
    if ((state.lanGameInventory?.remote || "") !== key) {
      // Marked before loading, so that several rights refreshes ask only once.
      state.lanGameInventory = { remote: key, root_path: "", folders: [] };
      renderLanGameSharePanel();
      if (visible) loadLanGameInventory({ serverRolePreview: !remote }).catch(() => {});
    }
    // The server refuses to remove its password from a distance, so the button is not offered.
    const removePassword = document.getElementById("lan-party-admin-remove");
    if (removePassword) removePassword.hidden = remote;
    if (el.lanServerSettingsHint) {
      el.lanServerSettingsHint.textContent = remote
        ? t("settings.lan_server_remote_hint", "You are changing the settings of the headless server you are logged in to.")
        : t("settings.lan_server_settings_hint", "These settings are shared with every connected client.");
    }
    const assetsBlock = document.getElementById("lan-server-assets-block");
    if (assetsBlock) assetsBlock.hidden = !visible;
    syncGameListsSection();
    if (visible && !state.lanServerSettings.settings) {
      loadLanServerSettings().catch(() => {});
    }
  }

  function renderLanServerSettings() {
    const settings = state.lanServerSettings.settings || {};
    el.lanServerTitle.value = String(settings.lan_title || "");
    el.lanServerUrl.value = String(settings.lan_url || "");
    el.lanServerStatsUrl.value = String(settings.stats_url || "");
    el.lanServerDiscordUrl.value = String(settings.discord_url || "");
    el.lanServerTs3Server.value = String(settings.ts3_server || "");
    const configuredLinks = new Map(
      (Array.isArray(settings.links) ? settings.links : []).map((item) => [
        String(item?.key || ""),
        item,
      ]),
    );
    el.lanServerLinksList.replaceChildren();
    for (let index = 1; index <= 5; index += 1) {
      const key = `link_${index}`;
      const configured = configuredLinks.get(key) || {};
      const row = document.createElement("div");
      row.className = "lan-server-link-row";
      const label = document.createElement("label");
      label.textContent = t("settings.lan_server_link_label", "Link {n} label").replace("{n}", String(index));
      label.dataset.linkLabelText = key;
      const labelInput = document.createElement("input");
      labelInput.type = "text";
      labelInput.maxLength = 128;
      labelInput.dataset.linkLabel = key;
      labelInput.value = String(configured.label || "");
      label.append(labelInput);
      const urlLabel = document.createElement("label");
      urlLabel.textContent = t("settings.lan_server_link_url", "Link {n} URL").replace("{n}", String(index));
      urlLabel.dataset.linkUrlText = key;
      const urlInput = document.createElement("input");
      urlInput.type = "url";
      urlInput.maxLength = 2048;
      urlInput.dataset.linkUrl = key;
      urlInput.value = String(configured.url || "");
      urlLabel.append(urlInput);
      row.append(label, urlLabel);
      el.lanServerLinksList.append(row);
    }
    const disabled = new Set(
      (Array.isArray(settings.disable_games) ? settings.disable_games : []).map((id) => String(id).toLowerCase()),
    );
    renderLanServerAssets(disabled);
    el.lanServerSettingsSave.classList.remove("is-dirty");
    document.getElementById("lan-server-assets-save")?.classList.remove("is-dirty");
  }

  function renderLanServerAssets(disabled) {
    el.lanServerAssetsList.replaceChildren();
    for (const asset of state.lanServerSettings.assets) {
      const gameId = String(asset?.game_id || "").trim();
      if (!gameId) continue;
      const label = document.createElement("label");
      label.className = "inline-check lan-server-asset";
      const checkbox = document.createElement("input");
      checkbox.type = "checkbox";
      checkbox.dataset.gameId = gameId;
      checkbox.checked = !disabled.has(gameId.toLowerCase());
      const title = document.createElement("span");
      title.textContent = localizedText(
        { en: asset?.title_en, de: asset?.title_de },
        state.locale,
      ) || gameId;
      label.append(checkbox, title);
      label.dataset.search = title.textContent.toLowerCase();
      el.lanServerAssetsList.append(label);
    }
    filterLanServerAssets();
  }

  // The server's games changed (LLNG-590): only the list is loaded again, so that unsaved input stays.
  async function refreshLanServerAssets() {
    if ((currentLanMode() !== "server" && !netbootRemote()) || !state.lanServerSettings.settings) return;
    const remote = serverKey();
    const payload = await serverApi("lan_get", () => apiGet("/settings/lan-server"));
    const result = payload?.result || {};
    // The answer may arrive after another server was chosen.
    if (!result.ok || !Array.isArray(result.assets) || remote !== serverKey() || !state.lanServerSettings.settings) return;
    const ticks = new Map(Array.from(el.lanServerAssetsList.querySelectorAll("input[data-game-id]"))
      .map((box) => [box.dataset.gameId.toLowerCase(), box.checked]));
    const saved = new Set((state.lanServerSettings.settings.disable_games || []).map((id) => String(id).toLowerCase()));
    const unsaved = document.getElementById("lan-server-assets-save")?.classList.contains("is-dirty");
    state.lanServerSettings.assets = result.assets;
    renderLanServerAssets(new Set(result.assets.map((asset) => String(asset?.game_id || "").trim().toLowerCase())
      .filter((id) => (unsaved && ticks.has(id) ? !ticks.get(id) : saved.has(id)))));
  }

  // The search only hides rows: ticks that are not saved yet stay as they are.
  function filterLanServerAssets() {
    const query = String(document.getElementById("lan-server-assets-search")?.value || "").trim().toLowerCase();
    for (const label of el.lanServerAssetsList?.children || []) {
      label.hidden = Boolean(query) && !String(label.dataset.search || "").includes(query);
    }
  }

  function setLanServerStatus(text) {
    el.lanServerSettingsStatus.textContent = text;
    const assets = document.getElementById("lan-server-assets-status");
    if (assets) assets.textContent = text;
  }

  async function loadLanServerSettings() {
    if (currentLanMode() !== "server" && !netbootRemote()) return;
    setLanServerStatus(t("settings.lan_server_loading", "Loading LAN server settings..."));
    try {
      const remote = serverKey();
      const payload = await serverApi("lan_get", () => apiGet("/settings/lan-server"));
      const result = payload?.result || {};
      if (!result.ok) throw new Error(String(result.message || "lan_server_settings_unavailable"));
      state.lanServerSettings = {
        settings: result.settings || {},
        assets: Array.isArray(result.assets) ? result.assets : [],
        remote,
      };
      renderLanServerSettings();
      setLanServerStatus("");
    } catch (_err) {
      setLanServerStatus(t("settings.lan_server_load_failed", "Could not load LAN server settings."));
    }
  }

  async function saveLanServerSettings() {
    const remote = netbootRemote();
    if (currentLanMode() !== "server" && !remote) return;
    // Values that were loaded from somewhere else are not saved here.
    if (!state.lanServerSettings.settings || state.lanServerSettings.remote !== serverKey()) return;
    if (!remote && String(state.settings.lan_mode || "client").toLowerCase() !== "server") {
      setLanServerStatus(t("settings.lan_server_save_server_first", "Save Server mode before publishing these settings."));
      return;
    }
    const links = [];
    for (let index = 1; index <= 5; index += 1) {
      const key = `link_${index}`;
      const url = String(el.lanServerLinksList.querySelector(`[data-link-url="${key}"]`)?.value || "").trim();
      if (!url) continue;
      const label = String(el.lanServerLinksList.querySelector(`[data-link-label="${key}"]`)?.value || "").trim() || `Link ${index}`;
      links.push({ key, label, url });
    }
    const disabled = Array.from(el.lanServerAssetsList.querySelectorAll("input[data-game-id]"))
      .filter((checkbox) => !checkbox.checked)
      .map((checkbox) => checkbox.dataset.gameId);
    el.lanServerSettingsSave.disabled = true;
    const assetsSave = document.getElementById("lan-server-assets-save");
    if (assetsSave) assetsSave.disabled = true;
    setLanServerStatus(t("settings.lan_server_saving", "Saving and sharing LAN server settings..."));
    try {
      const values = {
        lan_title: String(el.lanServerTitle.value || "").trim(),
        lan_url: String(el.lanServerUrl.value || "").trim(),
        stats_url: String(el.lanServerStatsUrl.value || "").trim(),
        discord_url: String(el.lanServerDiscordUrl.value || "").trim(),
        ts3_server: String(el.lanServerTs3Server.value || "").trim(),
        links,
        disable_games: disabled,
      };
      const payload = await serverApi("lan_set", () => apiPost("/settings/lan-server", values), values);
      const result = payload?.result || {};
      if (!result.ok) throw new Error(String(result.message || "lan_settings_save_failed"));
      state.lanServerSettings.settings = result.settings || {};
      el.lanServerSettingsSave.classList.remove("is-dirty");
      document.getElementById("lan-server-assets-save")?.classList.remove("is-dirty");
      setLanServerStatus(t("settings.lan_server_saved", "LAN server settings saved and shared."));
      await loadLauncherSite();
    } catch (_err) {
      setLanServerStatus(t("settings.lan_server_save_failed", "Could not save LAN server settings. Check the URLs and try again."));
    } finally {
      el.lanServerSettingsSave.disabled = false;
      if (assetsSave) assetsSave.disabled = false;
    }
  }

  async function scanLanServers() {
    if (!el.lanDiscoverySection || currentLanMode() !== "client") return;
    const generation = ++lanDiscoveryGeneration;
    lanServers = [];
    el.lanServerSelect.replaceChildren();
    el.lanServerSelect.disabled = true;
    el.lanPairConnect.disabled = true;
    if (String(state.settings.lan_mode || "client").toLowerCase() !== "client") {
      el.lanDiscoveryScan.disabled = false;
      el.lanDiscoveryStatus.textContent = t("settings.lan_discovery_save_first", "Save client mode before searching.");
      return;
    }
    el.lanDiscoveryScan.disabled = true;
    if (el.lanDiscoveryCancel) el.lanDiscoveryCancel.hidden = false;
    el.lanDiscoveryStatus.textContent = t("settings.lan_discovery_searching", "Searching for LAN servers...");
    try {
      const payload = await apiPost("/lan/games", {
        action: "discover_servers",
        address: el.lanDiscoveryAddress.value.trim(),
      });
      if (generation !== lanDiscoveryGeneration) return;
      lanServers = Array.isArray(payload?.result?.servers) ? payload.result.servers : [];
      for (const [index, server] of lanServers.entries()) {
        const item = document.createElement("option");
        item.value = String(index);
        item.textContent = `${server.name} — ${server.address} (${server.device_id})`;
        el.lanServerSelect.append(item);
      }
      el.lanServerSelect.disabled = lanServers.length === 0;
      el.lanPairConnect.disabled = lanServers.length === 0;
      applyLanPairOpen();
      el.lanDiscoveryStatus.textContent = lanServers.length
        ? (lanPairWithoutCode()
          ? t("settings.lan_discovery_found_open", "One server found. It lets you connect without a code.")
          : t("settings.lan_discovery_found", "Select a server and enter its approval code."))
        : t("settings.lan_discovery_empty", "No LAN servers found. Check that LLNG runs in server mode there and that UDP 28384 is open on the server (and UDP 28386 on this device for the broadcast search), or enter the server's IPv4 address.");
    } catch (_err) {
      if (generation === lanDiscoveryGeneration) {
        el.lanDiscoveryStatus.textContent = t("settings.lan_discovery_failed", "Server search failed. Check the IPv4 address and network.");
      }
    } finally {
      if (generation === lanDiscoveryGeneration) {
        el.lanDiscoveryScan.disabled = false;
        if (el.lanDiscoveryCancel) el.lanDiscoveryCancel.hidden = true;
      }
    }
  }

  // The text above the launcher mode says how new devices get in (LLNG-591).
  function renderLanModeHint() {
    if (!el.lanModeHint) return;
    const open = Boolean(el.lanPairOpen?.checked) && !el.lanPairServerSection?.hidden;
    el.lanModeHint.textContent = open
      ? t("settings.lan_mode_hint_open", "Client mode manages game downloads on request. Server mode includes these client features and also shares selected folders; new devices are added automatically when they find only this server.")
      : t("settings.lan_mode_hint", "Client mode manages game downloads on request. Server mode shares selected folders; new devices require explicit approval.");
  }

  // Exactly one server answered and it allows pairing without a code (LLNG-514).
  function lanPairWithoutCode() {
    return lanServers.length === 1 && lanServers[0].pair_open === true;
  }

  function applyLanPairOpen() {
    const open = lanPairWithoutCode();
    el.lanPairCodeLabel.hidden = open;
    el.lanPairCode.hidden = open;
  }

  async function onLanPairOpenToggle() {
    const wanted = el.lanPairOpen.checked;
    el.lanPairOpen.disabled = true;
    try {
      const payload = await lanPairingApi({ action: "set_open_pairing", enabled: wanted });
      el.lanPairOpen.checked = payload?.result?.open === true;
    } catch (_err) {
      el.lanPairOpen.checked = !wanted;
      el.lanPairServerStatus.textContent = t("settings.lan_pair_open_failed", "The setting could not be saved. Check that LLNG Share is running.");
    } finally {
      el.lanPairOpen.disabled = false;
      renderLanModeHint();
    }
  }

  async function loadLanPairOpen() {
    if ((currentLanMode() !== "server" && !netbootRemote()) || !el.lanPairOpen) return;
    try {
      const payload = await lanPairingApi({ action: "pairing_state" });
      el.lanPairOpen.checked = payload?.result?.open === true;
      renderLanModeHint();
    } catch (_err) {
      /* the setting stays as it is */
    }
  }

  function cancelLanServerScan() {
    // A newer generation makes the pending search result be ignored.
    lanDiscoveryGeneration += 1;
    el.lanDiscoveryScan.disabled = false;
    if (el.lanDiscoveryCancel) el.lanDiscoveryCancel.hidden = true;
    el.lanDiscoveryStatus.textContent = t("settings.lan_discovery_cancelled", "Search cancelled. Enter the server's IPv4 address and search again.");
    el.lanDiscoveryAddress?.focus?.();
  }

  async function beginLanPairing(renew = false) {
    const remote = netbootRemote();
    if (currentLanMode() !== "server" && !remote) return;
    const generation = ++lanPairGeneration;
    clearTimeout(lanPairExpiryTimer);
    el.lanPairServerStatus.textContent = "";
    if (!remote && String(state.settings.lan_mode || "client").toLowerCase() !== "server") {
      el.lanPairServerStatus.textContent = t("settings.lan_pair_save_server", "Save server mode first.");
      return;
    }
    const button = renew ? el.lanPairRenew : el.lanPairBegin;
    button.disabled = true;
    try {
      const payload = await lanPairingApi({ action: renew ? "renew_pairing" : "begin_pairing" });
      if (generation !== lanPairGeneration) return;
      const code = String(payload?.result?.code || "");
      if (!/^[0-9]{4}$/.test(code)) throw new Error("invalid code");
      const seconds = Number(payload?.result?.expires_in);
      if (!Number.isFinite(seconds) || seconds <= 0 || seconds > 259200) throw new Error("invalid expiry");
      const expires = new Date(Date.now() + seconds * 1000).toLocaleString(state.locale);
      el.lanPairServerStatus.textContent = `${t("settings.lan_pair_show_code", "Approval code")}: ${code} — ${t("settings.lan_pair_valid_until", "Valid until")}: ${expires}`;
      lanPairExpiryTimer = setTimeout(() => {
        if (generation === lanPairGeneration) el.lanPairServerStatus.textContent = t("settings.lan_pair_expired", "Approval code expired.");
      }, seconds * 1000);
    } catch (_err) {
      if (generation === lanPairGeneration) el.lanPairServerStatus.textContent = t("settings.lan_pair_begin_failed", "Could not create a code. Check that LLNG Share is running.");
    } finally {
      if (generation === lanPairGeneration) button.disabled = false;
    }
  }

  async function renewLanPairing() {
    return beginLanPairing(true);
  }

  async function connectLanServer() {
    if (currentLanMode() !== "client") return;
    const server = lanServers[Number(el.lanServerSelect.value)];
    const withoutCode = lanPairWithoutCode();
    const code = withoutCode ? "" : el.lanPairCode.value.trim();
    if (!server || (!withoutCode && !/^[0-9]{4}$/.test(code))) {
      el.lanPairStatus.textContent = t("settings.lan_pair_invalid", "Select a server and enter its four-digit code.");
      return;
    }
    const generation = ++lanPairGeneration;
    el.lanPairConnect.disabled = true;
    el.lanDiscoveryScan.disabled = true;
    el.lanPairStatus.textContent = t("settings.lan_pair_connecting", "Connecting to server...");
    try {
      await apiPost("/lan/games", {
        action: "pair_server", address: server.address, device_id: server.device_id, tcp_port: server.tcp_port, code,
      }, { timeoutMs: 30000 });
      if (generation !== lanPairGeneration) return;
      el.lanPairCode.value = "";
      el.lanPairStatus.textContent = t("settings.lan_pair_success", "Server connected. The local game catalog will sync automatically.");
      refreshLanPartyStatus().catch(() => {});
    } catch (error) {
      if (generation === lanPairGeneration) {
        // Specific reasons (no reply, timeout, missing catalog) where known.
        const key = String(error?.message || "");
        const specific = key ? t(`status.error_${key}`, "") : "";
        el.lanPairStatus.textContent = specific || t("settings.lan_pair_failed", "Connection failed. Check the code, server and LLNG Share status.");
      }
    } finally {
      if (generation === lanPairGeneration) {
        el.lanPairConnect.disabled = lanServers.length === 0;
        el.lanDiscoveryScan.disabled = false;
      }
    }
  }

  async function onLanGameShareToggle(folder, shared, button) {
    if (!button) {
      return;
    }
    button.disabled = true;
    button.classList.add("is-loading");
    button.setAttribute("aria-busy", "true");
    try {
      const payload = await serverApi(
        "folder_share",
        () => apiPost("/lan/games", { folder_path: String(folder?.path || ""), shared }),
        { name: String(folder?.name || ""), shared },
      );
      const inventory = payload?.result?.lan || payload?.lan || {};
      state.lanGameInventory = {
        remote: serverKey(),
        root_path: String(inventory.root_path || ""),
        folders: Array.isArray(inventory.folders) ? inventory.folders : [],
        message: String(inventory.message || ""),
      };
      if (el.statusLanGamesStatus) {
        el.statusLanGamesStatus.textContent = t(
          "status.lan_game_updated",
          "LAN game selection updated.",
        );
      }
      renderStatusPanel();
    } catch (err) {
      const backendMessage = String(err?.message || "error");
      if (el.statusLanGamesStatus) {
        el.statusLanGamesStatus.textContent = `${t(
          "status.lan_game_update_failed",
          "LAN game selection could not be updated.",
        )} (${t(`status.error_${backendMessage}`, backendMessage)})`;
      }
    } finally {
      button.classList.remove("is-loading");
      button.setAttribute("aria-busy", "false");
      button.disabled = false;
    }
  }

  function renderTopProviderBadges() {
    if (!el.topProviderBadges) {
      return;
    }
    // Resilio is optional: without its program there is nothing to show (LLNG-589).
    const providers = providerInterfaceList().filter((item) => item.installed);
    if (!renderChanged("top-provider-badges", JSON.stringify([providers, state.locale]))) {
      return;
    }
    el.topProviderBadges.innerHTML = "";
    if (!providers.length) {
      const placeholder = document.createElement("span");
      placeholder.className = "provider-badge provider-badge-empty";
      placeholder.textContent = t(
        "status.providers_unavailable",
        "Sync providers unavailable",
      );
      el.topProviderBadges.append(placeholder);
      return;
    }
    for (const provider of providers) {
      const badge = document.createElement("button");
      badge.type = "button";
      badge.className = `provider-badge ${providerStateClass(provider.state)}`;
      badge.title = provider.last_error
        ? `${provider.title || provider.provider_type}: ${providerStateLabel(provider.state)} | ${providerErrorLabel(provider.last_error)}`
        : `${provider.title || provider.provider_type}: ${providerStateLabel(provider.state)}`;
      badge.dataset.providerType = provider.provider_type;
      badge.innerHTML = "";

      const title = document.createElement("span");
      title.className = "provider-badge-title";
      title.textContent = provider.title || provider.provider_type;

      const state = document.createElement("span");
      state.className = "provider-badge-state";
      state.textContent = providerStateLabel(provider.state);

      badge.append(title, state);
      badge.addEventListener("click", () => {
        setActiveStatusProvider(provider.provider_type);
        setActiveTab("status");
      });
      el.topProviderBadges.append(badge);
    }
  }

  function renderStatusPanel() {
    if (!el.statusOverview || !el.statusProviderList) {
      return;
    }
    const providers = providerInterfaceList();
    const overall = state.syncStatus || {
      provider: "none",
      running: false,
      state: "disabled",
      pid: null,
      last_error: "",
    };
    const download = formatSpeed(state.topTrafficSample?.download_bps || 0);
    const upload = formatSpeed(state.topTrafficSample?.upload_bps || 0);
    const disk = formatSpeed(state.topTrafficSample?.disk_total_bps || 0);
    // Not shown (another tab): nothing to draw; the tab renders it when it opens.
    if (el.statusOverview.offsetParent === null) {
      return;
    }
    if (!renderChanged(
      "status-panel",
      JSON.stringify([providers, overall, download, upload, disk, state.activeStatusProvider, state.locale]),
    )) {
      return;
    }
    const runningCount = providers.filter((item) => item.running).length;
    const availableCount = providers.filter((item) => item.available).length;
    const activeProvider = providerInterfaceForType(state.activeStatusProvider);
    const providerPid = (providerType) => {
      const pid = providers.find((item) => item.provider_type === providerType)?.pid;
      return pid === null || pid === undefined || !Number.isFinite(pid)
        ? "-"
        : String(pid);
    };

    el.statusOverview.innerHTML = "";
    const overviewCards = [
      {
        label: t("status.overall_title", "Overall sync service"),
        value: providerStateLabel(overall.state),
        meta: [
          `${t("status.provider_name", "Provider")}: ${overall.provider || "-"}`,
          `${t("status.running", "Running")}: ${overall.running ? t("ui.yes", "yes") : t("ui.no", "no")}`,
          `${t("status.resilio_pid", "Resilio PID")}: ${providerPid("resilio")}`,
          `${t("status.share_pid", "LLNG Share PID")}: ${providerPid("iroh")}`,
          `${t("status.last_error", "Last error")}: ${providerErrorLabel(overall.last_error) || t("status.no_error", "none")}`,
        ],
      },
      {
        label: t("status.traffic_title", "Global traffic"),
        value: `${download} / ${upload}`,
        meta: [
          `${t("status.disk_total", "Disk")}: ${disk}`,
          `${t("status.provider_game", "Selected provider")}: ${activeProvider.title || activeProvider.provider_type}`,
        ],
      },
      {
        label: t("status.providers_title", "Providers"),
        value: `${runningCount}/${providers.length || 0}`,
        meta: [
          `${t("status.available", "Available")}: ${availableCount}/${providers.length || 0}`,
          `${t("status.active_provider", "Focused")}: ${activeProvider.title || activeProvider.provider_type}`,
        ],
      },
    ];
    for (const cardInfo of overviewCards) {
      const card = document.createElement("article");
      card.className = "status-card status-card-overview";
      const heading = document.createElement("h3");
      heading.textContent = cardInfo.label;
      const value = document.createElement("div");
      value.className = "status-card-value";
      value.textContent = cardInfo.value;
      const meta = document.createElement("ul");
      meta.className = "status-card-meta";
      for (const line of cardInfo.meta) {
        const item = document.createElement("li");
        item.textContent = line;
        meta.append(item);
      }
      card.append(heading, value, meta);
      el.statusOverview.append(card);
    }

    el.statusProviderList.innerHTML = "";
    if (!providers.length) {
      const empty = document.createElement("p");
      empty.className = "status-empty";
      empty.textContent = t(
        "status.providers_unavailable",
        "Sync providers unavailable",
      );
      el.statusProviderList.append(empty);
      return;
    }
    for (const provider of providers) {
      const card = document.createElement("article");
      card.className = `status-provider-card ${provider.provider_type === state.activeStatusProvider ? "is-selected" : ""}`;
      const head = document.createElement("div");
      head.className = "status-provider-card-head";

      const titleWrap = document.createElement("div");
      const title = document.createElement("h4");
      title.textContent = provider.title || provider.provider_type;
      const statusLabel = document.createElement("p");
      statusLabel.className = "status-provider-state";
      statusLabel.textContent = providerStateLabel(provider.state);
      titleWrap.append(title, statusLabel);

      const actionWrap = document.createElement("div");
      actionWrap.className = "status-provider-actions";
      const startBtn = document.createElement("button");
      startBtn.type = "button";
      startBtn.textContent = t("status.service_start", "Start");
      startBtn.disabled = providerActionDisabled(provider, "start");
      startBtn.addEventListener("click", () => {
        onProviderServiceAction(provider.provider_type, "start", startBtn);
      });
      actionWrap.append(startBtn);

      const stopBtn = document.createElement("button");
      stopBtn.type = "button";
      stopBtn.textContent = t("status.service_stop", "Stop");
      stopBtn.disabled = providerActionDisabled(provider, "stop");
      stopBtn.addEventListener("click", () => {
        onProviderServiceAction(provider.provider_type, "stop", stopBtn);
      });
      actionWrap.append(stopBtn);

      const restartBtn = document.createElement("button");
      restartBtn.type = "button";
      restartBtn.textContent = t("status.service_restart", "Restart");
      restartBtn.disabled = providerActionDisabled(provider, "restart");
      restartBtn.addEventListener("click", () => {
        onProviderServiceAction(
          provider.provider_type,
          "restart",
          restartBtn,
        );
      });
      actionWrap.append(restartBtn);

      if (provider.open_url) {
        const openBtn = document.createElement("button");
        openBtn.type = "button";
        openBtn.textContent = t(
          "status.open_provider_ui",
          "Open Provider UI",
        );
        openBtn.addEventListener("click", () => {
          setActiveStatusProvider(provider.provider_type);
          setActiveTab("providers");
          document.getElementById("provider-console-title")?.scrollIntoView({ behavior: "smooth", block: "start" });
        });
        actionWrap.append(openBtn);
      }
      const focusBtn = document.createElement("button");
      focusBtn.type = "button";
      focusBtn.textContent = t("status.focus_provider", "Focus");
      focusBtn.addEventListener("click", () => {
        setActiveStatusProvider(provider.provider_type);
      });
      actionWrap.append(focusBtn);

      head.append(titleWrap, actionWrap);

      const details = document.createElement("dl");
      details.className = "status-provider-details";
      const entries = [
        [t("status.provider_type", "Provider type"), provider.provider_type],
        [t("status.provider_available", "Available"), provider.available ? t("ui.yes", "yes") : t("ui.no", "no")],
        [t("status.provider_running", "Running"), provider.running ? t("ui.yes", "yes") : t("ui.no", "no")],
        [t("status.provider_pid", "PID"), provider.pid === null || provider.pid === undefined ? "-" : String(provider.pid)],
        [t("status.provider_url", "Web UI"), provider.open_url || "-"],
        [t("status.provider_error", "Last error"), providerErrorLabel(provider.last_error) || t("status.no_error", "none")],
      ];
      for (const [labelText, valueText] of entries) {
        const dt = document.createElement("dt");
        dt.textContent = labelText;
        const dd = document.createElement("dd");
        dd.textContent = valueText;
        details.append(dt, dd);
      }
      if (provider.provider_type === state.activeStatusProvider) {
        const note = document.createElement("p");
        note.className = "status-provider-note";
        note.textContent = t(
          "status.active_provider_note",
          "This provider is highlighted by the header badge.",
        );
        card.append(head, details, note);
      } else {
        card.append(head, details);
      }
      el.statusProviderList.append(card);
    }
  }

  function renderLanGameSharePanel() {
    if (!el.statusLanGamesSection || !el.statusLanGamesList) {
      return;
    }
    const isServer = currentLanMode() === "server" || netbootRemote();
    if (!isServer) {
      el.statusLanGamesSection.hidden = true;
      el.statusLanGamesList.innerHTML = "";
      return;
    }
    const inventory = state.lanGameInventory || {
      root_path: "",
      folders: [],
    };
    const folders = Array.isArray(inventory.folders) ? inventory.folders : [];
    const rootPath = String(inventory.root_path || "").trim();
    el.statusLanGamesSection.hidden = false;
    if (el.statusLanGamesRoot) {
      el.statusLanGamesRoot.textContent = `${t(
        "status.lan_root_label",
        "Root folder",
      )}: ${rootPath || t("status.lan_root_missing", "-")}`;
    }
    el.statusLanGamesList.innerHTML = "";
    if (inventory.message === "loading") {
      const loading = document.createElement("p");
      loading.className = "status-empty";
      loading.textContent = t(
        "status.lan_games_loading",
        "Refreshing folder list...",
      );
      el.statusLanGamesList.append(loading);
      return;
    }
    if (!rootPath) {
      const empty = document.createElement("p");
      empty.className = "status-empty";
      empty.textContent = t(
        "status.lan_root_unavailable",
        "Choose a library path in Settings to share LAN games.",
      );
      el.statusLanGamesList.append(empty);
      return;
    }
    if (inventory.message === "lan_game_inventory_unavailable") {
      const empty = document.createElement("p");
      empty.className = "status-empty";
      empty.textContent = t(
        "status.lan_game_inventory_unavailable",
        "LAN game folders could not be read. Check the library and local database.",
      );
      el.statusLanGamesList.append(empty);
      return;
    }
    if (!folders.length) {
      const empty = document.createElement("p");
      empty.className = "status-empty";
      empty.textContent = t(
        "status.lan_games_empty",
        "No game folders were found in the library.",
      );
      el.statusLanGamesList.append(empty);
      return;
    }
    for (const folder of folders) {
      const card = document.createElement("article");
      card.className = `status-lan-games-folder-card ${folder.shared ? "is-shared" : "is-local"}`;
      const head = document.createElement("div");
      head.className = "status-lan-games-folder-head";
      const titleWrap = document.createElement("div");
      const title = document.createElement("h4");
      title.textContent = String(folder.name || folder.path || "-");
      const status = document.createElement("p");
      status.className = "status-lan-games-folder-state";
      status.textContent = folder.shared
        ? t("status.lan_shared", "shared")
        : t("status.lan_local_only", "local only");
      titleWrap.append(title, status);

      const actions = document.createElement("div");
      actions.className = "status-lan-games-folder-actions";
      const toggleBtn = document.createElement("button");
      toggleBtn.type = "button";
      toggleBtn.textContent = folder.shared
        ? t("status.lan_keep_local", "Keep local")
        : t("status.lan_share_folder", "Share folder");
      toggleBtn.addEventListener("click", () => {
        if (!folder.shared && !folder.metadata_available) {
          openServerFolderEditor(folder, true, toggleBtn);
          return;
        }
        onLanGameShareToggle(folder, !folder.shared, toggleBtn);
      });
      const editBtn = document.createElement("button");
      editBtn.type = "button";
      editBtn.textContent = folder.metadata_available
        ? t("status.lan_edit_metadata", "Edit metadata")
        : t("status.lan_add_metadata", "Create metadata");
      editBtn.addEventListener("click", () => openServerFolderEditor(folder, false, toggleBtn));
      actions.append(editBtn);
      actions.append(toggleBtn);
      head.append(titleWrap, actions);

      const details = document.createElement("dl");
      details.className = "status-lan-games-folder-details";
      const entries = [
        [t("status.lan_game_path", "Path"), folder.path || "-"],
        [
          t("status.lan_game_configured", "Configured"),
          folder.configured ? t("ui.yes", "yes") : t("ui.no", "no"),
        ],
        [
          t("status.lan_game_paused", "Paused"),
          folder.paused ? t("ui.yes", "yes") : t("ui.no", "no"),
        ],
      ];
      for (const [labelText, valueText] of entries) {
        const dt = document.createElement("dt");
        dt.textContent = labelText;
        const dd = document.createElement("dd");
        dd.textContent = valueText;
        details.append(dt, dd);
      }
      card.append(head, details);
      el.statusLanGamesList.append(card);
    }
  }

  function syncWizardInputsFromSettings() {
    if (!el.wizardNicknameInput || !el.wizardStorageInput) {
      return;
    }
    el.wizardNicknameInput.value = state.settings.nickname || "";
    const isWindows = state.settings.platform === "windows";
    if (
      isWindows &&
      state.storageLocations.length > 0 &&
      el.wizardStorageSelect
    ) {
      el.wizardStorageSelect.value = state.settings.windows_game_drive_letter;
      if (!el.wizardStorageSelect.value) {
        el.wizardStorageSelect.value = state.storageLocations[0].id;
      }
      return;
    }
    el.wizardStorageInput.value = isWindows
      ? state.settings.windows_game_drive_letter
      : state.settings.linux_install_path;
  }

  function updateWizardStorageControl() {
    const isWindows = state.settings.platform === "windows";
    const hasWindowsLocations = state.storageLocations.length > 0;
    if (!el.wizardStorageInput || !el.wizardStorageSelect) {
      return;
    }

    if (isWindows && hasWindowsLocations) {
      if (el.wizardLabelStorage) {
        el.wizardLabelStorage.setAttribute("for", "wizard-storage-select");
      }
      el.wizardStorageInput.hidden = true;
      el.wizardStorageSelect.hidden = false;
      el.wizardStorageSelect.innerHTML = "";
      for (const location of state.storageLocations) {
        const option = document.createElement("option");
        option.value = location.id;
        option.textContent = location.display;
        el.wizardStorageSelect.append(option);
      }
      el.wizardStorageSelect.disabled = false;
      const currentDrive = String(
        state.settings.windows_game_drive_letter || "",
      );
      el.wizardStorageSelect.value =
        currentDrive &&
        state.storageLocations.some((item) => item.id === currentDrive)
          ? currentDrive
          : state.storageLocations[0].id;
      return;
    }

    el.wizardStorageSelect.hidden = true;
    el.wizardStorageSelect.disabled = true;
    el.wizardStorageSelect.innerHTML = "";
    if (el.wizardLabelStorage) {
      el.wizardLabelStorage.setAttribute("for", "wizard-storage-input");
    }
    el.wizardStorageInput.hidden = false;
    el.wizardStorageInput.value = isWindows
      ? state.settings.windows_game_drive_letter
      : state.settings.linux_install_path;
  }

  function wizardStorageValue() {
    const isWindows = state.settings.platform === "windows";
    if (
      isWindows &&
      state.storageLocations.length > 0 &&
      el.wizardStorageSelect
    ) {
      return String(el.wizardStorageSelect.value || "").trim();
    }
    return String(el.wizardStorageInput?.value || "").trim();
  }

  function updateSettingsStorageControl() {
    const isWindows = state.settings.platform === "windows";
    const hasWindowsLocations = state.storageLocations.length > 0;
    if (!el.storageInput || !el.storageSelect) {
      return;
    }
    if (isWindows && hasWindowsLocations) {
      if (el.labelStorage) {
        el.labelStorage.setAttribute("for", "storage-select");
      }
      el.storageInput.hidden = true;
      el.storageSelect.hidden = false;
      el.storageSelect.innerHTML = "";
      for (const location of state.storageLocations) {
        const option = document.createElement("option");
        option.value = location.id;
        option.textContent = location.display;
        el.storageSelect.append(option);
      }
      el.storageSelect.disabled = false;
      const currentDrive = String(
        state.settings.windows_game_drive_letter || "",
      );
      el.storageSelect.value =
        currentDrive &&
        state.storageLocations.some((item) => item.id === currentDrive)
          ? currentDrive
          : state.storageLocations[0].id;
      return;
    }
    el.storageSelect.hidden = true;
    el.storageSelect.disabled = true;
    el.storageSelect.innerHTML = "";
    if (el.labelStorage) {
      el.labelStorage.setAttribute("for", "storage-input");
    }
    el.storageInput.hidden = false;
    el.storageInput.value = isWindows
      ? state.settings.windows_game_drive_letter
      : state.settings.linux_install_path;
  }

  function updateLinuxRuntimeControl() {
    const isLinux = state.settings.platform === "linux";
    const runtime = String(state.settings.linux_windows_runtime || "wine");
    const showProtonPath = isLinux && runtime === "proton";
    const showProtonGePath = isLinux && runtime === "proton-ge";

    if (el.labelLinuxRuntime) {
      el.labelLinuxRuntime.hidden = !isLinux;
    }
    if (el.linuxRuntimeSelect) {
      el.linuxRuntimeSelect.hidden = !isLinux;
      el.linuxRuntimeSelect.disabled = !isLinux;
      el.linuxRuntimeSelect.value = runtime;
    }
    if (el.labelLinuxProtonPath) {
      el.labelLinuxProtonPath.hidden = !showProtonPath;
    }
    if (el.linuxProtonPathInput) {
      el.linuxProtonPathInput.hidden = !showProtonPath;
      el.linuxProtonPathInput.disabled = !showProtonPath;
      el.linuxProtonPathInput.value = state.settings.linux_proton_path || "";
    }
    if (el.labelLinuxProtonGePath) {
      el.labelLinuxProtonGePath.hidden = !showProtonGePath;
    }
    if (el.linuxProtonGePathInput) {
      el.linuxProtonGePathInput.hidden = !showProtonGePath;
      el.linuxProtonGePathInput.disabled = !showProtonGePath;
      el.linuxProtonGePathInput.value =
      state.settings.linux_proton_ge_path || "";
    }
  }

  function renderLocalGameGenreOptions(selectedValue = "all") {
    if (!el.localGameGenre) {
      return;
    }
    const currentValue = String(selectedValue || "all");
    el.localGameGenre.innerHTML = "";

    const noneOption = document.createElement("option");
    noneOption.value = "";
    noneOption.textContent = t("ui.filter_genre_all", "All genres");
    el.localGameGenre.append(noneOption);

    for (const genre of state.genres) {
      const id = Number(genre?.id || 0);
      if (!Number.isFinite(id) || id <= 0) {
        continue;
      }
      const option = document.createElement("option");
      option.value = String(id);
      option.textContent = String(genre?.name || "").trim() || String(id);
      el.localGameGenre.append(option);
    }

    el.localGameGenre.value = currentValue;
  }

  function localGameStartArgsValue() {
    return String(el.localGameStartArgs?.value || "")
      .split("\n")
      .map((line) => line.trim())
      .filter((line) => line.length > 0);
  }

  function setLocalGameModalVisible(visible) {
    if (!el.localGameModal) {
      return;
    }
    el.localGameModal.hidden = !visible;
  }

  function openServerFolderEditor(folder, shareAfter, button) {
    const metadata = folder.metadata || {};
    const title = metadata.title && typeof metadata.title === "object"
      ? metadata.title : { en: String(metadata.title || ""), de: String(metadata.title || "") };
    const description = metadata.description && typeof metadata.description === "object"
      ? metadata.description : { en: String(metadata.description || ""), de: String(metadata.description || "") };
    openLocalGameModal({ ...metadata, id: folder.name, title: title.en, readme: description.en,
      metadata: { ...metadata, title, description } }, { folder, shareAfter, button });
  }

  let downloadedServerCover = "";
  let serverCoverGeneration = 0;

  function openLocalGameModal(game = null, serverFolder = null) {
    state.serverFolderEditing = serverFolder;
    downloadedServerCover = "";
    serverCoverGeneration += 1;
    if (el.serverCoverDownload) el.serverCoverDownload.hidden = !serverFolder;
    if (el.serverCoverDownloadStatus) el.serverCoverDownloadStatus.textContent = "";
    if (el.serverCoverDownloadBtn) el.serverCoverDownloadBtn.disabled = false;
    if (el.serverCoverUrl) {
      const candidate = String(game?.metadata?.media?.image_url || game?.metadata?.media?.image || game?.metadata?.image || "");
      el.serverCoverUrl.value = /^https?:\/\//i.test(candidate) ? candidate : "";
    }
    if (el.localGameModalStatus) el.localGameModalStatus.textContent = "";
    state.localGameEditingOriginalId = String(game?.id || "").trim();
    if (el.localGameModalTitle) {
      el.localGameModalTitle.textContent = game
        ? t("game.local_modal_edit_title", "Edit Local Game")
        : t("game.local_modal_add_title", "Add Local Game");
    }
    if (el.localGameSaveBtn) {
      el.localGameSaveBtn.disabled = false;
      el.localGameSaveBtn.textContent = game
        ? t("game.local_modal_save_changes", "Save Changes")
        : t("game.local_modal_save", "Save Local Game");
    }
    if (el.localGameModalNote) {
      el.localGameModalNote.textContent = t(
        "game.local_modal_note",
        "Local entries are stored in the launcher database and are not synced to the network.",
      );
    }
    if (serverFolder) {
      if (el.localGameModalTitle) el.localGameModalTitle.textContent = t("game.server_modal_title", "Game folder metadata");
      if (el.localGameSaveBtn) el.localGameSaveBtn.textContent = t("game.server_modal_save", "Save metadata");
      if (el.localGameModalNote) el.localGameModalNote.textContent = t("game.server_modal_note", "Metadata is stored in this game folder and published when it is shared.");
    }
    const metadata = game?.metadata || {};
    const startMeta = metadata?.game_start || {};
    if (el.localGameId) {
      el.localGameId.value = String(game?.id || "");
      el.localGameId.disabled = Boolean(game);
    }
    if (el.localGameTitleEn) {
      el.localGameTitleEn.value = String(metadata?.title?.en || game?.title || "");
    }
    if (el.localGameTitleDe) {
      el.localGameTitleDe.value = String(metadata?.title?.de || game?.title || "");
    }
    renderLocalGameGenreOptions(String(game?.genre_id || metadata?.genre_id || ""));
    if (el.localGameReleaseYear) {
      el.localGameReleaseYear.value = String(game?.release_year || metadata?.release_year || "");
    }
    if (el.localGamePublisher) {
      el.localGamePublisher.value = String(game?.publisher || metadata?.publisher || "");
    }
    if (el.localGameSize) {
      el.localGameSize.value = String(game?.size_gb ?? metadata?.size_gb ?? 0);
    }
    if (el.localGameMaxPlayers) {
      el.localGameMaxPlayers.value = String(game?.max_players || metadata?.max_players || "");
    }
    if (el.localGameVersion) {
      el.localGameVersion.value = String(game?.version || metadata?.version || "");
    }
    if (el.localGameStartFile) {
      el.localGameStartFile.value = String(
        startMeta?.file || metadata?.game_start_file || "",
      );
    }
    if (el.localGameStartArgs) {
      const args = Array.isArray(startMeta?.args)
        ? startMeta.args
        : Array.isArray(metadata?.game_start_args)
          ? metadata.game_start_args
          : [];
      el.localGameStartArgs.value = args.join("\n");
    }
    if (el.localGameReadmeEn) {
      el.localGameReadmeEn.value = String(game?.readme || metadata?.description?.en || "");
    }
    if (el.localGameReadmeDe) {
      el.localGameReadmeDe.value = String(metadata?.description?.de || game?.readme || "");
    }
    if (el.localGameImage) {
      el.localGameImage.value = "";
    }
    setLocalGameModalVisible(true);
  }

  function closeLocalGameModal() {
    serverCoverGeneration += 1;
    downloadedServerCover = "";
    setLocalGameModalVisible(false);
    state.localGameEditingOriginalId = "";
    state.serverFolderEditing = null;
    if (el.localGameImage) {
      el.localGameImage.value = "";
    }
  }

  function buildLocalGamePayload(imageDataUrl = "", imageName = "") {
    return {
      original_game_id: state.localGameEditingOriginalId,
      item: {
        game_id: String(el.localGameId?.value || "").trim(),
        key: String(el.localGameId?.value || "").trim(),
        title_en: String(el.localGameTitleEn?.value || "").trim(),
        title_de: String(el.localGameTitleDe?.value || "").trim(),
        genre_id: String(el.localGameGenre?.value || "").trim(),
        release_year: String(el.localGameReleaseYear?.value || "").trim(),
        publisher: String(el.localGamePublisher?.value || "").trim(),
        size_gb: Number(el.localGameSize?.value || 0),
        max_players: String(el.localGameMaxPlayers?.value || "").trim(),
        version: String(el.localGameVersion?.value || "").trim(),
        game_start_file: String(el.localGameStartFile?.value || "").trim(),
        game_start_args: String(el.localGameStartArgs?.value || ""),
        readme_en: String(el.localGameReadmeEn?.value || "").trim(),
        readme_de: String(el.localGameReadmeDe?.value || "").trim(),
        master_required: false,
        game_provider_type: "local",
        game_image_data_url: imageDataUrl,
        game_image_name: imageName,
      },
    };
  }

  async function fileToDataUrl(file) {
    if (!file) {
      return "";
    }
    return await new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onerror = () => reject(new Error("file_read_failed"));
      reader.onload = () => resolve(String(reader.result || ""));
      reader.readAsDataURL(file);
    });
  }

  async function convertServerCover(dataUrl) {
    const response = await fetch(dataUrl);
    const bitmap = await createImageBitmap(await response.blob());
    try {
      if (!bitmap.width || !bitmap.height || bitmap.width * bitmap.height > 60000000) throw new Error("image_dimensions_invalid");
      const scale = Math.min(1, 1600 / bitmap.width, 1600 / bitmap.height);
      const canvas = document.createElement("canvas");
      canvas.width = Math.max(1, Math.round(bitmap.width * scale));
      canvas.height = Math.max(1, Math.round(bitmap.height * scale));
      const context = canvas.getContext("2d");
      if (!context) throw new Error("image_conversion_failed");
      context.fillStyle = "#ffffff";
      context.fillRect(0, 0, canvas.width, canvas.height);
      context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
      const result = canvas.toDataURL("image/jpeg", 0.85);
      if (!result.startsWith("data:image/jpeg;base64,")) throw new Error("image_conversion_failed");
      return result;
    } finally {
      bitmap.close();
    }
  }

  async function downloadServerCover() {
    if (!state.serverFolderEditing || !el.serverCoverDownloadBtn) return;
    const generation = ++serverCoverGeneration;
    downloadedServerCover = "";
    el.serverCoverDownloadBtn.disabled = true;
    el.localGameSaveBtn.disabled = true;
    el.serverCoverDownloadStatus.textContent = t("game.server_cover_downloading", "Downloading and resizing cover...");
    try {
      const payload = await apiPost("/lan/games", {
        action: "download_cover", url: String(el.serverCoverUrl.value || "").trim(),
      });
      const cover = await convertServerCover(String(payload?.result?.data_url || ""));
      if (generation !== serverCoverGeneration) return;
      downloadedServerCover = cover;
      el.localGameImage.value = "";
      el.serverCoverDownloadStatus.textContent = t("game.server_cover_ready", "Cover ready; save metadata to store it locally.");
    } catch (_err) {
      if (generation === serverCoverGeneration) el.serverCoverDownloadStatus.textContent = t("game.server_cover_failed", "Cover download or conversion failed. Check the public image URL.");
    } finally {
      if (generation === serverCoverGeneration) {
        el.serverCoverDownloadBtn.disabled = false;
        el.localGameSaveBtn.disabled = false;
      }
    }
  }

  async function onLocalGameSave() {
    if (!el.localGameSaveBtn) {
      return;
    }
    const imageFile = el.localGameImage?.files?.[0] || null;
    let imageDataUrl = state.serverFolderEditing ? downloadedServerCover : "";
    let imageName = "";
    try {
      if (imageFile) {
        imageDataUrl = await fileToDataUrl(imageFile);
        imageName = imageFile.name || "";
      }
      el.localGameSaveBtn.disabled = true;
      el.localGameSaveBtn.classList.add("is-loading");
      el.localGameSaveBtn.setAttribute("aria-busy", "true");
      const payload = buildLocalGamePayload(imageDataUrl, imageName);
      const serverEdit = state.serverFolderEditing;
      const response = serverEdit
        ? await serverApi(
          "folder_metadata",
          () => apiPost("/lan/games", { action: "save_metadata", folder_path: serverEdit.folder.path, item: payload.item }),
          { name: serverEdit.folder.name, item: netbootRemote() ? await fitCover(payload.item) : payload.item },
        )
        : await apiPost("/catalog/games/local-settings", payload);
      if (response?.result?.ok) {
        if (serverEdit) {
          if (response.result.lan) state.lanGameInventory = { ...response.result.lan, remote: serverKey() };
          closeLocalGameModal();
          renderStatusPanel();
          if (serverEdit.shareAfter) await onLanGameShareToggle(serverEdit.folder, true, serverEdit.button);
          return;
        }
        el.settingsStatus.textContent = t(
          "game.local_game_saved",
          "Local game saved.",
        );
        const gameId = String(response?.result?.game_id || payload.item.game_id || "").trim();
        closeLocalGameModal();
        await loadCatalog();
        if (gameId) {
          state.selectedGameId = gameId;
          await loadGameDetail(gameId);
        }
        return;
      }
      const backendMessage = String(response?.result?.message || "error");
      if (el.localGameModalStatus) {
        el.localGameModalStatus.textContent = t(`game.local_game_error_${backendMessage}`, backendMessage);
      }
      el.settingsStatus.textContent = `${t(
        "game.local_game_save_failed",
        "Local game could not be saved.",
      )} (${t(`game.local_game_error_${backendMessage}`, backendMessage)})`;
    } catch (err) {
      const backendMessage = String(err?.message || "error");
      if (el.localGameModalStatus) {
        el.localGameModalStatus.textContent = t(`game.local_game_error_${backendMessage}`, backendMessage);
      }
      el.settingsStatus.textContent = `${t(
        "game.local_game_save_failed",
        "Local game could not be saved.",
      )} (${t(`game.local_game_error_${backendMessage}`, backendMessage)})`;
    } finally {
      if (el.localGameSaveBtn) {
        el.localGameSaveBtn.classList.remove("is-loading");
        el.localGameSaveBtn.setAttribute("aria-busy", "false");
        el.localGameSaveBtn.disabled = false;
      }
    }
  }

  function settingsStorageValue() {
    const isWindows = state.settings.platform === "windows";
    if (isWindows && state.storageLocations.length > 0 && el.storageSelect) {
      return String(el.storageSelect.value || "").trim();
    }
    return String(el.storageInput?.value || "").trim();
  }

  function onLinuxRuntimeChange() {
    if (!el.linuxRuntimeSelect) {
      return;
    }
    state.settings.linux_windows_runtime = String(
      el.linuxRuntimeSelect.value || "wine",
    );
    updateLinuxRuntimeControl();
  }

  async function loadStorageLocations() {
    if (state.settings.platform !== "windows") {
      state.storageLocations = [];
      return;
    }
    try {
      const payload = await apiGet("/platform/storage-locations");
      const locations = Array.isArray(payload.storage_locations)
        ? payload.storage_locations
        : [];
      state.storageLocations = locations
        .map((item) => {
          const id = String(item?.id || "")
            .toUpperCase()
            .slice(0, 1);
          const display = String(item?.display || "").trim();
          return { id, display: display || `${id}:` };
        })
        .filter((item) => item.id);
    } catch (_err) {
      state.storageLocations = [];
    }
  }

  async function loadExtraSyncItems() {
    try {
      const payload = await apiGet("/settings/extra-sync-items");
      state.extraSyncItems = Array.isArray(payload.items) ? payload.items : [];
    } catch (_err) {
      state.extraSyncItems = [];
    }
    renderExtraSyncItems();
  }

  function renderExtraSyncItems() {
    if (!el.extraSyncList) {
      return;
    }
    el.extraSyncList.innerHTML = "";
    if (!state.extraSyncItems.length) {
      const row = document.createElement("li");
      row.className = "extra-sync-item-meta";
      row.textContent = t("settings.extra_sync_empty", "No manual sync items.");
      el.extraSyncList.append(row);
      return;
    }
    for (const item of state.extraSyncItems) {
      const isLocked = Boolean(item.is_seeded_default);
      const row = document.createElement("li");
      row.className = "extra-sync-item";
      const title = document.createElement("div");
      title.className = "extra-sync-item-title";
      title.textContent = `${item.title_en || item.game_id} (${item.game_id})`;

      const meta = document.createElement("div");
      meta.className = "extra-sync-item-meta";
      const enabled = item.sync_enabled
        ? t("settings.extra_sync_enabled", "enabled")
        : t("settings.extra_sync_disabled", "disabled");
      const provider = item.is_game_provider
        ? t("settings.extra_sync_is_provider_enabled", "provider")
        : t("settings.extra_sync_is_provider_disabled", "regular");
      const providerType = String(item.game_provider_type || "resilio").toLowerCase();
      const providerTypeLabel = providerType === "iroh"
        ? t("settings.extra_sync_provider_type_iroh", "LLNG Share")
        : t("settings.extra_sync_provider_type_resilio", "Resilio");
      const hasGameDb = item.has_game_db
        ? t("settings.extra_sync_has_game_db_enabled", "game.db")
        : t("settings.extra_sync_has_game_db_disabled", "no game.db");
      const packedImagePath = String(item.packed_image_path || "").trim();
      const packedImagePassword = String(
        item.packed_image_password || "",
      ).trim();
      const packedImageState = packedImagePath
        ? `${t("settings.extra_sync_packed_image_path", "Packed image path")}: ${packedImagePath}`
        : t(
            "settings.extra_sync_packed_image_path_empty",
            "Packed image path: none",
          );
      const packedPasswordState = packedImagePassword
        ? t("settings.extra_sync_packed_image_password_set", "password set")
        : t(
            "settings.extra_sync_packed_image_password_empty",
            "password empty",
          );
      meta.textContent = `${t("settings.extra_sync_key", "Key")}: ${item.game_key} | ${t("settings.extra_sync_state", "Sync")}: ${enabled} | ${t("settings.extra_sync_provider_type", "Provider Type")}: ${providerTypeLabel} | ${provider} | ${hasGameDb} | ${packedImageState} | ${packedPasswordState}`;

      const actions = document.createElement("div");
      actions.className = "extra-sync-item-actions";

      const editBtn = document.createElement("button");
      editBtn.type = "button";
      editBtn.textContent = t("settings.extra_sync_edit", "Edit");
      if (!isLocked) {
        editBtn.addEventListener("click", () => openExtraSyncModal(item));
      } else {
        editBtn.disabled = true;
      }
      actions.append(editBtn);

      const toggleBtn = document.createElement("button");
      toggleBtn.type = "button";
      toggleBtn.textContent = item.sync_enabled
        ? t("settings.extra_sync_disable", "Disable Sync")
        : t("settings.extra_sync_enable", "Enable Sync");
      toggleBtn.addEventListener("click", () =>
        onExtraSyncToggle(item.game_id, !item.sync_enabled),
      );
      actions.append(toggleBtn);

      if (item.is_game_provider) {
        const refreshImagesBtn = document.createElement("button");
        refreshImagesBtn.type = "button";
        refreshImagesBtn.textContent = t(
          "settings.extra_sync_update_images",
          "Update Images",
        );
        refreshImagesBtn.addEventListener("click", () =>
          onExtraSyncRefreshImages(item.game_id),
        );
        actions.append(refreshImagesBtn);
      }

      const deleteItemBtn = document.createElement("button");
      deleteItemBtn.type = "button";
      deleteItemBtn.textContent = t(
        "settings.extra_sync_delete_item",
        "Delete Item",
      );
      if (!isLocked) {
        deleteItemBtn.addEventListener("click", () =>
          onExtraSyncDeleteItem(item.game_id),
        );
      } else {
        deleteItemBtn.disabled = true;
      }
      actions.append(deleteItemBtn);

      const deleteDataBtn = document.createElement("button");
      deleteDataBtn.type = "button";
      deleteDataBtn.textContent = t(
        "settings.extra_sync_delete_data",
        "Delete Data",
      );
      if (!isLocked) {
        deleteDataBtn.addEventListener("click", () =>
          onExtraSyncDeleteData(item.game_id),
        );
      } else {
        deleteDataBtn.disabled = true;
      }
      actions.append(deleteDataBtn);

      const wipeBtn = document.createElement("button");
      wipeBtn.type = "button";
      wipeBtn.textContent = t("settings.extra_sync_wipe", "Wipe");
      if (!isLocked) {
        wipeBtn.addEventListener("click", () => onExtraSyncWipe(item.game_id));
      } else {
        wipeBtn.disabled = true;
      }
      actions.append(wipeBtn);

      row.append(title, meta, actions);
      el.extraSyncList.append(row);
    }
  }

  function openExtraSyncModal(item = null) {
    state.extraSyncEditingOriginalId = item?.game_id || "";
    el.extraSyncModalTitle.textContent = item
      ? t("settings.extra_sync_modal_edit", "Edit Provider")
      : t("settings.extra_sync_modal_add", "Add Provider");
    el.extraSyncGameId.value = item?.game_id || "";
    el.extraSyncGameId.disabled = Boolean(item);
    el.extraSyncKey.value = item?.game_key || "";
    el.extraSyncTitleEn.value = item?.title_en || "";
    el.extraSyncTitleDe.value = item?.title_de || "";
    el.extraSyncReleaseYear.value = item?.release_year || "";
    el.extraSyncPublisher.value = item?.publisher || "";
    el.extraSyncSize.value = String(item?.size_gb ?? 0);
    el.extraSyncPersons.value = item?.max_players || "";
    el.extraSyncVersion.value = item?.version || "";
    el.extraSyncReadmeEn.value = item?.readme_en || "";
    el.extraSyncReadmeDe.value = item?.readme_de || "";
    el.extraSyncMasterRequired.checked = Boolean(item?.master_required);
    el.extraSyncVisible.checked = item
      ? Boolean(item.visible_in_gamelist)
      : true;
    el.extraSyncEnabled.checked = item ? Boolean(item.sync_enabled) : true;
    el.extraSyncProviderType.value = item?.game_provider_type || "resilio";
    el.extraSyncIsProvider.checked = item
      ? Boolean(item.is_game_provider)
      : true;
    el.extraSyncHasGameDb.checked = item ? Boolean(item.has_game_db) : false;
    el.extraSyncPackedImagePath.value = item?.packed_image_path || "";
    el.extraSyncPackedImagePassword.value = item?.packed_image_password || "";
    el.extraSyncModal.hidden = false;
  }

  function closeExtraSyncModal() {
    el.extraSyncModal.hidden = true;
    state.extraSyncEditingOriginalId = "";
  }

  function buildExtraSyncItemPayload() {
    return {
      game_id: String(el.extraSyncGameId.value || "").trim(),
      game_key: String(el.extraSyncKey.value || "").trim(),
      title_en: String(el.extraSyncTitleEn.value || "").trim(),
      title_de: String(el.extraSyncTitleDe.value || "").trim(),
      release_year: String(el.extraSyncReleaseYear.value || "").trim(),
      publisher: String(el.extraSyncPublisher.value || "").trim(),
      size_gb: Number(el.extraSyncSize.value || "0"),
      max_players: String(el.extraSyncPersons.value || "").trim(),
      version: String(el.extraSyncVersion.value || "").trim(),
      readme_en: String(el.extraSyncReadmeEn.value || "").trim(),
      readme_de: String(el.extraSyncReadmeDe.value || "").trim(),
      master_required: Boolean(el.extraSyncMasterRequired.checked),
      visible_in_gamelist: Boolean(el.extraSyncVisible.checked),
      sync_enabled: Boolean(el.extraSyncEnabled.checked),
      game_provider_type: String(el.extraSyncProviderType.value || "resilio")
        .trim()
        .toLowerCase(),
      is_game_provider: Boolean(el.extraSyncIsProvider.checked),
      has_game_db: Boolean(el.extraSyncHasGameDb.checked),
      packed_image_path: String(el.extraSyncPackedImagePath.value || "").trim(),
      packed_image_password: String(
        el.extraSyncPackedImagePassword.value || "",
      ).trim(),
    };
  }

  async function onExtraSyncSave() {
    const payload = {
      original_game_id: state.extraSyncEditingOriginalId,
      item: buildExtraSyncItemPayload(),
    };
    try {
      const response = await apiPost("/settings/extra-sync-items", payload);
      state.extraSyncItems = response.result.items || [];
      renderExtraSyncItems();
      closeExtraSyncModal();
      el.settingsStatus.textContent = t("settings.saved", "Settings saved.");
      await loadCatalog();
    } catch (err) {
      const backendMessage = String(err?.message || "error");
      el.settingsStatus.textContent = `${t("settings.save_failed", "Saving settings failed.")} (${t(`settings.error_${backendMessage}`, backendMessage)})`;
    }
  }

  async function onExtraSyncBootstrapImport() {
    const file = el.extraSyncImportFile?.files?.[0];
    if (!file) return;
    el.extraSyncImportBtn.disabled = true;
    try {
      const bootstrap = JSON.parse(await file.text());
      if (!Array.isArray(bootstrap?.items)) {
        throw new Error("extra_sync_bootstrap_invalid");
      }
      const response = await apiPost(
        "/settings/extra-sync-items/import-bootstrap",
        { items: bootstrap.items },
      );
      const result = response.result || {};
      if (result.ok === false) {
        throw new Error(String(result.message || "provider_import_failed"));
      }
      state.extraSyncItems = Array.isArray(result.items) ? result.items : [];
      renderExtraSyncItems();
      el.settingsStatus.textContent = `${t("settings.provider_imported", "Providers imported")}: ${Number(result.imported || 0)}`;
      await loadCatalog();
    } catch (err) {
      const errorKey = String(err?.message || "provider_import_failed").split(":", 1)[0];
      el.settingsStatus.textContent = t(
        `settings.error_${errorKey}`,
        t("settings.provider_import_failed", "Provider import failed."),
      );
    } finally {
      el.extraSyncImportFile.value = "";
      el.extraSyncImportBtn.disabled = false;
    }
  }

  async function onExtraSyncToggle(gameId, enabled) {
    try {
      const response = await apiPost("/settings/extra-sync-items/toggle-sync", {
        game_id: gameId,
        sync_enabled: enabled,
      });
      state.extraSyncItems = response.result.items || [];
      renderExtraSyncItems();
      el.settingsStatus.textContent = t("settings.saved", "Settings saved.");
    } catch (err) {
      const errorMessage = String(err?.message || "");
      const errorKey = errorMessage.split(":", 1)[0];
      const localizedError = t(`status.error_${errorKey}`, errorMessage);
      el.settingsStatus.textContent = `${t("settings.save_failed", "Saving settings failed.")} (${localizedError})`;
    }
  }

  async function onExtraSyncRefreshImages(gameId) {
    try {
      const response = await apiPost(
        "/settings/extra-sync-items/refresh-images",
        {
          game_id: gameId,
        },
      );
      state.extraSyncItems = response.result.items || [];
      renderExtraSyncItems();
      el.settingsStatus.textContent = t(
        "settings.images_refreshed",
        "Images refreshed.",
      );
    } catch (err) {
      const backendMessage = String(err?.message || "error");
      el.settingsStatus.textContent = `${t("settings.image_refresh_failed", "Image refresh failed.")} (${t(`settings.error_${backendMessage}`, backendMessage)})`;
    }
  }

  async function onExtraSyncDeleteItem(gameId) {
    if (
      !await askConfirm(
        t(
          "settings.extra_sync_confirm_delete_item",
          "Delete item from settings and sync?",
        ),
        { danger: true },
      )
    ) {
      return;
    }
    try {
      const response = await apiPost("/settings/extra-sync-items/delete-item", {
        game_id: gameId,
      });
      state.extraSyncItems = response.result.items || [];
      renderExtraSyncItems();
      await loadCatalog();
      el.settingsStatus.textContent = t("settings.saved", "Settings saved.");
    } catch (err) {
      el.settingsStatus.textContent = `${t("settings.save_failed", "Saving settings failed.")} (${err.message})`;
    }
  }

  async function onExtraSyncDeleteData(gameId) {
    if (
      !await askConfirm(
        t(
          "settings.extra_sync_confirm_delete_data",
          "Delete local data and remove from sync?",
        ),
        { danger: true },
      )
    ) {
      return;
    }
    try {
      const response = await apiPost("/settings/extra-sync-items/delete-data", {
        game_id: gameId,
      });
      state.extraSyncItems = response.result.items || [];
      renderExtraSyncItems();
      await loadCatalog();
      el.settingsStatus.textContent = t("settings.saved", "Settings saved.");
    } catch (err) {
      el.settingsStatus.textContent = `${t("settings.save_failed", "Saving settings failed.")} (${err.message})`;
    }
  }

  async function onExtraSyncWipe(gameId) {
    if (
      !await askConfirm(
        t(
          "settings.extra_sync_confirm_wipe",
          "Wipe item from settings, sync, and disk?",
        ),
        { danger: true },
      )
    ) {
      return;
    }
    try {
      const response = await apiPost("/settings/extra-sync-items/wipe", {
        game_id: gameId,
      });
      state.extraSyncItems = response.result.items || [];
      renderExtraSyncItems();
      await loadCatalog();
      el.settingsStatus.textContent = t("settings.saved", "Settings saved.");
    } catch (err) {
      el.settingsStatus.textContent = `${t("settings.save_failed", "Saving settings failed.")} (${err.message})`;
    }
  }

  function updateWelcomeWizardState() {
    if (!el.welcomeWizard) {
      return;
    }
    if (!state.backendReady) {
      el.welcomeWizard.hidden = true;
      return;
    }
    const visible = shouldShowWelcomeWizard();
    el.welcomeWizard.hidden = !visible;
    if (visible) {
      if (!String(el.wizardConsole?.textContent || "").trim()) {
        setWizardConsoleLines([
          t(
            "wizard.console_idle",
            "Ready. Press Save And Continue to start setup.",
          ),
        ]);
      }
    }
  }

  // ---- HUD shell (LLNG-380): sidebar, settings categories and search, appearance ----
  const SETTINGS_CATEGORY_KEYS = {
    profile: ["settings.category_profile", "Profile & look"],
    library: ["settings.category_library", "Library"],
    network: ["settings.category_network", "Network & LAN"],
    providers: ["settings.category_providers", "Sync providers"],
    server: ["settings.category_server", "LAN server"],
    advanced: ["settings.category_advanced", "Advanced"],
  };
  const UI_PREF_LABELS = {
    seasonal: ["settings.ui_seasonal", "Seasonal effects (snow in December, New Year, Halloween, Easter)"],
    sounds: ["settings.ui_sounds", "Interface sounds"],
    spectrum: ["settings.ui_spectrum", "Spectrum at the bottom while the jukebox plays"],
    network_graph: ["settings.ui_network_graph", "Live network graph in the background"],
    cursor_trail: ["settings.ui_cursor_trail", "Cursor trail"],
    gamepad: ["settings.ui_gamepad", "Gamepad control"],
    boot_sequence: ["settings.ui_boot_sequence", "Boot sequence at startup"],
    reduced_motion: ["settings.ui_reduced_motion", "Reduce motion (still image instead of animation)"],
  };
  const UI_ACCENT_KEYS = {
    cyan: ["settings.ui_accent_cyan", "Cyan"],
    magenta: ["settings.ui_accent_magenta", "Magenta"],
    amber: ["settings.ui_accent_amber", "Amber"],
    lime: ["settings.ui_accent_lime", "Lime"],
    violet: ["settings.ui_accent_violet", "Violet"],
  };

  function setTextById(id, key, fallback) {
    const node = document.getElementById(id);
    if (node) node.textContent = t(key, fallback);
  }

  function applyHudStaticText() {
    setTextById("nav-group-play-title", "ui.nav_group_play", "Play");
    setTextById("nav-group-party-title", "ui.nav_group_party", "Party");
    setTextById("nav-group-system-title", "ui.nav_group_system", "System");
    setTabLabel(el.tabToolsBtn, t("tools.tab", "Tools"));
    setTextById("tools-title", "tools.title", "Tools");
    setTextById("tools-intro", "tools.intro", "Programs and system images that LANLauncherNG downloads but does not install or start as games.");
    setTextById("tools-empty", "tools.empty", "No tools are available yet.");
    toolsUi.render();
    netbootUi.render();
    netbootUi.relabel();
    setTextById("hud-countdown-label", "ui.hud_countdown", "New Year in");
    setTextById("hud-stat-online-label", "ui.hud_stat_online", "online");
    setTextById("hud-stat-playing-label", "ui.hud_stat_playing", "playing");
    setTextById("hud-stat-shared-label", "ui.hud_stat_shared", "shared in the party");
    setTextById("hud-disk-label", "ui.drive_label", "LAN drive");
    setTextById("lan-pair-server-title", "settings.lan_pair_server_title", "Approval code for new devices");
    for (const summary of document.querySelectorAll(".settings-more-summary")) summary.textContent = t("settings.more", "More");
    setTextById("provider-console-title", "ui.provider_console_title", "Provider console");
    setTextById("settings-search-empty", "settings.search_empty", "No setting matches the search.");
    setTextById("settings-section-appearance-title", "settings.section_appearance", "Interface & effects");
    setTextById("settings-section-storage-title", "settings.section_storage", "Storage and runtime");
    setTextById("settings-section-lan-title", "settings.section_lan", "LAN mode");
    setTextById("settings-section-advanced-title", "settings.section_advanced", "Advanced");
    setTextById("label-ui-effects", "settings.ui_effects", "Effect quality");
    setTextById("label-ui-accent", "settings.ui_accent", "Accent colour");
    setTextById("ui-preferences-hint", "settings.ui_hint", "Applies at once on this device. Animations pause while the window is in the background, for example while a game runs.");
    for (const [category, [key, fallback]] of Object.entries(SETTINGS_CATEGORY_KEYS)) {
      setTextById(`settings-nav-${category}`, key, fallback);
    }
    for (const [pref, [key, fallback]] of Object.entries(UI_PREF_LABELS)) {
      setTextById(`label-ui-pref-${pref.replace(/_/g, "-")}`, key, fallback);
    }
    if (el.uiEffectsSelect) {
      const names = { high: ["settings.ui_effects_high", "High"], low: ["settings.ui_effects_low", "Low (saves power)"], off: ["settings.ui_effects_off", "Off"] };
      for (const option of el.uiEffectsSelect.options) {
        const [key, fallback] = names[option.value];
        option.textContent = t(key, fallback);
      }
    }
    for (const swatch of el.uiAccentPicker?.querySelectorAll("[data-accent]") || []) {
      const [key, fallback] = UI_ACCENT_KEYS[swatch.dataset.accent];
      swatch.title = t(key, fallback);
      swatch.setAttribute("aria-label", t(key, fallback));
    }
    if (el.settingsSearch) {
      el.settingsSearch.placeholder = t("settings.search_placeholder", "Search settings");
      el.settingsSearch.setAttribute("aria-label", t("settings.search_placeholder", "Search settings"));
    }
    if (el.hudSidebarToggle) {
      const label = document.body.classList.contains("hud-sidebar-collapsed")
        ? t("ui.nav_expand", "Expand navigation") : t("ui.nav_collapse", "Collapse navigation");
      el.hudSidebarToggle.title = label;
      el.hudSidebarToggle.setAttribute("aria-label", label);
    }
    const nav = document.querySelector(".hud-sidebar");
    if (nav) nav.setAttribute("aria-label", t("ui.nav_label", "Primary sections"));
    updateHudTitle();
  }

  function applyUiPreferencesToForm() {
    const prefs = window.LLNGFxCore ? window.LLNGFxCore.preferences(state.settings.ui_preferences) : (state.settings.ui_preferences || {});
    if (el.uiEffectsSelect) el.uiEffectsSelect.value = prefs.effects || "high";
    for (const input of document.querySelectorAll("[data-ui-pref]")) {
      input.checked = Boolean(prefs[input.dataset.uiPref]);
    }
    for (const swatch of el.uiAccentPicker?.querySelectorAll("[data-accent]") || []) {
      const selected = swatch.dataset.accent === prefs.accent;
      swatch.classList.toggle("is-selected", selected);
      swatch.setAttribute("aria-checked", selected ? "true" : "false");
    }
  }

  async function saveUiPreference(changes) {
    const next = { ...(state.settings.ui_preferences || {}), ...changes };
    // Apply at once; the server copy only makes the choice survive a restart.
    state.settings.ui_preferences = next;
    fxEmit("preferences", { preferences: next });
    applyUiPreferencesToForm();
    try {
      const payload = await apiPost("/settings/ui", { ui_preferences: changes });
      const result = payload?.result || {};
      if (result.settings?.ui_preferences) state.settings.ui_preferences = result.settings.ui_preferences;
      if (result.ok === false) {
        el.uiPreferencesStatus.textContent = t(`settings.ui_error_${result.message}`, t("settings.ui_save_failed", "The interface settings could not be saved."));
        fxEmit("preferences", { preferences: state.settings.ui_preferences });
        applyUiPreferencesToForm();
        return;
      }
      el.uiPreferencesStatus.textContent = "";
    } catch (_err) {
      el.uiPreferencesStatus.textContent = t("settings.ui_save_failed", "The interface settings could not be saved.");
    }
  }

  function setSettingsCategory(category) {
    const value = SETTINGS_CATEGORY_KEYS[category] ? category : "profile";
    state.settingsCategory = value;
    localStorage.setItem("llng.settings_category", value);
    applySettingsFilter();
  }

  // A category is offered only if it has a visible section (e.g. LAN server).
  function settingsCategoryHasContent(panel) {
    return [...panel.children].some((child) => !child.hidden);
  }

  function applySettingsFilter() {
    const query = String(el.settingsSearch?.value || "").trim();
    const core = window.LLNGFxCore;
    const searching = query.length > 0 && Boolean(core);
    let anyMatch = false;
    let current = state.settingsCategory || localStorage.getItem("llng.settings_category") || "profile";
    const available = [...document.querySelectorAll(".settings-category")]
      .filter((panel) => settingsCategoryHasContent(panel))
      .map((panel) => panel.dataset.settingsCategory);
    if (!available.includes(current)) current = available[0] || "profile";
    for (const panel of document.querySelectorAll(".settings-category")) {
      const category = panel.dataset.settingsCategory;
      for (const group of panel.querySelectorAll(".settings-group")) {
        const title = group.querySelector("h4")?.textContent || "";
        const titleMatch = searching && core.searchMatches(query, title);
        let groupMatch = !searching || titleMatch;
        for (const item of group.children) {
          if (item.tagName === "H4") continue;
          const match = !searching || titleMatch || core.searchMatches(query, `${item.textContent} ${[...item.querySelectorAll("input, select")].map((node) => node.placeholder || "").join(" ")}`);
          item.classList.toggle("is-search-hidden", !match);
          // A hit inside a collapsed "More" block must be visible.
          if (searching && match && item.tagName === "DETAILS") item.open = true;
          if (match) groupMatch = true;
        }
        group.classList.toggle("is-search-hidden", !groupMatch);
        if (searching && groupMatch && !group.hidden) anyMatch = true;
      }
      // Only write changed values: the MutationObserver below watches "hidden".
      const hidePanel = searching ? false : category !== current;
      if (panel.hidden !== hidePanel) panel.hidden = hidePanel;
      panel.classList.toggle("is-searching", searching);
      const button = document.getElementById(`settings-nav-${category}`);
      if (button) {
        button.hidden = !available.includes(category);
        button.classList.toggle("is-active", !searching && category === current);
        button.setAttribute("aria-selected", !searching && category === current ? "true" : "false");
      }
    }
    if (el.settingsSearchEmpty) el.settingsSearchEmpty.hidden = !searching || anyMatch;
  }

  function setSidebarCollapsed(collapsed) {
    document.body.classList.toggle("hud-sidebar-collapsed", collapsed);
    localStorage.setItem("llng.sidebar_collapsed", collapsed ? "1" : "0");
    el.hudSidebarToggle?.setAttribute("aria-expanded", collapsed ? "false" : "true");
    applyHudStaticText();
    window.setTimeout(() => fxEmit("nav-changed", { tab: state.activeTab }), 260);
  }

  function bindHudShellEvents() {
    setSidebarCollapsed(localStorage.getItem("llng.sidebar_collapsed") === "1");
    el.hudSidebarToggle?.addEventListener("click", () => setSidebarCollapsed(!document.body.classList.contains("hud-sidebar-collapsed")));
    el.settingsNav?.addEventListener("click", (event) => {
      const button = event.target.closest("[data-settings-nav]");
      if (!button) return;
      if (el.settingsSearch) el.settingsSearch.value = "";
      setSettingsCategory(button.dataset.settingsNav);
    });
    el.settingsSearch?.addEventListener("input", applySettingsFilter);
    el.uiEffectsSelect?.addEventListener("change", () => saveUiPreference({ effects: el.uiEffectsSelect.value }));
    for (const input of document.querySelectorAll("[data-ui-pref]")) {
      input.addEventListener("change", () => saveUiPreference({ [input.dataset.uiPref]: input.checked }));
    }
    el.uiAccentPicker?.addEventListener("click", (event) => {
      const swatch = event.target.closest("[data-accent]");
      if (swatch) saveUiPreference({ accent: swatch.dataset.accent });
    });
    // Sections such as LAN server appear later; keep the category list in step.
    const body = document.getElementById("settings-body");
    if (body && window.MutationObserver) {
      new MutationObserver(() => {
        window.clearTimeout(state.settingsFilterTimer);
        state.settingsFilterTimer = window.setTimeout(applySettingsFilter, 50);
      }).observe(body, { attributes: true, attributeFilter: ["hidden"], subtree: true });
    }
    applySettingsFilter();
  }

  function applySettingsToForm() {
    applyUiPreferencesToForm();
    el.nicknameInput.value = state.settings.nickname || "";
    el.themeSelect.value = state.settings.theme || "dark";
    el.logLevelSelect.value = state.settings.log_level || "WARNING";
    if (el.logsLevelSelect) {
      el.logsLevelSelect.value = state.settings.log_level || "WARNING";
    }
    el.autoSyncCheckbox.checked = Boolean(state.settings.auto_start_sync);
    if (el.syncOnlyModeCheckbox) {
      el.syncOnlyModeCheckbox.checked = Boolean(state.settings.sync_only_mode);
    }
    if (el.lanStatisticsCheckbox) {
      el.lanStatisticsCheckbox.checked = state.settings.send_lan_statistics !== false;
    }
    if (el.playPauseCheckbox) {
      el.playPauseCheckbox.checked = Boolean(state.settings.pause_sync_while_playing);
    }
    if (el.gamepadKeysCheckbox) el.gamepadKeysCheckbox.checked = Boolean(state.settings.gamepad_keys);
    document.getElementById("beamer-view-checkbox").checked = state.settings.beamer_view === true;
    document.getElementById("beamer-language").value = state.settings.beamer_language || "";
    document.getElementById("beamer-url").textContent = beamerAddressText(state.settings.beamer);
    if (el.lanModeSelect) {
      el.lanModeSelect.value =
        state.settings.lan_mode || "client";
    }
    const isWindows = state.settings.platform === "windows";
    el.storageInput.value = isWindows
      ? state.settings.windows_game_drive_letter
      : state.settings.linux_install_path;
    if (el.linuxRuntimeSelect) {
      el.linuxRuntimeSelect.value =
        state.settings.linux_windows_runtime || "wine";
    }
    if (el.linuxProtonPathInput) {
      el.linuxProtonPathInput.value = state.settings.linux_proton_path || "";
    }
    if (el.linuxProtonGePathInput) {
      el.linuxProtonGePathInput.value =
        state.settings.linux_proton_ge_path || "";
    }
    updateSettingsStorageControl();
    updateLinuxRuntimeControl();
    renderLanGameSharePanel();
    renderLanDiscoveryVisibility();
    if (el.logsSourceFilterSelect) {
      el.logsSourceFilterSelect.value = normalizeLogFilter(
        state.logsSourceFilter,
      );
    }
    if (el.logsLengthSelect) {
      el.logsLengthSelect.value = normalizeLogLimit(state.logsLimit);
    }
    const syncBlocked = !state.settings.library_path_initialized;
    if (syncBlocked) {
      el.settingsStatus.textContent = t(
        "settings.first_run_path_required",
        "First run: save library path in settings before starting sync.",
      );
    }
    updateDetailActionStates();
    updateInstallPrereqButtonState();
    updateNetworkModeButtonState();
    syncWizardInputsFromSettings();
    setSettingsDirty(false);
    updateWelcomeWizardState();
  }

  function setSettingsDirty(dirty) {
    state.settingsDirty = Boolean(dirty);
    el.saveSettingsBtn?.classList.toggle("is-dirty", state.settingsDirty);
  }

  // Windows: the WebView2 window program (ADR-0006) has no texts of its own; it
  // takes its tray menu and notice from the page, in the current language.
  function sendWindowShellTexts() {
    const shell = window.chrome?.webview;
    if (!shell || typeof shell.postMessage !== "function") return;
    shell.postMessage([
      "llng-window:texts",
      t("window.tray_open", "Open"),
      t("window.tray_quit", "Quit"),
      t("window.tray_hidden", "LANLauncherNG keeps running in the notification area."),
      t("window.update_title", "LANLauncherNG update"),
      t("window.update_working", "Installing the update. Please wait..."),
      t("window.update_done", "Update installed. LANLauncherNG is starting..."),
      t("window.update_failed", "The update failed. The previous version is restored where possible."),
      t("window.update_close", "Close"),
      t("window.update_done_stopped", "Update installed. Start LANLauncherNG to use it."),
      t("window.update_step_start", "Starting the update"),
      t("window.update_step_verify", "Checking the update package"),
      t("window.update_step_elevate", "Administrator approval needed: Windows asks whether \"LLNG Updater\" may make changes to this computer. Please confirm that prompt."),
      t("window.update_step_elevated", "Approved. Continuing with administrator rights"),
      t("window.update_step_stage", "Unpacking the new version"),
      t("window.update_step_swap", "Replacing the program files (the old version is kept as a backup)"),
      t("window.update_step_health", "Checking the new version"),
      t("window.update_step_rollback", "The new version did not work. Restoring the previous version"),
      t("window.update_step_done", "Update applied"),
      t("window.update_step_blocked", "A file of the program folder is still in use. Close all windows showing this folder or restart Windows, then update again. Nothing was changed."),
    ].map((text) => String(text).replace(/\n/g, " ")).join("\n"));
  }

  function applyStaticText() {
    document.documentElement.lang = state.locale;
    sendWindowShellTexts();
    applyPartyDockText();
    applyLauncherSiteBranding();
    el.appSubtitle.textContent = t(
      "app.subtitle",
      "Cross-platform LAN game launcher",
    );
    if (el.topUpdateHint) {
      el.topUpdateHint.textContent = t(
        "app.update_available_hint",
        "Restart to install update",
      );
      el.topUpdateHint.hidden = !state.updateAvailable;
      const restartTip = t(
        "app.update_restart_tooltip",
        "Click to close LANLauncherNG, install the update and start it again.",
      );
      el.topUpdateHint.title = restartTip;
      el.topUpdateHint.setAttribute("aria-label", restartTip);
    }
    updateTopbarUpdateState();
    if (el.topHelpDocs) {
      const helpText = t("ui.open_local_docs", "Open local documentation");
      el.topHelpDocs.textContent = "?";
      el.topHelpDocs.title = helpText;
      el.topHelpDocs.setAttribute("aria-label", helpText);
    }
    if (el.topTrafficToggle) {
      const hoverText = trafficHintText();
      el.topTrafficToggle.removeAttribute("title");
      el.topTrafficToggle.setAttribute("aria-label", hoverText);
    }
    updateTopbarTrafficSizing();
    renderLauncherLinksDropdown();
    if (el.localeSelect) {
      el.localeSelect.setAttribute("aria-label", t("ui.language", "Language"));
      el.localeSelect.title = t("ui.language", "Language");
    }
    el.stopAppBtn.textContent = t("app.stop", "Stop App");
    // The Windows window hides to the notification area when closed and is quit there (LLNG-601). Without it
    // (WebView2 missing, Linux) the page is the only place to end the launcher.
    el.stopAppBtn.hidden = Boolean(window.chrome?.webview);
    el.searchInput.placeholder = t("ui.search_placeholder", "Search games");

    el.sortSelect.options[0].text = t("ui.sort_title_asc", "Title A-Z");
    el.sortSelect.options[1].text = t("ui.sort_title_desc", "Title Z-A");
    el.sortSelect.options[2].text = t(
      "ui.sort_version_desc",
      "Newest update date",
    );
    el.sortSelect.options[3].text = t("ui.sort_size_desc", "Largest first");
    el.sortSelect.options[4].text = t("ui.sort_players_desc", "Most players");
    el.sortSelect.options[5].text = t(
      "ui.sort_sync_progress_asc",
      "Sync Progress 0-100%",
    );
    el.sortSelect.options[6].text = t(
      "ui.sort_sync_progress_desc",
      "Sync Progress 100-0%",
    );

    el.installedSelect.options[0].text = t("ui.filter_all", "All");
    el.installedSelect.options[1].text = t("ui.filter_installed", "Installed");
    el.installedSelect.options[2].text = t("ui.filter_missing", "Missing");
    el.installedSelect.options[3].text = t(
      "ui.filter_downloading",
      "Downloading",
    );
    el.installedSelect.options[4].text = t(
      "ui.filter_updates",
      "Updates Available",
    );
    if (el.installedSelect.options.length >= 9) {
      el.installedSelect.options[5].text = t("ui.filter_installing", "Installing");
      el.installedSelect.options[6].text = t("ui.filter_syncing", "Syncing");
      el.installedSelect.options[7].text = t("ui.filter_not_syncing", "Not syncing");
      el.installedSelect.options[8].text = t("ui.filter_hidden", "Hidden");
    }
    renderGenreOptions();

    el.rescanBtn.textContent = t("ui.rescan", "Rescan");
    el.rescanBtn.title = t(
      "ui.rescan_help",
      "Rescan updates installed/missing state by checking local game folders and markers.",
    );
    el.installCheckBtn.textContent = t(
      "ui.install_check",
      "Re-Add Games to Sync",
    );
    el.syncRemoveAllBtn.textContent = t("ui.sync_remove_all", "Remove All Games from Sync");
    if (el.labelGridSize) {
      el.labelGridSize.textContent = t("ui.tile_size", "Tile size");
    }
    if (el.gridSizeSelect) {
      el.gridSizeSelect.setAttribute(
        "aria-label",
        t("ui.tile_size", "Tile size"),
      );
      el.gridSizeSelect.options[0].text = t(
        "ui.tile_size_very_small",
        "Very small",
      );
      el.gridSizeSelect.options[1].text = t("ui.tile_size_small", "Small");
      el.gridSizeSelect.options[2].text = t("ui.tile_size_medium", "Medium");
      el.gridSizeSelect.options[3].text = t("ui.tile_size_big", "Big");
      el.gridSizeSelect.options[4].text = t(
        "ui.tile_size_very_big",
        "Very big",
      );
    }
    el.viewListBtn.textContent = t("ui.view_list", "List");
    el.viewGridBtn.textContent = t("ui.view_grid", "Grid");
    el.detailEmpty.textContent = t(
      "ui.detail_empty",
      "Select a game to view details.",
    );
    el.syncStart.textContent = t("sync.start", "Start Sync");
    el.syncStop.textContent = t("sync.stop", "Stop Sync");
    if (el.syncOnly) {
      el.syncOnly.textContent = t("sync.download_only", "Start sync only");
    }
    el.openLibrary.textContent = t("ui.open_library", "Open Library Folder");
    el.openGameFolder.textContent = t(
      "ui.open_game_folder",
      "Open Game Folder",
    );
    if (el.installAnywayBtn) {
      el.installAnywayBtn.textContent = t(
        "game.install_anyway",
        "Install Anyway",
      );
    }
    if (el.editLocalGameBtn) {
      el.editLocalGameBtn.textContent = t(
        "game.edit_local_game",
        "Edit Local Game",
      );
    }
    if (el.labelDetailLinuxRuntime) {
      el.labelDetailLinuxRuntime.textContent = t(
        "game.detail_linux_runtime_label",
        "Runtime for this game",
      );
    }
    if (el.detailLinuxRuntimeSelect) {
      el.detailLinuxRuntimeSelect.options[0].text = t(
        "game.detail_linux_runtime_use_global",
        "Use global runtime",
      );
      el.detailLinuxRuntimeSelect.options[1].text = t(
        "settings.linux_runtime_native",
        "Native preferred",
      );
      el.detailLinuxRuntimeSelect.options[2].text = t(
        "settings.linux_runtime_wine",
        "Wine",
      );
      el.detailLinuxRuntimeSelect.options[3].text = t(
        "settings.linux_runtime_proton",
        "Proton",
      );
      el.detailLinuxRuntimeSelect.options[4].text = t(
        "settings.linux_runtime_proton_ge",
        "Proton GE",
      );
    }
    if (el.labelDetailLinuxLeaveTerminalOpenInline) {
      el.labelDetailLinuxLeaveTerminalOpenInline.textContent = t(
        "game.detail_linux_leave_terminal_open",
        "Leave terminal open after start",
      );
    }
    el.startGameBtn.textContent = t("game.start", "Start Game");
    el.startServerBtn.textContent = t("game.start_server", "Start Server");
    el.deleteGameBtn.textContent = t("game.delete", "Delete Game");
    if (el.installProtonCommonDepsBtn) {
      el.installProtonCommonDepsBtn.textContent = t(
        "game.install_prefix_common_deps_btn",
        "Install Common Prefix Dependencies",
      );
    }
    if (el.detailWinetricksTitle) {
      el.detailWinetricksTitle.textContent = t(
        "game.winetricks_title",
        "Prefix Dependencies",
      );
    }
    if (el.detailWinetricksNote) {
      el.detailWinetricksNote.textContent = t(
        "game.winetricks_note",
        "Select packages to install into this game prefix. Removal opens the prefix uninstaller.",
      );
    }
    if (el.detailWinetricksSelectCommon) {
      el.detailWinetricksSelectCommon.textContent = t(
        "game.winetricks_select_recommended",
        "Select Recommended For Game",
      );
    }
    if (el.detailWinetricksSelectAll) {
      el.detailWinetricksSelectAll.textContent = t(
        "game.winetricks_select_all",
        "Select All",
      );
    }
    if (el.detailWinetricksSelectNone) {
      el.detailWinetricksSelectNone.textContent = t(
        "game.winetricks_select_none",
        "Clear",
      );
    }
    if (el.detailWinetricksSaveBtn) {
      el.detailWinetricksSaveBtn.textContent = t(
        "game.winetricks_save_metadata",
        "Save current dependency config",
      );
    }
    if (el.detailWinetricksInstallBtn) {
      el.detailWinetricksInstallBtn.textContent = t(
        "game.winetricks_install_selected",
        "Install Selected",
      );
    }
    if (el.detailWinetricksRemoveBtn) {
      el.detailWinetricksRemoveBtn.textContent = t(
        "game.winetricks_open_uninstaller",
        "Open Prefix Uninstaller",
      );
    }
    if (el.detailLocalNote) {
      el.detailLocalNote.textContent = t(
        "game.local_detail_hint",
        "Local entries are not synced to the network.",
      );
    }
    renderDetailWinetricksPackages();

    setTabLabel(el.tabHomeBtn, t("ui.tab_home", "Home"));
    setTabLabel(el.tabProvidersBtn, t("ui.tab_providers", "Sync & providers"));
    setTabLabel(el.tabSettingsBtn, t("ui.tab_settings", "Settings"));
    setTabLabel(el.tabLogsBtn, t("ui.tab_logs", "Logs"));
    applyHudStaticText();
    if (el.providersPanel) {
      el.providersPanel.setAttribute(
        "aria-label",
        t("ui.providers_title", "Sync & providers"),
      );
    }
    setTextById("providers-title", "ui.providers_title", "Sync & providers");
    setTextById("providers-description", "ui.providers_description", "Sync health, live metrics and the console of each provider.");
    if (el.statusProvidersTitle) {
      el.statusProvidersTitle.textContent = t(
        "status.providers_heading",
        "Providers",
      );
    }
    if (el.statusProvidersDescription) {
      el.statusProvidersDescription.textContent = t(
        "status.providers_description",
        "Select a provider to show its console below.",
      );
    }
    if (el.providerOpenExternalBtn) {
      el.providerOpenExternalBtn.textContent = t(
        "ui.provider_open_external",
        "Open Provider Externally",
      );
    }
    if (el.providerFrameStatus) {
      el.providerFrameStatus.textContent = t(
        "ui.provider_embed_hint",
        "If the embedded view is blocked, open the provider externally.",
      );
    }
    if (el.providerTabs.iroh) {
      el.providerTabs.iroh.textContent = t("ui.provider_iroh", "LLNG Share");
    }
    for (const [column, fallback] of [["name", "Name"], ["state", "State"], ["progress", "Progress"], ["size", "Size"], ["peers", "Peers"], ["download", "Downloaded"], ["upload", "Uploaded"]]) {
      const node = document.getElementById(`share-th-${column}`);
      if (node) node.textContent = t(`ui.share_column_${column}`, fallback);
    }

    el.settingsTitle.textContent = t("settings.title", "Settings");
    el.settingsSectionGeneralTitle.textContent = t(
      "settings.section_general",
      "Profile",
    );
    el.settingsSectionLibraryTitle.textContent = t(
      "settings.section_library_scan",
      "Library and Scan",
    );
    el.settingsSectionNetworkTitle.textContent = t(
      "settings.section_network_service",
      "Network and Service",
    );
    el.wizardTitle.textContent = t("wizard.title", "Welcome");
    el.wizardText.textContent = t(
      "wizard.text",
      "Please configure nickname and install path.",
    );
    el.wizardProviderGuidanceTitle.textContent = t(
      "wizard.provider_guidance_title",
      "Game distribution",
    );
    el.wizardProviderGlobal.textContent = t("wizard.provider_global");
    el.wizardProviderLegacy.textContent = t("wizard.provider_legacy");
    el.wizardProviderLan.textContent = t("wizard.provider_lan");
    el.wizardLabelNickname.textContent = t("settings.nickname", "Nickname");
    el.wizardNicknameInput.placeholder = t(
      "settings.nickname_placeholder",
      "Player name",
    );
    el.wizardLabelStorage.textContent =
      state.settings.platform === "windows"
        ? t("settings.storage_windows", "Windows drive letter")
        : t("settings.storage_linux", "Install path");
    if (state.settings.platform === "windows") {
      el.wizardStorageInput.placeholder = "D";
    } else {
      el.wizardStorageInput.placeholder = "/media/library";
    }
    el.wizardSaveBtn.textContent = t("wizard.save", "Save And Continue");
    if (!String(el.wizardConsole?.textContent || "").trim()) {
      setWizardConsoleLines([
        t(
          "wizard.console_idle",
          "Ready. Press Save And Continue to start setup.",
        ),
      ]);
    }
    el.labelAppVersion.textContent = t("settings.app_version", "Version");
    el.labelNickname.textContent = t("settings.nickname", "Nickname");
    el.nicknameInput.placeholder = t(
      "settings.nickname_placeholder",
      "Player name",
    );
    el.labelTheme.textContent = t("settings.theme", "Theme");
    el.themeSelect.options[0].text = t("settings.theme_dark", "Dark");
    el.themeSelect.options[1].text = t("settings.theme_light", "Light");
    el.labelLogLevel.textContent = t("settings.log_level", "Log level");
    el.logLevelSelect.options[0].text = t("settings.log_warning", "Warning");
    el.logLevelSelect.options[1].text = t("settings.log_error", "Error");
    el.logLevelSelect.options[2].text = t("settings.log_info", "Info");
    el.logLevelSelect.options[3].text = t("settings.log_debug", "Debug");
    if (el.logLevelSelect.options.length >= 5) {
      el.logLevelSelect.options[4].text = t(
        "settings.log_critical",
        "Critical",
      );
    }
    if (el.logsLevelLabel) {
      el.logsLevelLabel.textContent = t(
        "logs.log_level",
        "Live log level",
      );
    }
    if (el.logsLevelSelect?.options?.length >= 5) {
      el.logsLevelSelect.options[0].text = t("settings.log_warning", "Warning");
      el.logsLevelSelect.options[1].text = t("settings.log_error", "Error");
      el.logsLevelSelect.options[2].text = t("settings.log_info", "Info");
      el.logsLevelSelect.options[3].text = t("settings.log_debug", "Debug");
      el.logsLevelSelect.options[4].text = t(
        "settings.log_critical",
        "Critical",
      );
    }
    if (el.logsSourceFilterLabel) {
      el.logsSourceFilterLabel.textContent = t(
        "logs.source_filter",
        "Log source",
      );
    }
    if (el.logsLengthLabel) {
      el.logsLengthLabel.textContent = t("logs.length", "Log length");
    }
    if (el.logsLengthSelect?.options?.length >= 4) {
      el.logsLengthSelect.options[0].text = t("logs.length_200", "200 lines");
      el.logsLengthSelect.options[1].text = t("logs.length_500", "500 lines");
      el.logsLengthSelect.options[2].text = t("logs.length_1000", "1000 lines");
      el.logsLengthSelect.options[3].text = t("logs.length_2000", "2000 lines");
    }
    if (el.logsSourceFilterSelect?.options?.length >= 5) {
      el.logsSourceFilterSelect.options[0].text = t(
        "logs.filter_all",
        "All logs",
      );
      el.logsSourceFilterSelect.options[1].text = t(
        "logs.source_lanlauncherng",
        "LANLauncherNG",
      );
      el.logsSourceFilterSelect.options[2].text = t(
        "logs.source_resilio",
        "Resilio",
      );
      el.logsSourceFilterSelect.options[3].text = t(
        "logs.source_iroh",
        "LLNG Share",
      );
      el.logsSourceFilterSelect.options[4].text = t(
        "logs.source_unknown",
        "Unknown",
      );
    }
    el.labelAutoSync.textContent = t(
      "settings.auto_sync",
      "Auto-start sync on launch",
    );
    if (el.labelSyncOnlyMode) {
      el.labelSyncOnlyMode.textContent = t(
        "settings.sync_only_mode",
        "Sync archives only",
      );
    }
    if (el.labelPlayPause) {
      el.labelLanStatistics.textContent = t("settings.send_lan_statistics", "Send statistics to the LAN page");
      el.hintLanStatistics.textContent = t(
        "settings.send_lan_statistics_hint",
        "Computer name, network address (MAC), player name, system data and the running game, unencrypted.",
      );
      setTextById("label-gamepad-keys", "settings.gamepad_keys", "Game controller as keyboard in games (Linux)");
      setTextById("hint-gamepad-keys", "settings.gamepad_keys_hint", "While a game runs, the controller presses keys for games without controller support. Needs access to /dev/uinput.");
      el.labelPlayPause.textContent = t("settings.pause_sync_while_playing", "Pause syncing while playing");
      el.hintPlayPause.textContent = t(
        "settings.pause_sync_while_playing_hint",
        "Stops the sync services while a game runs. A LAN server then supplies no other computer.",
      );
    }
    if (el.labelLanMode) {
      el.labelLanMode.textContent = t(
        "settings.lan_mode",
        "Launcher mode",
      );
    }
    if (el.lanModeSelect?.options?.length >= 2) {
      el.lanModeSelect.options[0].text = t(
        "settings.lan_mode_client",
        "Client",
      );
      el.lanModeSelect.options[1].text = t(
        "settings.lan_mode_server",
        "Server",
      );
    }
    renderLanModeHint();
    if (el.lanDiscoveryAddressLabel) el.lanDiscoveryAddressLabel.textContent = t("settings.lan_discovery_address", "Server IPv4 address (optional)");
    if (el.lanDiscoveryScan) el.lanDiscoveryScan.textContent = t("settings.lan_discovery_scan", "Find LAN servers");
    if (el.lanDiscoveryCancel) el.lanDiscoveryCancel.textContent = t("settings.lan_discovery_cancel", "Cancel search");
    if (el.lanServerLabel) el.lanServerLabel.textContent = t("settings.lan_server_label", "Available servers");
    if (el.lanPairCodeLabel) el.lanPairCodeLabel.textContent = t("settings.lan_pair_code", "Approval code");
    if (el.lanPairConnect) el.lanPairConnect.textContent = t("settings.lan_pair_connect", "Connect to server");
    if (el.lanPairBegin) el.lanPairBegin.textContent = t("settings.lan_pair_begin", "Show approval code");
    setTextById("lan-pair-open-label", "settings.lan_pair_open", "Allow connecting without a code");
    setTextById("lan-pair-open-hint", "settings.lan_pair_open_hint", "A device that finds only this server connects without the approval code. Nobody checks the device then, so use it only on a LAN party where everybody is welcome.");
    if (el.lanPairRenew) el.lanPairRenew.textContent = t("settings.lan_pair_renew", "Renew approval code");
    if (el.lanServerSettingsTitle) el.lanServerSettingsTitle.textContent = t("settings.lan_server_settings_title", "LAN server settings");
    if (el.lanServerSettingsHint) el.lanServerSettingsHint.textContent = t("settings.lan_server_settings_hint", "These settings are shared with every connected client.");
    if (el.lanServerTitleLabel) el.lanServerTitleLabel.textContent = t("settings.lan_server_title", "LAN title");
    if (el.lanServerUrlLabel) el.lanServerUrlLabel.textContent = t("settings.lan_server_url", "LAN page URL");
    if (el.lanServerStatsUrlLabel) el.lanServerStatsUrlLabel.textContent = t("settings.lan_server_stats_url", "Statistics URL");
    if (el.lanServerDiscordUrlLabel) el.lanServerDiscordUrlLabel.textContent = t("settings.lan_server_discord_url", "Discord URL");
    if (el.lanServerTs3Label) el.lanServerTs3Label.textContent = t("settings.lan_server_ts3", "TeamSpeak address");
    if (el.lanServerLinksTitle) el.lanServerLinksTitle.textContent = t("settings.lan_server_links_title", "LAN links");
    if (el.lanServerAssetsTitle) el.lanServerAssetsTitle.textContent = t("settings.lan_server_assets_title", "Available games");
    if (el.lanServerAssetsHint) el.lanServerAssetsHint.textContent = t("settings.lan_server_assets_hint", "Unchecked games are hidden on clients until already installed there.");
    if (el.lanServerSettingsSave) el.lanServerSettingsSave.textContent = t("settings.lan_server_save", "Save server settings");
    for (const label of el.lanServerLinksList?.querySelectorAll("[data-link-label-text]") || []) {
      const index = Number(String(label.dataset.linkLabelText || "").replace("link_", ""));
      if (label.firstChild) label.firstChild.textContent = t("settings.lan_server_link_label", "Link {n} label").replace("{n}", String(index));
    }
    for (const label of el.lanServerLinksList?.querySelectorAll("[data-link-url-text]") || []) {
      const index = Number(String(label.dataset.linkUrlText || "").replace("link_", ""));
      if (label.firstChild) label.firstChild.textContent = t("settings.lan_server_link_url", "Link {n} URL").replace("{n}", String(index));
    }
    for (const checkbox of el.lanServerAssetsList?.querySelectorAll("input[data-game-id]") || []) {
      const asset = state.lanServerSettings.assets.find(
        (item) => String(item?.game_id || "").toLowerCase() === String(checkbox.dataset.gameId || "").toLowerCase(),
      );
      const title = checkbox.parentElement?.querySelector("span");
      if (title) {
        title.textContent = localizedText(
          { en: asset?.title_en, de: asset?.title_de },
          state.locale,
        ) || String(asset?.game_id || "");
        checkbox.parentElement.dataset.search = title.textContent.toLowerCase();
      }
    }
    el.labelStorage.textContent =
      state.settings.platform === "windows"
        ? t("settings.storage_windows", "Windows drive letter")
        : t("settings.storage_linux", "Install path");
    el.storageInput.placeholder =
      state.settings.platform === "windows" ? "D" : "/media/library";
    if (el.labelLinuxRuntime) {
      el.labelLinuxRuntime.textContent = t(
        "settings.linux_runtime",
        "Windows runtime on Linux",
      );
    }
    if (el.linuxRuntimeSelect) {
      el.linuxRuntimeSelect.options[0].text = t(
        "settings.linux_runtime_native",
        "Native preferred",
      );
      el.linuxRuntimeSelect.options[1].text = t(
        "settings.linux_runtime_wine",
        "Wine",
      );
      el.linuxRuntimeSelect.options[2].text = t(
        "settings.linux_runtime_proton",
        "Proton",
      );
      el.linuxRuntimeSelect.options[3].text = t(
        "settings.linux_runtime_proton_ge",
        "Proton GE",
      );
    }
    if (el.labelLinuxProtonPath) {
      el.labelLinuxProtonPath.textContent = t(
        "settings.linux_proton_path",
        "Proton path",
      );
    }
    if (el.linuxProtonPathInput) {
      el.linuxProtonPathInput.placeholder = t(
        "settings.linux_proton_path_placeholder",
        "proton",
      );
    }
    if (el.labelLinuxProtonGePath) {
      el.labelLinuxProtonGePath.textContent = t(
        "settings.linux_proton_ge_path",
        "Proton GE path",
      );
    }
    if (el.linuxProtonGePathInput) {
      el.linuxProtonGePathInput.placeholder = t(
        "settings.linux_proton_ge_path_placeholder",
        "/opt/proton-ge/proton",
      );
    }
    el.saveSettingsBtn.textContent = t("settings.save", "Save Settings");
    el.updateRollbackBtn.textContent = t(
      "settings.update_rollback_btn",
      "Rollback Last Update",
    );
    el.installPrereqBtn.textContent = t(
      "settings.install_prereq_btn",
      "Install the Pre-Requirements Bundle",
    );
    if (el.installWineCommonDepsBtn) {
      el.installWineCommonDepsBtn.textContent = t(
        "settings.install_wine_common_deps_btn",
        "Install Common Wine Dependencies",
      );
    }
    el.syncModeLanBtn.textContent = t(
      "settings.sync_mode_lan_btn",
      "Resilio LAN Mode",
    );
    el.syncModeInternetBtn.textContent = t(
      "settings.sync_mode_internet_btn",
      "Resilio Internet Mode",
    );
    el.shareModeLanBtn.textContent = t(
      "settings.share_mode_lan_btn",
      "LLNG Share LAN Mode",
    );
    el.shareModeInternetBtn.textContent = t(
      "settings.share_mode_internet_btn",
      "LLNG Share Internet Mode",
    );
    el.setNetworkPrivateBtn.textContent = t(
      "settings.network_private_btn",
      "Set Local Network To Private",
    );
    el.extraSyncTitle.textContent = t(
      "settings.extra_sync_title",
      "Provider",
    );
    el.extraSyncAddBtn.textContent = t(
      "settings.extra_sync_add",
      "Add Provider",
    );
    el.extraSyncImportBtn.textContent = t(
      "settings.provider_import_bootstrap",
      "Import bootstrap.json",
    );
    el.extraSyncModalTitle.textContent = t(
      "settings.extra_sync_modal_add",
      "Add Provider",
    );
    if (el.localGameModalTitle) {
      el.localGameModalTitle.textContent = t(
        "game.local_modal_add_title",
        "Add Local Game",
      );
    }
    if (el.localGameModalNote) {
      el.localGameModalNote.textContent = t(
        "game.local_modal_note",
        "Local entries are stored in the launcher database and are not synced to the network.",
      );
    }
    if (el.localGameCancelBtn) {
      el.localGameCancelBtn.textContent = t("ui.cancel", "Cancel");
    }
    if (el.localGameSaveBtn) {
      el.localGameSaveBtn.textContent = t(
        "game.local_modal_save",
        "Save Local Game",
      );
    }
    if (el.localGameLabelId) el.localGameLabelId.textContent = t("game.local_field_id", "Game ID");
    if (el.localGameLabelTitleEn) el.localGameLabelTitleEn.textContent = t("game.local_field_title_en", "Title (EN)");
    if (el.localGameLabelTitleDe) el.localGameLabelTitleDe.textContent = t("game.local_field_title_de", "Title (DE)");
    if (el.localGameLabelGenre) el.localGameLabelGenre.textContent = t("ui.genre", "Genre");
    if (el.localGameLabelReleaseYear) el.localGameLabelReleaseYear.textContent = t("game.local_field_release_year", "Release Year");
    if (el.localGameLabelPublisher) el.localGameLabelPublisher.textContent = t("game.local_field_publisher", "Publisher");
    if (el.localGameLabelSize) el.localGameLabelSize.textContent = t("game.local_field_size", "Size (GB)");
    if (el.localGameLabelMaxPlayers) el.localGameLabelMaxPlayers.textContent = t("game.local_field_max_players", "Max Players");
    if (el.localGameLabelVersion) el.localGameLabelVersion.textContent = t("game.local_field_version", "Version");
    if (el.localGameLabelStartFile) el.localGameLabelStartFile.textContent = t("game.local_field_start_file", "Start File");
    if (el.localGameLabelStartArgs) el.localGameLabelStartArgs.textContent = t("game.local_field_start_args", "Start Arguments");
    if (el.localGameLabelReadmeEn) el.localGameLabelReadmeEn.textContent = t("game.local_field_readme_en", "Description (EN)");
    if (el.localGameLabelReadmeDe) el.localGameLabelReadmeDe.textContent = t("game.local_field_readme_de", "Description (DE)");
    if (el.localGameLabelImage) el.localGameLabelImage.textContent = t("game.local_field_image", "Game Picture");
    if (el.serverCoverUrlLabel) el.serverCoverUrlLabel.textContent = t("game.server_cover_url", "Cover image URL");
    if (el.serverCoverDownloadBtn) el.serverCoverDownloadBtn.textContent = t("game.server_cover_download", "Download and resize cover");
    el.extraSyncLabelGameId.textContent = t(
      "settings.extra_sync_game_id",
      "Game-ID",
    );
    el.extraSyncLabelKey.textContent = t(
      "settings.extra_sync_game_key",
      "Game-Key",
    );
    el.extraSyncLabelTitleEn.textContent = t(
      "settings.extra_sync_title_en",
      "Title (EN)",
    );
    el.extraSyncLabelTitleDe.textContent = t(
      "settings.extra_sync_title_de",
      "Title (DE)",
    );
    el.extraSyncLabelReleaseYear.textContent = t(
      "settings.extra_sync_release_year",
      "Release Year",
    );
    el.extraSyncLabelPublisher.textContent = t(
      "settings.extra_sync_publisher",
      "Publisher",
    );
    el.extraSyncLabelSize.textContent = t(
      "settings.extra_sync_size",
      "Size (GB)",
    );
    el.extraSyncLabelPersons.textContent = t(
      "settings.extra_sync_persons",
      "Persons",
    );
    el.extraSyncLabelVersion.textContent = t(
      "settings.extra_sync_version",
      "Version",
    );
    el.extraSyncLabelReadmeEn.textContent = t(
      "settings.extra_sync_readme_en",
      "Description (EN)",
    );
    el.extraSyncLabelReadmeDe.textContent = t(
      "settings.extra_sync_readme_de",
      "Description (DE)",
    );
    el.extraSyncLabelMasterRequired.textContent = t(
      "settings.extra_sync_master_required",
      "Master Required",
    );
    el.extraSyncLabelVisible.textContent = t(
      "settings.extra_sync_visible",
      "Visible in Game List",
    );
    el.extraSyncLabelEnabled.textContent = t(
      "settings.extra_sync_sync_enabled",
      "Sync Enabled",
    );
    el.extraSyncLabelProviderType.textContent = t(
      "settings.extra_sync_provider_type",
      "Provider Type",
    );
    if (el.extraSyncProviderType?.options?.length >= 2) {
      el.extraSyncProviderType.options[0].textContent = t(
        "settings.extra_sync_provider_type_iroh",
        "LLNG Share",
      );
      el.extraSyncProviderType.options[1].textContent = t(
        "settings.extra_sync_provider_type_resilio",
        "Resilio",
      );
    }
    el.extraSyncLabelIsProvider.textContent = t(
      "settings.extra_sync_is_provider",
      "Is Provider",
    );
    el.extraSyncLabelHasGameDb.textContent = t(
      "settings.extra_sync_has_game_db",
      "Has game.db",
    );
    el.extraSyncLabelPackedImagePath.textContent = t(
      "settings.extra_sync_packed_image_path",
      "Packed Image Path",
    );
    el.extraSyncPackedImagePath.placeholder = t(
      "settings.extra_sync_packed_image_path_placeholder",
      "image/images.rar",
    );
    el.extraSyncLabelPackedImagePassword.textContent = t(
      "settings.extra_sync_packed_image_password",
      "Packed Image Password",
    );
    el.extraSyncCancelBtn.textContent = t(
      "settings.extra_sync_cancel",
      "Cancel",
    );
    el.extraSyncSaveBtn.textContent = t("settings.extra_sync_save", "Save");
    renderTopTrafficChart();
    el.logsTitle.textContent = t("logs.title", "Logs");
    el.logsPauseBtn.textContent = state.logsPaused
      ? t("logs.continue", "Continue")
      : t("logs.pause", "Pause");
    el.logsRefreshBtn.textContent = t("logs.refresh", "Refresh Logs");
    if (el.statusLanGamesTitle) {
      el.statusLanGamesTitle.textContent = t(
        "status.lan_games_title",
        "LAN games",
      );
    }
    if (el.statusLanGamesDescription) {
      el.statusLanGamesDescription.textContent = t(
        "status.lan_games_description",
        "Choose which local game folders to publish for this LAN event.",
      );
    }
    if (el.statusLanGamesRefreshBtn) {
      el.statusLanGamesRefreshBtn.textContent = t(
        "status.lan_refresh_folders",
        "Refresh Folder List",
      );
    }
    if (el.shutdownUpdateTitle) {
      el.shutdownUpdateTitle.textContent = t(
        "app.shutdown_update_title",
        "Applying Update",
      );
    }
    if (el.shutdownUpdateText) {
      el.shutdownUpdateText.textContent = t(
        "app.shutdown_update_text",
        "Applying a newer launcher version before shutdown.",
      );
    }
    if (el.shutdownUpdateStatus) {
      el.shutdownUpdateStatus.textContent = t(
        "app.shutdown_update_status_idle",
        "Waiting for updater status...",
      );
    }
    if (el.shutdownUpdateConfirmBtn) {
      el.shutdownUpdateConfirmBtn.textContent = t(
        "app.shutdown_update_confirm_close",
        "Close App",
      );
    }
    if (el.shutdownUpdateResumeBtn) {
      el.shutdownUpdateResumeBtn.textContent = t(
        "app.shutdown_update_resume",
        "Resume Update",
      );
    }
    if (el.shutdownUpdateAbortBtn) {
      el.shutdownUpdateAbortBtn.textContent = t(
        "app.shutdown_update_abort",
        "Abort Update",
      );
    }
    if (!state.shutdownUpdateLines.length) {
      setShutdownUpdateConsoleLines([
        t(
          "app.shutdown_update_console_idle",
          "Waiting for shutdown update session...",
        ),
      ]);
    }
    updateWizardStorageControl();
    renderExtraSyncItems();
    applyViewMode();
    updateWelcomeWizardState();
    updateDetailActionStates();
    updateDetailBadges();
    updateStartupScreen();
  }

  async function loadLocale(locale) {
    const raw = await fetch(`/app/locales/${locale}/ui.json`, {
      cache: "no-store",
    });
    if (!raw.ok) {
      throw new Error(`locale-load-failed:${locale}`);
    }
    state.dictionary = await raw.json();
    state.locale = locale;
    localStorage.setItem("llng.locale", locale);
    el.localeSelect.value = locale;
    applyStaticText();
  }

  async function waitForBackendReady(maxAttempts = 80, delayMs = 150) {
    for (let attempt = 0; attempt < maxAttempts; attempt += 1) {
      try {
        const raw = await fetch("/health", {
          cache: "no-store",
        });
        if (raw.ok) {
          const payload = await raw.json();
          if (String(payload?.status || "").toLowerCase() === "ok") {
            return true;
          }
        }
      } catch (_err) {
        // Backend may still be warming up while static UI is already being served.
      }
      await new Promise((resolve) => window.setTimeout(resolve, delayMs));
    }
    return false;
  }

  async function loadSettings() {
    let payload = await apiGet("/settings");
    let nextSettings = payload.settings || state.settings;
    // The backend serves static assets before bootstrap has finished. Retry once
    // the service reports platform "unknown" so the welcome wizard does not
    // temporarily fall back to the Linux-style path field on Windows.
    if (String(nextSettings.platform || "").toLowerCase() === "unknown") {
      // A slow start (a computer booted from the network, a cold disk) must not end in the wizard with empty fields:
      // wait up to four minutes for the service, then ask again for the stored settings.
      fxEmit("boot", { text: t("ui.hud_boot_waiting", "Waiting for the service") });
      for (let attempt = 0; attempt < 480; attempt += 1) {
        await new Promise((resolve) => window.setTimeout(resolve, 500));
        try {
          payload = await apiGet("/settings");
        } catch (_err) {
          continue; // the service is still starting
        }
        nextSettings = payload.settings || nextSettings;
        if (String(nextSettings.platform || "").toLowerCase() !== "unknown") break;
      }
    }
    state.settings = nextSettings;
    state.settings.provider_interfaces = Array.isArray(
      nextSettings.provider_interfaces,
    )
      ? nextSettings.provider_interfaces
      : [];
    // The first-run wizard offers the drive list, so only there the startup
    // screen waits for it. Everything else arrives after the UI is usable.
    const firstRun = !state.settings.library_path_initialized;
    if (firstRun) await loadStorageLocations();
    fxEmit("preferences", { preferences: state.settings.ui_preferences || {} });
    fxEmit("boot", { text: t("ui.hud_boot_settings", "Settings loaded") });
    for (const provider of state.settings.provider_interfaces) {
      fxEmit("boot", {
        text: `${provider.title || provider.provider_type}: ${providerStateLabel(provider.state)}`,
        status: provider.running ? "ok" : provider.state === "failed" ? "fail" : "wait",
      });
    }
    state.backendReady = true;
    applyTheme(state.settings.theme);
    applySettingsToForm();
    applyStaticText();
    setActiveTab(state.activeTab, false);
    setActiveStatusProvider(state.activeStatusProvider, false);
    setActiveProviderTab(state.activeProviderTab, false);
    renderTopProviderBadges();
    renderStatusPanel();
    if (state.activeTab === "providers") {
      refreshProviderPanel();
    }
    if (!firstRun) {
      loadStorageLocations().then(updateSettingsStorageControl).then(updateWizardStorageControl).catch(() => {});
    }
    loadExtraSyncItems().catch(() => {});
  }

  async function loadLauncherSite() {
    const priorPolicy = `${Boolean(state.launcherSite?.managed_by_lan_server)}:${launcherDisabledGameSet().size}:${[...launcherDisabledGameSet()].sort().join(",")}`;
    try {
      const payload = await apiGet("/launcher-site");
      const site = payload?.launcher_site || {};
      state.launcherSite = {
        ...state.launcherSite,
        ...site,
      };
    } catch (_err) {
      // Keep last known launcher-site state on transient connectivity failures.
    }
    const currentDisabled = launcherDisabledGameSet();
    const nextPolicy = `${Boolean(state.launcherSite?.managed_by_lan_server)}:${currentDisabled.size}:${[...currentDisabled].sort().join(",")}`;
    state.catalogItems = filterVisibleCatalogItems(state.catalogItems);
    if (
      state.selectedGameId &&
      isGameDisabledByLauncher(state.selectedGameId)
    ) {
      state.selectedGameId = "";
      state.selectedGame = null;
      state.selectedGameProviderType = "";
      state.selectedGameLaunchSettings = {
        linux_runtime_override: "",
        linux_leave_terminal_open: false,
        effective_linux_runtime: "wine",
      };
      state.selectedGameWinetricksPackages = [];
      el.detailEmpty.hidden = false;
      el.detailCard.hidden = true;
      setLaunchConsoleLines([]);
      updateDetailLinuxRuntimeControl();
    }
    applyLauncherSiteBranding();
    renderLauncherLinksDropdown();
    if (priorPolicy !== nextPolicy) {
      loadCatalog().catch(() => {});
    }
  }

  async function loadVersion() {
    try {
      const payload = await apiGet("/version");
      el.appVersionValue.textContent = payload.version || "-";
    } catch (_err) {
      el.appVersionValue.textContent = "-";
    }
  }

  async function refreshUpdateAvailabilityHint() {
    try {
      const payload = await apiGet("/app/update/check");
      const update = payload?.update || {};
      state.updateAvailable = Boolean(update?.update_available);
    } catch (_err) {
      state.updateAvailable = false;
    }
    if (el.topUpdateHint) {
      el.topUpdateHint.hidden = !state.updateAvailable;
    }
    updateTopbarUpdateState();
  }

  function renderLogs(payload) {
    state.logsEntries = buildLogEntries(payload);
    renderLogsFromCache();
  }

  function logsViewVisible() {
    return state.activeTab === "logs" && !document.hidden;
  }

  async function loadLogs(force = false) {
    if (state.logsPaused && !force) {
      return;
    }
    if (state.logsLoading) return;
    state.logsLoading = true;
    try {
      const payload = await apiGet(
        `/logs?limit=${normalizeLogLimit(state.logsLimit)}`,
      );
      renderLogs(payload?.logs || {});
    } catch (_err) {
      if (!state.logsEntries.length) {
        el.logsOutput.textContent = t("logs.load_failed", "Could not load logs.");
      }
    } finally {
      state.logsLoading = false;
    }
  }

  function onLogsSourceFilterChange(event) {
    state.logsSourceFilter = normalizeLogFilter(event.target.value);
    localStorage.setItem("llng.logs_source_filter", state.logsSourceFilter);
    renderLogsFromCache();
  }

  function onLogsLimitChange(event) {
    state.logsLimit = normalizeLogLimit(event.target.value);
    localStorage.setItem("llng.logs_limit", state.logsLimit);
    loadLogs(true).catch(() => {});
  }

  async function onLogsLevelChange(event) {
    const level = String(event.target.value || "").trim().toUpperCase();
    if (!level) {
      return;
    }
    try {
      const payload = await apiPost("/app/log-level", { level });
      const settings = payload?.result?.settings || {};
      state.settings = {
        ...state.settings,
        ...settings,
      };
      if (el.logLevelSelect) {
        el.logLevelSelect.value = state.settings.log_level || level;
      }
      if (el.logsLevelSelect) {
        el.logsLevelSelect.value = state.settings.log_level || level;
      }
      el.settingsStatus.textContent = t(
        "logs.level_updated",
        "Log level updated.",
      );
    } catch (_err) {
      if (el.logsLevelSelect) {
        el.logsLevelSelect.value = state.settings.log_level || "WARNING";
      }
      if (el.logLevelSelect) {
        el.logLevelSelect.value = state.settings.log_level || "WARNING";
      }
      el.settingsStatus.textContent = t(
        "logs.level_update_failed",
        "Log level could not be updated.",
      );
    }
  }

  function renderGenreOptions() {
    if (!el.genreSelect) {
      return;
    }
    const selectedId = String(state.genreId || "all");
    el.genreSelect.innerHTML = "";

    const allOption = document.createElement("option");
    allOption.value = "all";
    allOption.textContent = t("ui.filter_genre_all", "All genres");
    el.genreSelect.append(allOption);

    for (const genre of state.genres) {
      const id = Number(genre?.id || 0);
      if (!Number.isFinite(id) || id <= 0) {
        continue;
      }
      const option = document.createElement("option");
      option.value = String(id);
      option.textContent = String(genre?.name || "").trim() || String(id);
      el.genreSelect.append(option);
    }

    const availableValues = new Set(
      Array.from(el.genreSelect.options).map((option) => option.value),
    );
    state.genreId = availableValues.has(selectedId) ? selectedId : "all";
    el.genreSelect.value = state.genreId;
    renderLocalGameGenreOptions(el.localGameGenre?.value || "");
  }

  async function loadGenres() {
    try {
      const payload = await apiGet(`/catalog/genres?locale=${state.locale}`);
      state.genres = Array.isArray(payload?.items) ? payload.items : [];
    } catch (_err) {
      state.genres = [];
    }
    renderGenreOptions();
  }

  function buildCatalogQuery() {
    const params = new URLSearchParams();
    params.set("locale", state.locale);
    params.set("q", state.query);
    // Sync progress sort is resolved from live sync-status polling on frontend.
    params.set("sort", state.sort === "sync_progress" ? "title" : state.sort);
    params.set("order", state.order);
    params.set("page", String(state.page));
    params.set("page_size", String(state.pageSize));
    if (state.installed === "hidden") {
      params.set("visibility", "hidden");
    } else if (!["all", "downloading", "installing", "syncing", "not_syncing"].includes(state.installed)) {
      params.set("installed", state.installed);
    }
    if (state.genreId !== "all") {
      params.set("genre_id", state.genreId);
    }
    return `/catalog/games?${params.toString()}`;
  }

  function sortBySyncProgressEnabled() {
    return state.sort === "sync_progress";
  }

  function effectiveInstallState(item) {
    const gameId = String(item?.id || "");
    const sync = state.listSyncStatus?.[gameId] || {};
    const catalogState = String(item?.install_state || "missing").toLowerCase();
    const syncState = String(
      sync.sync_state || sync.install_state || "",
    ).toLowerCase();
    if (syncState === "installing" || syncState === "downloading") {
      return syncState;
    }
    return catalogState;
  }

  function effectiveSyncState(item) {
    const gameId = String(item?.id || "");
    const sync = state.listSyncStatus?.[gameId] || {};
    return String(
      sync.sync_state || item?.sync_state || item?.install_state || "",
    ).toLowerCase();
  }

  // Waiting for its installation (complete download, or in line for the extraction),
  // being installed, or neither.
  function installationStage(item) {
    if (state.listSyncStatus?.[String(item?.id || "")]?.install_waiting) {
      return "waiting";
    }
    return isInstalling(effectiveInstallState(item)) ? "installing" : "";
  }

  // The game's folder is being synced: downloading, or handing its files on to others.
  function syncActive(item) {
    const status = state.listSyncStatus?.[String(item?.id || "")];
    return Boolean(status?.active) && !status.distribution_paused;
  }

  function createSyncMark() {
    const mark = document.createElement("span");
    mark.className = "tile-sync-mark";
    mark.title = t("game.sync_active", "Sync active");
    mark.setAttribute("role", "img");
    mark.setAttribute("aria-label", mark.title);
    mark.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M20 11a8 8 0 0 0-14.3-4.3L4 9"/><path d="M4 4v5h5"/><path d="M4 13a8 8 0 0 0 14.3 4.3L20 15"/><path d="M20 20v-5h-5"/></svg>';
    return mark;
  }

  function installWaitingLabel(status) {
    const position = Number(status?.install_queue_position || 0);
    // Without a place in the queue nothing installs it by itself: it needs a click (LLNG-607).
    return position > 0
      ? t("game.install_waiting_queued", "Waiting for installation (#{position})")
        .replace("{position}", position)
      : t("game.ready_to_install", "Ready to install");
  }

  function itemMatchesInstalledFilter(item) {
    if (state.installed === "hidden") {
      return true;
    }
    if (state.installed === "all") {
      return true;
    }
    const installState = effectiveInstallState(item);
    if (state.installed === "syncing") {
      return syncActive(item);
    }
    if (state.installed === "not_syncing") {
      return !syncActive(item);
    }
    if (state.installed === "installing") {
      return installationStage(item) !== "";
    }
    if (state.installed === "downloading") {
      return installState === "downloading";
    }
    if (state.installed === "installed") {
      return installState === "installed";
    }
    if (state.installed === "missing") {
      return installState !== "installed";
    }
    if (state.installed === "updates") {
      return installState === "installed" && Boolean(item?.needs_update);
    }
    return true;
  }

  function listSyncProgressState(item) {
    const gameId = String(item?.id || "");
    const sync = state.listSyncStatus?.[gameId] || {};
    const progress = Math.max(
      0,
      Math.min(100, Number(sync.progress_percent || 0)),
    );
    const installState = effectiveInstallState(item);
    if (installationStage(item) === "waiting") {
      return { show: false, label: "", progress_percent: progress };
    }
    if (isInstalling(installState)) {
      const install = installProgressState(sync);
      return {
        show: true,
        label: install.label,
        progress_percent: install.percent,
      };
    }
    const showForState =
      installState === "installed" ||
      installState === "downloading" ||
      isSyncing(sync.sync_state);
    const active = Boolean(sync.active);
    return {
      show: showForState && active,
      label: t("sync.item_progress", "Sync progress"),
      progress_percent: progress,
    };
  }

  function sortCatalogItemsBySyncProgress(items, order) {
    const normalizedOrder =
      String(order || "asc").toLowerCase() === "desc" ? "desc" : "asc";
    return [...items].sort((a, b) => {
      const aState = listSyncProgressState(a);
      const bState = listSyncProgressState(b);
      if (aState.show !== bState.show) {
        return aState.show ? -1 : 1;
      }
      if (aState.show && bState.show) {
        if (aState.progress_percent !== bState.progress_percent) {
          return normalizedOrder === "desc"
            ? bState.progress_percent - aState.progress_percent
            : aState.progress_percent - bState.progress_percent;
        }
      }
      return String(a?.title || "").localeCompare(String(b?.title || ""));
    });
  }

  function catalogItemsForRender() {
    const items = (
      Array.isArray(state.catalogItems) ? state.catalogItems : []
    ).filter(itemMatchesInstalledFilter)
      .filter((item) => !state.playingOnly || playersOf(item.id).length > 0);
    if (!sortBySyncProgressEnabled()) {
      return items;
    }
    return sortCatalogItemsBySyncProgress(items, state.order);
  }

  // First start: the game list lives in a repository that is still downloading. A
  // placeholder tile shows that, with the share already loaded.
  function catalogRepositoryLoadingVisible() {
    const loading = state.catalogRepositoryLoading;
    const defaultFilters =
      !state.query && state.genreId === "all" && state.installed === "all";
    return Boolean(loading && loading.pending && defaultFilters);
  }

  function createRepositoryLoadingTile() {
    const percent = Math.max(
      0,
      Math.min(100, Number(state.catalogRepositoryLoading?.percent || 0)),
    );
    const grid = state.viewMode === "grid";
    const li = document.createElement("li");
    li.className = grid
      ? "game-card game-card-repo-loading"
      : "game-row game-row-repo-loading";
    li.dataset.gameId = "__repository_loading__";
    const label = t("game.repository_loading", "Loading repository");
    li.setAttribute("role", "progressbar");
    li.setAttribute("aria-label", label);
    li.setAttribute("aria-valuemin", "0");
    li.setAttribute("aria-valuemax", "100");
    li.setAttribute("aria-valuenow", String(percent));
    const body = document.createElement("div");
    body.className = "repo-loading-body";
    const spinner = document.createElement("span");
    spinner.className = "inline-spinner";
    spinner.setAttribute("aria-hidden", "true");
    const value = document.createElement("span");
    value.className = "repo-loading-percent";
    value.textContent = `${percent} %`;
    const title = document.createElement("span");
    title.className = "game-title";
    title.textContent = label;
    const note = document.createElement("span");
    note.className = "meta-badge";
    note.textContent = t(
      "game.repository_loading_hint",
      "The game list is being downloaded",
    );
    const track = document.createElement("div");
    track.className = "list-sync-progress-track";
    const fill = document.createElement("div");
    fill.className = "list-sync-progress-fill";
    fill.style.width = `${percent}%`;
    track.append(fill);
    body.append(spinner, value, title, note, track);
    li.append(body);
    return li;
  }

  function stopCatalogRepositoryLoadingPoll() {
    if (state.catalogRepositoryLoadingTimer) {
      window.clearTimeout(state.catalogRepositoryLoadingTimer);
      state.catalogRepositoryLoadingTimer = 0;
    }
  }

  // Polls the repository behind the game list while the catalog is empty. The tile
  // stays until the games of the downloaded index have been loaded into the list.
  async function pollCatalogRepositoryLoading() {
    stopCatalogRepositoryLoadingPoll();
    if (state.catalogItems.length) {
      state.catalogRepositoryLoading = null;
      return;
    }
    let pending = false;
    try {
      const payload = await apiGet(
        "/catalog/games/ng_provider/sync-status",
        { timeoutMs: POLL_TIMEOUT_MS },
      );
      const result = payload?.result || {};
      pending = result.ok !== false && !result.catalog_loaded;
      state.catalogRepositoryLoading = {
        pending,
        percent: Math.max(0, Math.min(100, Number(result.progress_percent || 0))),
      };
    } catch (_err) {
      pending = Boolean(state.catalogRepositoryLoading?.pending);
    }
    if (state.catalogItems.length) {
      return;
    }
    if (!pending && state.catalogRepositoryLoading) {
      // The index may have arrived since the last catalog load: load once more.
      const reload = state.catalogRepositoryWasPending !== false;
      if (state.catalogRepositoryWasPending) {
        state.catalogRepositoryLoading = { pending: true, percent: 100 };
        renderGameList(catalogItemsForRender());
      }
      state.catalogRepositoryWasPending = false;
      if (reload) {
        // With no games in the answer this polls again and then drops the tile.
        await loadCatalog().catch(() => {});
        return;
      }
      renderGameList(catalogItemsForRender());
      return;
    }
    state.catalogRepositoryWasPending = pending;
    renderGameList(catalogItemsForRender());
    state.catalogRepositoryLoadingTimer = window.setTimeout(() => {
      pollCatalogRepositoryLoading().catch(() => {});
    }, 2000);
  }

  function createLocalGameTile() {
    const li = document.createElement("li");
    li.className = "game-card game-card-add-local";
    li.dataset.gameId = "__add_local_game__";
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "game-card-btn game-card-btn-add-local";
    btn.setAttribute(
      "aria-label",
      t("game.add_local_game", "Add local game"),
    );
    const symbol = document.createElement("span");
    symbol.className = "game-card-add-symbol";
    symbol.textContent = "+";
    const overlay = document.createElement("div");
    overlay.className = "game-card-overlay game-card-overlay-add-local";
    const title = document.createElement("span");
    title.className = "game-title";
    title.textContent = t("game.add_local_game", "Add local game");
    const note = document.createElement("span");
    note.className = "meta-badge";
    note.textContent = t(
      "game.add_local_game_hint",
      "Create a local launcher entry",
    );
    overlay.append(title, note);
    btn.append(symbol, overlay);
    btn.addEventListener("click", () => openLocalGameModal(null));
    li.append(btn);
    return li;
  }

  function hideCatalogContextMenu() {
    if (!el.catalogContextMenu) {
      return;
    }
    el.catalogContextMenu.hidden = true;
    el.catalogContextMenu.replaceChildren();
  }

  function catalogContextMenuButton(label, action) {
    const button = document.createElement("button");
    button.type = "button";
    button.setAttribute("role", "menuitem");
    button.textContent = label;
    button.addEventListener("click", async (event) => {
      event.stopPropagation();
      hideCatalogContextMenu();
      await action();
    });
    return button;
  }

  async function updateCatalogVisibility(item, hidden) {
    const gameId = String(item?.id || "").trim();
    if (!gameId) {
      return;
    }
    const title = String(item?.title || gameId);
    const confirmKey = hidden
      ? "game.catalog_hide_confirm"
      : "game.catalog_unhide_confirm";
    if (!await askConfirm(t(confirmKey, "Update catalog visibility for {title}?").replace("{title}", title))) {
      return;
    }
    try {
      const response = await apiPost(
        `/catalog/games/${encodeURIComponent(gameId)}/visibility`,
        { hidden },
      );
      if (!response?.result?.ok) {
        throw new Error(response?.result?.message || "visibility_update_failed");
      }
      if (state.selectedGameId === gameId && hidden) {
        state.selectedGameId = "";
        state.selectedGame = null;
        el.detailEmpty.hidden = false;
        el.detailCard.hidden = true;
      }
      await loadCatalog();
    } catch (err) {
      el.settingsStatus.textContent = `${t(
        "game.catalog_visibility_failed",
        "Catalog visibility could not be updated.",
      )} (${String(err?.message || "error")})`;
    }
  }

  async function deleteCatalogEntry(item) {
    const gameId = String(item?.id || "").trim();
    if (!gameId) {
      return;
    }
    const title = String(item?.title || gameId);
    if (!await askConfirm(t(
      "game.catalog_delete_local_confirm",
      "Delete the local entry for {title}? Game data will be preserved.",
    ).replace("{title}", title), { danger: true })) {
      return;
    }
    try {
      const response = await apiGet(
        `/catalog/games/${encodeURIComponent(gameId)}/delete`,
      );
      if (!response?.result?.ok) {
        throw new Error(response?.result?.message || "delete_failed");
      }
      forgetGameStatus(gameId);
      if (state.selectedGameId === gameId) {
        state.selectedGameId = "";
        state.selectedGame = null;
        el.detailEmpty.hidden = false;
        el.detailCard.hidden = true;
      }
      await loadCatalog();
    } catch (err) {
      el.settingsStatus.textContent = `${t(
        "game.catalog_delete_failed",
        "Game entry could not be deleted.",
      )} (${String(err?.message || "error")})`;
    }
  }

  function showCatalogContextMenu(item, event) {
    if (!el.catalogContextMenu || !item?.id) {
      return;
    }
    event.preventDefault();
    event.stopPropagation();
    const hidden = Boolean(item.hidden);
    const isLocal = String(item.game_provider_type || "").toLowerCase() === "local";
    el.catalogContextMenu.replaceChildren();
    el.catalogContextMenu.append(
      catalogContextMenuButton(
        t(hidden ? "game.catalog_unhide" : "game.catalog_hide", hidden ? "Show again" : "Hide permanently"),
        () => updateCatalogVisibility(item, !hidden),
      ),
    );
    if (isLocal) {
      el.catalogContextMenu.append(
        catalogContextMenuButton(
          t("game.catalog_delete_local", "Delete local entry"),
          () => deleteCatalogEntry(item),
        ),
      );
    }
    const menuWidth = 220;
    const menuHeight = isLocal ? 90 : 52;
    el.catalogContextMenu.style.left = `${Math.max(8, Math.min(event.clientX, window.innerWidth - menuWidth - 8))}px`;
    el.catalogContextMenu.style.top = `${Math.max(8, Math.min(event.clientY, window.innerHeight - menuHeight - 8))}px`;
    el.catalogContextMenu.hidden = false;
  }

  function listStatusFrom(result) {
    return {
      active: Boolean(result.active),
      progress_percent: Math.max(0, Math.min(100, Number(result.progress_percent || 0))),
      install_state: String(result.install_state || "").toLowerCase(),
      sync_state: String(result.sync_state || result.install_state || "").toLowerCase(),
      distribution_paused: Boolean(result.distribution_paused),
      install_phase: String(result.install_phase || ""),
      install_percent: result.install_percent ?? null,
      install_waiting: Boolean(result.install_waiting),
      install_queue_position: result.install_queue_position ?? null,
      download_only: Boolean(result.download_only),
      image_version: Number(result.image_version || 0),
    };
  }

  // Between those rounds, only tiles with a running operation are asked, one per tick
  // (tile-poll.js, LLNG-471).
  const tileAskedAt = new Map();
  const tileForgottenAt = new Map();

  // The game's data was just removed: the tile must not keep its progress until the next poll.
  // `installed: true` keeps the installation (only the downloaded data went away).
  function forgetGameStatus(gameId, { installed = false } = {}) {
    tileForgottenAt.set(gameId, performance.now());
    const statuses = { ...state.listSyncStatus };
    delete statuses[gameId];
    state.listSyncStatus = statuses;
    for (const item of installed ? [] : state.catalogItems || []) {
      if (String(item?.id || "") === gameId) {
        Object.assign(item, { install_state: "missing", sync_state: "missing", installed_version: "", needs_update: false });
      }
    }
    if (state.selectedGameId === gameId && installed) {
      appliedSyncRequest = ++syncRequest;
      Object.assign(state.selectedGameSync || {}, { active: false, progress_percent: 0 });
    } else if (state.selectedGameId === gameId) {
      appliedSyncRequest = ++syncRequest;
      state.selectedGameSync = {
        active: false, progress_percent: 0, install_state: "missing", sync_state: "missing", installed: false,
        needs_update: false, down_eta: 0, down_speed: 0, upload_speed: 0, down_status: 0, install_console_lines: [],
      };
      if (state.selectedGame) Object.assign(state.selectedGame, { install_state: "missing", installed_version: "", needs_update: false });
    }
    renderGameList(catalogItemsForRender());
    if (state.selectedGameId === gameId) {
      renderDetailMeta();
      updateDetailBadges();
      updateDetailActionStates();
    }
  }

  async function refreshBusyTile() {
    const ids = Array.from(el.gameList.querySelectorAll(".game-card[data-game-id]"), (card) => card.dataset.gameId);
    const now = Date.now();
    const id = window.LLNGTilePoll.next(ids, state.listSyncStatus || {}, tileAskedAt, now);
    if (!id) {
      return;
    }
    tileAskedAt.set(id, now);
    const askedAt = performance.now();
    const payload = await apiGet(`/catalog/games/${encodeURIComponent(id)}/sync-status`, { timeoutMs: POLL_TIMEOUT_MS });
    if (!payload?.result || window.LLNGTilePoll.outdated(tileForgottenAt, id, askedAt)) {
      return;
    }
    state.listSyncStatus = { ...state.listSyncStatus, [id]: listStatusFrom(payload.result) };
    renderGameList(catalogItemsForRender());
  }

  async function refreshCatalogSyncProgress() {
    if (state.listSyncPollBusy) {
      return;
    }
    if (shouldShowWelcomeWizard()) {
      return;
    }
    if (!Array.isArray(state.catalogItems) || state.catalogItems.length === 0) {
      state.listSyncStatus = {};
      return;
    }
    state.listSyncPollBusy = true;
    try {
      const gameIds = state.catalogItems
        .filter(
          (item) =>
            String(item?.game_provider_type || "").trim().toLowerCase() !==
            "local",
        )
        .map((item) => String(item?.id || ""))
        .filter((id) => id.length > 0);
      const fresh = {};
      // One request for many games (chunks keep the URL short and the answer quick); the
      // list used to send one request per game, two at a time (LLNG-414).
      const chunkSize = 40;
      for (let index = 0; index < gameIds.length; index += chunkSize) {
        const ids = gameIds.slice(index, index + chunkSize);
        let results = null;
        const askedAt = performance.now();
        try {
          const payload = await apiGet(
            `/catalog/games/sync-status?ids=${encodeURIComponent(ids.join(","))}`,
            { timeoutMs: POLL_TIMEOUT_MS },
          );
          results = payload?.results || null;
        } catch (_err) {
          results = null;
        }
        for (const gameId of ids) {
          const result = results?.[gameId];
          if (!result || window.LLNGTilePoll.outdated(tileForgottenAt, gameId, askedAt)) {
            continue;
          }
          fresh[gameId] = [listStatusFrom(result), askedAt];
        }
      }
      // Merged at the end, and checked again: a game can be deleted while the later chunks load.
      const nextStatus = { ...state.listSyncStatus };
      for (const [gameId, [status, askedAt]] of Object.entries(fresh)) {
        if (!window.LLNGTilePoll.outdated(tileForgottenAt, gameId, askedAt)) nextStatus[gameId] = status;
      }
      state.listSyncStatus = nextStatus;
      renderGameList(catalogItemsForRender());
    } finally {
      state.listSyncPollBusy = false;
    }
  }

  // A message row replaces the list; the next render must not be skipped as unchanged.
  function setGameListMessage(text) {
    renderSignatures.delete("game-list");
    const row = document.createElement("li");
    row.className = "empty-row";
    row.textContent = text;
    el.gameList.replaceChildren(row);
  }

  // Everything renderGameList draws, as one string: polls that bring no change leave the
  // cards (and their images and listeners) alone instead of rebuilding them.
  function gameListSignature(items) {
    const grid = state.viewMode === "grid";
    const rows = items.map((item) => {
      const sync = state.listSyncStatus?.[String(item?.id || "")] || {};
      return [
        item.id,
        item.title,
        item.max_players,
        item.size_gb,
        item.genre,
        item.game_provider_type,
        item.needs_update,
        item.hidden,
        effectiveInstallState(item),
        effectiveSyncState(item),
        Boolean(sync.distribution_paused),
        syncActive(item),
        sync.install_waiting ? `wait:${sync.install_queue_position || 0}` : "",
        grid || !listSyncProgressState(item).show
          ? ""
          : `${listSyncProgressState(item).label}:${listSyncProgressState(item).progress_percent}`,
        scheduleGameMark(item.id),
        playersOf(item.id).join(","),
      ].join("|");
    });
    const loading = catalogRepositoryLoadingVisible()
      ? `load:${state.catalogRepositoryLoading?.percent || 0}`
      : "";
    return [state.viewMode, state.locale, state.installed === "hidden", state.playingOnly, loading, ...rows].join("\n");
  }

  // The not yet downloaded part of a tile stays grey (LLNG-448). Updated in place so that a
  // poll does not rebuild the cards just because a download moved on.
  function applyTileProgress(li, item) {
    const image = li.querySelector(".game-card-image, .game-thumb");
    const veil = li.querySelector(".tile-veil");
    if (!image || !veil) {
      return;
    }
    const installState = effectiveInstallState(item);
    const waiting = installationStage(item) === "waiting";
    const color =
      waiting ||
      isInstalled(installState) ||
      isInstalling(installState) ||
      isReadyToInstall(effectiveSyncState(item));
    const sync = state.listSyncStatus?.[String(item?.id || "")] || {};
    const installPercent = !waiting && isInstalling(installState)
      ? installProgressState(sync).percent
      : null;
    const progress =
      installPercent ??
      (color ? 0 : Math.max(0, Math.min(100, Math.round(Number(sync.progress_percent || 0)))));
    const partial = progress > 0 && progress < 100;
    image.classList.toggle("grayscale", !color && !partial);
    veil.hidden = !partial;
    veil.style.setProperty("--progress", `${progress}%`);
    const percent = li.querySelector(".download-percent");
    if (percent) {
      percent.textContent = partial && installPercent === null ? ` ${progress}%` : "";
    }
    for (const installText of li.querySelectorAll(".install-percent")) {
      installText.textContent = installPercent === null ? "" : ` ${installPercent}%`;
    }
  }

  function renderGameList(items) {
    const transitions = window.LLNGFxCore
      ? window.LLNGFxCore.installTransitions(state.fxInstallStates, items.map((item) => ({
        id: item.id,
        title: item.title,
        installing: isInstalling(effectiveInstallState(item)),
        installed: isInstalled(effectiveInstallState(item)),
      })))
      : null;
    if (transitions) {
      state.fxInstallStates = transitions.next;
      if (transitions.completed.length) {
        window.setTimeout(() => {
          for (const game of transitions.completed) {
            const card = el.gameList.querySelector(`[data-game-id="${CSS.escape(game.id)}"]`);
            fxEmit("install-complete", { title: game.title, element: card });
          }
        }, 0);
      }
    }

    if (state.playingOnly && !items.length) {
      setGameListMessage(t("ui.playing_empty", "Nothing is being played right now."));
      return;
    }

    if (el.gameList.childElementCount && !renderChanged("game-list", gameListSignature(items))) {
      for (const item of items) {
        const card = el.gameList.querySelector(`[data-game-id="${CSS.escape(String(item.id))}"]`);
        if (card) {
          applyTileProgress(card, item);
          applyTileImage(card, item);
        }
      }
      highlightSelectedGameInList();
      return;
    }
    el.gameList.innerHTML = "";

    for (const item of items) {
      const li = document.createElement("li");
      li.className = state.viewMode === "grid" ? "game-card" : "game-row";
      li.dataset.gameId = item.id;
      // The global guard permits native/custom menus only on explicit opt-in areas.
      li.dataset.contextMenuEnabled = "true";
      li.classList.toggle("is-selected", item.id === state.selectedGameId);
      const installState = effectiveInstallState(item);
      const syncState = effectiveSyncState(item);
      const installed = isInstalled(installState);
      const readyToInstall = isReadyToInstall(syncState);
      const visuallyInstalled = installed || readyToInstall;
      const stage = installationStage(item);
      const installing = stage === "installing";
      const waitingLabel = stage === "waiting"
        ? installWaitingLabel(state.listSyncStatus?.[String(item?.id || "")])
        : "";
      li.classList.toggle("installed", visuallyInstalled);
      li.classList.toggle("not-installed", !visuallyInstalled);
      li.classList.toggle("is-installing", installing);
      const scheduleMark = scheduleGameMark(item.id);
      li.classList.toggle("is-scheduled-now", scheduleMark === "now");
      li.classList.toggle("is-scheduled-soon", scheduleMark === "soon");
      const players = playersOf(item.id);
      li.classList.toggle("is-being-played", players.length > 0);

      const btn = document.createElement("button");
      btn.className =
        state.viewMode === "grid" ? "game-card-btn" : "game-row-btn";
      btn.type = "button";
      btn.setAttribute(
        "aria-label",
        `${t("ui.open_detail", "Open detail")}: ${item.title}`,
      );

      const image = document.createElement("img");
      image.className =
        state.viewMode === "grid" ? "game-card-image" : "game-thumb";
      image.dataset.imageVersion = String(listImageVersion(item.id));
      image.src = gameImageUrl(item.id, listImageVersion(item.id));
      image.alt = `${item.title} artwork`;
      image.loading = "lazy";
      image.decoding = "async";
      image.classList.toggle("grayscale", !visuallyInstalled);
      applyImageFallback(image);
      const downloading = isDownloading(installState);
      const spinnerOverlay = document.createElement("div");
      spinnerOverlay.className =
        state.viewMode === "grid"
          ? "download-overlay download-overlay-grid"
          : "download-overlay download-overlay-list";
      spinnerOverlay.hidden = !downloading && !stage;
      spinnerOverlay.classList.toggle("is-install", stage !== "");
      spinnerOverlay.classList.toggle("is-waiting", stage === "waiting");
      if (stage === "waiting") {
        spinnerOverlay.textContent = waitingLabel;
      } else if (stage === "installing") {
        spinnerOverlay.innerHTML = `<span class="inline-spinner" aria-hidden="true"></span><span>${t("game.installing", "Installing")}<span class="install-percent"></span></span>`;
      } else {
        spinnerOverlay.innerHTML = `<span class="inline-spinner" aria-hidden="true"></span><span>${t("game.downloading", "Downloading")}<span class="download-percent"></span></span>`;
      }
      const veil = document.createElement("div");
      veil.className = "tile-veil";
      veil.hidden = true;

      const title = document.createElement("span");
      title.className = "game-title";
      title.textContent = item.title;

      const playersBadge = document.createElement("span");
      playersBadge.className = "meta-badge";
      playersBadge.textContent = `${t("ui.players", "Players")}: ${item.max_players || "-"}`;

      const sizeBadge = document.createElement("span");
      sizeBadge.className = "meta-badge";
      sizeBadge.textContent = `${item.size_gb} GB`;

      const badges = document.createElement("div");
      badges.className = "meta-badges";
      badges.append(playersBadge, sizeBadge);
      if (scheduleMark) {
        const scheduleBadge = document.createElement("span");
        scheduleBadge.className = `meta-badge meta-badge-schedule is-${scheduleMark}`;
        scheduleBadge.textContent = scheduleMark === "now"
          ? t("game.schedule_now", "Now in the plan")
          : t("game.schedule_soon", "Soon in the plan");
        badges.prepend(scheduleBadge);
      }
      if (String(item?.game_provider_type || "").toLowerCase() === "local") {
        const localBadge = document.createElement("span");
        localBadge.className = "meta-badge meta-badge-local";
        localBadge.textContent = t("game.local_label", "Local");
        badges.append(localBadge);
      }
      if (state.listSyncStatus?.[String(item?.id || "")]?.distribution_paused) {
        const pausedBadge = document.createElement("span");
        pausedBadge.className = "meta-badge meta-badge-paused";
        pausedBadge.textContent = t("game.distribution_paused", "Distribution paused");
        badges.append(pausedBadge);
      }
      if (stage === "waiting") {
        // Said on the cover; it replaces "fully synced" and "update available".
      } else if (installing) {
        const installingBadge = document.createElement("span");
        installingBadge.className = "meta-badge installing-badge-inline";
        installingBadge.innerHTML = `<span class="inline-spinner" aria-hidden="true"></span>${t("game.installing", "Installing")}<span class="install-percent"></span>`;
        badges.append(installingBadge);
      } else if (isDownloading(installState)) {
        const downloadingBadge = document.createElement("span");
        downloadingBadge.className = "meta-badge";
        downloadingBadge.textContent = t("game.downloading", "Downloading");
        badges.append(downloadingBadge);
      } else if (readyToInstall) {
        const readyBadge = document.createElement("span");
        readyBadge.className = "meta-badge";
        readyBadge.textContent = t("game.fully_synced", "Fully synced");
        badges.append(readyBadge);
      } else if (item.needs_update) {
        const updateBadge = document.createElement("span");
        updateBadge.className = "update-badge";
        updateBadge.textContent = t(
          "game.update_available",
          "Update available",
        );
        badges.append(updateBadge);
      }

      let liveBadge = null;
      if (players.length) {
        liveBadge = document.createElement("span");
        liveBadge.className = "live-badge";
        liveBadge.textContent = t("game.playing_now", "Playing now · {n}").replace("{n}", String(players.length));
        liveBadge.title = players.join(", ");
        const who = t("game.playing_by", "Being played by {names}").replace("{names}", players.join(", "));
        btn.setAttribute("aria-label", `${btn.getAttribute("aria-label")} – ${who}`);
        btn.title = who;
      }

      if (state.viewMode === "grid") {
        const overlay = document.createElement("div");
        overlay.className = "game-card-overlay";
        overlay.append(title, badges);
        btn.append(image, veil, spinnerOverlay, overlay);
        if (liveBadge) btn.append(liveBadge);
        if (syncActive(item)) {
          btn.append(createSyncMark());
        }
      } else {
        const thumbWrap = document.createElement("div");
        thumbWrap.className = "game-thumb-wrap";
        thumbWrap.append(image, veil, spinnerOverlay);
        if (syncActive(item)) {
          // Next to the title: the small thumbnail already carries the overlay.
          title.prepend(createSyncMark());
        }
        if (liveBadge) title.append(liveBadge);
        const meta = document.createElement("span");
        meta.className = "game-meta";
        meta.textContent = item.genre || "-";
        const progressState = listSyncProgressState(item);
        const syncProgress = document.createElement("div");
        syncProgress.className = "list-sync-progress";
        syncProgress.hidden = !progressState.show;
        if (progressState.show) {
          const progressLabel = document.createElement("span");
          progressLabel.className = "list-sync-progress-label";
          progressLabel.textContent =
            progressState.progress_percent === null
              ? progressState.label
              : `${progressState.label}: ${progressState.progress_percent}%`;
          const progressTrack = document.createElement("div");
          progressTrack.className = "list-sync-progress-track";
          const progressFill = document.createElement("div");
          progressFill.className = "list-sync-progress-fill";
          if (progressState.progress_percent === null) {
            progressTrack.classList.add("is-indeterminate");
          } else {
            progressFill.style.width = `${progressState.progress_percent}%`;
          }
          progressTrack.append(progressFill);
          syncProgress.append(progressLabel, progressTrack);
        }
        const textWrap = document.createElement("div");
        textWrap.className = "game-row-text";
        textWrap.append(title, meta, badges, syncProgress);
        btn.append(thumbWrap, textWrap);
      }

      btn.addEventListener("click", async () => {
        state.selectedGameId = item.id;
        highlightSelectedGameInList();
        await loadGameDetail(item.id);
      });

      li.addEventListener("contextmenu", (event) =>
        showCatalogContextMenu(item, event),
      );

      li.append(btn);
      applyTileProgress(li, item);
      el.gameList.append(li);
    }

    if (!items.length && catalogRepositoryLoadingVisible()) {
      el.gameList.append(createRepositoryLoadingTile());
    }

    const localGameTile =
      state.viewMode === "grid" ? createLocalGameTile() : null;
    if (localGameTile && state.installed !== "hidden" && !state.playingOnly) {
      el.gameList.append(localGameTile);
    }

    if (!items.length && state.viewMode !== "grid" && !catalogRepositoryLoadingVisible()) {
      const empty = document.createElement("li");
      empty.className = "empty-row";
      empty.textContent = t("ui.no_results", "No games found.");
      el.gameList.append(empty);
    }
    highlightSelectedGameInList();
  }

  function highlightSelectedGameInList() {
    const selectedId = String(state.selectedGameId || "");
    const rows = el.gameList.querySelectorAll(".game-row, .game-card");
    for (const row of rows) {
      const rowGameId = String(row.dataset.gameId || "");
      row.classList.toggle(
        "is-selected",
        !!selectedId && rowGameId === selectedId,
      );
    }
  }

  async function loadCatalog() {
    if (!state.catalogLoaded && state.catalogLoadAttempts < 10) {
      state.catalogLoadAttempts += 1;
      setGameListMessage(t("ui.catalog_loading", "Loading catalog..."));
    }
    try {
      const payload = await apiGet(buildCatalogQuery());
      if (state.catalogRetryTimer) {
        window.clearTimeout(state.catalogRetryTimer);
        state.catalogRetryTimer = 0;
      }
      state.catalogLoaded = true;
      state.catalogLoadAttempts = 0;
      state.total = payload.total || 0;
      state.catalogItems = filterVisibleCatalogItems(
        Array.isArray(payload.items) ? payload.items : [],
      );
      renderGameList(catalogItemsForRender());
      toolsUi.load({ forceVisible: toolsForceVisible() }).catch(() => {});
      if (state.catalogItems.length) {
        stopCatalogRepositoryLoadingPoll();
        state.catalogRepositoryLoading = null;
      } else if (!state.catalogRepositoryLoadingTimer) {
        pollCatalogRepositoryLoading().catch(() => {});
      }
      if (state.catalogSyncRefreshTimer) {
        window.clearTimeout(state.catalogSyncRefreshTimer);
      }
      state.catalogSyncRefreshTimer = window.setTimeout(() => {
        state.catalogSyncRefreshTimer = 0;
        refreshCatalogSyncProgress().catch(() => {});
      }, 0);
    } catch (err) {
      if (!state.catalogLoaded) {
        if (state.catalogLoadAttempts >= 10) {
          setGameListMessage(t("ui.catalog_error", "Catalog unavailable."));
        } else {
          setGameListMessage(t("ui.catalog_loading", "Loading catalog..."));
        }
      }
      // Repository initialization can outlast the initial readiness window.
      // Keep retrying transient startup/network failures without replacing the
      // first-load progress message with an error immediately.
      if (!state.catalogRetryTimer) {
        state.catalogRetryTimer = window.setTimeout(() => {
          state.catalogRetryTimer = 0;
          loadCatalog().catch(() => {});
        }, !state.catalogLoaded && state.catalogLoadAttempts < 10 ? 900 : 3000);
      }
    }
  }

  async function loadSelectedGameLaunchSettings() {
    if (!state.selectedGameId) {
      state.selectedGameLaunchSettings = {
        linux_runtime_override: "",
        linux_leave_terminal_open: false,
        effective_linux_runtime: "wine",
      };
      state.selectedGameWinetricksPackages = [];
      renderDetailWinetricksPackages();
      updateDetailLinuxRuntimeControl();
      return;
    }
    try {
      const payload = await apiGet(
        `/catalog/games/${encodeURIComponent(state.selectedGameId)}/launch-settings`,
      );
      const result = payload?.result || {};
      state.selectedGameLaunchSettings = {
        linux_runtime_override: String(
          result.linux_runtime_override || "",
        ).toLowerCase(),
        linux_leave_terminal_open: Boolean(result.linux_leave_terminal_open),
        effective_linux_runtime: String(
          result.effective_linux_runtime || "wine",
        ).toLowerCase(),
      };
    } catch (_err) {
      state.selectedGameLaunchSettings = {
        linux_runtime_override: "",
        linux_leave_terminal_open: false,
        effective_linux_runtime: "wine",
      };
    }
    updateDetailLinuxRuntimeControl();
  }

  async function onDetailLinuxRuntimeChange() {
    if (
      !state.selectedGameId ||
      state.settings.platform !== "linux" ||
      !el.detailLinuxRuntimeSelect
    ) {
      return;
    }
    const override = String(
      el.detailLinuxRuntimeSelect.value || "",
    ).toLowerCase();
    const leaveTerminalOpen = Boolean(
      el.detailLinuxLeaveTerminalOpenCheckbox?.checked,
    );
    try {
      const payload = await apiPost(
        `/catalog/games/${encodeURIComponent(state.selectedGameId)}/launch-settings`,
        {
          linux_runtime_override: override,
          linux_leave_terminal_open: leaveTerminalOpen,
        },
      );
      const result = payload?.result || {};
      state.selectedGameLaunchSettings = {
        linux_runtime_override: String(
          result.linux_runtime_override || "",
        ).toLowerCase(),
        linux_leave_terminal_open: Boolean(result.linux_leave_terminal_open),
        effective_linux_runtime: String(
          result.effective_linux_runtime || "wine",
        ).toLowerCase(),
      };
      updateDetailLinuxRuntimeControl();
      el.settingsStatus.textContent = t(
        "game.launch_runtime_saved",
        "Game runtime setting saved.",
      );
    } catch (err) {
      await loadSelectedGameLaunchSettings();
      const backendMessage = String(err?.message || "error");
      el.settingsStatus.textContent = `${t(
        "game.launch_runtime_save_failed",
        "Game runtime setting could not be saved.",
      )} (${t(`game.error_${backendMessage}`, backendMessage)})`;
    }
  }

  async function onDetailLinuxLeaveTerminalOpenChange() {
    if (
      !state.selectedGameId ||
      state.settings.platform !== "linux" ||
      !el.detailLinuxLeaveTerminalOpenCheckbox
    ) {
      return;
    }
    const override = String(
      state.selectedGameLaunchSettings?.linux_runtime_override || "",
    ).toLowerCase();
    const leaveTerminalOpen = Boolean(
      el.detailLinuxLeaveTerminalOpenCheckbox.checked,
    );
    try {
      const payload = await apiPost(
        `/catalog/games/${encodeURIComponent(state.selectedGameId)}/launch-settings`,
        {
          linux_runtime_override: override,
          linux_leave_terminal_open: leaveTerminalOpen,
        },
      );
      const result = payload?.result || {};
      state.selectedGameLaunchSettings = {
        linux_runtime_override: String(
          result.linux_runtime_override || "",
        ).toLowerCase(),
        linux_leave_terminal_open: Boolean(result.linux_leave_terminal_open),
        effective_linux_runtime: String(
          result.effective_linux_runtime || "wine",
        ).toLowerCase(),
      };
      updateDetailLinuxRuntimeControl();
      el.settingsStatus.textContent = t(
        "game.launch_runtime_saved",
        "Game runtime setting saved.",
      );
    } catch (err) {
      await loadSelectedGameLaunchSettings();
      const backendMessage = String(err?.message || "error");
      el.settingsStatus.textContent = `${t(
        "game.launch_runtime_save_failed",
        "Game runtime setting could not be saved.",
      )} (${t(`game.error_${backendMessage}`, backendMessage)})`;
    }
  }

  // Whether the game folder has a server start script. It appears while the archive is unpacked,
  // so it must be read again when the install finishes, not only when the detail opens (LLNG-544).
  async function refreshSelectedGameServerStart(gameId) {
    let exists = false;
    try {
      const payload = await apiGet(
        `/catalog/games/${encodeURIComponent(gameId)}/status-local`,
      );
      exists = Boolean(payload?.result?.details?.server_start_exists);
    } catch (_err) {
      exists = false;
    }
    if (state.selectedGameId === gameId && state.selectedGameStatus) {
      state.selectedGameStatus.server_start_exists = exists;
    }
  }

  // Detail status answers can overtake each other, or arrive after another game was chosen.
  let syncRequest = 0;
  let appliedSyncRequest = 0;

  async function loadSelectedGameSyncStatus() {
    if (!state.selectedGameId) {
      state.selectedGameSync = {
        active: false,
        progress_percent: 0,
        install_state: "missing",
        sync_state: "missing",
        installed: false,
        needs_update: false,
        down_eta: 0,
        down_speed: 0,
        upload_speed: 0,
        down_status: 0,
        install_console_lines: [],
      };
      updateDetailActionStates();
      return;
    }
    const gameId = state.selectedGameId;
    const request = ++syncRequest;
    try {
      const [statusPayload, speedPayload] = await Promise.all([
        apiGet(
          `/catalog/games/${encodeURIComponent(gameId)}/sync-status`,
        ),
        apiGet(
          `/sync/speed?game_id=${encodeURIComponent(gameId)}`,
        ),
      ]);
      if (state.selectedGameId !== gameId || request < appliedSyncRequest
        || (state.selectedGame && String(state.selectedGame.id) !== gameId)) {
        return;
      }
      appliedSyncRequest = request;
      const payload = statusPayload;
      const result = payload?.result || {};
      const speed = normalizeTrafficSample(speedPayload?.speed || {});
      const previousInstallState = String(
        state.selectedGame?.install_state || "",
      ).toLowerCase();
      const previousNeedsUpdate = Boolean(state.selectedGame?.needs_update);
      const installConsoleLines = Array.isArray(result.install_console_lines)
        ? result.install_console_lines
            .map((line) => String(line || "").trim())
            .filter((line) => line.length > 0)
        : [];
      state.selectedGameSync = {
        active: Boolean(result.active),
        repository_present: Boolean(result.repository_present),
        distribution_paused: Boolean(result.distribution_paused),
        progress_percent: Number(result.progress_percent || 0),
        install_state: String(result.install_state || "missing").toLowerCase(),
        sync_state: String(
          result.sync_state || result.install_state || "missing",
        ).toLowerCase(),
        installed: Boolean(result.installed),
        needs_update: Boolean(result.needs_update),
        down_eta: Number(result.down_eta || 0),
        down_speed: Number(speed.download_bps || result.down_speed || 0),
        upload_speed: Number(speed.upload_bps || 0),
        down_status: Number(result.down_status || 0),
        install_console_lines: installConsoleLines,
        install_phase: String(result.install_phase || ""),
        install_percent: result.install_percent ?? null,
      };
      if (state.selectedGame) {
        state.selectedGame.install_state = state.selectedGameSync.install_state;
        state.selectedGame.needs_update = state.selectedGameSync.needs_update;
        state.selectedGame.installed_version = String(
          result.installed_version ??
            state.selectedGame.installed_version ??
            "",
        );
        state.selectedGame.version = String(
          result.version || state.selectedGame.version || "",
        );
        if (
          previousInstallState !== state.selectedGame.install_state ||
          previousNeedsUpdate !== state.selectedGame.needs_update
        ) {
          await refreshSelectedGameServerStart(state.selectedGameId);
          await loadCatalog();
        }
      }
      if (
        installConsoleLines.length > 0 &&
        (state.selectedGameSync.install_state === "installing" ||
          isReadyToInstall(state.selectedGameSync.sync_state))
      ) {
        setLaunchConsoleLines(installConsoleLines);
      } else if (
        state.selectedGameSync.sync_state === "downloading" ||
        state.selectedGameSync.sync_state === "syncing"
      ) {
        const downStatusLabel =
          state.selectedGameSync.down_status > 0
            ? t("sync.down_status_active", "downloading")
            : t("sync.down_status_idle", "idle");
        setLaunchConsoleLines([
          `${t("sync.down_speed", "Download speed")}: ${formatSpeed(state.selectedGameSync.down_speed)} | ${t("sync.upload_speed", "Upload speed")}: ${formatSpeed(state.selectedGameSync.upload_speed)} | ${t("sync.down_eta", "Download ETA")}: ${formatEta(state.selectedGameSync.down_eta)} | ${t("sync.down_status", "Download status")}: ${downStatusLabel} | ${t("sync.item_progress", "Sync progress")}: ${Math.max(0, Math.min(100, Number(state.selectedGameSync.progress_percent || 0)))}%`,
        ]);
      }
    } catch (_err) {
      // Keep the last known detail sync state on transient polling failures so
      // the progress bar does not jump to 0% between refresh ticks.
    }
    updateDetailArtworkState();
    updateDetailBadges();
    renderDetailMeta();
    updateDetailActionStates();
    highlightSelectedGameInList();
  }

  // Every call, also for another game, makes the answers of earlier ones stale.
  let detailRequest = 0;

  async function loadGameDetail(gameId) {
    const request = (detailRequest += 1);
    if (isGameDisabledByLauncher(gameId)) {
      state.selectedGameId = "";
      state.selectedGame = null;
      state.selectedGameProviderType = "";
      state.selectedGameLaunchSettings = {
        linux_runtime_override: "",
        linux_leave_terminal_open: false,
        effective_linux_runtime: "wine",
      };
      el.detailEmpty.hidden = false;
      el.detailCard.hidden = true;
      setLaunchConsoleLines([]);
      updateDetailLinuxRuntimeControl();
      updateDetailBadges();
      updateDetailActionStates();
      return;
    }
    setLaunchConsoleLines([]);
    try {
      const payload = await apiGet(
        `/catalog/games/${encodeURIComponent(gameId)}?locale=${state.locale}`,
      );
      if (request !== detailRequest) return;
      const previousSync =
        state.selectedGameId === gameId && state.selectedGameSync
          ? state.selectedGameSync
          : null;
      state.selectedGame = payload;
      state.selectedGameProviderType = String(
        payload.game_provider_type || "",
      ).toLowerCase();
      state.selectedGameSync = {
        active: Boolean(previousSync?.active),
        progress_percent: Number(previousSync?.progress_percent || 0),
        install_state: String(payload.install_state || "missing").toLowerCase(),
        sync_state: String(
          payload.sync_state || payload.install_state || "missing",
        ).toLowerCase(),
        installed: isInstalled(payload.install_state),
        needs_update: Boolean(payload.needs_update),
        down_eta: Number(previousSync?.down_eta || 0),
        down_speed: Number(previousSync?.down_speed || 0),
        down_status: Number(previousSync?.down_status || 0),
        install_console_lines: Array.isArray(
          previousSync?.install_console_lines,
        )
          ? previousSync.install_console_lines
          : [],
      };
      state.selectedGameStatus = {
        server_start_exists: false,
      };

      el.detailEmpty.hidden = true;
      el.detailCard.hidden = false;
      const metadataImage = String(payload?.metadata?.image || "").trim();
      const metadataVideo = String(payload?.metadata?.video || "").trim();
      const videoSrc = isRemoteHttpUrl(metadataVideo)
        ? metadataVideo
        : gameVideoUrl(payload.id);
      el.detailVideo.hidden = true;
      el.detailVideo.src = videoSrc;
      el.detailVideo.load();
      el.detailVideo.onloadeddata = () => {
        el.detailVideo.hidden = false;
        el.detailImage.hidden = true;
        const playPromise = el.detailVideo.play();
        if (playPromise && typeof playPromise.catch === "function") {
          playPromise.catch(() => {});
        }
      };
      el.detailVideo.onerror = () => {
        el.detailVideo.hidden = true;
        el.detailImage.hidden = false;
      };
      el.detailImage.hidden = false;
      el.detailImage.dataset.fallbackApplied = "0";
      el.detailImage.src = isRemoteHttpUrl(metadataImage)
        ? metadataImage
        : gameImageUrl(payload.id, listImageVersion(payload.id));
      el.detailImage.alt = `${payload.title} artwork`;
      updateDetailArtworkState();
      applyImageFallback(el.detailImage);
      el.detailGameTitle.textContent = payload.title;
      await ensureWinetricksCatalogLoaded();
      if (request !== detailRequest) return;
      loadSelectedGameWinetricksPackages();
      await refreshSelectedGameServerStart(gameId);
      if (request !== detailRequest) return;
      updateDetailBadges();
      el.detailGenre.textContent = `${t("ui.genre", "Genre")}: ${payload.genre || "-"}`;
      await loadSelectedGameLaunchSettings();
      if (request !== detailRequest) return;
      await loadSelectedGameSyncStatus();
      if (request !== detailRequest) return;
      renderDetailMeta();
      renderDetailLinks();
      el.detailReadme.textContent =
        payload.readme || t("ui.no_readme", "No description available.");
      if (el.detailLocalNote) {
        el.detailLocalNote.textContent = t(
          "game.local_detail_hint",
          "Local entries are not synced to the network.",
        );
      }
      updateDetailActionStates();
    } catch (_err) {
      if (request !== detailRequest) return;
      state.selectedGame = null;
      state.selectedGameLaunchSettings = {
        linux_runtime_override: "",
        linux_leave_terminal_open: false,
        effective_linux_runtime: "wine",
      };
      state.selectedGameWinetricksPackages = [];
      state.selectedGameSync = {
        active: false,
        progress_percent: 0,
        install_state: "missing",
        sync_state: "missing",
        installed: false,
        needs_update: false,
        down_eta: 0,
        down_speed: 0,
        upload_speed: 0,
        down_status: 0,
        install_console_lines: [],
      };
      if (el.detailLinks) {
        el.detailLinks.hidden = true;
      }
      if (el.detailLinksList) {
        el.detailLinksList.innerHTML = "";
      }
      state.selectedGameStatus = {
        server_start_exists: false,
      };
      el.detailEmpty.hidden = false;
      el.detailCard.hidden = true;
      setLaunchConsoleLines([]);
      updateDetailLinuxRuntimeControl();
      updateDetailArtworkState();
      updateDetailBadges();
      updateDetailActionStates();
    }
  }

  async function refreshSyncWidgets() {
    const [statusResult, speedResult, providersResult] = await Promise.allSettled([
      apiGet("/sync/status", { timeoutMs: POLL_TIMEOUT_MS }),
      apiGet("/sync/speed", { timeoutMs: POLL_TIMEOUT_MS }),
      apiGet("/sync/providers", { timeoutMs: POLL_TIMEOUT_MS }),
    ]);
    const statusPayload = statusResult.status === "fulfilled" ? statusResult.value : null;
    const speedPayload = speedResult.status === "fulfilled" ? speedResult.value : null;
    const providerItems =
      providersResult.status === "fulfilled" && Array.isArray(providersResult.value?.providers)
        ? providersResult.value.providers
        : null;
    // Only the status answer decides whether the sync service runs. Errors in
    // later rendering steps (for example provider cards without Resilio) used
    // to reset it to "stopped" and made the start/stop buttons flicker.
    applySyncStatusPayload(statusPayload);
    try {
      const trafficSample = normalizeTrafficSample(speedPayload?.speed || {});
      updateTopTrafficSample(trafficSample);
      el.syncSpeed.textContent = trafficSummaryText(trafficSample);
      if (speedPayload) renderLibraryDrive(speedPayload.speed);
      if (providerItems) state.settings.provider_interfaces = providerItems;
      renderTopProviderBadges();
      renderStatusPanel();
      if (providerItems && state.activeTab === "providers") refreshProviderPanel(false);
      if (state.activeTab === "status") loadLanGameInventory().catch(() => {});
      if (state.selectedGameId) await loadSelectedGameSyncStatus();
      if (state.viewMode === "list" || sortBySyncProgressEnabled()) await refreshCatalogSyncProgress();
    } catch (error) {
      console.error("sync widget refresh failed", error);
    }
    updateDetailActionStates();
    updateWelcomeWizardState();
  }

  function formatDriveSize(bytes) {
    const gib = Number(bytes || 0) / window.LLNGDiskSpace.GIB;
    return `${gib >= 100 ? Math.round(gib) : gib.toFixed(1)} GB`;
  }

  // The addresses of this computer, bottom left in the sidebar (LLNG-636).
  function renderLocalAddresses(speed) {
    const box = document.getElementById("hud-ips");
    if (!box) return;
    const addresses = Array.isArray(speed?.local_addresses) ? speed.local_addresses : [];
    box.hidden = !addresses.length;
    box.title = t("ui.local_addresses", "IP addresses of this computer");
    const text = addresses.join("\n");
    // Rewritten only on a change, so a selected address stays selected.
    if (box.textContent !== text) box.textContent = text;
  }

  function renderLibraryDrive(speed) {
    renderLocalAddresses(speed);
    state.libraryDrive = window.LLNGDiskSpace.fill(speed);
    const box = document.getElementById("hud-disk");
    if (!box) return;
    box.hidden = !state.libraryDrive;
    if (!state.libraryDrive) return;
    const { total, free, percent } = state.libraryDrive;
    document.getElementById("hud-disk-free").textContent =
      t("ui.drive_free", "{free} free").replace("{free}", formatDriveSize(free));
    box.title = t("ui.drive_usage", "{used} of {total} used ({percent}%)")
      .replace("{used}", formatDriveSize(total - free))
      .replace("{total}", formatDriveSize(total))
      .replace("{percent}", percent);
    document.getElementById("hud-disk-track").setAttribute("aria-valuenow", String(percent));
    document.getElementById("hud-disk-fill").style.width = `${percent}%`;
    box.classList.toggle("is-full", percent >= 90);
  }

  // The estimate may be wrong, so the player decides (LLNG-496).
  async function confirmDriveSpace({ download, extract }) {
    const needed = window.LLNGDiskSpace.needed(
      state.selectedGame?.size_gb,
      state.selectedGameSync?.progress_percent,
      { download, extract },
    );
    if (!window.LLNGDiskSpace.shortfall(state.libraryDrive, needed)) return true;
    return askConfirm(
      t(
        "game.drive_space_warning",
        "There is probably not enough space on the drive: about {needed} are needed, {free} are free. Continue anyway?",
      )
        .replace("{needed}", formatDriveSize(needed))
        .replace("{free}", formatDriveSize(state.libraryDrive.free)),
    );
  }

  function applySyncStatusPayload(statusPayload) {
    const sync = statusPayload?.sync || null;
    const syncPid = Number(sync?.pid);
    state.syncRunning = Boolean(sync?.running);
    state.syncStatus = {
      provider: String(sync?.provider || "none"),
      running: Boolean(sync?.running),
      state: String(sync?.state || "disabled"),
      pid: Number.isFinite(syncPid) && sync?.pid !== null ? syncPid : null,
      last_error: String(sync?.last_error || ""),
    };
    // A running game gets the game controller; the launcher stops navigating with it (LLNG-523).
    globalThis.LLNGGameRunning = Boolean(sync?.game_running);
    el.syncState.textContent = sync?.paused_while_playing
      ? t("sync.paused_while_playing", "Sync paused while playing")
      : `${t("sync.state", "sync")}: ${sync?.state || t("sync.unavailable", "unavailable")}`;
  }


  async function onRescan() {
    await apiGet("/catalog/scan?force=true");
    await loadCatalog();
  }

  async function onInstallCheck() {
    await startInstallCheckBackground(true);
  }

  async function onSyncRemoveAll() {
    const question = t("ui.sync_remove_all_confirm", "Stop syncing all games? Downloaded and installed files stay.");
    if (!await askConfirm(question, { danger: true })) return;
    el.syncRemoveAllBtn.disabled = true;
    try {
      const result = (await apiGet("/catalog/sync-remove-all")).result || {};
      const lines = [t("settings.sync_remove_all_done", "Games removed from sync: {count}").replace("{count}", result.removed || 0)];
      if (result.failed) lines.push(t("settings.sync_remove_all_failed", "Failed: {count}").replace("{count}", result.failed));
      if ((result.unreachable || []).length) {
        lines.push(t("settings.sync_remove_all_unreachable", "Resilio is not running; its games were not changed."));
      }
      el.settingsStatus.textContent = lines.join(" | ");
      await loadCatalog();
      if (state.selectedGameId) await loadGameDetail(state.selectedGameId);
    } catch (_err) {
      el.settingsStatus.textContent = t("settings.sync_remove_all_error", "Removing the games from sync failed.");
    } finally {
      el.syncRemoveAllBtn.disabled = false;
    }
  }

  async function refreshInstallStateBackground() {
    try {
      await apiGet("/catalog/scan?force=false");
      await loadCatalog();
      if (state.selectedGameId) {
        // Avoid full detail reload here to prevent transient progress reset flicker.
        await loadSelectedGameSyncStatus();
      }
    } catch (_err) {
      // Keep silent for periodic refresh.
    }
  }

  async function startInstallCheckBackground(refreshCatalogAfterStart = false) {
    if (state.rescanMonitorRunning || state.rescanStartBusy) {
      return;
    }
    state.rescanStartBusy = true;
    try {
      const payload = await apiGet("/catalog/rescan?force=true");
      const scan = payload.scan || {};
      if (refreshCatalogAfterStart) {
        await loadCatalog();
      }
      el.settingsStatus.textContent = `${t("settings.install_check_background_started", "Install check started in background.")} ${scan.installed || 0}/${scan.scanned || 0}`;
      pollRescanProgressInBackground().catch(() => {});
    } catch (_err) {
      el.settingsStatus.textContent = t(
        "settings.install_check_failed",
        "Install check failed.",
      );
    } finally {
      state.rescanStartBusy = false;
    }
  }

  async function pollRescanProgressInBackground() {
    if (state.rescanMonitorRunning) {
      return;
    }
    state.rescanMonitorRunning = true;
    const startedAt = Date.now();
    const timeoutMs = 5 * 60 * 1000;
    try {
      while (Date.now() - startedAt < timeoutMs) {
        let payload;
        try {
          payload = await apiGet("/catalog/rescan-status");
        } catch (_err) {
          return;
        }
        const sync = payload?.resync || {};
        const total = Number(sync.total || 0);
        const processed = Number(sync.processed || 0);
        const percent = Number(sync.percent || 0);
        const current = String(
          sync.current_title || sync.current_game_id || "",
        );
        if (sync.running) {
          if (current) {
            el.settingsStatus.textContent = `${t("settings.rescan_progress", "Resync")}: ${percent}% (${processed}/${total}) - ${current}`;
          } else {
            el.settingsStatus.textContent = `${t("settings.rescan_progress", "Resync")}: ${percent}% (${processed}/${total})`;
          }
          await new Promise((resolve) => window.setTimeout(resolve, 400));
          continue;
        }
        el.settingsStatus.textContent = `${t("settings.rescan_done", "Resync done")}: ${percent}% | ${t("settings.rescan_added", "added")} ${sync.added || 0}, ${t("settings.rescan_skipped", "skipped")} ${sync.skipped || 0}, ${t("settings.rescan_failed", "failed")} ${sync.failed || 0}`;
        await loadCatalog();
        if (state.selectedGameId) {
          await loadGameDetail(state.selectedGameId);
        }
        return;
      }
    } finally {
      state.rescanMonitorRunning = false;
    }
  }

  async function onSaveSettings(
    collapseWhenComplete = false,
    progressReporter = null,
  ) {
    const reportProgress = (key, fallback) => {
      if (typeof progressReporter !== "function") {
        return;
      }
      progressReporter(t(key, fallback));
    };
    reportProgress("wizard.console_saving_settings", "Saving settings...");
    reportProgress(
      "wizard.console_background_services",
      "Starting Background Provider Services ...",
    );
    const wasFirstRun =
      !state.settings.library_path_initialized ||
      String(state.settings.nickname || "").trim().length === 0;
    const isWindows = state.settings.platform === "windows";
    const storageValue = settingsStorageValue();
    const payload = {
      nickname: el.nicknameInput.value.trim(),
      theme: el.themeSelect.value,
      log_level: el.logLevelSelect.value,
      auto_start_sync: el.autoSyncCheckbox.checked,
      sync_only_mode: Boolean(el.syncOnlyModeCheckbox?.checked),
      pause_sync_while_playing: Boolean(el.playPauseCheckbox?.checked),
      gamepad_keys: Boolean(el.gamepadKeysCheckbox?.checked),
      send_lan_statistics: el.lanStatisticsCheckbox ? Boolean(el.lanStatisticsCheckbox.checked) : true,
      beamer_view: Boolean(document.getElementById("beamer-view-checkbox")?.checked),
      beamer_language: document.getElementById("beamer-language")?.value || "",
      lan_mode: String(
        el.lanModeSelect?.value || state.settings.lan_mode || "client",
      ),
      windows_game_drive_letter: isWindows
        ? storageValue.toUpperCase().slice(0, 1)
        : state.settings.windows_game_drive_letter,
      linux_install_path: isWindows
        ? state.settings.linux_install_path
        : storageValue,
      linux_windows_runtime:
        state.settings.platform === "linux"
          ? String(el.linuxRuntimeSelect?.value || "wine")
          : state.settings.linux_windows_runtime,
      linux_proton_path:
        state.settings.platform === "linux"
          ? String(el.linuxProtonPathInput?.value || "").trim()
          : state.settings.linux_proton_path,
      linux_proton_ge_path:
        state.settings.platform === "linux"
          ? String(el.linuxProtonGePathInput?.value || "").trim()
          : state.settings.linux_proton_ge_path,
    };

    showLibraryElevation("", null);
    try {
      const response = await apiPost("/settings", payload);
      reportProgress(
        "wizard.console_settings_saved",
        "Settings saved. Refreshing catalog...",
      );
      state.settings = response.result.settings;
      await loadStorageLocations();
      applyTheme(state.settings.theme);
      applySettingsToForm();
      applyStaticText();
      // The LAN party tabs follow the saved mode at once, without waiting for the next event.
      refreshLanPartyStatus().catch(() => {});
      if (state.activeTab === "settings" && currentLanMode() === "client") scanLanServers().catch(() => {});
      el.settingsStatus.textContent = response.result.library_changed
        ? t("settings.library_moved", "Settings saved. Games in the new folder are used as they are; \"Add games to sync again\" puts them back into sync.")
        : t("settings.saved", "Settings saved.");
      updateWelcomeWizardState();
      reportProgress(
        "wizard.console_scan_started",
        "Scanning installed games from local library...",
      );
      if (wasFirstRun) {
        await apiGet("/catalog/scan?force=true");
        await loadCatalog();
        if (state.selectedGameId) {
          await loadGameDetail(state.selectedGameId);
        }
        reportProgress(
          "wizard.console_catalog_ready",
          "Catalog loaded. Starting background sync reconciliation...",
        );
        startInstallCheckBackground(false).catch(() => {});
      } else {
        await apiGet("/catalog/scan?force=true");
        await loadCatalog();
        if (state.selectedGameId) {
          await loadGameDetail(state.selectedGameId);
        }
      }
      await refreshSyncWidgets();
      await loadLogs();
      return true;
    } catch (err) {
      const reason = providerErrorLabel(err.message);
      el.settingsStatus.textContent = `${t("settings.save_failed", "Saving settings failed.")} (${reason})`;
      reportProgress(
        "wizard.console_failed",
        "Setup failed. Please check your configuration and try again.",
      );
      if (typeof progressReporter === "function") progressReporter(reason);
      if (isWindows && err.message === "library_folder_denied") {
        showLibraryElevation(payload.windows_game_drive_letter, progressReporter ? onWizardSave : onSaveSettings);
      }
      return false;
    }
  }

  // Windows refused the library folder: offer the one step that needs administrator rights.
  let libraryElevation = null;

  function showLibraryElevation(drive, retry) {
    libraryElevation = retry ? { drive, retry } : null;
    for (const id of ["wizard-library-elevate", "settings-library-elevate"]) {
      const button = document.getElementById(id);
      if (!button) continue;
      button.hidden = !retry;
      button.textContent = t("ui.library_folder_elevate", "Create with administrator rights");
    }
  }

  async function createLibraryFolderElevated() {
    if (!libraryElevation) return;
    const { drive, retry } = libraryElevation;
    try {
      await apiPost("/platform/library-folder", { drive });
    } catch (error) {
      const reason = providerErrorLabel(error.message);
      el.settingsStatus.textContent = reason;
      if (retry === onWizardSave) appendWizardConsoleLine(reason);
      return;
    }
    await retry();
  }

  async function onWizardSave() {
    if (!el.wizardNicknameInput || !el.wizardStorageInput) {
      return;
    }
    el.wizardSaveBtn.disabled = true;
    el.wizardSaveBtn.classList.add("is-loading");
    el.wizardSaveBtn.setAttribute("aria-busy", "true");
    setWizardConsoleLines([t("wizard.console_start", "Setup started...")]);
    try {
      el.nicknameInput.value = el.wizardNicknameInput.value.trim();
      el.storageInput.value = wizardStorageValue();
      const ok = await onSaveSettings(true, appendWizardConsoleLine);
      if (!ok) {
        updateWelcomeWizardState();
        return;
      }
      if (isInitialSetupComplete()) {
        el.welcomeWizard.hidden = true;
      } else {
        updateWelcomeWizardState();
      }
    } finally {
      el.wizardSaveBtn.disabled = false;
      el.wizardSaveBtn.classList.remove("is-loading");
      el.wizardSaveBtn.setAttribute("aria-busy", "false");
    }
  }

  function onWizardEnterSubmit(event) {
    if (event.key !== "Enter") {
      return;
    }
    if (el.welcomeWizard?.hidden || el.wizardSaveBtn?.disabled) {
      return;
    }
    event.preventDefault();
    onWizardSave();
  }

  const FOLDER_ERRORS = ["game_folder_not_writable", "game_folder_drive_missing"];

  function folderErrorText(reason, path) {
    const text = reason === "game_folder_drive_missing"
      ? t(
        "game.folder_drive_missing",
        "The drive for the folder {path} is not available. Connect it or choose another drive for the game library in the settings.",
      )
      : t(
        "game.folder_not_writable",
        "No write access to the folder {path}. Give your user write permission for it or choose another library folder.",
      );
    return text.replace("{path}", () => String(path || ""));
  }

  async function onSyncStart(_event, verb = "sync-start") {
    if (!state.selectedGameId) {
      return;
    }
    const extract =
      verb === "sync-start" &&
      !state.settings.sync_only_mode &&
      !isInstalled(state.selectedGame?.install_state);
    if (!await confirmDriveSpace({ download: true, extract })) {
      return;
    }
    let payload;
    try {
      payload = await apiGet(
        `/catalog/games/${encodeURIComponent(state.selectedGameId)}/${verb}`,
      );
    } catch (err) {
      payload = { result: { ok: false, message: String(err?.message || "error") } };
    }
    let message;
    if (!payload?.result?.ok) {
      const reason = String(payload?.result?.message || "");
      const detailKey = {
        lan_game_unavailable: "sync.lan_game_unavailable",
        download_only_save_failed: "sync.download_only_save_failed",
        sync_provider_stopped: "sync.provider_stopped",
      }[reason];
      message = detailKey
        ? t(detailKey, "Could not start item sync.")
        : t("sync.item_start_failed", "Could not start item sync.");
      if (FOLDER_ERRORS.includes(reason)) {
        message = folderErrorText(reason, payload.result.path);
      }
      // Show the backend reason on the game page; the settings status is not visible there.
      setLaunchConsoleLines(
        reason && !detailKey && !FOLDER_ERRORS.includes(reason)
          ? [message, t("sync.item_start_reason", "Reason: {reason}").replace("{reason}", reason)]
          : [message],
      );
    } else {
      message = t("sync.item_started", "Item sync started.");
      setLaunchConsoleLines([message]);
    }
    el.settingsStatus.textContent = message;
    await loadSelectedGameSyncStatus();
    renderDetailMeta();
    await refreshSyncWidgets();
    await loadLogs();
    await loadCatalog();
  }

  async function onDistributionPause() {
    if (!state.selectedGameId) {
      return;
    }
    const verb = state.selectedGameSync?.distribution_paused ? "resume" : "pause";
    const payload = await apiGet(
      `/catalog/games/${encodeURIComponent(state.selectedGameId)}/distribution-${verb}`,
    );
    if (!payload?.result?.ok) {
      el.settingsStatus.textContent = t(
        "sync.distribution_failed",
        "Could not change distribution for this game.",
      );
    }
    await loadSelectedGameSyncStatus();
    renderDetailMeta();
    await refreshSyncWidgets();
    await loadCatalog();
  }

  async function onSyncStop() {
    if (!state.selectedGameId) {
      return;
    }
    const payload = await apiGet(
      `/catalog/games/${encodeURIComponent(state.selectedGameId)}/sync-stop`,
    );
    if (!payload?.result?.ok) {
      el.settingsStatus.textContent = t(
        "sync.item_stop_failed",
        "Could not stop item sync.",
      );
    } else {
      el.settingsStatus.textContent = t(
        "sync.item_stopped",
        "Item sync stopped.",
      );
    }
    await loadSelectedGameSyncStatus();
    renderDetailMeta();
    await refreshSyncWidgets();
    await loadLogs();
    await loadCatalog();
  }

  async function onSyncRemoveData() {
    const gameId = state.selectedGameId;
    if (!gameId) return;
    const confirmed = await askConfirm(
      t("sync.remove_downloaded_data_confirm", "Remove this game's downloaded data? The installed game will remain."),
      { danger: true },
    );
    if (!confirmed) return;
    const failed = t("sync.remove_downloaded_data_failed", "Could not remove the downloaded data.");
    el.syncRemoveData.disabled = true;
    el.syncRemoveData.classList.add("is-loading");
    el.syncRemoveData.setAttribute("aria-busy", "true");
    showDetailActionStatus(gameId, t("sync.remove_downloaded_data_running", "Removing downloaded data…"));
    try {
      const payload = await apiGet(`/catalog/games/${encodeURIComponent(gameId)}/sync-remove`);
      if (payload?.result?.ok) forgetGameStatus(gameId, { installed: true });
      showDetailActionStatus(
        gameId,
        payload?.result?.ok
          ? t("sync.remove_downloaded_data_done", "Downloaded data removed. The installed game was kept.")
          : t(`status.error_${String(payload?.result?.message || "share_request_failed")}`, failed),
      );
      await loadSelectedGameSyncStatus();
      await refreshSyncWidgets();
      await loadCatalog();
    } catch {
      showDetailActionStatus(gameId, failed);
    } finally {
      el.syncRemoveData.classList.remove("is-loading");
      el.syncRemoveData.removeAttribute("aria-busy");
      updateDetailActionStates();
    }
  }

  async function onInstallAnyway() {
    const gameId = state.selectedGameId;
    if (!state.selectedGameId || !el.installAnywayBtn) {
      return;
    }
    const action =
      isInstalled(state.selectedGame?.install_state) &&
      Boolean(state.selectedGame?.needs_update)
        ? "update"
        : "install";
    if (!await confirmDriveSpace({ download: false, extract: true })) {
      return;
    }
    el.installAnywayBtn.disabled = true;
    el.installAnywayBtn.classList.add("is-loading");
    el.installAnywayBtn.setAttribute("aria-busy", "true");
    // The request only returns when unpacking is done: the tile switches over right away.
    state.listSyncStatus = {
      ...state.listSyncStatus,
      [gameId]: {
        ...state.listSyncStatus?.[gameId],
        install_state: "installing",
        sync_state: "installing",
        install_waiting: false,
        install_queue_position: null,
      },
    };
    renderGameList(catalogItemsForRender());
    try {
      const payload = await apiGet(
        `/catalog/games/${encodeURIComponent(state.selectedGameId)}/${action}`,
      );
      if (payload?.result?.ok) {
        showDetailActionStatus(gameId, t(
          "game.install_anyway_ok",
          "Manual extraction completed.",
        ));
      } else {
        const backendMessage = String(payload?.result?.message || "error");
        if (FOLDER_ERRORS.includes(backendMessage)) {
          const text = folderErrorText(backendMessage, payload.result.details?.path);
          showDetailActionStatus(gameId, text);
          setLaunchConsoleLines([text]);
        } else {
          showDetailActionStatus(gameId, `${t(
            "game.install_anyway_failed",
            "Manual extraction could not be completed.",
          )} (${t(`game.install_error_${backendMessage}`, backendMessage)})`);
        }
      }
      await loadSelectedGameSyncStatus();
      renderDetailMeta();
      await refreshSyncWidgets();
      await loadLogs();
      await loadCatalog();
    } catch (err) {
      const backendMessage = String(err?.message || "error");
      showDetailActionStatus(gameId, `${t(
        "game.install_anyway_failed",
        "Manual extraction could not be completed.",
      )} (${t(`game.install_error_${backendMessage}`, backendMessage)})`);
    } finally {
      el.installAnywayBtn.classList.remove("is-loading");
      el.installAnywayBtn.setAttribute("aria-busy", "false");
      updateDetailActionStates();
    }
  }

  async function onProviderServiceAction(providerType, action, sourceButton) {
    if (!sourceButton) {
      return;
    }
    const provider = providerInterfaceForType(providerType);
    sourceButton.disabled = true;
    sourceButton.classList.add("is-loading");
    sourceButton.setAttribute("aria-busy", "true");
    try {
      const payload = await apiGet(
        `/sync/providers/${encodeURIComponent(provider.provider_type)}/${encodeURIComponent(action)}`,
      );
      const sync = payload?.sync || {};
      const providerLabel =
        provider.title || provider.provider_type || t("status.provider_name", "Provider");
      if (sync.state === "blocked") {
        el.settingsStatus.textContent = t(
          "settings.first_run_path_required",
          "First run: save library path in settings before starting sync.",
        );
      } else if (action === "stop" && !sync.running) {
        el.settingsStatus.textContent = `${providerLabel} ${t(
          "status.service_stop_ok",
          "stopped.",
        )}`;
      } else if (action !== "stop" && sync.running) {
        el.settingsStatus.textContent = `${providerLabel} ${t(
          action === "restart"
            ? "status.service_restart_ok"
            : "status.service_start_ok",
          action === "restart" ? "restarted." : "started.",
        )}`;
      } else {
        const backendMessage = String(sync.last_error || sync.state || "error");
        el.settingsStatus.textContent = `${providerLabel} ${t(
          "status.service_action_failed",
          "action failed.",
        )} (${t(`sync.provider_${backendMessage}`, backendMessage)})`;
      }
      await refreshSyncWidgets();
      await loadLogs();
      if (state.selectedGameId) {
        await loadSelectedGameSyncStatus();
      }
    } catch (err) {
      const backendMessage = String(err?.message || "error");
      const providerLabel =
        provider.title || provider.provider_type || t("status.provider_name", "Provider");
      el.settingsStatus.textContent = `${providerLabel} ${t(
        "status.service_action_failed",
        "action failed.",
      )} (${backendMessage})`;
    } finally {
      sourceButton.classList.remove("is-loading");
      sourceButton.setAttribute("aria-busy", "false");
      sourceButton.disabled = providerActionDisabled(
        providerInterfaceForType(providerType),
        action,
      );
    }
  }

  async function onOpenLibrary() {
    try {
      const payload = await apiGet("/platform/open-folder?path=library");
      if (!payload.action.ok) {
        showNotice(t("ui.open_folder_failed", "Could not open folder."));
      }
    } catch (_err) {
      showNotice(t("ui.open_folder_failed", "Could not open folder."));
    }
  }

  async function onOpenGameFolder() {
    if (!state.selectedGameId) {
      return;
    }
    const library = state.settings.effective_library_path || "";
    const path = `${library}/${state.selectedGameId}`;
    try {
      const payload = await apiGet(
        `/platform/open-folder?path=${encodeURIComponent(path)}`,
      );
      if (!payload.action.ok) {
        showNotice(t("ui.open_folder_failed", "Could not open folder."));
      }
    } catch (_err) {
      showNotice(t("ui.open_folder_failed", "Could not open folder."));
    }
  }

  function onOpenLocalDocs() {
    const target = String(state.settings.local_docs_file_url || "").trim();
    const localPath = String(state.settings.local_docs_file_path || "").trim();
    if (!target && !localPath) {
      showNotice(
        t(
          "ui.local_docs_unavailable",
          "Local documentation is not available on this installation.",
        ),
      );
      return;
    }
    let openedDirectly = false;
    if (target) {
      try {
        const popup = window.open(target, "_blank", "noopener,noreferrer");
        openedDirectly = Boolean(popup);
      } catch (_err) {}
    }
    if (openedDirectly || !localPath) {
      return;
    }
    apiGet(`/platform/open-folder?path=${encodeURIComponent(localPath)}`)
      .then((payload) => {
        if (!payload?.action?.ok) {
          showNotice(
            t(
              "ui.local_docs_unavailable",
              "Local documentation is not available on this installation.",
            ),
          );
        }
      })
      .catch(() => {
        showNotice(
          t(
            "ui.local_docs_unavailable",
            "Local documentation is not available on this installation.",
          ),
        );
      });
  }

  async function onStartGame() {
    if (!state.selectedGameId) {
      return;
    }
    const gameTitle = state.selectedGame?.title || state.selectedGameId;
    setLaunchConsoleLines([
      t("game.console_starting", "starting the game {title} ...").replace(
        "{title}",
        gameTitle,
      ),
      t("game.console_wait_window", "opening interactive launcher window ..."),
    ]);
    el.startGameBtn.disabled = true;
    el.startGameBtn.classList.add("is-loading");
    el.startGameBtn.setAttribute("aria-busy", "true");
    try {
      const payload = await apiGet(
        `/catalog/games/${encodeURIComponent(state.selectedGameId)}/start?locale=${encodeURIComponent(state.locale)}`,
      );
      const ok = Boolean(payload?.result?.ok);
      const launchDetails = payload?.result?.details || {};
      const lines = [];
      lines.push(
        ok
          ? t("game.console_started", "game launch command sent.")
          : t("game.console_failed", "game launch failed."),
      );
      const launchMethod = String(launchDetails.launch_method || "");
      const launchCall = String(launchDetails.launch_command_display || "");
      if (launchMethod) {
        lines.push(
          `${t("game.console_launch_method", "launch method")}: ${launchMethodLabel(launchMethod)}`,
        );
      }
      if (launchCall) {
        lines.push(
          `${t("game.console_execution_call", "execution call")}: ${launchCall}`,
        );
      } else {
        const binaryPath = String(launchDetails.script || "");
        if (binaryPath) {
          lines.push(
            `${t("game.console_call_binary", "call binary")}: ${binaryPath}`,
          );
        }
      }
      setLaunchConsoleLines(lines);
      const backendMessage = String(payload?.result?.message || "error");
      el.settingsStatus.textContent = ok
        ? t("game.start_ok", "Game started.")
        : `${t("game.start_failed", "Game could not be started.")} (${t(`game.error_${backendMessage}`, backendMessage)})`;
      await loadLogs();
    } catch (_err) {
      setLaunchConsoleLines([t("game.console_failed", "game launch failed.")]);
      el.settingsStatus.textContent = t(
        "game.start_failed",
        "Game could not be started.",
      );
    } finally {
      el.startGameBtn.classList.remove("is-loading");
      el.startGameBtn.setAttribute("aria-busy", "false");
      updateDetailActionStates();
    }
  }

  async function onStartServer() {
    if (!state.selectedGameId) {
      return;
    }
    const gameTitle = state.selectedGame?.title || state.selectedGameId;
    setLaunchConsoleLines([
      t(
        "game.console_starting_server",
        "starting the server for {title} ...",
      ).replace("{title}", gameTitle),
      t("game.console_wait_window", "opening interactive launcher window ..."),
    ]);
    el.startServerBtn.disabled = true;
    el.startServerBtn.classList.add("is-loading");
    el.startServerBtn.setAttribute("aria-busy", "true");
    try {
      const payload = await apiGet(
        `/catalog/games/${encodeURIComponent(state.selectedGameId)}/start-server?locale=${encodeURIComponent(state.locale)}`,
      );
      const ok = Boolean(payload?.result?.ok);
      const launchDetails = payload?.result?.details || {};
      const lines = [];
      lines.push(
        ok
          ? t("game.console_started", "game launch command sent.")
          : t("game.console_failed", "game launch failed."),
      );
      const launchMethod = String(launchDetails.launch_method || "");
      const launchCall = String(launchDetails.launch_command_display || "");
      if (launchMethod) {
        lines.push(
          `${t("game.console_launch_method", "launch method")}: ${launchMethodLabel(launchMethod)}`,
        );
      }
      if (launchCall) {
        lines.push(
          `${t("game.console_execution_call", "execution call")}: ${launchCall}`,
        );
      } else {
        const binaryPath = String(launchDetails.script || "");
        if (binaryPath) {
          lines.push(
            `${t("game.console_call_binary", "call binary")}: ${binaryPath}`,
          );
        }
      }
      setLaunchConsoleLines(lines);
      const backendMessage = String(payload?.result?.message || "error");
      el.settingsStatus.textContent = ok
        ? t("game.server_start_ok", "Server started.")
        : `${t("game.server_start_failed", "Server could not be started.")} (${t(`game.error_${backendMessage}`, backendMessage)})`;
      await loadLogs();
    } catch (_err) {
      setLaunchConsoleLines([t("game.console_failed", "game launch failed.")]);
      el.settingsStatus.textContent = t(
        "game.server_start_failed",
        "Server could not be started.",
      );
    } finally {
      el.startServerBtn.classList.remove("is-loading");
      el.startServerBtn.setAttribute("aria-busy", "false");
      updateDetailActionStates();
    }
  }

  async function onDeleteGame() {
    if (!state.selectedGameId || !state.selectedGame) {
      return;
    }
    const gameId = state.selectedGameId;
    const gameTitle = String(state.selectedGame.title || state.selectedGameId);
    const isLocalGame = selectedGameProviderType() === "local";
    const confirmed = await askConfirm(
      t(
        isLocalGame ? "game.delete_local_confirm" : "game.delete_confirm",
        "Do you really want to delete {title}?",
      ).replace("{title}", gameTitle),
      { danger: true },
    );
    if (!confirmed) {
      return;
    }
    setLaunchConsoleLines([
      t(
        isLocalGame
          ? "game.delete_local_console_start"
          : "game.delete_console_start",
        "deleting game {title} ...",
      ).replace("{title}", gameTitle),
      ...(
        isLocalGame
          ? []
          : [t("game.delete_console_sync", "removing folder from sync ...")]
      ),
      t(
        isLocalGame
          ? "game.delete_local_console_database"
          : "game.delete_console_disk",
        isLocalGame
          ? "deleting local database entry ..."
          : "deleting game data from disk ...",
      ),
    ]);
    showDetailActionStatus(gameId, t("game.delete_running", "Deleting game…"));
    try {
      const payload = await apiGet(
        `/catalog/games/${encodeURIComponent(gameId)}/delete`,
      );
      const ok = Boolean(payload?.result?.ok);
      if (ok) {
        forgetGameStatus(gameId);
        const details = payload?.result?.details || {};
        const folder = String(details.folder || "");
        const syncDetail = String(details.sync_detail || "ok");
        const lines = [
          ...(
            isLocalGame
              ? []
              : [
                  t(
                    "game.delete_console_sync_result",
                    "sync remove result: {result}",
                  ).replace("{result}", syncDetail),
                ]
          ),
        ];
        if (folder && !isLocalGame) {
          lines.push(
            t(
              "game.delete_console_disk_result",
              "deleted folder: {path}",
            ).replace("{path}", folder),
          );
        }
        lines.push(t("game.delete_console_done", "delete completed."));
        setLaunchConsoleLines(lines);
        el.settingsStatus.textContent = t(
          isLocalGame ? "game.delete_local_ok" : "game.delete_ok",
          "Game deleted from sync and disk.",
        );
        showDetailActionStatus(gameId, el.settingsStatus.textContent);
      } else {
        const message = String(payload?.result?.message || "error");
        setLaunchConsoleLines([
          t("game.delete_console_failed", "delete failed: {reason}").replace(
            "{reason}",
            message,
          ),
        ]);
        el.settingsStatus.textContent = `${t(
          "game.delete_failed_with_title",
          "Game {title} could not be deleted.",
        ).replace("{title}", gameTitle)} (${t(`status.error_${message}`, message)})`;
        showDetailActionStatus(gameId, el.settingsStatus.textContent);
      }
      await loadCatalog();
      await loadGameDetail(state.selectedGameId);
      await refreshSyncWidgets();
      await loadLogs();
    } catch (_err) {
      setLaunchConsoleLines([
        t("game.delete_console_failed", "delete failed: {reason}").replace(
          "{reason}",
          "request_error",
        ),
      ]);
      el.settingsStatus.textContent = t(
        isLocalGame ? "game.delete_local_failed_with_title" : "game.delete_failed_with_title",
        "Game {title} could not be deleted.",
      ).replace("{title}", gameTitle);
      showDetailActionStatus(gameId, el.settingsStatus.textContent);
    }
  }

  function onEditLocalGame() {
    if (selectedGameProviderType() !== "local" || !state.selectedGame) {
      return;
    }
    openLocalGameModal(state.selectedGame);
  }

  async function onInstallPrerequisitesBundle() {
    try {
      const payload = await apiGet("/platform/install-prerequisites");
      const ok = Boolean(payload?.result?.ok);
      if (ok) {
        el.settingsStatus.textContent = t(
          "settings.install_prereq_ok",
          "Pre-requirements installer started.",
        );
        return;
      }
      el.settingsStatus.textContent = `${t(
        "settings.install_prereq_failed",
        "Could not start pre-requirements installer.",
      )} (${payload?.result?.message || "error"})`;
    } catch (_err) {
      el.settingsStatus.textContent = t(
        "settings.install_prereq_failed",
        "Could not start pre-requirements installer.",
      );
    }
  }

  async function onInstallWineCommonDependencies() {
    if (!el.installWineCommonDepsBtn) {
      return;
    }
    el.installWineCommonDepsBtn.disabled = true;
    el.installWineCommonDepsBtn.classList.add("is-loading");
    el.installWineCommonDepsBtn.setAttribute("aria-busy", "true");
    try {
      const payload = await apiGet("/platform/install-wine-common-deps");
      const ok = Boolean(payload?.result?.ok);
      if (ok) {
        el.settingsStatus.textContent = t(
          "settings.install_wine_common_deps_ok",
          "Common Wine dependencies installation started.",
        );
        return;
      }
      const backendMessage = String(payload?.result?.message || "error");
      el.settingsStatus.textContent = `${t(
        "settings.install_wine_common_deps_failed",
        "Could not start common Wine dependencies installation.",
      )} (${t(`settings.install_wine_common_deps_error_${backendMessage}`, backendMessage)})`;
    } catch (err) {
      const backendMessage = String(err?.message || "error");
      el.settingsStatus.textContent = `${t(
        "settings.install_wine_common_deps_failed",
        "Could not start common Wine dependencies installation.",
      )} (${t(`settings.install_wine_common_deps_error_${backendMessage}`, backendMessage)})`;
    } finally {
      el.installWineCommonDepsBtn.classList.remove("is-loading");
      el.installWineCommonDepsBtn.setAttribute("aria-busy", "false");
      updateInstallPrereqButtonState();
    }
  }

  async function onInstallGameProtonCommonDependencies() {
    if (!state.selectedGameId || !el.installProtonCommonDepsBtn) {
      return;
    }
    el.installProtonCommonDepsBtn.disabled = true;
    el.installProtonCommonDepsBtn.classList.add("is-loading");
    el.installProtonCommonDepsBtn.setAttribute("aria-busy", "true");
    try {
      const payload = await apiPost(
        `/catalog/games/${encodeURIComponent(state.selectedGameId)}/prefix-wine-dependencies`,
        {
          action: "install",
          packages: currentDefaultWinetricksPackages(),
        },
      );
      const ok = Boolean(payload?.result?.ok);
      if (ok) {
        el.settingsStatus.textContent = t(
          "game.install_prefix_common_deps_ok",
          "Common prefix dependencies installation started.",
        );
        return;
      }
      const backendMessage = String(payload?.result?.message || "error");
      el.settingsStatus.textContent = `${t(
        "game.install_prefix_common_deps_failed",
        "Could not start common prefix dependencies installation.",
      )} (${t(`game.install_prefix_common_deps_error_${backendMessage}`, backendMessage)})`;
    } catch (err) {
      const backendMessage = String(err?.message || "error");
      el.settingsStatus.textContent = `${t(
        "game.install_prefix_common_deps_failed",
        "Could not start common prefix dependencies installation.",
      )} (${t(`game.install_prefix_common_deps_error_${backendMessage}`, backendMessage)})`;
    } finally {
      el.installProtonCommonDepsBtn.classList.remove("is-loading");
      el.installProtonCommonDepsBtn.setAttribute("aria-busy", "false");
      updateDetailActionStates();
    }
  }

  async function onInstallSelectedGameWinetricksPackages() {
    if (
      !state.selectedGameId ||
      !el.detailWinetricksInstallBtn ||
      state.selectedGameWinetricksPackages.length === 0
    ) {
      return;
    }
    el.detailWinetricksInstallBtn.disabled = true;
    el.detailWinetricksInstallBtn.classList.add("is-loading");
    el.detailWinetricksInstallBtn.setAttribute("aria-busy", "true");
    try {
      const payload = await apiPost(
        `/catalog/games/${encodeURIComponent(state.selectedGameId)}/prefix-wine-dependencies`,
        {
          action: "install",
          packages: state.selectedGameWinetricksPackages,
        },
      );
      if (payload?.result?.ok) {
        el.settingsStatus.textContent = t(
          "game.winetricks_install_selected_ok",
          "Selected prefix dependencies installation started.",
        );
        return;
      }
      const backendMessage = String(payload?.result?.message || "error");
      el.settingsStatus.textContent = `${t(
        "game.winetricks_install_selected_failed",
        "Could not start selected prefix dependencies installation.",
      )} (${t(`game.install_prefix_common_deps_error_${backendMessage}`, backendMessage)})`;
    } catch (err) {
      const backendMessage = String(err?.message || "error");
      el.settingsStatus.textContent = `${t(
        "game.winetricks_install_selected_failed",
        "Could not start selected prefix dependencies installation.",
      )} (${t(`game.install_prefix_common_deps_error_${backendMessage}`, backendMessage)})`;
    } finally {
      el.detailWinetricksInstallBtn.classList.remove("is-loading");
      el.detailWinetricksInstallBtn.setAttribute("aria-busy", "false");
      updateDetailActionStates();
    }
  }

  async function onOpenSelectedGamePrefixUninstaller() {
    if (!state.selectedGameId || !el.detailWinetricksRemoveBtn) {
      return;
    }
    el.detailWinetricksRemoveBtn.disabled = true;
    el.detailWinetricksRemoveBtn.classList.add("is-loading");
    el.detailWinetricksRemoveBtn.setAttribute("aria-busy", "true");
    try {
      const payload = await apiPost(
        `/catalog/games/${encodeURIComponent(state.selectedGameId)}/prefix-wine-dependencies`,
        {
          action: "remove",
          packages:
            state.selectedGameWinetricksPackages.length > 0
              ? state.selectedGameWinetricksPackages
              : currentDefaultWinetricksPackages(),
        },
      );
      if (payload?.result?.ok) {
        el.settingsStatus.textContent = t(
          "game.winetricks_open_uninstaller_ok",
          "Prefix uninstaller started.",
        );
        return;
      }
      const backendMessage = String(payload?.result?.message || "error");
      el.settingsStatus.textContent = `${t(
        "game.winetricks_open_uninstaller_failed",
        "Could not start the prefix uninstaller.",
      )} (${t(`game.install_prefix_common_deps_error_${backendMessage}`, backendMessage)})`;
    } catch (err) {
      const backendMessage = String(err?.message || "error");
      el.settingsStatus.textContent = `${t(
        "game.winetricks_open_uninstaller_failed",
        "Could not start the prefix uninstaller.",
      )} (${t(`game.install_prefix_common_deps_error_${backendMessage}`, backendMessage)})`;
    } finally {
      el.detailWinetricksRemoveBtn.classList.remove("is-loading");
      el.detailWinetricksRemoveBtn.setAttribute("aria-busy", "false");
      updateDetailActionStates();
    }
  }

  async function onSaveSelectedGameWinetricksMetadata() {
    if (!state.selectedGameId || !el.detailWinetricksSaveBtn) {
      return;
    }
    el.detailWinetricksSaveBtn.disabled = true;
    el.detailWinetricksSaveBtn.classList.add("is-loading");
    el.detailWinetricksSaveBtn.setAttribute("aria-busy", "true");
    try {
      const payload = await apiPost(
        `/catalog/games/${encodeURIComponent(state.selectedGameId)}/metadata`,
        {
          packages: state.selectedGameWinetricksPackages,
        },
      );
      if (payload?.result?.ok) {
        el.settingsStatus.textContent = t(
          "game.winetricks_save_metadata_ok",
          "Current dependency config saved.",
        );
        await loadGameDetail(state.selectedGameId);
        return;
      }
      const backendMessage = String(payload?.result?.message || "error");
      el.settingsStatus.textContent = `${t(
        "game.winetricks_save_metadata_failed",
        "Could not save current dependency config.",
      )} (${t(`game.save_game_metadata_error_${backendMessage}`, backendMessage)})`;
    } catch (err) {
      const backendMessage = String(err?.message || "error");
      el.settingsStatus.textContent = `${t(
        "game.winetricks_save_metadata_failed",
        "Could not save current dependency config.",
      )} (${t(`game.save_game_metadata_error_${backendMessage}`, backendMessage)})`;
    } finally {
      el.detailWinetricksSaveBtn.classList.remove("is-loading");
      el.detailWinetricksSaveBtn.setAttribute("aria-busy", "false");
      updateDetailActionStates();
    }
  }

  async function onManualUpdateRollback() {
    if (!el.updateRollbackBtn) {
      return;
    }
    el.updateRollbackBtn.disabled = true;
    el.updateRollbackBtn.classList.add("is-loading");
    el.updateRollbackBtn.setAttribute("aria-busy", "true");
    try {
      const payload = await apiGet("/app/update/rollback");
      if (payload?.result?.ok) {
        el.settingsStatus.textContent = t(
          "settings.update_rollback_ok",
          "Rollback applied.",
        );
      } else {
        const backendMessage = String(payload?.result?.message || "error");
        el.settingsStatus.textContent = `${t(
          "settings.update_rollback_failed",
          "Rollback could not be applied.",
        )} (${t(`settings.update_rollback_error_${backendMessage}`, backendMessage)})`;
      }
    } catch (err) {
      const backendMessage = String(err.message || "error");
      el.settingsStatus.textContent = `${t(
        "settings.update_rollback_failed",
        "Rollback could not be applied.",
      )} (${t(`settings.update_rollback_error_${backendMessage}`, backendMessage)})`;
    } finally {
      el.updateRollbackBtn.classList.remove("is-loading");
      el.updateRollbackBtn.setAttribute("aria-busy", "false");
      el.updateRollbackBtn.disabled = false;
    }
  }

  // Both providers share the handler: LAN mode keeps the provider off the internet
  // (firewall rules; LLNG Share also stops using public relays and discovery).
  async function onSetResilioNetworkMode(mode, sourceButton, provider = "resilio") {
    if (!sourceButton) {
      return;
    }
    const share = provider === "iroh";
    const prefix = share ? "settings.share_mode" : "settings.sync_mode";
    const name = share ? "LLNG Share" : "Resilio";
    sourceButton.disabled = true;
    sourceButton.classList.add("is-loading");
    sourceButton.setAttribute("aria-busy", "true");
    try {
      const payload = await apiPost(
        share ? "/platform/iroh-network-mode" : "/platform/resilio-network-mode",
        { mode },
      );
      if (payload?.result?.ok) {
        el.settingsStatus.textContent =
          mode === "lan"
            ? t(`${prefix}_lan_ok`, `${name} LAN mode has been enabled.`)
            : t(`${prefix}_internet_ok`, `${name} Internet mode has been enabled.`);
      } else {
        const backendMessage = String(payload?.result?.message || "error");
        el.settingsStatus.textContent = `${t(`${prefix}_apply_failed`, `Could not apply ${name} network mode.`)} (${t(`settings.sync_mode_error_${backendMessage}`, backendMessage)})`;
      }
    } catch (err) {
      const backendMessage = String(err.message || "error");
      el.settingsStatus.textContent = `${t(`${prefix}_apply_failed`, `Could not apply ${name} network mode.`)} (${t(`settings.sync_mode_error_${backendMessage}`, backendMessage)})`;
    } finally {
      sourceButton.classList.remove("is-loading");
      sourceButton.setAttribute("aria-busy", "false");
      updateNetworkModeButtonState();
    }
  }

  async function onSetLocalNetworkPrivate() {
    if (!el.setNetworkPrivateBtn) {
      return;
    }
    el.setNetworkPrivateBtn.disabled = true;
    el.setNetworkPrivateBtn.classList.add("is-loading");
    el.setNetworkPrivateBtn.setAttribute("aria-busy", "true");
    try {
      const payload = await apiPost("/platform/set-local-network-private", {});
      if (payload?.result?.ok) {
        el.settingsStatus.textContent = t(
          "settings.network_private_ok",
          "Tried to switch connected public networks to private mode.",
        );
      } else {
        const backendMessage = String(payload?.result?.message || "error");
        el.settingsStatus.textContent = `${t(
          "settings.network_private_failed",
          "Could not switch local network profile.",
        )} (${t(`settings.network_private_error_${backendMessage}`, backendMessage)})`;
      }
    } catch (err) {
      const backendMessage = String(err.message || "error");
      el.settingsStatus.textContent = `${t(
        "settings.network_private_failed",
        "Could not switch local network profile.",
      )} (${t(`settings.network_private_error_${backendMessage}`, backendMessage)})`;
    } finally {
      el.setNetworkPrivateBtn.classList.remove("is-loading");
      el.setNetworkPrivateBtn.setAttribute("aria-busy", "false");
      updateNetworkModeButtonState();
    }
  }

  function openStatusTab(providerType = state.activeStatusProvider) {
    setActiveStatusProvider(providerType);
    setActiveTab("providers");
  }

  function attemptWindowClose() {
    try {
      window.close();
    } catch (_err) {}
    try {
      self.close();
    } catch (_err) {}
  }

  async function startShutdownUpdateAction(sessionId, action = "start") {
    // Only the update hint restarts the launcher after the update; "Stop app" ends it.
    const restart = state.shutdownRestartAfterUpdate ? "&restart=1" : "";
    const payload = await apiGet(
      `/app/shutdown/apply?session_id=${encodeURIComponent(sessionId)}&action=${encodeURIComponent(action)}${restart}`,
    );
    const shutdown = payload?.shutdown || {};
    setShutdownUpdateRecoveryButtonsVisible(false);
    state.shutdownUpdateRecoveryRequired = false;
    return shutdown;
  }

  async function onStopApp(restartAfterUpdate = false) {
    state.shutdownRestartAfterUpdate = restartAfterUpdate === true;
    state.shutdownSignalSent = true;
    el.stopAppBtn.disabled = true;
    el.stopAppBtn.textContent = t("app.stopping", "Stopping...");
    el.settingsStatus.textContent = t("app.stopping", "Stopping...");
    try {
      stopShutdownUpdatePolling();
      stopShutdownUpdateAutoClose();
      const preparePayload = await apiGet("/app/shutdown/prepare");
      const shutdown = preparePayload?.shutdown || {};
      const sessionId = String(shutdown?.session_id || "").trim();
      const willApplyUpdate = Boolean(shutdown?.will_apply_update);
      const initialLines = Array.isArray(shutdown?.console_lines)
        ? shutdown.console_lines
        : [];

      if (!willApplyUpdate || !sessionId) {
        setShutdownUpdateModalVisible(false);
        attemptWindowClose();
        window.setTimeout(() => {
          attemptWindowClose();
        }, 120);
        return;
      }

      state.shutdownUpdateSessionId = sessionId;
      state.shutdownUpdateRecoveryRequired = Boolean(
        shutdown?.recovery_required,
      );
      setShutdownUpdateConfirmVisible(false);
      setShutdownUpdateRecoveryButtonsVisible(false);
      setShutdownUpdateConsoleLines(
        initialLines.length
          ? initialLines
          : [t("app.shutdown_update_checking", "Checking update...")],
      );
      setShutdownUpdateStatusText(shutdown);
      setShutdownUpdateModalVisible(true);
      if (state.shutdownUpdateRecoveryRequired) {
        if (el.shutdownUpdateText) {
          el.shutdownUpdateText.textContent = t(
            "app.shutdown_update_recovery_required",
            "An interrupted update was detected. Resume or abort recovery.",
          );
        }
        setShutdownUpdateRecoveryButtonsVisible(true);
      } else {
        const applyState = await startShutdownUpdateAction(sessionId, "start");
        const autoCloseSeconds = Number(
          applyState?.frontend_auto_close_seconds || 0,
        );
        if (
          Boolean(applyState?.detached_handoff_pending) &&
          autoCloseSeconds > 0
        ) {
          setShutdownUpdateConsoleLines([
            ...state.shutdownUpdateLines,
            t(
              "app.shutdown_update_handoff_log",
              "detached updater launched; stopping app for Windows file swap",
            ),
          ]);
          setShutdownUpdateStatusText({
            ...applyState,
            phase: "handoff",
          });
          startShutdownUpdateAutoClose(autoCloseSeconds);
          return;
        }
      }
      state.shutdownUpdatePollTimer = window.setInterval(async () => {
        try {
          const statusPayload = await apiGet(
            `/app/shutdown/status?session_id=${encodeURIComponent(state.shutdownUpdateSessionId)}`,
          );
          const status = statusPayload?.shutdown || {};
          const phase = String(status?.phase || "").toLowerCase();
          const lines = Array.isArray(status?.console_lines)
            ? status.console_lines
            : [];
          setShutdownUpdateConsoleLines(lines);
          setShutdownUpdateStatusText(status);
          const recoveryRequired = Boolean(status?.recovery_required);
          const autoCloseSeconds = Number(
            status?.frontend_auto_close_seconds || 0,
          );
          if (
            Boolean(status?.detached_handoff_pending) &&
            autoCloseSeconds > 0
          ) {
            startShutdownUpdateAutoClose(autoCloseSeconds);
            return;
          }
          if (recoveryRequired && !state.shutdownUpdateRecoveryRequired) {
            state.shutdownUpdateRecoveryRequired = true;
            setShutdownUpdateRecoveryButtonsVisible(true);
            if (el.shutdownUpdateText) {
              el.shutdownUpdateText.textContent = t(
                "app.shutdown_update_recovery_required",
                "An interrupted update was detected. Resume or abort recovery.",
              );
            }
          }
          if (
            phase === "done" ||
            phase === "failed" ||
            phase === "no_update" ||
            phase === "aborted"
          ) {
            stopShutdownUpdatePolling();
            state.shutdownUpdateRecoveryRequired = false;
            if (el.shutdownUpdateText) {
              el.shutdownUpdateText.textContent = t(
                "app.shutdown_update_waiting_confirm",
                "Update step finished. Confirm to close the app.",
              );
            }
            setShutdownUpdateRecoveryButtonsVisible(false);
            setShutdownUpdateConfirmVisible(true);
          }
        } catch (_pollErr) {
          // Ignore transient read errors while backend is stopping.
        }
      }, 700);
    } catch (_err) {
      // Fallback: keep previous immediate shutdown behavior if prep flow fails.
      try {
        await fetch("/app/shutdown", {
          method: "GET",
          cache: "no-store",
          keepalive: true,
        });
      } catch (_shutdownErr) {}
      closeFrontendWindow();
    }
  }

  async function onShutdownUpdateResume() {
    const sessionId = String(state.shutdownUpdateSessionId || "").trim();
    if (!sessionId) {
      return;
    }
    try {
      const applyState = await startShutdownUpdateAction(sessionId, "resume");
      if (el.shutdownUpdateText) {
        el.shutdownUpdateText.textContent = t(
          "app.shutdown_update_text",
          "Applying a newer launcher version before shutdown.",
        );
      }
      const autoCloseSeconds = Number(
        applyState?.frontend_auto_close_seconds || 0,
      );
      if (
        Boolean(applyState?.detached_handoff_pending) &&
        autoCloseSeconds > 0
      ) {
        setShutdownUpdateStatusText({
          ...applyState,
          phase: "handoff",
        });
        setShutdownUpdateConsoleLines([
          ...state.shutdownUpdateLines,
          t(
            "app.shutdown_update_handoff_log",
            "detached updater launched; stopping app for Windows file swap",
          ),
        ]);
        startShutdownUpdateAutoClose(autoCloseSeconds);
      }
    } catch (_err) {
      // Keep modal open and continue polling existing status.
    }
  }

  async function onShutdownUpdateAbort() {
    const sessionId = String(state.shutdownUpdateSessionId || "").trim();
    if (!sessionId) {
      return;
    }
    try {
      await startShutdownUpdateAction(sessionId, "abort");
      if (el.shutdownUpdateText) {
        el.shutdownUpdateText.textContent = t(
          "app.shutdown_update_waiting_confirm",
          "Update step finished. Confirm to close the app.",
        );
      }
    } catch (_err) {
      // Keep modal open and continue polling existing status.
    }
  }

  async function onShutdownUpdateConfirm() {
    state.shutdownSignalSent = true;
    const sessionId = String(state.shutdownUpdateSessionId || "").trim();
    if (el.shutdownUpdateConfirmBtn) {
      el.shutdownUpdateConfirmBtn.disabled = true;
      el.shutdownUpdateConfirmBtn.textContent = t(
        "app.shutdown_update_finalizing",
        "Closing...",
      );
    }
    try {
      if (sessionId) {
        await apiGet(
          `/app/shutdown/finalize?session_id=${encodeURIComponent(sessionId)}`,
        );
      } else {
        await apiGet("/app/shutdown");
      }
    } catch (_err) {
      try {
        await fetch("/app/shutdown", {
          method: "GET",
          cache: "no-store",
          keepalive: true,
        });
      } catch (_shutdownErr) {}
    }
    closeFrontendWindow();
  }

  function bindEvents() {
    bindHudShellEvents();
    // App-mode browsers may still expose browser shortcuts to the page. Block
    // the common fullscreen, source-view and DevTools shortcuts when delivered.
    document.addEventListener(
      "keydown",
      (event) => {
        const key = String(event.key || "").toLowerCase();
        const devToolsShortcut =
          event.key === "F12" ||
          (event.ctrlKey &&
            event.shiftKey &&
            ["i", "j", "c", "m"].includes(key)) ||
          (event.ctrlKey && key === "u");
        if (event.key === "F11" || devToolsShortcut) {
          event.preventDefault();
          event.stopImmediatePropagation();
        }
      },
      true,
    );

    // Best-effort app shutdown when the UI process/window is closed outside the
    // in-app stop button flow (browser window close, process exit, tab close).
    window.addEventListener("pagehide", () => {
      sendShutdownKeepaliveOnWindowClose();
    });
    window.addEventListener("beforeunload", () => {
      sendShutdownKeepaliveOnWindowClose();
    });
    document.addEventListener("contextmenu", (event) => {
      const target = event.target instanceof Element ? event.target : null;
      if (
        !target?.closest(
          "[data-context-menu-enabled=\"true\"], #catalog-context-menu",
        )
      ) {
        event.preventDefault();
      }
    });

    el.localeSelect.addEventListener("change", async (event) => {
      await loadLocale(event.target.value);
      await loadGenres();
      await loadCatalog();
      if (state.selectedGameId) {
        await loadGameDetail(state.selectedGameId);
      }
    });

    const markGeneralSettingsDirty = (event) => {
      const target = event.target;
      if (
        !(target instanceof Element) ||
        !target.matches("input, select, textarea")
      ) {
        return;
      }
      // Only fields saved by "Save Settings" mark it dirty; the other sections
      // (appearance, pairing, party admin, providers, LAN server) save themselves.
      if (target.closest("#settings-search, #settings-section-appearance, #lan-discovery-section, #lan-pair-server-section, #lan-server-settings-section, #game-lists-section, #party-admin-box, .extra-sync, #status-lan-games-section")) {
        return;
      }
      setSettingsDirty(true);
    };
    el.settingsBody?.addEventListener(
      "input",
      markGeneralSettingsDirty,
    );
    el.settingsBody?.addEventListener(
      "change",
      markGeneralSettingsDirty,
    );
    const markLanSettingsDirty = (event) => {
      if (event.target.closest("#beamer-settings")) {
        return; // saves itself
      } else if (event.target.closest("#lan-server-settings-section")) {
        el.lanServerSettingsSave?.classList.add("is-dirty");
      } else if (event.target.closest("#lan-server-assets-block") && event.target.type !== "search") {
        document.getElementById("lan-server-assets-save")?.classList.add("is-dirty");
      }
    };
    el.lanServerSettingsSection?.addEventListener("input", markLanSettingsDirty);
    el.lanServerSettingsSection?.addEventListener("change", markLanSettingsDirty);
    document.getElementById("beamer-settings")?.addEventListener("change", () => saveBeamerSettings());
    const assetsBlock = document.getElementById("lan-server-assets-block");
    assetsBlock?.addEventListener("change", markLanSettingsDirty);
    document.getElementById("lan-server-assets-search")?.addEventListener("input", filterLanServerAssets);
    document.getElementById("lan-server-assets-save")?.addEventListener("click", () => saveLanServerSettings());

    el.searchInput.addEventListener("input", async (event) => {
      state.query = event.target.value.trim();
      state.page = 1;
      await loadCatalog();
    });

    el.sortSelect.addEventListener("change", async (event) => {
      const [sort, order] = event.target.value.split(":");
      state.sort = sort;
      state.order = order;
      await loadCatalog();
    });

    el.installedSelect.addEventListener("change", async (event) => {
      state.installed = event.target.value;
      state.page = 1;
      await loadCatalog();
    });
    document.addEventListener("pointerdown", (event) => {
      if (!el.catalogContextMenu?.contains(event.target)) {
        hideCatalogContextMenu();
      }
    });
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape") {
        hideCatalogContextMenu();
      }
    });
    window.addEventListener("scroll", hideCatalogContextMenu, true);
    el.genreSelect.addEventListener("change", async (event) => {
      state.genreId = event.target.value || "all";
      state.page = 1;
      await loadCatalog();
    });

    el.rescanBtn.addEventListener("click", onRescan);
    document.getElementById("playing-filter-btn")?.addEventListener("click", () => {
      state.playingOnly = !state.playingOnly;
      updatePlayingGames();
      renderGameList(catalogItemsForRender());
    });
    el.installCheckBtn.addEventListener("click", onInstallCheck);
    el.syncRemoveAllBtn.addEventListener("click", onSyncRemoveAll);
    el.syncStart.addEventListener("click", onSyncStart);
    if (el.syncOnly) {
      el.syncOnly.addEventListener("click", (event) => onSyncStart(event, "download-start"));
    }
    el.syncStop.addEventListener("click", onSyncStop);
    el.distributionPause?.addEventListener("click", onDistributionPause);
    el.syncRemoveData?.addEventListener("click", onSyncRemoveData);
    el.openLibrary.addEventListener("click", onOpenLibrary);
    el.openGameFolder.addEventListener("click", onOpenGameFolder);
    if (el.installAnywayBtn) {
      el.installAnywayBtn.addEventListener("click", onInstallAnyway);
    }
    if (el.editLocalGameBtn) {
      el.editLocalGameBtn.addEventListener("click", onEditLocalGame);
    }
    if (el.detailLinuxRuntimeSelect) {
      el.detailLinuxRuntimeSelect.addEventListener(
        "change",
        onDetailLinuxRuntimeChange,
      );
    }
    if (el.detailLinuxLeaveTerminalOpenCheckbox) {
      el.detailLinuxLeaveTerminalOpenCheckbox.addEventListener(
        "change",
        onDetailLinuxLeaveTerminalOpenChange,
      );
    }
    el.startGameBtn.addEventListener("click", onStartGame);
    el.startServerBtn.addEventListener("click", onStartServer);
    el.deleteGameBtn.addEventListener("click", onDeleteGame);
    if (el.localGameCancelBtn) {
      el.localGameCancelBtn.addEventListener("click", closeLocalGameModal);
    }
    el.serverCoverDownloadBtn?.addEventListener("click", downloadServerCover);
    if (el.localGameSaveBtn) {
      el.localGameSaveBtn.addEventListener("click", onLocalGameSave);
    }
    if (el.localGameModal) {
      el.localGameModal.addEventListener("click", (event) => {
        if (event.target === el.localGameModal) {
          closeLocalGameModal();
        }
      });
    }
    if (el.installProtonCommonDepsBtn) {
      el.installProtonCommonDepsBtn.addEventListener(
        "click",
        onInstallGameProtonCommonDependencies,
      );
    }
    if (el.detailWinetricksSelectCommon) {
      el.detailWinetricksSelectCommon.addEventListener("click", () =>
        setSelectedGameWinetricksPackages(currentDefaultWinetricksPackages()),
      );
    }
    if (el.detailWinetricksSelectAll) {
      el.detailWinetricksSelectAll.addEventListener("click", () =>
        setSelectedGameWinetricksPackages(availableWinetricksPackageIds()),
      );
    }
    if (el.detailWinetricksSelectNone) {
      el.detailWinetricksSelectNone.addEventListener("click", () =>
        setSelectedGameWinetricksPackages([]),
      );
    }
    if (el.detailWinetricksSaveBtn) {
      el.detailWinetricksSaveBtn.addEventListener(
        "click",
        onSaveSelectedGameWinetricksMetadata,
      );
    }
    if (el.detailWinetricksInstallBtn) {
      el.detailWinetricksInstallBtn.addEventListener(
        "click",
        onInstallSelectedGameWinetricksPackages,
      );
    }
    if (el.detailWinetricksRemoveBtn) {
      el.detailWinetricksRemoveBtn.addEventListener(
        "click",
        onOpenSelectedGamePrefixUninstaller,
      );
    }
    if (el.linuxRuntimeSelect) {
      el.linuxRuntimeSelect.addEventListener("change", onLinuxRuntimeChange);
    }
    if (el.lanModeSelect) {
      el.lanModeSelect.addEventListener("change", () => {
        renderLanGameSharePanel();
        renderLanDiscoveryVisibility();
        if (currentLanMode() === "client") scanLanServers().catch(() => {});
        if (currentLanMode() === "server") {
          loadLanGameInventory({
            serverRolePreview: true,
            showLoading: true,
          }).catch(() => {});
        }
      });
    }
    el.lanDiscoveryScan?.addEventListener("click", () => scanLanServers());
    el.lanDiscoveryCancel?.addEventListener("click", cancelLanServerScan);
    el.lanPairBegin?.addEventListener("click", () => beginLanPairing());
    el.lanPairOpen?.addEventListener("change", () => onLanPairOpenToggle());
    el.lanPairRenew?.addEventListener("click", () => renewLanPairing());
    el.lanPairConnect?.addEventListener("click", () => connectLanServer());
    el.lanServerSettingsSave?.addEventListener("click", () => saveLanServerSettings());
    el.saveSettingsBtn.addEventListener("click", () => onSaveSettings(false));
    el.updateRollbackBtn.addEventListener("click", onManualUpdateRollback);
    el.installPrereqBtn.addEventListener("click", onInstallPrerequisitesBundle);
    if (el.installWineCommonDepsBtn) {
      el.installWineCommonDepsBtn.addEventListener(
        "click",
        onInstallWineCommonDependencies,
      );
    }
    el.syncModeLanBtn.addEventListener("click", () =>
      onSetResilioNetworkMode("lan", el.syncModeLanBtn),
    );
    el.shareModeLanBtn.addEventListener("click", () =>
      onSetResilioNetworkMode("lan", el.shareModeLanBtn, "iroh"),
    );
    el.shareModeInternetBtn.addEventListener("click", () =>
      onSetResilioNetworkMode("internet", el.shareModeInternetBtn, "iroh"),
    );
    el.syncModeInternetBtn.addEventListener("click", () =>
      onSetResilioNetworkMode("internet", el.syncModeInternetBtn),
    );
    el.setNetworkPrivateBtn.addEventListener("click", onSetLocalNetworkPrivate);
    if (el.statusLanGamesRefreshBtn) {
      el.statusLanGamesRefreshBtn.addEventListener("click", () =>
        loadLanGameInventory(),
      );
    }
    el.extraSyncAddBtn.addEventListener("click", () =>
      openExtraSyncModal(null),
    );
    el.extraSyncImportBtn.addEventListener("click", () =>
      el.extraSyncImportFile.click(),
    );
    el.extraSyncImportFile.addEventListener("change", onExtraSyncBootstrapImport);
    el.extraSyncCancelBtn.addEventListener("click", closeExtraSyncModal);
    el.extraSyncSaveBtn.addEventListener("click", onExtraSyncSave);
    el.extraSyncModal.addEventListener("click", (event) => {
      if (event.target === el.extraSyncModal) {
        closeExtraSyncModal();
      }
    });
    el.wizardSaveBtn.addEventListener("click", onWizardSave);
    for (const id of ["wizard-library-elevate", "settings-library-elevate"]) {
      document.getElementById(id)?.addEventListener("click", createLibraryFolderElevated);
    }
    el.wizardNicknameInput.addEventListener("keydown", onWizardEnterSubmit);
    el.wizardStorageInput.addEventListener("keydown", onWizardEnterSubmit);
    el.wizardStorageSelect.addEventListener("keydown", onWizardEnterSubmit);
    if (el.tabHomeBtn) {
      el.tabHomeBtn.addEventListener("click", () => setActiveTab("home"));
    }
    if (el.tabFoodBtn) {
      el.tabFoodBtn.addEventListener("click", () => setActiveTab("food"));
    }
    if (el.tabFilesBtn) {
      el.tabFilesBtn.addEventListener("click", () => setActiveTab("files"));
    }
    if (el.tabInfoBtn) {
      el.tabInfoBtn.addEventListener("click", () => setActiveTab("info"));
    }
    if (el.tabDiagBtn) {
      el.tabDiagBtn.addEventListener("click", () => setActiveTab("diag"));
    }
    if (el.tabToolsBtn) {
      el.tabToolsBtn.addEventListener("click", () => setActiveTab("tools"));
    }
    if (el.tabDownloadsBtn) {
      el.tabDownloadsBtn.addEventListener("click", () => setActiveTab("downloads"));
    }
    if (el.tabJukeboxBtn) {
      el.tabJukeboxBtn.addEventListener("click", () => setActiveTab("jukebox"));
    }
    if (el.tabMinigamesBtn) {
      el.tabMinigamesBtn.addEventListener("click", () => setActiveTab("minigames"));
    }
    if (el.tabSeatsBtn) {
      el.tabSeatsBtn.addEventListener("click", () => setActiveTab("seats"));
    }
    if (el.tabScheduleBtn) {
      el.tabScheduleBtn.addEventListener("click", () => setActiveTab("schedule"));
    }
    if (el.tabTournamentBtn) {
      el.tabTournamentBtn.addEventListener("click", () => setActiveTab("tournament"));
    }
    if (el.tabStatusBtn) {
      el.tabStatusBtn.addEventListener("click", () => setActiveTab("status"));
    }
    if (el.tabProvidersBtn) {
      el.tabProvidersBtn.addEventListener("click", () =>
        setActiveTab("providers"),
      );
    }
    if (el.tabSettingsBtn) {
      el.tabSettingsBtn.addEventListener("click", () =>
        setActiveTab("settings"),
      );
    }
    if (el.tabLogsBtn) {
      el.tabLogsBtn.addEventListener("click", () => setActiveTab("logs"));
    }
    for (const [providerType, button] of Object.entries(el.providerTabs)) {
      if (!button) {
        continue;
      }
      button.addEventListener("click", () => {
        setActiveProviderTab(providerType);
        refreshProviderPanel(true);
      });
    }
    if (el.providerOpenExternalBtn) {
      el.providerOpenExternalBtn.addEventListener(
        "click",
        openActiveProviderExternally,
      );
    }
    if (el.logsSourceFilterSelect) {
      el.logsSourceFilterSelect.addEventListener(
        "change",
        onLogsSourceFilterChange,
      );
    }
    if (el.logsLengthSelect) {
      el.logsLengthSelect.addEventListener("change", onLogsLimitChange);
    }
    if (el.logsLevelSelect) {
      el.logsLevelSelect.addEventListener("change", onLogsLevelChange);
    }
    if (el.topTrafficToggle) {
      el.topTrafficToggle.addEventListener("click", toggleTopTrafficMode);
    }
    if ((el.topTrafficToggle || el.topActions) && "ResizeObserver" in window) {
      topTrafficResizeObserver = new ResizeObserver(() => {
        updateTopbarTrafficSizing();
        measureTopTrafficChart();
        renderTopTrafficChart();
      });
      if (el.topTrafficToggle) {
        topTrafficResizeObserver.observe(el.topTrafficToggle);
      }
      if (el.topActions) {
        topTrafficResizeObserver.observe(el.topActions);
      }
      if (el.topTrafficChart?.parentElement) {
        topTrafficResizeObserver.observe(el.topTrafficChart.parentElement);
      }
    } else {
      window.addEventListener("resize", () => {
        updateTopbarTrafficSizing();
        measureTopTrafficChart();
        renderTopTrafficChart();
      });
    }
    if (el.gameList && "ResizeObserver" in window) {
      catalogResizeObserver = new ResizeObserver(() => {
        updateCatalogGridSizing();
      });
      catalogResizeObserver.observe(el.gameList);
    } else {
      window.addEventListener("resize", updateCatalogGridSizing);
    }
    if (el.topHelpDocs) {
      el.topHelpDocs.addEventListener("click", onOpenLocalDocs);
    }
    if (el.topLinksSelect) {
      el.topLinksSelect.addEventListener("change", (event) => {
        const url = String(event.target?.value || "").trim();
        if (isSafeLinkTarget(url)) {
          window.open(url, "_blank", "noopener,noreferrer");
        }
        el.topLinksSelect.value = "";
      });
    }
    el.stopAppBtn.addEventListener("click", () => onStopApp(false));
    if (el.topUpdateHint) {
      const restartNow = () => onStopApp(true);
      el.topUpdateHint.addEventListener("click", restartNow);
      el.topUpdateHint.addEventListener("keydown", (event) => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          restartNow();
        }
      });
    }
    if (el.shutdownUpdateResumeBtn) {
      el.shutdownUpdateResumeBtn.addEventListener(
        "click",
        onShutdownUpdateResume,
      );
    }
    if (el.shutdownUpdateAbortBtn) {
      el.shutdownUpdateAbortBtn.addEventListener(
        "click",
        onShutdownUpdateAbort,
      );
    }
    if (el.shutdownUpdateConfirmBtn) {
      el.shutdownUpdateConfirmBtn.addEventListener(
        "click",
        onShutdownUpdateConfirm,
      );
    }
    el.viewListBtn.addEventListener("click", async () => {
      state.viewMode = "list";
      applyViewMode();
      await loadCatalog();
    });
    el.viewGridBtn.addEventListener("click", async () => {
      state.viewMode = "grid";
      applyViewMode();
      await loadCatalog();
    });
    el.gridSizeSelect.addEventListener("change", async (event) => {
      state.gridTileSize = normalizeGridTileSize(event.target.value);
      applyViewMode();
      await loadCatalog();
    });
    el.logsRefreshBtn.addEventListener("click", () => loadLogs(true));
    el.logsPauseBtn.addEventListener("click", async () => {
      state.logsPaused = !state.logsPaused;
      el.logsPauseBtn.textContent = state.logsPaused
        ? t("logs.continue", "Continue")
        : t("logs.pause", "Pause");
      if (!state.logsPaused) {
        await loadLogs(true);
      }
    });
  }

  async function bootstrap() {
    window.LLNGDialog.configure(t);
    // Calls off the shutdown a reload of this page has just announced.
    fetch("/app/ui-opened", { cache: "no-store" }).catch(() => {});
    bindEvents();
    await loadLocale(state.locale);
    window.LLNGFx?.init({ t, cycleTab });
    updateStartupScreen();
    fxEmit("boot", { text: t("ui.hud_boot_interface", "Interface online") });
    await waitForBackendReady();
    fxEmit("boot", { text: t("ui.hud_boot_backend", "Core service reachable") });
    await loadVersion();
    await loadSettings();
    // The texts were set before this was known.
    if (await loadKidsMode()) applyMinigamesText();
    // Render the locally available catalog first; remote/site enrichment can
    // catch up in the background without delaying first paint.
    loadLauncherSite().catch(() => {});
    ensureWinetricksCatalogLoaded().catch(() => {});
    loadGenres().catch(() => {});
    setActiveTab(state.activeTab, false);
    setActiveProviderTab(state.activeProviderTab, false);
    applyViewMode();
    await loadCatalog();
    refreshSyncWidgets().catch(() => {});
    refreshUpdateAvailabilityHint().catch(() => {});
    loadLogs().catch(() => {});
    for (const type of PARTY_STATUS_EVENTS) onPartyEvent(type, scheduleLanPartyStatusRefresh);
    bindPartyDockEvents();
    bindFirewallEvents();
    loadFirewallStatus().catch(() => {});
    refreshLanPartyStatus().catch(() => {});

    // Polls pause while the page is hidden; showing it again catches up at once.
    document.addEventListener("visibilitychange", () => {
      if (document.hidden) return;
      pollOnce("sync", refreshSyncWidgets);
      pollOnce("catalog", refreshCatalogSyncProgress);
      pollOnce("update", refreshUpdateAvailabilityHint);
      pollOnce("install", refreshInstallStateBackground);
    });
    window.setInterval(() => pollOnce("sync", refreshSyncWidgets), 1500);
    // LLNG-415: the log gathers the sync programs' own logs too (Resilio's takes 0.5 s);
    // asked every 3 s it held one of the browser's few connections to the launcher.
    window.setInterval(() => {
      if (logsViewVisible()) pollOnce("logs", loadLogs);
    }, 3000);
    window.setInterval(() => pollOnce("catalog", refreshCatalogSyncProgress), 4000);
    window.setInterval(() => {
      if (state.activeTab === "home") pollOnce("tile", refreshBusyTile);
    }, window.LLNGTilePoll.TICK_MS);
    window.setInterval(() => pollOnce("install", refreshInstallStateBackground), 30000);
    window.setInterval(() => pollOnce("schedule", scheduleTick), 30000);
    window.setInterval(() => pollOnce("update", refreshUpdateAvailabilityHint), 15000);
    window.setInterval(() => pollOnce("site", loadLauncherSite), 15000);
    window.setInterval(() => partyDebug.timerTick(), window.LLNGPartyDebug.TIMER_MS);
    window.setInterval(() => {
      if (partyDebug.isEnabled()) partyDebug.report(partyDebugNonce()).catch(() => {});
    }, window.LLNGPartyDebug.REPORT_MS);
  }

  bootstrap().catch((err) => {
    console.error(err);
  });
})();
