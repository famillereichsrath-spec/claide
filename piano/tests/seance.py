"""Échauffement, mesures difficiles, partition colorée, jeu libre, moniteur micro et mascotte fixe."""
import json, sys
from playwright.sync_api import sync_playwright

URL = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8765/piano/"
# joue le morceau en cours ; faute(i) : indices de groupes où l'on se trompe d'abord
JOUER = """async([fautes,max])=>{const nap=()=>new Promise(r=>setTimeout(r,8)),t0=performance.now(),S=__t.s.S;let i=0,vu=null;
while(__t.s.on&&__t.s.S===S&&performance.now()-t0<60000&&i<max){const s=__t.s,g=s.G[s.gi];if(g&&g!==vu&&g.t-s.T<.2){vu=g;if(fautes.includes(i)){const f=g.x[0].m+1;__t.on(f);__t.off(f)}for(const n of g.x){__t.on(n.m);__t.off(n.m)}i++}await nap()}return i}"""

with sync_playwright() as p:
    b = p.chromium.launch(args=["--autoplay-policy=no-user-gesture-required"])
    page = b.new_page(viewport={"width": 400, "height": 800})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(URL, wait_until="domcontentloaded")
    page.evaluate("()=>{localStorage.clear()}"); page.reload(wait_until="domcontentloaded")
    page.wait_for_function("__t.cat.length>500"); page.evaluate("()=>{__t.conf.visJ=1;__t.conf.voix=false;__t.conf.vnote=false}")

    # écrans vides : la mascotte fixe, bien chargée
    page.click('[data-t="tInst"]'); page.wait_for_function("document.querySelector('#pir img')?.naturalWidth>100"); assert page.is_hidden("#pirB")
    page.click('[data-t="tSongs"]'); page.click('[data-v="vMine"]'); assert page.locator("#rec img").count() == 1; page.click('[data-v="vCat"]')

    # erreurs gardées par mesure, même si on quitte avant la fin ; partition verte et rouge
    page.click('.song:has-text("Hymne") >> nth=0'); page.wait_for_selector("#sLines svg"); page.click("#go")
    assert page.evaluate(JOUER, [[1, 5, 6], 14]) == 14
    page.wait_for_function("document.querySelectorAll('#sLines .nok').length>0")
    page.click("#back")
    P = page.evaluate("__t.pires(9)"); print("difficiles :", [(x["id"], x["i"], x["h"], x["e"]) for x in P])
    assert [(x["id"], x["i"], x["h"]) for x in P] == [("joie", 1, "R"), ("joie", 0, "R")]

    # rejouer : les deux passages s'enchaînent ; réussis, ils disparaissent de la liste
    page.click('[data-t="tInst"]'); page.click("#pirB")
    for k in range(2):
        page.wait_for_selector("#dSe[open]"); page.click("#seG"); page.wait_for_function("__t.s.on")
        assert page.evaluate("[__t.s.A,__t.s.B]") == ([0, 1] if k == 0 else [0, 0])
        if k == 0:
            page.evaluate(JOUER, [[], 2]); page.wait_for_function("document.querySelectorAll('#sLines .nok').length==2&&!document.querySelector('#sLines .nko')", timeout=8000)
        page.evaluate(JOUER, [[], 99]); page.wait_for_selector("#dSe[open]", timeout=8000)
    assert "terminé" in page.inner_text("#seT"); page.click("#seG")
    assert page.evaluate("__t.pires(9).length") == 0 and page.is_hidden("#play") and page.evaluate("__t.se") is None

    # échauffement complet, sans toucher aux boutons : gamme, jeu, passage
    page.click('[data-t="tHome"]'); page.click("#hE"); titres = []
    for k in range(3):
        page.wait_for_selector("#dSe[open]"); titres.append(page.inner_text("#seT"))
        page.wait_for_selector("#dSe:not([open])", state="attached", timeout=8000)
        if k == 1:
            page.wait_for_function("__t.jeu?.run", timeout=9000); assert page.evaluate("__t.jeu.dur") == 40
            page.evaluate("()=>{for(const m of __t.jeu.set){__t.on(m);__t.off(m)}__t.jeu.t0-=40000}")
            page.wait_for_selector("#dSe[open]", timeout=8000)
        else:
            for _ in range(3):
                if page.evaluate("__t.s.on"): page.evaluate(JOUER, [[], 99])
                page.wait_for_timeout(1700)
                if page.evaluate("document.getElementById('dSe').open"): break
    print("échauffement :", titres, "/", page.inner_text("#seP").replace("\n", " ; "))
    assert titres[0].startswith("Gamme") and "terminé" in page.inner_text("#seT") and page.locator("#seP span").count() == 3
    page.click("#seG"); page.click('[data-t="tHome"]'); assert "Fait aujourd" in page.inner_text("#hE")
    # arrêt en cours de route : plus rien ne s'enchaîne
    page.click("#hE"); page.click("#seX"); page.wait_for_timeout(4500); assert page.is_hidden("#play") and page.evaluate("__t.se") is None
    page.click("#hE"); page.click("#seG"); page.wait_for_function("__t.s.on"); page.click("#back"); page.wait_for_timeout(1500); assert page.evaluate("__t.se") is None and page.is_visible("#tHome")

    # données abîmées dans un export : ignorées
    r = page.evaluate("""()=>{const a=__t.fusion({best:{},les:{},jeux:{},j:{},train:{},dur:{}},{dur:{'joie|R':{t:5,b:{3:.5,x:1,4:9}},'<b>|R':{t:1,b:{1:1}},'lune|L':null}});return a.dur}""")
    assert r == {"joie|R": {"t": 5, "b": {"3": .5}}}, r

    # noms d'accords
    A = {"60,64,67": "Do majeur", "64,67,72": "Do majeur, basse mi", "57,60,64": "La mineur", "67,71,74,77": "Sol 7", "58,62,65": "Si♭ majeur", "60,65,67": "Do sus 4", "59,62,65": "Si diminué", "61,64,68": "Do♯ mineur", "60,61,62": None}
    for k, v in A.items():
        r = page.evaluate("m=>{const a=__t.nomAccord(m);return a&&a.n+(a.b?', '+a.b:'')}", [int(x) for x in k.split(",")]); assert r == v, (k, r)
    page.click('[data-t="tGame"]'); page.click('[data-j="libre"]')
    page.evaluate("()=>{__t.on(60);__t.on(64);__t.on(67)}"); assert page.inner_text("#gP") == "Do majeur"
    page.evaluate("()=>{[60,64,67].forEach(__t.off);__t.on(69)}"); assert page.inner_text("#gP") == "La"; page.evaluate("__t.off(69)"); page.click("#gBack")

    # moniteur micro : tout le clavier, puis un son en direct 12 cents trop haut
    r = page.evaluate("""()=>{const r=[];for(let m=21;m<=108;m++){const sr=48000,f=440*2**((m-69)/12),x=new Float32Array(8192);for(let h=1;h<=8&&h*f<sr/2;h++)for(let i=0;i<8192;i++)x[i]+=Math.sin(2*Math.PI*h*f*i/sr+h)/h;const p=__t.pitch(x,sr,1,1);if(p==null||Math.abs(p-m)>.2)r.push([m,p])}return r}""")
    print("moniteur, notes mal lues :", r); assert not r
    page.evaluate("""()=>{const a=__t.audio(),d=a.createGain();__t.pickSrc('mic','');__t.micFrom(d);const o=a.createOscillator();o.type='triangle';o.frequency.value=440*2**(12/1200);const v=a.createGain();v.gain.value=.2;o.connect(v);v.connect(d);o.start();window.__o=o}""")
    page.click('[data-t="tInst"]'); page.wait_for_function("/^\\+1[0-4] cents, un peu haut$/.test(document.getElementById('moP').textContent)")
    assert page.inner_text("#moN") == "La 3"; page.evaluate("__o.stop()"); page.wait_for_function("document.getElementById('moN').textContent=='…'")
    page.click("#sTouch"); assert page.is_hidden("#mon")
    assert not errors, errors
    b.close()
print("OK")
