"""Comptes et export, technique, jeux, voix, plein écran, voyant du métronome et visites guidées."""
import json, sys
from playwright.sync_api import sync_playwright

URL = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8765/piano/"
FAUX = """
const port={name:'Piano test',onmidimessage:null};window.__send=(...d)=>port.onmidimessage?.({data:d});
Object.defineProperty(navigator,'requestMIDIAccess',{value:async()=>({inputs:new Map([['1',port]])})});
window.__dit=[];window.SpeechSynthesisUtterance=function(t){this.text=t};
Object.defineProperty(window,'speechSynthesis',{value:{speaking:false,getVoices:()=>[],cancel(){},speak(u){__dit.push(u.text)},addEventListener(){}}});
"""
JOUER = """async max=>{const nap=()=>new Promise(r=>setTimeout(r,6)),t0=performance.now(),q=__t.jeu;
while(__t.jeu===q&&performance.now()-t0<max&&!(q.fini=(!q.run&&q.sc>0))){
 if(q.run&&!q.wait){if(q.id=='pluie'){const g=q.gt[0];if(g&&q.sc<8){__send(0x90,g.m,90);__send(0x80,g.m,0)}}
  else if(q.id=='echo'){if(q.ecoute){const m=q.seq.length>3?99:q.seq[q.k];__send(0x90,m,90);__send(0x80,m,0)}}
  else if(q.sc<12)for(const m of q.set||[]){__send(0x90,m,90);__send(0x80,m,0)}
  else q.t0-=1000}
 await nap()}return{sc:q.sc,fini:!q.run}}"""

