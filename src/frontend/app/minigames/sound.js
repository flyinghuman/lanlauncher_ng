// Minigame sounds (LLNG-387): short synthesized cues, no audio files. One
// switch for all games, kept in localStorage; off means not a single node is
// created. The AudioContext starts on the first cue (after a key or click).
(() => {
  const STORAGE_KEY = "llng.minigames.sound";
  // A cue is a list of notes: [start s, length s, frequency from, frequency to, wave, volume].
  const CUES = {
    tick: [[0, 0.08, 660, 660, "square", 0.08]],
    go: [[0, 0.24, 880, 1320, "square", 0.1]],
    move: [[0, 0.03, 320, 280, "triangle", 0.05]],
    rotate: [[0, 0.04, 440, 560, "triangle", 0.05]],
    drop: [[0, 0.1, 190, 70, "triangle", 0.18]],
    line: [[0, 0.07, 523, 523, "square", 0.07], [0.07, 0.07, 659, 659, "square", 0.07], [0.14, 0.12, 784, 784, "square", 0.07]],
    attack: [[0, 0.28, 150, 55, "sawtooth", 0.1]],
    special: [[0, 0.2, 950, 280, "sine", 0.14]],
    hit: [[0, 0.08, 540, 300, "sine", 0.2]],
    bounce: [[0, 0.05, 240, 190, "triangle", 0.09]],
    point: [[0, 0.1, 660, 660, "square", 0.07], [0.1, 0.2, 990, 990, "square", 0.07]],
    boost: [[0, 0.32, 200, 820, "sawtooth", 0.06]],
    crash: [[0, 0.45, 260, 40, "sawtooth", 0.14], [0.02, 0.3, 120, 30, "square", 0.08]],
    card: [[0, 0.05, 1900, 900, "triangle", 0.06]],
    turn: [[0, 0.09, 587, 587, "sine", 0.12], [0.1, 0.14, 880, 880, "sine", 0.12]],
    win: [[0, 0.12, 523, 523, "square", 0.07], [0.12, 0.12, 659, 659, "square", 0.07], [0.24, 0.12, 784, 784, "square", 0.07], [0.36, 0.3, 1047, 1047, "square", 0.08]],
    lose: [[0, 0.18, 392, 392, "triangle", 0.12], [0.18, 0.18, 330, 330, "triangle", 0.12], [0.36, 0.4, 262, 200, "triangle", 0.12]],
    pause: [[0, 0.14, 620, 380, "sine", 0.12]],
    resume: [[0, 0.14, 380, 620, "sine", 0.12]],
    stop: [[0, 0.3, 300, 120, "triangle", 0.12]],
    pickup: [[0, 0.06, 880, 880, "square", 0.06], [0.06, 0.1, 1320, 1760, "square", 0.06]],
    laser: [[0, 0.18, 1800, 300, "sawtooth", 0.07]],
    launch: [[0, 0.35, 120, 520, "sawtooth", 0.08], [0, 0.35, 60, 200, "square", 0.05]],
    explode: [[0, 0.5, 180, 30, "sawtooth", 0.16], [0, 0.35, 90, 25, "square", 0.1]],
    skid: [[0, 0.4, 700, 500, "sawtooth", 0.05], [0.05, 0.35, 650, 420, "triangle", 0.05]],
    lap: [[0, 0.09, 784, 784, "square", 0.07], [0.1, 0.16, 1175, 1175, "square", 0.07]],
    shield: [[0, 0.25, 300, 900, "sine", 0.12]],
  };
  // Kids mode (LLNG-488): soft tones for what sounds like weapons, crashes or defeat.
  const KIDS_CUES = {
    attack: [[0, 0.1, 523, 523, "sine", 0.1], [0.1, 0.16, 659, 659, "sine", 0.1]],
    hit: [[0, 0.09, 700, 950, "sine", 0.12]],
    crash: [[0, 0.16, 520, 260, "sine", 0.12], [0.14, 0.16, 330, 520, "sine", 0.1]],
    explode: [[0, 0.14, 420, 900, "sine", 0.12], [0.08, 0.2, 800, 500, "triangle", 0.08]],
    laser: [[0, 0.12, 900, 620, "sine", 0.09]],
    launch: [[0, 0.22, 330, 660, "sine", 0.1]],
    lose: [[0, 0.16, 523, 523, "sine", 0.1], [0.16, 0.24, 440, 440, "sine", 0.1]],
    boost: [[0, 0.25, 400, 800, "sine", 0.09]],
    skid: [[0, 0.2, 600, 520, "sine", 0.07]],
    drop: [[0, 0.1, 420, 260, "sine", 0.12]],
  };
  const kids = () => typeof document !== "undefined" && Boolean(document.body?.classList.contains("kids-mode"));
  function cueFor(name, child = kids()) {
    const cue = CUES[name];
    if (!cue || !child) return cue;
    if (KIDS_CUES[name]) return KIDS_CUES[name];
    return cue.map(([start, length, from, to, wave, volume]) => [start, length, from, to, wave === "triangle" ? wave : "sine", volume]);
  }

  const listeners = new Set();
  let audio = null;
  const lastPlayed = {};

  function storage() {
    try { return typeof window !== "undefined" ? window.localStorage : null; } catch (_err) { return null; }
  }

  function enabled() {
    try { return storage()?.getItem(STORAGE_KEY) !== "0"; } catch (_err) { return true; }
  }

  function setEnabled(on) {
    try { storage()?.setItem(STORAGE_KEY, on ? "1" : "0"); } catch (_err) { /* private window */ }
    if (!on && audio) audio.suspend?.().catch?.(() => {});
    for (const listener of listeners) listener(Boolean(on));
  }

  function toggle() {
    setEnabled(!enabled());
    return enabled();
  }

  function onChange(listener) {
    listeners.add(listener);
    return () => listeners.delete(listener);
  }

  function context() {
    if (audio) return audio;
    const Context = typeof window !== "undefined" && (window.AudioContext || window.webkitAudioContext);
    if (!Context) return null;
    audio = new Context();
    return audio;
  }

  // The same cue within 40 ms plays once (several events for one moment).
  function play(name) {
    const cue = cueFor(name);
    if (!cue || !enabled()) return false;
    const ac = context();
    if (!ac) return false;
    if (ac.state === "suspended") ac.resume().catch(() => {});
    const now = ac.currentTime;
    if (lastPlayed[name] !== undefined && now - lastPlayed[name] < 0.04) return false;
    lastPlayed[name] = now;
    for (const [start, length, from, to, wave, volume] of cue) {
      const oscillator = ac.createOscillator();
      const gain = ac.createGain();
      const at = now + start;
      oscillator.type = wave;
      oscillator.frequency.setValueAtTime(from, at);
      if (to !== from) oscillator.frequency.exponentialRampToValueAtTime(Math.max(1, to), at + length);
      gain.gain.setValueAtTime(0.0001, at);
      gain.gain.exponentialRampToValueAtTime(volume, at + 0.01);
      gain.gain.exponentialRampToValueAtTime(0.0001, at + length);
      oscillator.connect(gain).connect(ac.destination);
      oscillator.start(at);
      oscillator.stop(at + length + 0.02);
    }
    return true;
  }

  const api = { CUES, KIDS_CUES, cueFor, STORAGE_KEY, enabled, setEnabled, toggle, onChange, play };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else window.MinigameSound = api;
})();
