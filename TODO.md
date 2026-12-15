- [x] LLNG-435 Glowtrail: the chase camera swings softly after a turn (exponential easing, about 0.45 s) instead of snapping, and walls fade like in Tron: 120 cells long, the old end vanishes and is no obstacle any more (server `_expire_trails_locked`, tick field `expired`), crashed bikes dissolve 4 cells per tick and keep the crash cell; the client rebuilds the fixed walls every tick and slides the tail per frame.
## Scope and Constraints
- Target platforms: Windows and Linux.
- Distribution model: fully runnable package with bundled runtime tools in `vendor/bin`.
- Dependency policy: prefer standard library and small, auditable dependencies; avoid heavy frameworks unless there is a clear payoff.
- Languages: all user-facing features must ship in English and German at the same time.

## LAN Party Features
- [ ] LLNG-350 Statistics and LAN awards: playtime per game and per player during the event (from launch tracking, opt-out per client), end-of-event awards (for example most played game, night owl, most games tried), exportable summary.
