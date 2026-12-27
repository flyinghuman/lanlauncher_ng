// Network boot section of the Tools tab (ADR-0008, LLNG-505/506): shows and controls the netboot service of the
// Linux server (PXE/iPXE boot of player computers, proxyDHCP or DHCP, DNS).
(() => {
  // Settings of the form as the API expects them; fields of the other DHCP mode are left out.
  function payloadFromForm(form) {
    const full = form.dhcp_mode === "full";
    return {
      image_id: String(form.image_id || ""),
      interface: String(form.interface || ""),
      dhcp_mode: full ? "full" : "proxy",
      autostart: form.autostart !== false,
      ...(full
        ? {
            dhcp_range_start: String(form.dhcp_range_start || "").trim(),
            dhcp_range_end: String(form.dhcp_range_end || "").trim(),
            dhcp_gateway: String(form.dhcp_gateway || "").trim(),
            dhcp_lease: String(form.dhcp_lease || "12h").trim(),
            dhcp_dns: String(form.dhcp_dns || "").trim(),
            dhcp_force: Boolean(form.dhcp_force),
          }
        : {}),
      dns_enabled: Boolean(form.dns_enabled),
      dns_upstream: String(form.dns_upstream || "").trim(),
      dns_domain: String(form.dns_domain || "").trim(),
      dns_hostname: String(form.dns_hostname || "").trim(),
      dns_records: (Array.isArray(form.dns_records) ? form.dns_records : [])
        .map((record) => ({ name: String(record?.name || "").trim(), address: String(record?.address || "").trim() }))
        .filter((record) => record.name || record.address),
    };
  }

  // The text key that says what the server is doing, or why it is not.
  function statusKey(state) {
    if (!state?.supported) return "netboot.status_unsupported";
    if (state.running && state.dhcp_blocked) return "netboot.status_dhcp_blocked";
    if (state.running) return state.boot === false ? "netboot.status_services" : "netboot.status_running";
    if (state.error) return `netboot.error.${String(state.error).replace(/^netboot_/, "")}`;
    return state.enabled ? "netboot.status_starting" : "netboot.status_stopped";
  }

  // Which of the three network services run; derived from the status, so it works with older servers too.
  function serviceStates(state) {
    const running = Boolean(state?.running);
    const blocked = (running && Boolean(state.dhcp_blocked)) || (!running && state?.error === "netboot_dhcp_conflict");
    const settings = state?.settings || {};
    const boot = running && !blocked && state.boot !== false;
    let dhcp = "off";
    if (blocked) dhcp = "blocked";
    else if (running && settings.dhcp_mode === "full") dhcp = "active";
    else if (boot) dhcp = "router";
    return {
      dns: running && settings.dns_enabled ? "active" : "off",
      dhcp,
      boot: blocked ? "blocked" : boot ? "active" : "off",
    };
  }

  // One chip per service: which ones run, and which one is held back.
  function serviceList(state, t) {
    const names = { dns: ["netboot.service_dns", "DNS"], dhcp: ["netboot.service_dhcp", "DHCP"], boot: ["netboot.service_boot", "Image boot"] };
    const states = {
      active: ["netboot.service_active", "active"],
      off: ["netboot.service_off", "off"],
      blocked: ["netboot.service_blocked", "blocked"],
      router: ["netboot.service_router", "from the router"],
    };
    const list = document.createElement("ul");
    list.className = "netboot-services";
    for (const [name, value] of Object.entries(serviceStates(state))) {
      const item = document.createElement("li");
      item.className = `is-${value}`;
      item.textContent = `${t(...names[name])}: ${t(...states[value])}`;
      list.append(item);
    }
    return list;
  }

  // Share of the files a client has fetched so far, 0..100.
  function clientProgress(client) {
    const files = Object.values(client?.files || {}).filter((file) => Number(file.total) > 1);
    const total = files.reduce((sum, file) => sum + Number(file.total), 0);
    const sent = files.reduce((sum, file) => sum + Math.min(Number(file.sent) || 0, Number(file.total)), 0);
    return total > 0 ? Math.round((100 * sent) / total) : 0;
  }

  // ---- console (LLNG-519): who asks for what ----
  const CONSOLE_KINDS = ["dhcp", "dns", "tftp", "http", "system"];
  const CONSOLE_MAX_LINES = 400;

  // New events appended to the lines kept so far (by sequence number), at most CONSOLE_MAX_LINES.
  function mergeEvents(lines, events) {
    const last = lines.length ? lines[lines.length - 1].seq : 0;
    const fresh = (Array.isArray(events) ? events : []).filter((event) => Number(event?.seq) > last);
    return [...lines, ...fresh].slice(-CONSOLE_MAX_LINES);
  }

  // The text of a console line; system lines carry a key (and a detail after a colon).
  function consoleText(event, t) {
    if (event.kind !== "system") return `${event.client ? `${event.client}  ` : ""}${event.text}`;
    const [key, detail = ""] = String(event.text).split(/:(.*)/s);
    const names = {
      sys_started: ["netboot.console.sys_started", "Network boot started on {address}"],
      sys_stopped: ["netboot.console.sys_stopped", "Network boot stopped"],
      sys_start_failed: ["netboot.console.sys_start_failed", "Start failed: {detail}"],
      sys_dhcp_blocked: ["netboot.console.sys_dhcp_blocked", "DHCP not activated: another DHCP server answers. Only DHCP and image boot are affected; DHCP is tried again."],
      sys_dhcp_other: ["netboot.console.sys_dhcp_other", "Another DHCP server answers: {address}"],
    };
    const [textKey, fallback] = names[key] || ["", event.text];
    const detailKey = detail ? `netboot.error.${detail.replace(/^netboot_/, "")}` : "";
    return (textKey ? t(textKey, fallback) : fallback)
      .replace("{address}", event.client || "")
      .replace("{detail}", detailKey ? t(detailKey, detail) : detail);
  }

  function create({ apiGet, apiPost, t, remote }) {
    const ui = { state: null, timer: 0, busy: false, message: "", dirty: false, records: null };
    const log = { seq: 0, lines: [], hidden: new Set(), paused: false, timer: 0, built: false };
    const root = () => document.getElementById("tools-netboot");

    function el(tag, className, text) {
      const node = document.createElement(tag);
      if (className) node.className = className;
      if (text !== undefined) node.textContent = text;
      return node;
    }

    function field(labelText, control) {
      const label = el("label", "netboot-field");
      label.append(el("span", "", labelText), control);
      return label;
    }

    function input(id, value, placeholder = "") {
      const node = document.createElement("input");
      node.type = "text";
      node.id = id;
      node.value = value || "";
      node.placeholder = placeholder;
      node.addEventListener("input", () => { ui.dirty = true; });
      return node;
    }

    function select(id, options, value) {
      const node = document.createElement("select");
      node.id = id;
      for (const [optionValue, text] of options) {
        const option = document.createElement("option");
        option.value = optionValue;
        option.textContent = text;
        node.append(option);
      }
      node.value = value || "";
      node.addEventListener("change", () => { ui.dirty = true; render(); });
      return node;
    }

    function checkbox(id, labelText, checked) {
      const label = el("label", "netboot-check");
      const node = document.createElement("input");
      node.type = "checkbox";
      node.id = id;
      node.checked = Boolean(checked);
      node.addEventListener("change", () => { ui.dirty = true; render(); });
      label.append(node, el("span", "", labelText));
      return label;
    }

    const value = (id) => document.getElementById(id)?.value ?? "";
    const checked = (id) => Boolean(document.getElementById(id)?.checked);

    // Manual DNS entries: one row of two fields per entry.
    function readRecords() {
      return Array.from(document.querySelectorAll(".netboot-record")).map((row) => ({
        name: row.querySelector(".netboot-record-name")?.value || "",
        address: row.querySelector(".netboot-record-address")?.value || "",
      }));
    }

    function recordsEditor(records) {
      const wrap = el("div", "netboot-records");
      wrap.append(el("h4", "", t("netboot.dns_records", "Own DNS entries")));
      wrap.append(el("p", "settings-hint", t("netboot.dns_records_hint", "A name without a dot belongs to the domain above (nas becomes nas.lan).")));
      for (const record of records) {
        const row = el("div", "netboot-record");
        const name = input("", record.name, t("netboot.dns_record_name", "Name"));
        name.className = "netboot-record-name";
        const address = input("", record.address, t("netboot.dns_record_address", "IPv4 address"));
        address.className = "netboot-record-address";
        const remove = el("button", "", t("netboot.dns_record_remove", "Remove"));
        remove.type = "button";
        remove.addEventListener("click", () => {
          ui.dirty = true;
          ui.recordsFresh = true;
        ui.records = readRecords().filter((_, index) => index !== Array.from(wrap.querySelectorAll(".netboot-record")).indexOf(row));
          render();
        });
        row.append(name, address, remove);
        wrap.append(row);
      }
      const add = el("button", "", t("netboot.dns_record_add", "Add entry"));
      add.type = "button";
      add.addEventListener("click", () => {
        ui.dirty = true;
        ui.recordsFresh = true;
        ui.records = [...readRecords(), { name: "", address: "" }];
        render();
      });
      wrap.append(add);
      return wrap;
    }

    function readForm() {
      return {
        image_id: value("netboot-image"),
        interface: value("netboot-interface"),
        dhcp_mode: value("netboot-dhcp-mode"),
        dhcp_range_start: value("netboot-range-start"),
        dhcp_range_end: value("netboot-range-end"),
        dhcp_gateway: value("netboot-gateway"),
        dhcp_lease: value("netboot-lease"),
        dhcp_dns: value("netboot-dhcp-dns"),
        dhcp_force: checked("netboot-dhcp-force"),
        autostart: checked("netboot-autostart"),
        dns_enabled: checked("netboot-dns"),
        dns_upstream: value("netboot-dns-upstream"),
        dns_domain: value("netboot-dns-domain"),
        dns_hostname: value("netboot-dns-hostname"),
        dns_records: readRecords(),
      };
    }

    function render() {
      const target = root();
      if (!target) return;
      const state = ui.state;
      if (!state) {
        target.textContent = "";
        return;
      }
      // Keep what is being typed while the page refreshes the status.
      const form = ui.dirty && document.getElementById("netboot-image") ? readForm() : null;
      // Typed rows are kept; after adding or removing a row the new list wins over the old DOM.
      if (form && !ui.recordsFresh) ui.records = form.dns_records;
      ui.recordsFresh = false;
      const settings = form || state.settings || {};
      target.textContent = "";
      const box = el("div", "netboot-box");
      box.append(el("h3", "", t("netboot.title", "Network boot")));
      if (remote?.()) box.append(el("p", "settings-hint netboot-remote", t("netboot.remote", "You are controlling the network boot of the server, not of this computer.")));
      box.append(el("p", "settings-hint", t("netboot.intro", "Computers on this network can start a prepared Linux with LANLauncherNG, Wine and Proton from this server (PXE). The image is a tool from the catalog.")));
      if (!state.supported) {
        box.append(el("p", "netboot-status is-off", t("netboot.status_unsupported", "Network boot needs a Linux server.")));
        target.append(box);
        return;
      }
      const key = statusKey(state);
      const status = el("p", `netboot-status ${state.running && state.dhcp_blocked ? "is-warning" : state.running ? "is-on" : state.error ? "is-error" : "is-off"}`);
      status.textContent = t(key, key)
        .replace("{address}", state.server?.address || "")
        .replace("{interface}", state.server?.interface || "");
      box.append(status);
      box.append(serviceList(state, t));
      if (state.dhcp_others?.length) {
        const text = state.dhcp_blocked || !state.running
          ? t("netboot.dhcp_others", "Other DHCP server on the network: {servers}")
          : t("netboot.dhcp_others_running", "A second DHCP server answers: {servers}. Computers take whichever offer arrives first; find it and switch it off.");
        box.append(el("p", "settings-hint netboot-warning", text.replace("{servers}", state.dhcp_others.join(", "))));
      }
      for (const warning of state.warnings || []) {
        const warningKey = `netboot.error.${String(warning).replace(/^netboot_/, "")}`;
        box.append(el("p", "settings-hint netboot-warning", t(warningKey, warning)));
      }
      if (ui.message) box.append(el("p", "settings-hint", ui.message));

      // Granting is done on the server itself: it asks for that machine's password.
      if (!state.privileges?.granted && remote?.()) {
        box.append(el("p", "settings-hint", t("netboot.privileges_remote", "The server does not have the rights for the network ports yet. Allow them on the server; the systemd service of LLNG Headless already has them.")));
      } else if (!state.privileges?.granted) {
        const row = el("div", "netboot-privileges");
        row.append(el("p", "settings-hint", t("netboot.privileges_hint", "The network services use ports below 1024. Allow this once; LANLauncherNG itself keeps running without administrator rights.")));
        const grant = el("button", "", t("netboot.privileges_button", "Allow network services"));
        grant.type = "button";
        grant.disabled = ui.busy || !state.privileges?.available;
        grant.addEventListener("click", () => run("setup-privileges", {}));
        row.append(grant);
        box.append(row);
      }

      const images = (state.tools || []).filter((tool) => tool.ready);
      const imageOptions = [["", t("netboot.image_none", "Choose an image")]].concat(
        (state.tools || []).map((tool) => [tool.id, `${tool.title}${tool.ready ? ` (${tool.version})` : ` – ${t("netboot.image_not_downloaded", "not downloaded")}`}`]),
      );
      const interfaceOptions = [["", t("netboot.interface_auto", "Automatic (default route)")]].concat(
        (state.interfaces || []).map((item) => [item.name, `${item.name} – ${item.address}/${item.prefix}`]),
      );
      const grid = el("div", "netboot-grid");
      grid.append(field(t("netboot.image", "Image"), select("netboot-image", imageOptions, settings.image_id)));
      grid.append(field(t("netboot.interface", "Network interface"), select("netboot-interface", interfaceOptions, settings.interface)));
      grid.append(
        field(
          t("netboot.dhcp_mode", "Addresses (DHCP)"),
          select(
            "netboot-dhcp-mode",
            [
              ["proxy", t("netboot.dhcp_proxy", "The router assigns addresses (proxyDHCP, recommended)")],
              ["full", t("netboot.dhcp_full", "This server assigns addresses (own DHCP server)")],
            ],
            settings.dhcp_mode || "proxy",
          ),
        ),
      );
      box.append(grid);
      // The server fetches its image itself, also when it is controlled from a client (LLNG-587).
      for (const tool of (state.tools || []).filter((item) => !item.ready)) {
        const row = el("div", "netboot-actions");
        if (tool.active) row.append(el("span", "settings-hint", `${tool.title}: ${tool.progress || 0} %`));
        else {
          const get = el("button", "", `${t("netboot.download", "Download to the server")}: ${tool.title}`);
          get.type = "button";
          get.disabled = ui.busy;
          get.addEventListener("click", () => run("download", { id: tool.id }));
          row.append(get);
        }
        box.append(row);
      }
      if ((form ? form.dhcp_mode : settings.dhcp_mode) === "full") {
        const dhcp = el("div", "netboot-grid");
        dhcp.append(field(t("netboot.range_start", "First address"), input("netboot-range-start", settings.dhcp_range_start, "192.168.1.100")));
        dhcp.append(field(t("netboot.range_end", "Last address"), input("netboot-range-end", settings.dhcp_range_end, "192.168.1.200")));
        dhcp.append(field(t("netboot.gateway", "Gateway (router)"), input("netboot-gateway", settings.dhcp_gateway, "192.168.1.1")));
        dhcp.append(field(t("netboot.lease", "Lease time"), input("netboot-lease", settings.dhcp_lease || "12h", "12h")));
        dhcp.append(field(t("netboot.dhcp_dns", "DNS servers for the computers (comma separated)"), input("netboot-dhcp-dns", Array.isArray(settings.dhcp_dns) ? settings.dhcp_dns.join(", ") : settings.dhcp_dns, t("netboot.dhcp_dns_auto", "empty: automatic"))));
        box.append(dhcp);
        box.append(el("p", "settings-hint", t("netboot.dhcp_full_hint", "Only one DHCP server may run on a network. Switch the router's DHCP server off first.")));
        box.append(checkbox("netboot-dhcp-force", t("netboot.dhcp_force", "Run DHCP even if another DHCP server answers"), form ? form.dhcp_force : settings.dhcp_force));
        box.append(el("p", "settings-hint", t("netboot.dhcp_force_hint", "Keeps someone from switching this server's DHCP off by starting their own. It does not switch the other one off: computers take whichever offer arrives first. Only DHCP snooping on the network switch blocks a foreign server. Save after changing.")));
      }
      box.append(checkbox("netboot-dns", t("netboot.dns", "Answer DNS queries (name server, with local names)"), settings.dns_enabled));
      if (form ? form.dns_enabled : settings.dns_enabled) {
        const dns = el("div", "netboot-grid");
        dns.append(field(t("netboot.dns_upstream", "Forward to (comma separated)"), input("netboot-dns-upstream", Array.isArray(settings.dns_upstream) ? settings.dns_upstream.join(", ") : settings.dns_upstream, "1.1.1.1, 9.9.9.9")));
        dns.append(field(t("netboot.dns_domain", "Domain"), input("netboot-dns-domain", settings.dns_domain || "lan")));
        dns.append(field(t("netboot.dns_hostname", "Name of this server"), input("netboot-dns-hostname", settings.dns_hostname || "llng-server")));
        box.append(dns);
        const stored = (state.settings?.dns_records || []).map((record) => ({ ...record }));
        box.append(recordsEditor(ui.records || stored));
      }
      box.append(checkbox("netboot-autostart", t("netboot.autostart", "Start automatically with the server"), form ? form.autostart : settings.autostart !== false));
      box.append(el("p", "settings-hint", t("netboot.autostart_hint", "DNS, DHCP and network boot are then there after every start of the server, also if you stopped them before. Off: start by hand. Save after changing.")));
      const actions = el("div", "netboot-actions");
      const save = el("button", "", t("netboot.save", "Save"));
      save.type = "button";
      save.disabled = ui.busy;
      save.addEventListener("click", () => run("settings", payloadFromForm(readForm())));
      // DNS and an own DHCP server also start without an image.
      const services = form ? form.dns_enabled || form.dhcp_mode === "full" : settings.dns_enabled || settings.dhcp_mode === "full";
      const noImage = state.running ? state.boot === false : services && !(form ? form.image_id : settings.image_id);
      const label = state.running
        ? (noImage ? t("netboot.stop_services", "Stop DNS/DHCP") : t("netboot.stop", "Stop network boot"))
        : (noImage ? t("netboot.start_services", "Start DNS/DHCP") : t("netboot.start", "Start network boot"));
      const toggle = el("button", state.running ? "" : "primary", label);
      toggle.type = "button";
      toggle.disabled = ui.busy || (!state.running && !services && images.length === 0 && !settings.image_id);
      toggle.addEventListener("click", () => run(state.running ? "stop" : "start-with-form", {}));
      actions.append(save, toggle);
      box.append(actions);

      if ((state.clients || []).length) {
        box.append(el("h4", "", t("netboot.clients", "Computers that boot")));
        const list = el("ul", "netboot-clients");
        for (const client of state.clients) {
          const row = el("li", "");
          row.append(el("strong", "", client.address), el("span", "", ` ${clientProgress(client)} %`));
          list.append(row);
        }
        box.append(list);
      }
      if ((state.leases || []).length) {
        box.append(el("h4", "", t("netboot.leases", "Assigned addresses")));
        const list = el("ul", "netboot-clients");
        for (const lease of state.leases) {
          const item = el("li", "", `${lease.ip}  ${lease.mac}  ${lease.name}  `);
          const drop = el("button", "", t("netboot.lease_delete", "Delete"));
          drop.type = "button";
          drop.disabled = ui.busy;
          drop.addEventListener("click", () => run("delete-lease", { mac: lease.mac }));
          item.append(drop);
          list.append(item);
        }
        box.append(list);
      }
      target.append(box);
    }

    async function load() {
      const payload = await apiGet("/netboot/state").catch(() => null);
      const result = payload?.result;
      if (!result?.ok) {
        ui.state = null;
        render();
        return false;
      }
      ui.state = result.state;
      render();
      return true;
    }

    async function run(action, body) {
      ui.busy = true;
      ui.message = "";
      render();
      let verb = action;
      let payload = body;
      // The state is reloaded afterwards, so anything typed is saved first: before switching on and before a download.
      if (action === "start-with-form" || (ui.dirty && (action === "download" || action === "delete-lease"))) {
        const saved = await apiPost("/netboot/settings", payloadFromForm(readForm())).catch(() => null);
        if (!saved?.result?.ok) {
          ui.message = t(`netboot.error.${String(saved?.result?.message || "start_failed").replace(/^netboot_/, "")}`, "Network boot could not be started.");
          ui.busy = false;
          render();
          return;
        }
        if (action === "start-with-form") {
          verb = "start";
          payload = {};
        }
      }
      const answer = await apiPost(`/netboot/${verb}`, payload).catch(() => null);
      const result = answer?.result;
      if (result?.ok) {
        ui.dirty = false;
        ui.records = null;
        if (result.state) ui.state = result.state;
        ui.message = "";
      } else {
        const keyName = String(result?.message || "start_failed").replace(/^netboot_/, "");
        ui.message = t(`netboot.error.${keyName}`, t("netboot.error.start_failed", "Network boot could not be started."));
      }
      ui.busy = false;
      await load();
    }

    // The console lives outside render(): the status view is rebuilt every few seconds, the log must keep its scroll.
    const consoleRoot = () => document.getElementById("tools-netboot-console");

    function buildConsole(target) {
      target.textContent = "";
      const head = el("div", "netboot-console-head");
      head.append(el("h4", "", t("netboot.console.title", "Console")));
      for (const kind of CONSOLE_KINDS) {
        const label = el("label", "inline-check");
        const box = document.createElement("input");
        box.type = "checkbox";
        box.checked = !log.hidden.has(kind);
        box.addEventListener("change", () => {
          if (box.checked) log.hidden.delete(kind);
          else log.hidden.add(kind);
          paintConsole();
        });
        label.append(box, el("span", "", t(`netboot.console.kind_${kind}`, kind.toUpperCase())));
        head.append(label);
      }
      // Live filter over names and addresses, for example one domain or one computer (LLNG-638).
      const filter = document.createElement("input");
      filter.type = "search";
      filter.id = "netboot-console-filter";
      filter.value = log.filter || "";
      filter.placeholder = t("netboot.console.filter", "Filter");
      filter.setAttribute("aria-label", filter.placeholder);
      filter.addEventListener("input", () => { log.filter = filter.value; paintConsole(); });
      head.append(filter);
      const pause = el("button", "", t("netboot.console.pause", "Pause"));
      pause.type = "button";
      pause.addEventListener("click", () => {
        log.paused = !log.paused;
        pause.textContent = log.paused ? t("netboot.console.resume", "Resume") : t("netboot.console.pause", "Pause");
      });
      const clear = el("button", "", t("netboot.console.clear", "Clear"));
      clear.type = "button";
      clear.addEventListener("click", () => { log.lines = []; paintConsole(); });
      head.append(pause, clear);
      const body = el("div", "netboot-console-log");
      body.id = "netboot-console-log";
      body.setAttribute("role", "log");
      target.append(head, body);
      log.built = true;
    }

    function paintConsole() {
      const body = document.getElementById("netboot-console-log");
      if (!body) return;
      const follow = body.scrollTop + body.clientHeight >= body.scrollHeight - 24;
      body.textContent = "";
      const needle = String(log.filter || "").trim().toLowerCase();
      const rows = log.lines.filter((event) => !log.hidden.has(event.kind)
        && (!needle || consoleText(event, t).toLowerCase().includes(needle)));
      if (!rows.length) body.append(el("div", "netboot-console-empty", needle
        ? t("netboot.console.no_match", "No line matches the filter.")
        : t("netboot.console.empty", "Nothing yet. Requests of the computers appear here.")));
      for (const event of rows) {
        const row = el("div", `netboot-console-line is-${event.kind}`);
        const time = new Date(Number(event.ts) * 1000).toTimeString().slice(0, 8);
        row.append(el("span", "netboot-console-time", time), el("span", "netboot-console-kind", t(`netboot.console.kind_${event.kind}`, event.kind.toUpperCase())), el("span", "netboot-console-text", consoleText(event, t)));
        body.append(row);
      }
      if (follow) body.scrollTop = body.scrollHeight;
    }

    async function pollConsole() {
      const target = consoleRoot();
      if (!target) return;
      target.hidden = !ui.state?.supported;
      if (target.hidden || log.paused) return;
      if (!log.built || !document.getElementById("netboot-console-log")) {
        buildConsole(target);
        paintConsole();
      }
      const answer = await apiPost("/netboot/events", { since: log.seq }).catch(() => null);
      const result = answer?.result;
      if (!result?.ok) return;
      // The server restarted (the numbers start again): begin with what it sends now.
      if (Number(result.seq) < log.seq) {
        log.lines = [];
        log.seq = 0;
        paintConsole();
        return;
      }
      log.seq = Number(result.seq) || 0;
      const merged = mergeEvents(log.lines, result.events);
      if (merged.length !== log.lines.length || merged[merged.length - 1] !== log.lines[log.lines.length - 1]) {
        log.lines = merged;
        paintConsole();
      }
    }

    function start() {
      stop();
      ui.timer = window.setInterval(() => { if (!ui.busy && !ui.dirty) load().catch(() => {}); }, 3000);
      log.timer = window.setInterval(() => { pollConsole().catch(() => {}); }, 1500);
      pollConsole().catch(() => {});
    }

    function stop() {
      if (ui.timer) window.clearInterval(ui.timer);
      if (log.timer) window.clearInterval(log.timer);
      ui.timer = 0;
      log.timer = 0;
    }

    // The labels follow a change of the language.
    function relabel() { log.built = false; paintConsole(); }

    return { load, render, relabel, start, stop, state: ui, log };
  }

  const api = { payloadFromForm, statusKey, serviceStates, serviceList, clientProgress, mergeEvents, consoleText, create };
  if (typeof module === "object" && module.exports) module.exports = api;
  else window.LLNGNetboot = api;
})();
