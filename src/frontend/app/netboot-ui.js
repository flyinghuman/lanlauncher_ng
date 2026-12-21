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
      ...(full
        ? {
            dhcp_range_start: String(form.dhcp_range_start || "").trim(),
            dhcp_range_end: String(form.dhcp_range_end || "").trim(),
            dhcp_gateway: String(form.dhcp_gateway || "").trim(),
            dhcp_lease: String(form.dhcp_lease || "12h").trim(),
            dhcp_dns: String(form.dhcp_dns || "").trim(),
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
    if (state.running) return "netboot.status_running";
    if (state.error) return `netboot.error.${String(state.error).replace(/^netboot_/, "")}`;
    return state.enabled ? "netboot.status_starting" : "netboot.status_stopped";
  }

  // Share of the files a client has fetched so far, 0..100.
  function clientProgress(client) {
    const files = Object.values(client?.files || {}).filter((file) => Number(file.total) > 1);
    const total = files.reduce((sum, file) => sum + Number(file.total), 0);
    const sent = files.reduce((sum, file) => sum + Math.min(Number(file.sent) || 0, Number(file.total)), 0);
    return total > 0 ? Math.round((100 * sent) / total) : 0;
  }

  function create({ apiGet, apiPost, t }) {
    const ui = { state: null, timer: 0, busy: false, message: "", dirty: false, records: null };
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
      box.append(el("p", "settings-hint", t("netboot.intro", "Computers on this network can start a prepared Linux with LANLauncherNG, Wine and Proton from this server (PXE). The image is a tool from the catalog.")));
      if (!state.supported) {
        box.append(el("p", "netboot-status is-off", t("netboot.status_unsupported", "Network boot needs a Linux server.")));
        target.append(box);
        return;
      }
      const key = statusKey(state);
      const status = el("p", `netboot-status ${state.running ? "is-on" : state.error ? "is-error" : "is-off"}`);
      status.textContent = t(key, key)
        .replace("{address}", state.server?.address || "")
        .replace("{interface}", state.server?.interface || "");
      box.append(status);
      for (const warning of state.warnings || []) {
        const warningKey = `netboot.error.${String(warning).replace(/^netboot_/, "")}`;
        box.append(el("p", "settings-hint netboot-warning", t(warningKey, warning)));
      }
      if (ui.message) box.append(el("p", "settings-hint", ui.message));

      if (!state.privileges?.granted) {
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
      if ((form ? form.dhcp_mode : settings.dhcp_mode) === "full") {
        const dhcp = el("div", "netboot-grid");
        dhcp.append(field(t("netboot.range_start", "First address"), input("netboot-range-start", settings.dhcp_range_start, "192.168.1.100")));
        dhcp.append(field(t("netboot.range_end", "Last address"), input("netboot-range-end", settings.dhcp_range_end, "192.168.1.200")));
        dhcp.append(field(t("netboot.gateway", "Gateway (router)"), input("netboot-gateway", settings.dhcp_gateway, "192.168.1.1")));
        dhcp.append(field(t("netboot.lease", "Lease time"), input("netboot-lease", settings.dhcp_lease || "12h", "12h")));
        dhcp.append(field(t("netboot.dhcp_dns", "DNS servers for the computers (comma separated)"), input("netboot-dhcp-dns", Array.isArray(settings.dhcp_dns) ? settings.dhcp_dns.join(", ") : settings.dhcp_dns, t("netboot.dhcp_dns_auto", "empty: automatic"))));
        box.append(dhcp);
        box.append(el("p", "settings-hint", t("netboot.dhcp_full_hint", "Only one DHCP server may run on a network. Switch the router's DHCP server off first.")));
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
      const actions = el("div", "netboot-actions");
      const save = el("button", "", t("netboot.save", "Save"));
      save.type = "button";
      save.disabled = ui.busy;
      save.addEventListener("click", () => run("settings", payloadFromForm(readForm())));
      const toggle = el("button", state.running ? "" : "primary", state.running ? t("netboot.stop", "Stop network boot") : t("netboot.start", "Start network boot"));
      toggle.type = "button";
      toggle.disabled = ui.busy || (!state.running && images.length === 0 && !settings.image_id);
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
      if (action === "start-with-form") {
        // Save what is in the form first, then switch on.
        const saved = await apiPost("/netboot/settings", payloadFromForm(readForm())).catch(() => null);
        if (!saved?.result?.ok) {
          ui.message = t(`netboot.error.${String(saved?.result?.message || "start_failed").replace(/^netboot_/, "")}`, "Network boot could not be started.");
          ui.busy = false;
          render();
          return;
        }
        verb = "start";
        payload = {};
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

    function start() {
      stop();
      ui.timer = window.setInterval(() => { if (!ui.busy && !ui.dirty) load().catch(() => {}); }, 3000);
    }

    function stop() {
      if (ui.timer) window.clearInterval(ui.timer);
      ui.timer = 0;
    }

    return { load, render, start, stop, state: ui };
  }

  const api = { payloadFromForm, statusKey, clientProgress, create };
  if (typeof module === "object" && module.exports) module.exports = api;
  else window.LLNGNetboot = api;
})();
