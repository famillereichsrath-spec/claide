"""Import de fichiers amateurs, correction de notes et calibrage du micro avec un piano simulé."""
import json, random, struct, sys, tempfile, pathlib
from playwright.sync_api import sync_playwright

URL = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8765/piano/"
random.seed(3)

def vl(n):
    b = [n & 127]; n >>= 7
    while n: b.insert(0, (n & 127) | 128); n >>= 7
    return bytes(b)

def track(notes, prog=0, ch=0, name="", head=b""):
    ev = [(t, bytes([0x90 | ch, m, 80])) for t, d, m in notes] + [(t + d, bytes([0x80 | ch, m, 0])) for t, d, m in notes]
    ev.sort(key=lambda e: (e[0], e[1][0]))
    d, k = b"\0\xff\x03" + vl(len(name)) + name.encode() + head + b"\0" + bytes([0xC0 | ch, prog]), 0
    for t, e in ev: d += vl(t - k) + e; k = t
    d += b"\0\xff\x2f\0"
    return b"MTrk" + struct.pack(">I", len(d)) + d

def midi(*tr): return b"MThd" + struct.pack(">IHHH", 6, 1, len(tr), 480) + b"".join(tr)

mel = [(i * 480, 440, m) for i, m in enumerate([60, 62, 64, 65, 67, 65, 64, 62] * 4)]
bas = [(i * 960, 900, m) for i, m in enumerate([36, 43] * 8)]
live = [(int(200 + t * 0.83 + random.gauss(0, 14)), 300, m) for t, _, m in mel + bas]
F = {
    "orchestre.mid": midi(track(mel, 73, 0, "Flute"), track(bas, 33, 1, "Bass"), track([(t, 200, 72) for t, _, _ in mel], 48, 2, "Strings"), track(mel, 0, 9, "Drums")),
    "une_piste.mid": midi(track(mel + bas)),
    "en direct.mid": midi(track(live)),
    "coupe.mid": midi(track(mel), track(bas))[:-60],
    "texte.mid": b"pas un midi",
}
d = pathlib.Path(tempfile.mkdtemp())
for n, b in F.items(): (d / n).write_bytes(b)

PIANO = """async()=>{const nap=m=>new Promise(r=>setTimeout(r,m)),ac=__t.audio(),g=ac.createGain();g.gain.value=.2;
const nb=ac.createBuffer(1,ac.sampleRate*2,ac.sampleRate),x=nb.getChannelData(0);for(let i=0;i<x.length;i++)x[i]=(Math.random()-.5)*.002;const ns=ac.createBufferSource();ns.buffer=nb;ns.loop=true;ns.connect(g);ns.start();
__t.pickSrc('mic','');__t.micFrom(g);const play=(...m)=>m.map(k=>__t.tone(k+.18,.9,.8,g)),D=45;
document.getElementById('calB').click();await nap(300);document.getElementById('cOk').click();const t0=performance.now(),seen=[];let last='',bt=0,wrong=true;
while(__t.cal&&__t.cal.st!='end'&&performance.now()-t0<60000){const c=__t.cal,k=c.st+c.i;
 if(c.st=='note'&&k!=last){last=k;await nap(500);if(wrong){wrong=false;play(72);await nap(1300);seen.push(document.getElementById('cIns').textContent)}play([60,48,72][c.i]);await nap(1100)}
 else if(c.st=='chord'&&k!=last){last=k;await nap(900);play(60,64,67);await nap(1200)}
 else if(c.st=='beat'){const e=performance.now()-c.t0,n=Math.floor((e-D)/750);if(n>bt&&n>1){bt=n;play(60)}await nap(4)}
 else await nap(20)}
await nap(900);play(67);await nap(700);seen.push(document.getElementById('cIns').textContent);document.getElementById('cOk').click();return {cal:__t.conf.cal,seen}}"""

