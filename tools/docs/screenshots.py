"""Render the documentation screenshots from the real frontend.

Starts the demo backend (tools/docs/demo_backend.py) once per language, opens
the launcher page in a headless Chromium-based browser and drives it over the
DevTools protocol. The WebSocket client below is a minimal standard-library
implementation, so the tool needs no extra dependency, only a Chrome, Chromium,
Edge or Brave installation (the same browsers the launcher itself uses).

Output: docs/assets/screenshots/<locale>/<name>.webp plus sources.sha256, the
hash of all inputs. tests/core/test_docs_screenshots.py re-renders the images
whenever that hash no longer matches, so code changes refresh the docs.

Usage: python tools/docs/screenshots.py [--force] [--only party-tournament]
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.core.platform.browser import find_browser_executable  # noqa: E402
from tools.docs.demo_backend import DemoBackend  # noqa: E402

OUTPUT_DIR = REPO_ROOT / "docs" / "assets" / "screenshots"
STAMP_FILE = OUTPUT_DIR / "sources.sha256"
LOCALES = ("en", "de")
VIEWPORT = (1440, 900)

# Everything the screenshots depend on. A change to any of these files makes
# the stored images stale.
SOURCE_GLOBS = (
    "src/frontend/**/*",
    "src/core/party/*.py",
    "src/core/api/server.py",
    "src/core/catalog/repository.py",
    "tools/docs/*.py",
)

_TAB = "document.querySelector('[data-tab=\"{tab}\"]').click();"
_MINIGAME = "document.querySelector('[data-minigame=\"{game}\"]').click();"
# Party actions straight against the local API, for shots that need a live round.
_ACT = (
    "const act=(type,payload={})=>fetch('/party/action',{method:'POST',headers:{'Content-Type':'application/json'},"
    "body:JSON.stringify({type,payload})}).then(r=>r.json()).then(j=>j.result);"
)
# Metro Link: the first wagon arrives after a game week; attach it and show the running trains.
_LATER = {
    "metrolink": (
        "await new Promise(r=>setTimeout(r,62000));"
        "for(const tool of ['wagon0','double0','speed1','bus0']) await act('metrolink.play',{...p,tool,node:-1});"
        "for(const [tool,node] of [['pink',4],['pink',5],['gold',2],['gold',6]])"
        " await act('metrolink.play',{...p,tool,node});"
        "await new Promise(r=>setTimeout(r,3500));"
        "for(let i=0;i<300;i++){const c=(await act('metrolink.state')).round.board.convoys[0];"
        "if(c.progress===1&&c.duration>2)break;await new Promise(r=>setTimeout(r,100));}"
    ),
}
_SETTINGS = _TAB.format(tab="settings") + "document.getElementById('settings-nav-{category}').click();"

# name -> (JavaScript run before the shot, settle time in seconds)
SHOTS: dict[str, tuple[str, float]] = {
    # A page of its own (LLNG-597): the script only waits until the schedule page is on.
    "beamer": ("await new Promise(r=>setTimeout(r,2500));", 1.0),
    "library": (
        _TAB.format(tab="home")
        + "const c=[...document.querySelectorAll('.game-card')].find(n=>n.textContent.includes('0 A.D.'));"
        "(c.querySelector('button')||c).click();",
        2.5,
    ),
    # A running installation with its progress bar (LLNG-463).
    "library-installing": (
        _TAB.format(tab="home")
        + "const c=[...document.querySelectorAll('.game-card')].find(n=>n.textContent.includes('OpenTTD'));"
        "(c.querySelector('button')||c).click();",
        4.5,
    ),
    "party-dock": (
        _TAB.format(tab="home")
        + "const t=document.getElementById('party-dock-toggle');"
        "if(t.getAttribute('aria-expanded')!=='true')t.click();",
        1.5,
    ),
    "party-downloads": (_TAB.format(tab="downloads"), 1.5),
    "party-tournament": (
        _TAB.format(tab="tournament")
        + "const b=[...document.querySelectorAll('#tournament-list button')].find(n=>n.textContent.includes('Xonotic'));"
        "if(b)b.click();",
        1.5,
    ),
    # A question in LLNG's own dialog (LLNG-616), here before deleting a tournament.
    "dialog-confirm": (
        _TAB.format(tab="tournament")
        + "await new Promise(r=>setTimeout(r,1000));"
        "[...document.querySelectorAll('#tournament-panel button')].find(n=>n.parentElement&&/(Turnier löschen|Delete tournament)/.test(n.textContent)).click();",
        1.0,
    ),
    "party-minigames": (_TAB.format(tab="minigames") + _MINIGAME.format(game="rowstorm"), 1.5),
    # Rowstorm against bots (LLNG-403): the nine other fields, and the tab badges
    # that show where games are open.
    "party-rowstorm-bots": (
        _TAB.format(tab="minigames") + _MINIGAME.format(game="rowstorm") + _ACT +
        "await act('rowstorm.create');"
        "const id=(await act('rowstorm.state')).round.id;"
        "for(let i=0;i<4;i++) await act('rowstorm.add_bot',{round:id});"
        "await act('rowstorm.start',{round:id});",
        14.0,
    ),
    # A heat of bots, watched by the host from the chase camera of one rider.
    "party-glowtrail": (
        _TAB.format(tab="minigames") + _MINIGAME.format(game="glowtrail") + _ACT +
        "await act('glowtrail.create');"
        "const id=(await act('glowtrail.state')).round.id;"
        "for(let i=0;i<5;i++) await act('glowtrail.add_bot',{round:id});"
        "await act('glowtrail.leave',{round:id});"
        "await act('glowtrail.start',{round:id});",
        6.5,
    ),
    # The same kind of heat from the top-down camera (V twice from the chase camera).
    "party-glowtrail-top": (
        _TAB.format(tab="minigames") + _MINIGAME.format(game="glowtrail") + _ACT +
        "await act('glowtrail.create');"
        "const id=(await act('glowtrail.state')).round.id;"
        "for(let i=0;i<5;i++) await act('glowtrail.add_bot',{round:id});"
        "await act('glowtrail.leave',{round:id});"
        "await act('glowtrail.start',{round:id});"
        "for(let i=0;i<2;i++) document.getElementById('glowtrail-camera').click();",
        8.0,
    ),
    # Pulseball 2 against 2: the host and three bots; after the countdown a bot
    # takes over the host's dome, so the shot shows a real rally.
    "party-pulseball": (
        _TAB.format(tab="minigames") + _MINIGAME.format(game="pulseball") + _ACT +
        "await act('pulseball.create');"
        "const id=(await act('pulseball.state')).round.id;"
        "for(let i=0;i<3;i++) await act('pulseball.add_bot',{round:id});"
        "await act('pulseball.start',{round:id});"
        "await new Promise(r=>setTimeout(r,3500));"
        "await act('pulseball.leave',{round:id});"
        "await new Promise(r=>setTimeout(r,6000));",
        0.3,
    ),
    # Skidfire with the host and five bots; after the start a bot takes the
    # host's car and the camera follows it.
    "party-skidfire": (
        _TAB.format(tab="minigames") + _MINIGAME.format(game="skidfire") + _ACT +
        "await act('skidfire.create');"
        "const id=(await act('skidfire.state')).round.id;"
        "for(let i=0;i<5;i++) await act('skidfire.add_bot',{round:id});"
        "await act('skidfire.start',{round:id});"
        "await new Promise(r=>setTimeout(r,3500));"
        "await act('skidfire.leave',{round:id});"
        "await new Promise(r=>setTimeout(r,9000));",
        0.3,
    ),
    # A Skidfire race on one of the hairpin tracks, camera on the whole track.
    "party-skidfire-track": (
        _TAB.format(tab="minigames") + _MINIGAME.format(game="skidfire") + _ACT +
        "await act('skidfire.create');"
        "const id=(await act('skidfire.state')).round.id;"
        "for(let i=0;i<5;i++) await act('skidfire.add_bot',{round:id});"
        "await act('skidfire.configure',{round:id,track:'canyon',laps:3});"
        "await act('skidfire.start',{round:id});"
        "await new Promise(r=>setTimeout(r,3500));"
        "await act('skidfire.leave',{round:id});"
        "await new Promise(r=>setTimeout(r,12000));"
        "document.getElementById('skidfire-camera').click();"
        "await new Promise(r=>setTimeout(r,400));",
        0.3,
    ),
    # Skidfire before the start: the lobby shows the track the host picked.
    "party-skidfire-lobby": (
        _TAB.format(tab="minigames") + _MINIGAME.format(game="skidfire") + _ACT +
        "await act('skidfire.create');"
        "const id=(await act('skidfire.state')).round.id;"
        "for(let i=0;i<3;i++) await act('skidfire.add_bot',{round:id});"
        "await act('skidfire.configure',{round:id,track:'canyon',laps:3});"
        "await new Promise(r=>setTimeout(r,400));"
        "document.querySelector('[data-minigame=\"skidfire\"]').click();",
        0.6,
    ),
    # Swarm Watch: the host joins the waiting demo team and starts; the picture shows the first queen.
    **{
        "party-" + game: (
            _TAB.format(tab="minigames") + _ACT +
            f"const g='{game}', s=await act(g+'.state'), p={{round:s.round.id,room:s.room}};"
            "await act(g+'.start',p);"
            f"for(const [tool,node] of {moves!r}) await act(g+'.play',{{...p,tool,node}});"
            + _MINIGAME.format(game=game) + _LATER.get(game, ""), 1.4
        )
        for game, moves in {
            "metrolink": [["blue", 0], ["blue", 1], ["gold", 1], ["gold", 2], ["pink", 2], ["pink", 4], ["blue", 3], ["blue", 2], ["gold", 0], ["gold", 1]],
        }.items()
    },
    # Space Engineer: the host opens the saved demo colony, plans one more house and looks at it.
    "party-colony": (
        _TAB.format(tab="minigames") + _MINIGAME.format(game="colony") + _ACT +
        "const room=(await act('colony.create')).room;"
        "const id=(await act('colony.state',{room})).round.id;"
        "await act('colony.start',{room,round:id});"
        "await act('colony.plan',{room,round:id,kind:'habitat'});"
"await new Promise(r=>setTimeout(r,3000));"
        # Turn the view from the landing pad to the new building site.
        "const c=document.getElementById('colony-canvas');c.setPointerCapture=()=>{};"
        "for(const [type,x] of [['pointerdown',600],['pointermove',354],['pointerup',354]])"
        "c.dispatchEvent(new PointerEvent(type,{clientX:x,clientY:300,bubbles:true}));"
        "c.dispatchEvent(new WheelEvent('wheel',{deltaY:200,bubbles:true,cancelable:true}));"
        "await new Promise(r=>setTimeout(r,4000));",
        0.3,
    ),
    # The panel of a building (LLNG-621), here the shipyard with its ship stages; continues the round above.
    "party-colony-building": (
        "[...document.querySelectorAll('#colony-build button')]"
        ".find(b=>/▲ (Werft|Shipyard)/.test(b.textContent))?.click();"
        "await new Promise(r=>setTimeout(r,800));",
        0.6,
    ),
    "party-swarmwatch": (
        _TAB.format(tab="minigames") + _MINIGAME.format(game="swarmwatch") + _ACT +
        "const room=(await act('swarmwatch.rooms')).rooms[0].room;"
        "const id=(await act('swarmwatch.state',{room})).round.id;"
        "await act('swarmwatch.join',{room,round:id});"
        "await act('swarmwatch.start',{room,round:id});"
        "[...document.querySelectorAll('#swarmwatch-rooms button:not(.minigame-room-end)')].forEach(b=>b.click());"
        "await new Promise(r=>setTimeout(r,13500));",
        0.3,
    ),
    # The same game after that wave: the choice of an upgrade.
    "party-swarmwatch-pick": (
        _TAB.format(tab="minigames") + _MINIGAME.format(game="swarmwatch") + _ACT +
        "for(let i=0;i<250;i++){const s=await act('swarmwatch.state');"
        "if(s.round&&s.round.phase==='pick')break;await new Promise(z=>setTimeout(z,100));}"
        "document.querySelector('[data-minigame=\"swarmwatch\"]').click();"
        "await new Promise(r=>setTimeout(r,600));",
        0.3,
    ),
    # Glowtrail as it opens: the empty arena before anybody opened a round.
    "party-glowtrail-idle": (_TAB.format(tab="minigames") + _MINIGAME.format(game="glowtrail"), 0.8),
    # Arcfall: the protractor at the own turret while it is the host's turn, wind blowing.
    "party-arcfall-aim": (
        _TAB.format(tab="minigames") + _MINIGAME.format(game="arcfall") + _ACT +
        "await act('arcfall.create');"
        "const id=(await act('arcfall.state')).round.id;"
        "await act('arcfall.add_bot',{round:id});"
        "await act('arcfall.start',{round:id});"
        "for(let i=0;i<120;i++){const s=await act('arcfall.state');const r=s.round;"
        "const me=r.players.find(p=>p.client_id===s.client_id);"
        "if(r.phase==='aim'&&r.turn_slot===me.slot)break;await new Promise(z=>setTimeout(z,100));}"
        "document.querySelector('[data-minigame=\"arcfall\"]').click();"
        "await new Promise(r=>setTimeout(r,2200));",
        0.3,
    ),
    # The game list of Skidfire: games of other players next to the own one.
    "party-minigame-rooms": (
        _TAB.format(tab="minigames") + _MINIGAME.format(game="skidfire") + _ACT +
        "await act('skidfire.create');"
        "await new Promise(r=>setTimeout(r,300));"
        "document.querySelector('[data-minigame=\"skidfire\"]').click();",
        0.6,
    ),
    # Arcfall: the host against three bots; a bot aims for the host after the
    # start, so the picture shows a charge in flight or its crater.
    "party-arcfall": (
        _TAB.format(tab="minigames") + _MINIGAME.format(game="arcfall") + _ACT +
        "await act('arcfall.create');"
        "const id=(await act('arcfall.state')).round.id;"
        "for(let i=0;i<3;i++) await act('arcfall.add_bot',{round:id});"
        "await act('arcfall.start',{round:id});"
        "await act('arcfall.leave',{round:id});"
        "await new Promise(r=>setTimeout(r,6000));"
        "for(let i=0;i<80;i++){const r=(await act('arcfall.state')).round;"
        "if(r.phase==='flight')break;await new Promise(s=>setTimeout(s,100));}"
        "await new Promise(r=>setTimeout(r,700));",
        0.3,
    ),
    # Turfline (LLNG-649): the host drives loops among bots for a while, so there is ground to see.
    "party-turfline": (
        _TAB.format(tab="minigames") + _MINIGAME.format(game="turfline") + _ACT +
        "await act('turfline.create');"
        "const id=(await act('turfline.state')).round.id;"
        "for(let i=0;i<7;i++) await act('turfline.add_bot',{round:id});"
        "await act('turfline.start',{round:id});"
        "await new Promise(r=>setTimeout(r,3300));"
        "for(let i=0;i<150;i++){await act('turfline.steer',{round:id,angle:(i*0.22)%6.283,seq:i+1});"
        "await new Promise(r=>setTimeout(r,90));}",
        0.3,
    ),
    # The control bar (LLNG-387): a Glowtrail heat of bots, paused by the host.
    "party-minigame-paused": (
        _TAB.format(tab="minigames") + _MINIGAME.format(game="glowtrail") + _ACT +
        "await act('glowtrail.create');"
        "const id=(await act('glowtrail.state')).round.id;"
        "for(let i=0;i<4;i++) await act('glowtrail.add_bot',{round:id});"
        "await act('glowtrail.leave',{round:id});"
        "await act('glowtrail.start',{round:id});"
        "await new Promise(r=>setTimeout(r,4500));"
        "await act('glowtrail.pause',{round:id,paused:true});",
        1.5,
    ),
    # Mau-Mau with the host and two bots; the bots move until it is the host's turn.
    "party-maumau": (
        _TAB.format(tab="minigames") + _MINIGAME.format(game="cards") + _ACT +
        "document.querySelector('[data-cards-game=\"maumau\"]').click();"
        "await act('cards.create',{game:'maumau'});"
        "const tid=(await act('cards.state',{game:'maumau'})).table.id;"
        "for(let i=0;i<2;i++) await act('cards.add_bot',{game:'maumau',table:tid});"
        "await act('cards.start',{game:'maumau',table:tid});",
        4.0,
    ),
    # Rommé with three bots: the host draws and discards until the bots have melded.
    "party-romme": (
        _TAB.format(tab="minigames") + _MINIGAME.format(game="cards") + _ACT +
        "document.querySelector('[data-cards-game=\"romme\"]').click();"
        "await act('cards.create',{game:'romme'});"
        "const tid=(await act('cards.state',{game:'romme'})).table.id;"
        "for(let i=0;i<3;i++) await act('cards.add_bot',{game:'romme',table:tid});"
        "await act('cards.start',{game:'romme',table:tid});"
        "const go=m=>act('cards.move',{game:'romme',table:tid,move:m});"
        "for(let i=0;i<600;i++){await new Promise(z=>setTimeout(z,200));"
        "const tb=(await act('cards.state',{game:'romme'})).table;const p=tb.public;"
        "if(tb.status==='finished'){await act('cards.next',{game:'romme',table:tid});continue;}"
        "if(p.turn!==tb.my_seat)continue;"
        "if(p.phase==='draw'){if(p.melds.length>3)break;await go({type:'draw'});continue;}"
        "await go({type:'discard',card:tb.mine.drawn||tb.mine.hand[0]});}"
        "await new Promise(r=>setTimeout(r,600));",
        0.6,
    ),
    # Skat with two bots: the host passes in the bidding, a bot plays, and the
    # shot waits until the host has to play a card in the middle of a trick.
    "party-skat": (
        _TAB.format(tab="minigames") + _MINIGAME.format(game="cards") + _ACT +
        "document.querySelector('[data-cards-game=\"skat\"]').click();"
        "await act('cards.create',{game:'skat'});"
        "const tid=(await act('cards.state',{game:'skat'})).table.id;"
        "for(let i=0;i<2;i++) await act('cards.add_bot',{game:'skat',table:tid});"
        "await act('cards.start',{game:'skat',table:tid});"
        "for(let i=0;i<80;i++){"
        "const tb=(await act('cards.state',{game:'skat'})).table;const p=tb.public;"
        "if(tb.status==='finished'){await act('cards.next',{game:'skat',table:tid});continue;}"
        "if(p.turn===tb.my_seat){"
        "if(p.phase==='bidding'){await act('cards.move',{game:'skat',table:tid,move:{type:'pass'}});continue;}"
        "if(p.phase==='playing'&&p.trick.length>0)break;"
        "if(p.phase==='playing'){await act('cards.move',{game:'skat',table:tid,move:{type:'play',card:tb.mine.playable[0]}});continue;}}"
        "await new Promise(r=>setTimeout(r,500));}",
        1.5,
    ),
    "party-food": (_TAB.format(tab="food"), 1.5),
    # The LAN expenses and the fee per person below the tally (LLNG-605).
    "party-expenses": (
        _TAB.format(tab="food") + "await new Promise(r=>setTimeout(r,1500));"
        "document.getElementById('expenses-section').scrollIntoView();",
        1.5,
    ),
    "party-jukebox": (_TAB.format(tab="jukebox"), 1.5),
    "party-seats": (_TAB.format(tab="seats"), 1.5),
    "party-schedule": (_TAB.format(tab="schedule"), 1.5),
    # The editor of the running entry, opened the way a click does it.
    "party-schedule-edit": (
        _TAB.format(tab="schedule")
        + "await new Promise(r=>setTimeout(r,800));"
        "const e=document.querySelector('.schedule-entry.is-now');const r=e.getBoundingClientRect();"
        "for(const type of ['pointerdown','pointerup'])e.dispatchEvent(new PointerEvent(type,"
        "{bubbles:true,clientX:r.left+12,clientY:r.top+12,pointerId:1,button:0}));",
        1.5,
    ),
    "party-files": (_TAB.format(tab="files"), 1.5),
    "party-info": (_TAB.format(tab="info"), 1.5),
    "tools-netboot": (_TAB.format(tab="tools"), 2.5),
    # The console of the network boot section (LLNG-519).
    "tools-netboot-console": (
        _TAB.format(tab="tools")
        + "await new Promise(r=>setTimeout(r,3500));"
        "document.getElementById('tools-netboot-console').scrollIntoView();",
        2.0,
    ),
    "providers": (_TAB.format(tab="providers"), 1.5),
    "providers-repositories": (
        _TAB.format(tab="providers")
        + "document.getElementById('provider-tab-iroh-btn').click();"
        "await new Promise(r=>setTimeout(r,1500));"
        "document.querySelectorAll('.share-toggle')[1]?.click();"
        "document.getElementById('share-panel').scrollIntoView();",
        2.0,
    ),
    "party-diagnostics": (_TAB.format(tab="diag"), 1.5),
    # Client debugging switched on at the server (LLNG-409).
    "party-client-debugging": (
        _TAB.format(tab="diag") + _ACT + "await act('debug.set',{enabled:true});"
        "document.getElementById('diag-check').click();",
        2.0,
    ),
    "settings-look": (_SETTINGS.format(category="profile"), 1.2),
    "settings-library": (_SETTINGS.format(category="library"), 1.2),
    "settings-network": (_SETTINGS.format(category="network"), 1.2),
    # Devices and the kids list in the LAN party admin box (LLNG-475).
    "settings-kids": (
        _SETTINGS.format(category="server")
        + "await new Promise(r=>setTimeout(r,800));"
        "document.getElementById('game-lists-title').scrollIntoView();",
        1.2,
    ),
    # The server settings a client shows for a headless server (LLNG-510); the demo is a server, so the box is shown by hand.
    "settings-headless": (
        _SETTINGS.format(category="server")
        + "await new Promise(r=>setTimeout(r,800));"
        "const box=document.getElementById('server-remote');box.hidden=false;"
        "document.getElementById('server-remote-nickname').value='LLNG LAN-Box';"
        "document.getElementById('server-remote-library').value='/srv/lan';"
        "document.getElementById('server-remote-autosync').checked=true;"
        "document.getElementById('server-remote-stats').checked=true;"
        "document.getElementById('party-manage').hidden=false;"
        "const de=document.documentElement.lang==='de';"
        "document.getElementById('server-games').innerHTML=[['SuperTuxKart',de?'vollständig':'complete'],"
        "['Xonotic','42 %'],['0 A.D.',de?'nicht heruntergeladen':'not downloaded']].map(([n,w])=>"
        "`<li><span>${n} – ${w}</span><button type=button>${w==='42 %'?(de?'Stoppen':'Stop'):(de?'Herunterladen':'Download')}</button></li>`).join('');"
        "box.scrollIntoView();",
        1.2,
    ),
    # Bulwark stays last: the host cannot leave a cooperative game before the picture,
    # so it would show up in every later shot.
    # The lobby with the host's mana setting. The Bulwark shots share the host's
    # open game, so the order lobby, map, follow matters.
    "party-bulwark-lobby": (
        _TAB.format(tab="minigames") + _MINIGAME.format(game="bulwark") + _ACT +
        "await act('bulwark.create');"
        "const id=(await act('bulwark.state')).round.id;"
        "await act('bulwark.configure',{round:id,income:150});",
        1.5,
    ),
    # The upgrade tree dialog opened from the lobby (LLNG-541).
    "party-bulwark-tree": (
        _TAB.format(tab="minigames") + _MINIGAME.format(game="bulwark") + _ACT +
        "await act('bulwark.create');"
        "await new Promise(r=>setTimeout(r,1000));"
        "document.getElementById('bulwark-tree-open').click();",
        1.2,
    ),
    # Bulwark in the first wave: a wall, two towers and the attackers on their way.
    "party-bulwark": (
        _TAB.format(tab="minigames") + _MINIGAME.format(game="bulwark") + _ACT +
        "await act('bulwark.create');"
        "const id=(await act('bulwark.state')).round.id;"
        "await act('bulwark.start',{round:id});"
        "for(let y=8;y<=14;y++) await act('bulwark.build',{round:id,x:9,y:y,kind:'wall'});"
        "await act('bulwark.build',{round:id,x:10,y:14,kind:'gun'});"
        "await act('bulwark.build',{round:id,x:8,y:16,kind:'frost'});"
        "await act('bulwark.ready',{round:id});"
        "document.getElementById('bulwark-camera').click();",
        9.0,
    ),
    # The same defence seen by the follow camera next to the own figure.
    # A minigame filling the window, with all its controls (LLNG-487).
    "party-minigame-fullscreen": (
        _TAB.format(tab="minigames") + _MINIGAME.format(game="bulwark") + _ACT +
        "await act('bulwark.create');"
        "const id=(await act('bulwark.state')).round.id;"
        "await act('bulwark.start',{round:id});"
        "await new Promise(r=>setTimeout(r,800));"
        "document.getElementById('minigames-fullscreen').click();",
        2.5,
    ),
    "party-bulwark-follow": (
        _TAB.format(tab="minigames") + _MINIGAME.format(game="bulwark") + _ACT +
        # Start over in the game of the shot before and switch back from the map view.
        "await act('bulwark.create');"
        "await act('bulwark.reset',{round:(await act('bulwark.state')).round.id});"
        "const id=(await act('bulwark.state')).round.id;"
        "document.getElementById('bulwark-camera').click();"
        "for(let y=8;y<=14;y++) await act('bulwark.build',{round:id,x:9,y:y,kind:'wall'});"
        "await act('bulwark.build',{round:id,x:10,y:14,kind:'gun'});"
        "await act('bulwark.build',{round:id,x:8,y:16,kind:'frost'});"
        "await act('bulwark.ready',{round:id});",
        11.0,
    ),
    # A map with lakes and rocks (LLNG-527); last, because the next game of Bulwark keeps the map.
    "party-bulwark-map": (
        _TAB.format(tab="minigames") + _MINIGAME.format(game="bulwark") + _ACT +
        "await act('bulwark.create');"
        "const id=(await act('bulwark.state')).round.id;"
        "await act('bulwark.reset',{round:id});"
        "const rid=(await act('bulwark.state')).round.id;"
        "await act('bulwark.configure',{round:rid,map:'archipelago'});"
        "await act('bulwark.start',{round:rid});"
        "document.getElementById('bulwark-camera').click();"
        "await new Promise(r=>setTimeout(r,1500));",
        4.0,
    ),
}

_CLOSE_DOCK = (
    "const t=document.getElementById('party-dock-toggle');"
    "if(t&&t.getAttribute('aria-expanded')==='true')t.click();"
)


def source_hash() -> str:
    digest = hashlib.sha256()
    files = sorted({path for pattern in SOURCE_GLOBS for path in REPO_ROOT.glob(pattern) if path.is_file()})
    for path in files:
        if "__pycache__" in path.parts:
            continue
        digest.update(path.relative_to(REPO_ROOT).as_posix().encode())
        digest.update(b"\0")
        digest.update(path.read_bytes())
    return digest.hexdigest()


def is_current() -> bool:
    try:
        stored = STAMP_FILE.read_text(encoding="ascii").strip()
    except OSError:
        return False
    expected = [OUTPUT_DIR / locale / f"{name}.webp" for locale in LOCALES for name in SHOTS]
    return stored == source_hash() and all(path.is_file() for path in expected)


class DevTools:
    """Minimal DevTools protocol client over a raw WebSocket (RFC 6455, client side)."""

    def __init__(self, ws_url: str, timeout: float = 90.0) -> None:
        rest = ws_url.split("://", 1)[1]
        hostport, _, path = rest.partition("/")
        host, _, port = hostport.partition(":")
        self._sock = socket.create_connection((host, int(port)), timeout=timeout)
        key = base64.b64encode(os.urandom(16)).decode()
        self._sock.sendall(
            (f"GET /{path} HTTP/1.1\r\nHost: {hostport}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
             f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode()
        )
        response = b""
        while b"\r\n\r\n" not in response:
            chunk = self._sock.recv(4096)
            if not chunk:
                raise ConnectionError("devtools handshake closed")
            response += chunk
        header, _, self._buffer = response.partition(b"\r\n\r\n")
        if b" 101 " not in header.split(b"\r\n", 1)[0]:
            raise ConnectionError("devtools handshake rejected")
        self._next_id = 0

    def _recv_exact(self, count: int) -> bytes:
        while len(self._buffer) < count:
            chunk = self._sock.recv(max(65536, count - len(self._buffer)))
            if not chunk:
                raise ConnectionError("devtools connection closed")
            self._buffer += chunk
        data, self._buffer = self._buffer[:count], self._buffer[count:]
        return data

    def _send_frame(self, payload: bytes) -> None:
        # Client frames must be masked; text frame, FIN set.
        header = bytearray([0x81])
        length = len(payload)
        if length < 126:
            header.append(0x80 | length)
        elif length < 65536:
            header += bytes([0x80 | 126]) + struct.pack("!H", length)
        else:
            header += bytes([0x80 | 127]) + struct.pack("!Q", length)
        mask = os.urandom(4)
        header += mask
        self._sock.sendall(bytes(header) + bytes(b ^ mask[i % 4] for i, b in enumerate(payload)))

    def _recv_message(self) -> str:
        parts: list[bytes] = []
        while True:
            first, second = self._recv_exact(2)
            length = second & 0x7F
            if length == 126:
                length = struct.unpack("!H", self._recv_exact(2))[0]
            elif length == 127:
                length = struct.unpack("!Q", self._recv_exact(8))[0]
            mask = self._recv_exact(4) if second & 0x80 else b""
            payload = self._recv_exact(length)
            if mask:
                payload = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
            opcode = first & 0x0F
            if opcode == 0x8:
                raise ConnectionError("devtools connection closed")
            if opcode in (0x9, 0xA):  # ping/pong: not used by DevTools in practice
                continue
            parts.append(payload)
            if first & 0x80:
                return b"".join(parts).decode("utf-8")

    def call(self, method: str, **params) -> dict:
        self._next_id += 1
        call_id = self._next_id
        self._send_frame(json.dumps({"id": call_id, "method": method, "params": params}).encode())
        while True:
            message = json.loads(self._recv_message())
            if message.get("id") == call_id:
                if "error" in message:
                    raise RuntimeError(f"{method}: {message['error']}")
                return message.get("result", {})

    def evaluate(self, expression: str):
        result = self.call("Runtime.evaluate", expression=expression, returnByValue=True, awaitPromise=True)
        if result.get("exceptionDetails"):
            raise RuntimeError(f"page script failed: {result['exceptionDetails'].get('text')}: {expression[:120]}")
        return result.get("result", {}).get("value")

    def close(self) -> None:
        try:
            self._sock.close()
        except OSError:
            pass


def _wait_for(check, timeout: float, what: str):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = check()
        if value:
            return value
        time.sleep(0.2)
    raise TimeoutError(f"timed out waiting for {what}")


def _open_browser(browser: str, profile: Path) -> tuple[subprocess.Popen, DevTools]:
    process = subprocess.Popen(
        [browser, "--headless=new", "--remote-debugging-port=0", f"--user-data-dir={profile}",
         f"--window-size={VIEWPORT[0]},{VIEWPORT[1]}", "--hide-scrollbars", "--mute-audio",
         "--no-first-run", "--no-default-browser-check", "--disable-extensions",
         # Software WebGL, so the 3D minigame renders without a GPU.
         "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "about:blank"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    port_file = profile / "DevToolsActivePort"
    port = _wait_for(lambda: port_file.is_file() and port_file.read_text().split("\n", 1)[0].strip(), 20, "browser")
    targets = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=5).read())
    page = next(target for target in targets if target.get("type") == "page")
    return process, DevTools(page["webSocketDebuggerUrl"])


def _render_locale(browser: str, locale: str, names: list[str]) -> list[Path]:
    written: list[Path] = []
    backend = DemoBackend(locale).start()
    profile = Path(tempfile.mkdtemp(prefix="llng-shots-"))
    process, tools = _open_browser(browser, profile)
    try:
        tools.call("Page.enable")
        tools.call("Emulation.setDeviceMetricsOverride", width=VIEWPORT[0], height=VIEWPORT[1],
                   deviceScaleFactor=1, mobile=False)
        tools.call("Emulation.setFocusEmulationEnabled", enabled=True)
        tools.call("Page.addScriptToEvaluateOnNewDocument", source=(
            f"localStorage.setItem('llng.locale', {json.dumps(locale)});"
            "localStorage.setItem('llng.top_traffic_mode', 'line');"
        ))
        tools.call("Page.navigate", url=f"http://127.0.0.1:{backend.port}/")
        _wait_for(lambda: tools.evaluate("document.querySelectorAll('.game-card').length > 3"), 30, "game library")
        _wait_for(lambda: tools.evaluate("!document.getElementById('party-dock').hidden"), 20, "party connection")
        time.sleep(4)  # let the traffic chart collect a few samples
        target = OUTPUT_DIR / locale
        target.mkdir(parents=True, exist_ok=True)
        for name in [name for name in names if name != "beamer"] + [name for name in names if name == "beamer"]:
            script, settle = SHOTS[name]
            if name == "beamer":
                tools.call("Page.navigate", url=f"http://127.0.0.1:{backend.beamer().port}/?lang={locale}")
            tools.evaluate(f"(()=>{{{_CLOSE_DOCK}}})()" if name != "party-dock" else "0")
            # The shots share one page: leave the fullscreen an earlier one opened.
            tools.evaluate("document.body.classList.contains('minigame-fullscreen')&&document.getElementById('minigames-fullscreen').click()")
            tools.evaluate(f"(async()=>{{{script}}})()")
            time.sleep(settle)
            shot = tools.call("Page.captureScreenshot", format="webp", quality=82)
            path = target / f"{name}.webp"
            path.write_bytes(base64.b64decode(shot["data"]))
            written.append(path)
    finally:
        tools.close()
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
        backend.close()
        shutil.rmtree(profile, ignore_errors=True)
    return written


def render(names: list[str] | None = None, browser: str | None = None) -> list[Path]:
    """Render the screenshots; raises RuntimeError when no browser is installed."""
    browser = browser or os.environ.get("LLNG_DOCS_BROWSER") or find_browser_executable()
    if not browser:
        raise RuntimeError("no Chromium-based browser found (set LLNG_DOCS_BROWSER)")
    selected = names or list(SHOTS)
    unknown = [name for name in selected if name not in SHOTS]
    if unknown:
        raise ValueError(f"unknown screenshot: {', '.join(unknown)}")
    previous = os.getcwd()
    os.chdir(REPO_ROOT)  # the API serves the frontend relative to the working directory
    try:
        written = [path for locale in LOCALES for path in _render_locale(browser, locale, selected)]
    finally:
        os.chdir(previous)
    if names is None:
        STAMP_FILE.write_text(source_hash() + "\n", encoding="ascii")
    return written


def main() -> int:
    parser = argparse.ArgumentParser(description="Render documentation screenshots")
    parser.add_argument("--force", action="store_true", help="render even when the images are current")
    parser.add_argument("--only", action="append", help="render only this screenshot (repeatable)")
    args = parser.parse_args()
    if not args.force and not args.only and is_current():
        print("screenshots are current")
        return 0
    for path in render(args.only):
        print(path.relative_to(REPO_ROOT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
