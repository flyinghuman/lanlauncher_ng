"""Render one server snapshot on two devices with different local preferences."""

import json
from pathlib import Path
import shutil
import subprocess
import unittest

from src.core.party.coop import GAMES

APP = Path(__file__).resolve().parents[2] / "src/frontend/app"
SCRIPT = r"""
const assert=require("node:assert/strict");
const data=JSON.parse(require("fs").readFileSync(0,"utf8"));
global.window={MinigameControls:{create:()=>({applyText(){},update(){}}),flowText:()=>""}};
require("./minigames/coop.js");
function element(){
  return {style:{}, dataset:{},classList:{toggle(){}},children:[],
    addEventListener(k,f){this[k]=f},setAttribute(){},append(b){this.children.push(b)},
    prepend(){},replaceChildren(){this.children=[]},querySelector(){return null},
    getBoundingClientRect(){return {left:0,top:0,width:100,height:50}},
    getContext(){return new Proxy({createLinearGradient:()=>({addColorStop(){}}),createRadialGradient:()=>({addColorStop(){}})}, {get:(a,k)=>a[k]||(()=>{})})}};
}
async function render(name,board,kids,dict){
  const boxes={}, calls=[];
  global.document={getElementById:k=>boxes[k]??=element(),createElement:element,querySelector:element};
  const ctx={t:k=>{assert.ok(dict[k],k);return kids&&dict[k+"_kids"]||dict[k]},
    kids:()=>kids,isActive:()=>true,onPartyEvent(){},room:()=>"abc",
    partyAction:async(key,payload)=>{
      if(payload) calls.push([key,payload]);
      return {client_id:"a",round:{id:"r",status:"running",players:[{name:"A",client_id:"a"}],board}};
    }};
  const game=window.CoopGames.create(name,ctx);
  game.bind();
  await game.load();
  const sites=boxes[name+"-stage"].children.flatMap(b=>[b,...b.children]).filter(b=>b.dataset.site!==undefined);
  assert.equal(sites.length,board.nodes.length);
  sites[0].onclick();
  return {calls,sites:sites.map(b=>[b.style,b.disabled]),rules:boxes[name+"-rules"].textContent};
}
(async()=>{
  const {zoomAt,laneOffset}=window.CoopGames;
  // The point under the pointer stays; the map never leaves the frame; 1x to 3x.
  const zoomed=zoomAt({s:1,x:0,y:0},0.5,0.5,2);
  assert.deepEqual(zoomed,{s:2,x:-0.5,y:-0.5});
  assert.deepEqual(zoomAt(zoomed,0,0,10),{s:3,x:-0.75,y:-0.75});
  assert.deepEqual(zoomAt(zoomed,1,1,0.1),{s:1,x:0,y:0});
  const map={nodes:[{x:10,y:50},{x:60,y:50}],links:[[0,1,"blue"],[1,0,"gold"]]};
  assert.deepEqual([laneOffset(map,0,1,"blue").y,laneOffset(map,1,0,"gold").y],[-8,8]);
  assert.deepEqual(laneOffset({...map,links:[[0,1,"blue"]]},0,1,"blue"),{x:0,y:0});
  for(const name of window.CoopGames.names){
    for(const dict of data.locales){
      const a=await render(name,data.games[name],false,dict),b=await render(name,data.games[name],true,dict);
      assert.deepEqual(a.calls,b.calls);
      assert.deepEqual(a.sites,b.sites);
      assert.notEqual(a.rules,b.rules);
    }
  }
})().catch(err=>{console.error(err);process.exitCode=1});
"""


class CoopUITests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node required for frontend checks")
    def test_parallel_kids_mode(self):
        games = {}
        for key, rules in GAMES.items():
            board = rules()
            board.join(["a"])
            if key == "metrolink":
                # A running train with a double-deck wagon, so trains and their list are drawn.
                for node in (0, 1):
                    board.play("a", "blue", node, ["a"])
                board.data["depot"] = 1
                board.play("a", "wagon0", -1, ["a"])
                board.play("a", "double0", -1, ["a"])
                board.data["time"] = 1
                board.step()
            games[key] = board.data
        locales = [
            json.loads((APP / "locales" / lang / "ui.json").read_text())
            for lang in ("de", "en")
        ]
        subprocess.run(
            ["node", "-e", SCRIPT],
            cwd=APP,
            text=True,
            check=True,
            input=json.dumps(dict(games=games, locales=locales)),
        )
