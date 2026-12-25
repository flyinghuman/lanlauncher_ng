// Big screen view of the LAN party (LLNG-597). No frameworks and no newer syntax than ES5: it has to run in the
// browser of a TV stick. Every name and text from the party is set with textContent, never as markup.
(function () {
  "use strict";

  var POLL_MS = 2000;
  var PAGE_MS = 15000;
  var ASKING_PAGE_MS = 30000; // votes and ready checks need a second look
  var timerUntil = 0;
  var ANNOUNCEMENT_MS = 15000;
  var MAX_ROWS = 8; // longer lists continue on further pages

  var strings = {};
  var language = "";
  var data = null;
  var etag = "";
  var clockOffset = 0;
  var pageKey = "";
  var pageUntil = 0;
  var seenAnnouncements = null;
  var announcements = [];
  var announcementUntil = 0;
  var loadedSong = "";
  var askingBefore = "";
  var playFailed = false;

  function byId(id) { return document.getElementById(id); }
  function t(key) { return strings["beamer." + key] || ""; }

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function fill(node, children) {
    while (node.firstChild) node.removeChild(node.firstChild);
    children.forEach(function (child) { node.appendChild(child); });
  }

  // The id this screen proves itself with when an administrator chooses it for the music.
  function screenSecret() {
    var stored = "";
    try { stored = window.localStorage.getItem("llng.beamer_id") || ""; } catch (e) { /* private mode */ }
    if (/^[a-f0-9]{32}$/.test(stored)) return stored;
    var bytes = window.crypto.getRandomValues(new Uint8Array(16));
    stored = Array.prototype.map.call(bytes, function (b) { return (b < 16 ? "0" : "") + b.toString(16); }).join("");
    try { window.localStorage.setItem("llng.beamer_id", stored); } catch (e) { /* lasts until reload */ }
    return stored;
  }

  var secret = screenSecret();

  function request(method, url, headers, body, done) {
    var xhr = new XMLHttpRequest();
    xhr.open(method, url, true);
    xhr.timeout = 8000;
    Object.keys(headers).forEach(function (name) { xhr.setRequestHeader(name, headers[name]); });
    xhr.onload = function () { done(xhr); };
    xhr.onerror = xhr.ontimeout = function () { done(null); };
    xhr.send(body);
  }

  function wantedLanguage() {
    var fromAddress = /[?&]lang=(de|en)\b/.exec(window.location.search);
    if (fromAddress) return fromAddress[1];
    if (data && data.language) return data.language;
    return String(navigator.language || "en").indexOf("de") === 0 ? "de" : "en";
  }

  function loadStrings(wanted, done) {
    request("GET", "/strings?lang=" + wanted, {}, null, function (xhr) {
      if (xhr && xhr.status === 200) {
        strings = JSON.parse(xhr.responseText);
        language = wanted;
        document.documentElement.lang = wanted;
      }
      done();
    });
  }

  function poll() {
    var headers = etag ? { "If-None-Match": etag } : {};
    request("GET", "/data?d=" + secret, headers, null, function (xhr) {
      var ok = Boolean(xhr) && (xhr.status === 200 || xhr.status === 304);
      var next = function () { window.setTimeout(poll, POLL_MS); };
      byId("lost").hidden = ok;
      byId("lost").textContent = t("lost") || "…";
      if (!ok) { next(); return; }
      var serverTime = Number(xhr.getResponseHeader("X-Server-Time"));
      if (serverTime) clockOffset = serverTime - Date.now();
      if (xhr.status === 200) {
        etag = xhr.getResponseHeader("ETag") || "";
        data = JSON.parse(xhr.responseText);
      }
      var changed = xhr.status === 200;
      if (wantedLanguage() !== language) {
        loadStrings(wantedLanguage(), function () { render(); next(); });
        return;
      }
      if (changed) render();
      syncAudio();
      next();
    });
  }

  // Times are shown in the server's time zone, whatever the screen is set to.
  function timeText(ms) {
    var date = new Date(ms + (data ? data.utc_offset_min : 0) * 60000);
    var minutes = date.getUTCMinutes();
    return date.getUTCHours() + ":" + (minutes < 10 ? "0" : "") + minutes;
  }

  function row(className, parts) {
    var node = el("div", "row" + (className ? " " + className : ""));
    parts.forEach(function (part) { node.appendChild(part); });
    return node;
  }

  function schedulePage() {
    return data.schedule.map(function (entry) {
      return row(entry.running ? "on" : "", [
        el("span", "time", entry.running ? t("now") + " – " + timeText(entry.end_ms) : timeText(entry.start_ms) + " – " + timeText(entry.end_ms)),
        el("span", "grow", entry.title)
      ]);
    });
  }

  function playingPage() {
    return data.playing.map(function (game) {
      return row("on", [
        el("span", "grow", game.title),
        el("span", "muted", game.players.join(", ")),
        el("strong", "", game.players.length)
      ]);
    });
  }

  function matchRow(match) {
    var score = match.score_a === null || match.score_a === undefined ? "–" : match.score_a + " : " + match.score_b;
    var round = match.bracket === "f" ? t("final") : (match.bracket === "l" ? t("losers") : t("round")) + " " + match.round;
    return row(match.status === "ready" ? "on" : "", [
      el("span", "time", round),
      el("span", "grow", (match.a || "?") + "  ·  " + (match.b || "?")),
      el("strong", "", score)
    ]);
  }

  function tournamentPage(tournament) {
    if (tournament.status === "signup") {
      return tournament.entrants.map(function (name) { return row("", [el("span", "grow", name)]); });
    }
    if (tournament.format === "round_robin") {
      return tournament.standings.map(function (entry, index) {
        return row(index === 0 ? "on" : "", [
          el("strong", "", index + 1), el("span", "grow", entry.name),
          el("span", "muted", entry.wins + " / " + entry.draws + " / " + entry.losses), el("strong", "", entry.points)
        ]);
      });
    }
    var named = tournament.matches.filter(function (match) { return (match.a || match.b) && match.status !== "bye" && match.status !== "skipped"; });
    var open = named.filter(function (match) { return match.status !== "done"; });
    var done = named.filter(function (match) { return match.status === "done"; });
    var room = Math.max(0, MAX_ROWS - open.length);
    return (room ? done.slice(-room) : []).concat(open).map(matchRow);
  }

  function votePage() {
    var total = data.poll.options.reduce(function (sum, option) { return sum + option.votes; }, 0);
    return data.poll.options.map(function (option) {
      var share = el("b", "fill");
      share.style.width = (total ? Math.round(option.votes * 100 / total) : 0) + "%";
      return row("bar", [share, el("span", "grow", option.title), el("span", "", option.votes)]);
    });
  }

  function readyPage() {
    return data.ready.participants.map(function (person) {
      var mark = person.ready === true ? "✔" : person.ready === false ? "✘" : "…";
      return row(person.ready === true ? "on" : "", [el("span", "grow", person.name), el("strong", "", mark)]);
    });
  }

  function pages() {
    var list = [];
    function add(key, title, rows, asking, note) {
      var count = Math.ceil(rows.length / MAX_ROWS);
      for (var at = 0; at < count; at += 1) {
        list.push({
          key: key + ":" + at, asking: asking && count === 1, note: note,
          title: title + (count > 1 ? " (" + (at + 1) + "/" + count + ")" : ""),
          rows: rows.slice(at * MAX_ROWS, (at + 1) * MAX_ROWS)
        });
      }
    }
    if (data.poll) add("vote", t("vote"), votePage(), true);
    if (data.ready) add("ready", t("ready") + ": " + data.ready.title, readyPage(), true);
    add("schedule", t("schedule"), schedulePage());
    add("playing", t("playing"), playingPage());
    data.tournaments.forEach(function (tournament, index) {
      var note = tournament.status === "signup" ? t("signup") : tournament.format === "round_robin" ? t("standings") : "";
      add("tournament" + index, t("tournament") + ": " + tournament.title, tournamentPage(tournament), false, note);
    });
    return list;
  }

  // Every poll renders again; the bar only starts over when the page's end changes.
  function runTimer(duration) {
    var until = duration ? pageUntil : 0;
    if (until === timerUntil) return;
    timerUntil = until;
    var bar = byId("page-timer");
    var left = Math.max(0, until - Date.now());
    scaleTimer(bar, "none", until ? Math.max(0, 1 - left / duration) : 0);
    if (!until) return;
    void bar.offsetWidth; // apply the start position before the run begins
    scaleTimer(bar, "transform " + left + "ms linear", 1);
  }

  function scaleTimer(bar, transition, share) {
    bar.style.webkitTransition = transition === "none" ? "none" : "-webkit-" + transition;
    bar.style.transition = transition;
    bar.style.webkitTransform = bar.style.transform = "scaleX(" + share + ")";
  }

  function renderStage(advance) {
    var list = pages();
    var index = -1;
    var asking = (data.poll ? "v" + data.poll.closes_at : "") + (data.ready ? "r" + data.ready.expires_at : "");
    list.forEach(function (page, at) { if (page.key === pageKey) index = at; });
    // A new vote or ready check does not wait for its turn.
    if (asking && asking !== askingBefore) { index = 0; pageUntil = 0; advance = false; }
    askingBefore = asking;
    if (advance) index += 1;
    if (index < 0 || index >= list.length) index = 0;
    var page = list[index];
    if (!page) {
      pageKey = "";
      byId("page-title").textContent = "";
      fill(byId("page"), [el("p", "idle", t("idle"))]);
      fill(byId("dots"), []);
      runTimer(0);
      return;
    }
    var duration = page.asking ? ASKING_PAGE_MS : PAGE_MS;
    if (page.key !== pageKey || !pageUntil) pageUntil = Date.now() + duration;
    pageKey = page.key;
    // With a single page there is no next one to wait for.
    runTimer(list.length > 1 ? duration : 0);
    byId("page-title").textContent = page.title;
    fill(byId("page"), (page.note ? [el("p", "sub", page.note)] : []).concat(page.rows));
    fill(byId("dots"), list.length > 1 ? list.map(function (_item, at) { return el("i", at === index ? "on" : ""); }) : []);
  }

  function queueAnnouncements() {
    var first = seenAnnouncements === null;
    if (first) seenAnnouncements = {};
    data.announcements.forEach(function (item) {
      // What was announced before the page was opened is old news.
      if (!seenAnnouncements[item.id] && !first) announcements.push(item);
      seenAnnouncements[item.id] = true;
    });
  }

  function showAnnouncement() {
    if (Date.now() < announcementUntil) return;
    var box = byId("announcement");
    var item = announcements.shift();
    box.hidden = !item;
    if (!item) return;
    box.className = item.level + (item.text.length > 110 ? " long" : "");
    byId("announcement-title").textContent = t("announcement");
    byId("announcement-text").textContent = item.text;
    announcementUntil = Date.now() + ANNOUNCEMENT_MS;
  }

  function render() {
    if (!data) return;
    byId("name").textContent = data.name;
    document.title = data.name;
    var food = byId("food");
    food.textContent = data.food === "open" ? t("food_open") : t("food_closed");
    food.className = "pill" + (data.food === "open" ? " open" : "");
    byId("chat-title").textContent = t("chat");
    fill(byId("chat"), data.chat.length ? data.chat.map(function (message) {
      var item = el("li", message.admin ? "admin" : "");
      item.appendChild(el("b", "", message.name));
      item.appendChild(document.createTextNode(message.text));
      return item;
    }) : [el("li", "empty", t("chat_empty"))]);
    var box = data.jukebox;
    byId("song-title").textContent = box.current ? "♪ " + box.current.title : t("nothing");
    renderSongLine();
    byId("queue").textContent = box.queue.length
      ? t("next") + ": " + box.queue.slice(0, 3).map(function (song) { return song.title + " (" + song.votes + ")"; }).join("\n")
      : "";
    byId("sound").textContent = t("sound");
    byId("screen-name").textContent = t("screen") + " " + data.display.name;
    queueAnnouncements();
    showAnnouncement();
    renderStage(false);
  }

  function renderSongLine() {
    var box = data.jukebox;
    var failed = playFailed && box.current && box.current.id === loadedSong;
    byId("song-by").textContent = !box.current ? t("jukebox")
      : (box.current.random ? t("random") : box.current.requester) + (failed ? " · " + t("play_failed") : box.paused ? " · " + t("paused") : "");
  }

  function failPlayback() {
    if (!loadedSong) return;
    playFailed = true;
    renderSongLine();
    // A broken file must not stop endless playback; wait a little in case all of them are broken.
    var box = data && data.jukebox;
    var id = loadedSong;
    if (box && box.current && box.current.random && box.current.id === id) {
      window.setTimeout(function () { if (loadedSong === id) songEnded(id); }, 3000);
    }
  }

  // The same steps as the player of the app (jukeboxPlayerStep), without its manual controls.
  function syncAudio() {
    var audio = byId("audio");
    var box = data && data.jukebox;
    if (!box || !data.display.is_player) {
      stopAudio(audio);
      byId("sound").hidden = true;
      return;
    }
    audio.volume = box.volume / 100;
    if (!box.current) {
      stopAudio(audio);
      if (box.queued || (box.random_ready && !box.paused)) songEnded("");
      return;
    }
    if (loadedSong !== box.current.id) {
      loadedSong = box.current.id;
      playFailed = false;
      renderSongLine();
      audio.src = "/audio/" + encodeURIComponent(box.current.file_id) + "?d=" + secret;
    }
    // The report that it ended can get lost; the server ignores a repeated one.
    if (audio.ended) { songEnded(loadedSong); return; }
    if (box.paused) { audio.pause(); return; }
    if (audio.paused && !playFailed) play(audio);
  }

  function play(audio) {
    var started = audio.play();
    if (!started || !started.then) return;
    // Browsers only play after a touch or key press unless the screen is set up to allow it.
    started.then(function () { byId("sound").hidden = true; }, function (error) {
      if (error && error.name === "NotAllowedError") byId("sound").hidden = false;
      else if (error && error.name !== "AbortError") failPlayback();
    });
  }

  function stopAudio(audio) {
    if (!loadedSong) return;
    loadedSong = "";
    audio.pause();
    audio.removeAttribute("src");
  }

  function songEnded(after) {
    request("POST", "/ended", { "Content-Type": "application/json" }, JSON.stringify({ display: secret, after: after }), function () {});
  }

  byId("audio").addEventListener("ended", function () { songEnded(loadedSong); });
  byId("audio").addEventListener("error", failPlayback);
  byId("sound").addEventListener("click", function () { byId("sound").hidden = true; play(byId("audio")); });
  // A remote control's OK button is a key press: it unlocks the sound too.
  document.addEventListener("keydown", function () { if (!byId("sound").hidden) byId("sound").click(); });

  window.setInterval(function () {
    var date = data ? timeText(Date.now() + clockOffset) : "";
    byId("clock").textContent = date;
    if (!data) return;
    showAnnouncement();
    if (pageUntil && Date.now() >= pageUntil) { pageUntil = 0; renderStage(true); }
  }, 250);

  poll();
}());
