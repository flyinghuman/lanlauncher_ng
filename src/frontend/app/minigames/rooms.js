// Game lists (LLNG-392): every minigame can run several games at once. This
// list shows the open ones of one minigame ("Ada's game · waiting · 2/8") and
// lets the player show one of them in the panel below; joining then works
// with the game's own buttons. The list reloads when the server announces a
// change (games.rooms) while the minigame is in view.
(() => {
  const TEXT = {
    title: ["ui.minigame_rooms", "Open games"],
    none: ["ui.minigame_rooms_none", "No open games yet. Open one with the button below."],
    of: ["ui.minigame_room_of", "{name}'s game"],
    lobby: ["ui.minigame_room_lobby", "waiting for players"],
    running: ["ui.minigame_room_running", "running"],
    finished: ["ui.minigame_room_finished", "next round open"],
    paused: ["ui.minigame_room_paused", "paused"],
    players: ["ui.minigame_room_players", "{n}/{max} players"],
    show: ["ui.minigame_room_show", "Show"],
    shown: ["ui.minigame_room_shown", "shown"],
    mine: ["ui.minigame_room_mine", "you play here"],
    remote: ["ui.minigame_room_remote", "runs on {name}'s computer"],
    badge: ["ui.minigame_tab_badge", "Games open or running: {n}"],
    end: ["ui.minigame_room_end", "End"],
    endConfirm: ["ui.minigame_room_end_confirm", "End {name}'s game for everyone? Nothing of it counts."],
  };

  const fill = (text, params) => Object.entries(params || {}).reduce((out, [key, value]) => out.split(`{${key}}`).join(String(value)), text);

  function statusText(t, room) {
    if (room.paused) return t(...TEXT.paused);
    if (room.status === "lobby") return t(...TEXT.lobby);
    if (room.status === "finished") return t(...TEXT.finished);
    return t(...TEXT.running);
  }

  // One line per game, e.g. "Skat · Ada's game · waiting for players · 2/3 players".
  function roomLine(t, room) {
    const parts = [];
    if (room.title) parts.push(room.title);
    parts.push(fill(t(...TEXT.of), { name: room.host }));
    parts.push(statusText(t, room));
    parts.push(fill(t(...TEXT.players), { n: room.players, max: room.max }));
    return parts.join(" · ");
  }

  // Own games first, then games still waiting for players, then by host.
  function sortRooms(rooms) {
    const rank = (room) => (room.mine ? 0 : room.status === "lobby" ? 1 : room.status === "finished" ? 3 : 2);
    return [...rooms].sort((a, b) => rank(a) - rank(b) || String(a.host).localeCompare(String(b.host)) || String(a.room).localeCompare(String(b.room)));
  }

  // The number on a minigame's tab (LLNG-403): games one can join or watch right
  // now. Finished ones stay in the list for a while but are no reason to look.
  const openCount = (rooms) => (rooms || []).filter((room) => room.status !== "finished").length;
  const badgeTitle = (t, count) => fill(t(...TEXT.badge), { n: count });

  function create(options) {
    const { game, ctx, onSelect } = options;
    const t = ctx.t;
    const box = document.getElementById(options.boxId || `${game}-rooms`);
    let rooms = [];
    let manager = false;
    let stale = true;

    function render() {
      if (!box) return;
      box.replaceChildren();
      const title = document.createElement("h4");
      title.textContent = t(...TEXT.title);
      box.append(title);
      if (!rooms.length) {
        const empty = document.createElement("p");
        empty.className = "settings-hint";
        empty.textContent = t(...TEXT.none);
        box.append(empty);
        return;
      }
      const list = document.createElement("ul");
      list.className = "minigame-room-list";
      for (const room of sortRooms(rooms)) {
        const item = document.createElement("li");
        item.className = "minigame-room";
        const current = room.room === ctx.room();
        item.classList.toggle("current", current);
        const label = document.createElement("span");
        label.className = "minigame-room-label";
        label.textContent = roomLine(t, room);
        label.title = room.names.join(", ");
        item.append(label);
        if (room.mine) {
          const tag = document.createElement("span");
          tag.className = "minigame-room-tag";
          tag.textContent = t(...TEXT.mine);
          item.append(tag);
        }
        if (room.remote) {
          // The game runs on a player's machine (ADR-0005), not on the party server.
          const tag = document.createElement("span");
          tag.className = "minigame-room-tag minigame-room-remote";
          tag.textContent = fill(t(...TEXT.remote), { name: room.runs_on || room.host });
          item.append(tag);
        }
        if (current) {
          const tag = document.createElement("span");
          tag.className = "minigame-room-tag";
          tag.textContent = t(...TEXT.shown);
          item.append(tag);
        } else {
          const show = document.createElement("button");
          show.type = "button";
          show.textContent = t(...TEXT.show);
          item.append(show);
          // The whole row opens the game, not only the button (the click of the button bubbles up to the row).
          item.classList.add("is-clickable");
          item.addEventListener("click", () => {
            ctx.setRoom(room.room);
            render();
            onSelect?.(room);
          });
        }
        if (manager) {
          const end = document.createElement("button");
          end.type = "button";
          end.className = "minigame-room-end";
          end.textContent = t(...TEXT.end);
          end.addEventListener("click", (event) => {
            event.stopPropagation(); // the row behind it opens the game
            endRoom(room).catch(() => {});
          });
          item.append(end);
        }
        list.append(item);
      }
      box.append(list);
    }

    async function endRoom(room) {
      const question = fill(t(...TEXT.endConfirm), { name: room.host });
      if (window.LLNGDialog && !await window.LLNGDialog.confirm(question, { danger: true })) return;
      try {
        await ctx.partyAction(`${game}.end`, { room: room.room });
      } catch (_error) {
        // Already gone: the list shows it.
      }
      await refresh();
    }

    async function refresh() {
      stale = false;
      try {
        const answer = await ctx.partyAction(`${game}.rooms`, {});
        rooms = answer.rooms || [];
        manager = Boolean(answer.can_manage);
      } catch (_error) {
        rooms = [];
      }
      options.onRooms?.(rooms);
      // Showing no game while one of the own games is open (opened in another window,
      // or before a reload): show that one.
      const own = ctx.room() ? null : sortRooms(rooms).find((room) => room.mine);
      if (own) {
        ctx.setRoom(own.room);
        onSelect?.(own);
      }
      render();
    }

    ctx.onRoomsChanged(() => {
      if (ctx.isActive()) refresh().catch(() => {});
      else stale = true;
    });
    ctx.onRoomChanged(() => render());

    return { refresh, render, applyText: render, isStale: () => stale };
  }

  const api = { create, roomLine, sortRooms, statusText, openCount, badgeTitle, TEXT };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else window.MinigameRooms = api;
})();
