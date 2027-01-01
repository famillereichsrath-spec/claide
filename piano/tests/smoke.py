"""Joue Frère Jacques avec un clavier MIDI simulé, avec puis sans fausse note, et vérifie le score."""
import sys
from playwright.sync_api import sync_playwright

URL = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8765/piano/"
FAKE = """
const port={name:'Piano test',onmidimessage:null};window.__send=(...d)=>port.onmidimessage?.({data:d});
Object.defineProperty(navigator,'requestMIDIAccess',{value:async()=>({inputs:new Map([['1',port]])})});
"""
BOT = """async wrong=>{const nap=()=>new Promise(r=>setTimeout(r,8)),t0=performance.now();
while(__t.s.on&&performance.now()-t0<60000){const s=__t.s,g=s.G[s.gi];if(g&&g.t-s.T<.03){
if(wrong){wrong--;__send(0x90,g.x[0].m+1,90);__send(0x80,g.x[0].m+1,0)}
for(const n of [...g.x]){__send(0x90,n.m,90);__send(0x80,n.m,0)}}await nap()}
return {score:__t.s.score,extra:__t.s.extra,on:__t.s.on}}"""

with sync_playwright() as p:
    b = p.chromium.launch(args=["--autoplay-policy=no-user-gesture-required"])
    page = b.new_page(viewport={"width": 400, "height": 800})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.add_init_script(FAKE)
    page.goto(URL, wait_until="domcontentloaded")
    page.wait_for_function("document.querySelectorAll('.song').length === 57")
    page.click("#sMidi")
    page.wait_for_function("document.getElementById('srcMsg').textContent.includes('Piano test')")
    for wrong in (0, 2):
        page.click('.song:has-text("Frère Jacques")')
        page.click("#go")
        r = page.evaluate(BOT, wrong)
        print(wrong, "fausse(s) note(s) :", r)
        assert not r["on"] and r["extra"] == wrong and (r["score"] == 100) == (wrong == 0)
        page.click("#rBack")
    # entraînement guidé : main droite, main gauche, puis deux mains
    page.click('.song:has-text("Frère Jacques")')
    page.click('[data-h="B"]')
    page.click('[data-m="train"]')
    page.click("#go")
    hands = page.evaluate("""async()=>{const seen=[],nap=()=>new Promise(r=>setTimeout(r,8)),t0=performance.now();
while(__t.tr.i<4&&performance.now()-t0<90000){const s=__t.s,i=__t.tr.i;seen[i]=__t.tr.L[i].h+__t.tr.L[i].m;
if(s.mode=='wait'){const g=s.G[s.gi];if(g&&g.t-s.T<.03)for(const n of [...g.x]){__send(0x90,n.m,90);__send(0x80,n.m,0)}}
else for(const g of s.G)for(const n of g.x)if(!n.s&&g.t<=s.T&&g.t>s.T-.1){__send(0x90,n.m,90);__send(0x80,n.m,0)}
await nap()}return seen}""")
    print("entraînement :", hands)
    assert hands == ["Rwait", "Lwait", "Bwait", "Btempo"]
    # partition : chaque ligne dessinée, toutes les mesures complètes
    page.click("#back")
    page.fill("#q", "marche turque")
    page.click(".song")
    page.click("#sBtn")
    page.wait_for_function("__t.sc && __t.sc.R.filter(Boolean).length >= 4", timeout=30000)
    bad = page.evaluate("""()=>{const q=__t.sc,S=q.S;let n=0;q.L.forEach(([a,b])=>{const x=new DOMParser().parseFromString(__t.lineXml(S,q.D,a,b),'text/xml');
[...x.querySelectorAll('measure')].forEach((m,j)=>{for(const k of['1','2']){let s=0;m.querySelectorAll('note').forEach(e=>{if(e.querySelector('staff').textContent==k&&!e.querySelector('chord'))s+=+e.querySelector('duration').textContent});if(s!=Math.round(S.bq[a+j]*24))n++}})});
return n+q.R.filter(l=>l&&l.bad).length}""")
    print("partition, mesures ou lignes fausses :", bad)
    assert bad == 0 and page.locator("#sLines svg").count() > 0
    assert not errors, errors
    b.close()
print("OK")