with sync_playwright() as p:
    b = p.chromium.launch(args=["--autoplay-policy=no-user-gesture-required"])
    page = b.new_context(viewport={"width": 400, "height": 800}, accept_downloads=True).new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.add_init_script(FAUX)
    # une ancienne sauvegarde (avant les comptes) doit être reprise
    page.goto(URL, wait_until="domcontentloaded")
    page.evaluate("()=>{localStorage.clear();localStorage.setItem('piano-v1',JSON.stringify({best:{joieRwait:91},les:{p1:100},sco:false,lat:70}))}")
    page.reload(wait_until="domcontentloaded")
    assert page.evaluate("[__t.acc.l.length,__t.conf.best.joieRwait,__t.conf.lat,__t.conf.sco]") == [1, 91, 70, True]

    # visites guidées : jusqu'au bout
    page.click("#hT")
    n = 0
    while page.is_visible("#tu"):
        page.click("#tuN"); n += 1; assert n < 12
    assert n == 7 and page.is_hidden("#hT")
    page.click('[data-t="tInst"]'); page.click("#sMidi")
    page.click('[data-t="tSongs"]'); page.click('.song:has-text("Hymne")')
    page.wait_for_selector("#tu:not([hidden])")
    while page.is_visible("#tu"): page.click("#tuN")
    assert page.is_visible("#score")

    # voix : annonce la première note attendue (mi), puis se tait quand elle est jouée
    page.evaluate("__dit.length=0"); page.click("#go"); page.wait_for_function("__dit.length")
    assert page.evaluate("__dit[0]") == "mi", page.evaluate("__dit")
    # plein écran : le menu disparaît, même en portrait, puis revient
    page.click("#fBtn"); assert page.is_hidden("#top") and page.is_visible("#fx") and page.is_visible("#cv")
    page.click("#fX"); assert page.is_visible("#top")
    # voyant du métronome
    page.click('[data-m="tempo"]'); page.click("#go"); page.wait_for_selector("#vm:not([hidden])")
    assert page.locator("#vm i").count() == 4 and page.locator("#vm .on").count() == 1
    page.click("#back")

    # technique : chaque exercice s'ouvre, doigtés présents, mesures justes, partition dessinable
    bad = page.evaluate("""()=>__t.TECH.flatMap(s=>{const D=__t.staves(s),x=new DOMParser().parseFromString(__t.lineXml(s,D,0,s.bars.length-1),'text/xml');let e=x.querySelector('parsererror')?1:0;
[...x.querySelectorAll('measure')].forEach((m,j)=>{for(const k of['1','2']){let t=0;m.querySelectorAll('note').forEach(n=>{if(n.querySelector('staff').textContent==k&&!n.querySelector('chord'))t+=+n.querySelector('duration').textContent});if(t!=s.bq[j]*24)e++}});
return e||s.notes.some(n=>!(n.f>0&&n.f<6))||!x.querySelector('fingering')?[s.id]:[]})""")
    print("technique :", page.evaluate("__t.TECH.length"), "exercices, en erreur :", bad)
    assert not bad
    page.click('[data-t="tLes"]'); page.click('[data-v="vTec"]'); page.click(".tc >> nth=0"); assert page.is_visible("#cv"); page.click("#back")

    # jeux
    page.click('[data-t="tGame"]')
    for j, i in (("eclair", 2), ("lecture", 2), ("accord", 2), ("echo", 0), ("pluie", 1)):
        page.click(f'[data-j="{j}"][data-i="{i}"]'); page.click("#gGo")
        r = page.evaluate(JOUER, 70000)
        print("jeu", j, r, page.inner_text("#gP"))
        assert r["fini"] and r["sc"] >= 3 and page.evaluate("([j,i])=>__t.conf.jeux[j+i]", [j, i]) == r["sc"]
        page.click("#gBack")

    # comptes : séparés, exportés, puis restaurés sur un « autre appareil »
    page.click('[data-t="tInst"]')
    page.fill("#accN", "Léa <b>"); page.click("#accA button")
    assert page.evaluate("[__t.acc.l.length,Object.keys(__t.conf.best).length,__t.conf.lat]") == [2, 0, 70]
    page.evaluate("__t.conf.best.luneRwait=88"); page.click("#accL button >> nth=0")
    assert page.evaluate("__t.conf.best.joieRwait") == 91
    page.click('summary:has-text("Renommer")')
    with page.expect_download() as d: page.click("#exT")
    path = d.value.path(); data = json.load(open(path)); print("export :", d.value.suggested_filename, len(data["comptes"]), "comptes")
    assert len(data["comptes"]) == 2 and "cal" not in data["comptes"][0]["st"]
    data["comptes"][0]["st"]["best"]["joieRwait"] = 40; data["comptes"][0]["st"]["best"]["luneRwait"] = 77; data["comptes"][1]["st"]["best"]["x"] = "<img src=x>"
    page.evaluate("localStorage.clear()"); page.evaluate("v=>{localStorage.setItem('piano-comptes',v[0]);localStorage.setItem('piano-v1:'+v[1],v[2])}", [json.dumps({"cur": data["comptes"][0]["id"], "l": [{"id": data["comptes"][0]["id"], "n": "Moi", "k": 0}]}), data["comptes"][0]["id"], json.dumps({"best": {"joieRwait": 91}})])
    page.reload(wait_until="domcontentloaded"); page.click('[data-t="tInst"]')
    page.set_input_files("#exI", files=[{"name": "e.json", "mimeType": "application/json", "buffer": json.dumps(data).encode()}])
    page.wait_for_function("__t.acc.l.length==2"); page.wait_for_function("document.getElementById('accM').textContent")
    print(page.inner_text("#accM"))
    assert page.evaluate("[__t.conf.best.joieRwait,__t.conf.best.luneRwait]") == [91, 77]
    page.click("#accL button >> nth=1")
    assert page.evaluate("[__t.conf.best.luneRwait,'x' in __t.conf.best]") == [88, False] and page.locator("#accL b").count() == 0
    page.set_input_files("#exI", files=[{"name": "e.json", "mimeType": "application/json", "buffer": b"{}"}])
    page.wait_for_function("document.getElementById('accM').textContent.includes('pas un export')")
    assert not errors, errors
    b.close()
print("OK")