with sync_playwright() as p:
    b = p.chromium.launch(args=["--autoplay-policy=no-user-gesture-required"])
    page = b.new_page(viewport={"width": 400, "height": 800})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(URL, wait_until="domcontentloaded")
    page.wait_for_function("__t.cat.length > 500")
    page.evaluate("__t.conf.visJ=1"); page.click('[data-t="tSongs"]'); page.click('[data-v="vMine"]')

    def roles(): return page.eval_on_selector_all("#iP select", "s=>s.map(x=>x.value)")
    page.set_input_files("#file", d / "orchestre.mid")
    page.wait_for_selector("#dImp[open]")
    assert roles() == ["R", "L", "A"], roles()
    assert "batterie" in page.inner_text("#iWarn").lower()
    page.screenshot(path=str(d / "import.png"))
    page.fill("#iN", "Mon <b>air</b>"); page.select_option("#iE", "1950 à 1980"); page.click("#iPlay"); page.click("#iOk")
    page.wait_for_function("document.querySelectorAll('#mine .song').length === 1")
    assert page.inner_text("#mine .song >> nth=0").startswith("Mon <b>air</b>")

    page.set_input_files("#file", d / "en direct.mid")
    page.wait_for_selector("#dImp[open]")
    assert roles() == ["2"] and page.inner_text("#iQ") == "Oui"
    page.click("#iOk")
    r = page.evaluate("(()=>{const s=__t.derive(__t.imp[0]),R=s.notes.filter(n=>n.h=='R');return{R:R.length,L:s.notes.filter(n=>n.h=='L').length,ok:R.slice(1).filter((n,i)=>Math.abs((n.t-R[i].t)/s.beat-Math.round((n.t-R[i].t)/s.beat*2)/2)<.02).length}})()")
    print("joué en direct :", r)
    assert r["R"] == 32 and r["L"] == 16 and r["ok"] >= 30

    page.set_input_files("#file", [d / "une_piste.mid", d / "coupe.mid", d / "texte.mid"])
    page.wait_for_function("document.querySelectorAll('#mine .song').length === 4")
    print(page.inner_text("#impMsg"))
    assert "texte.mid" in page.inner_text("#impMsg")
    page.reload(wait_until="domcontentloaded")
    page.wait_for_function("document.querySelectorAll('#mine .song').length === 4")

    # corriger une note : supprimer la première, puis annuler, puis monter d'un demi-ton
    page.evaluate("__t.conf.visJ=1"); page.click('[data-t="tSongs"]'); page.click('[data-v="vMine"]')
    page.click('#mine .song:has-text("une piste")')
    page.click("#opt"); page.click("#oEd")
    page.wait_for_timeout(800)  # le temps que le clavier soit redessiné à sa nouvelle taille
    pos = page.evaluate("(()=>{const n=__t.s.S.notes.find(n=>n.h=='R'),q=document.getElementById('cv').getBoundingClientRect(),a=__t.noteAt(),[x,w]=a.kx(n.m);return{x:q.x+x+w/2,y:q.y+a.Hh-a.kh-10,n:__t.s.S.notes.length}})()")
    page.mouse.click(pos["x"], pos["y"])
    assert page.inner_text("#eT").startswith("Do 3"), page.inner_text("#eT")
    page.screenshot(path=str(d / "correction.png"))
    page.click("#eD"); assert page.evaluate("__t.s.S.notes.length") == pos["n"] - 1
    page.click("#eU"); assert page.evaluate("__t.s.S.notes.length") == pos["n"]
    page.click("#eP"); assert page.inner_text("#eT").startswith("Do♯ 3")
    page.click("#eO"); page.click("#back")

    c = page.evaluate(PIANO)
    print("calibrage :", json.dumps(c, ensure_ascii=False))
    k = c["cal"]
    assert 8 <= k["tune"] <= 28 and 40 <= k["lat"] <= 260 and "octave" in c["seen"][0] and "Sol 3" in c["seen"][1]
    assert not errors, errors
    print("images :", d)
    b.close()
print("OK")
