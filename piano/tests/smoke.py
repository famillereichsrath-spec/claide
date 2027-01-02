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
    page.wait_for_function("__t.cat.length > 500")
    page.evaluate("__t.conf.visJ=1")
    page.click('[data-t="tInst"]')
    page.click("#sMidi")
    page.wait_for_function("document.getElementById('srcMsg').textContent.includes('Piano test')")
    page.click('[data-t="tSongs"]')
    for wrong in (0, 2):
        page.click('.song:has-text("Frère Jacques")')
        page.click("#go")
        if not wrong:
            page.evaluate("window.__duo=[];new MutationObserver(()=>{const v=document.querySelector('#duo video');if(v)__duo.push(v.getAttribute('src'))}).observe(document.getElementById('duo'),{childList:true})")
        r = page.evaluate(BOT, wrong)
        print(wrong, "fausse(s) note(s) :", r)
        assert page.get_attribute("#rC video", "src") == "mascotte/bravo.mp4"
        assert not r["on"] and r["extra"] == wrong and (r["score"] == 100) == (wrong == 0)
        page.click("#rBack")
    # entraînement guidé : main droite, main gauche, puis deux mains
    page.click('.song:has-text("Frère Jacques")')
    assert 'mascotte/reussi.mp4' in page.evaluate('__duo'), 'pas de réaction à une belle série'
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
    # version simplifiée : moins de notes à jouer, le reste est joué par l'appli, et retour à la version complète
    page.click("#opt")
    full = page.evaluate("__t.s.S.notes.filter(n=>n.h!='A').length")
    page.select_option("#ver", "mel"); mel = page.evaluate("__t.s.S.notes.filter(n=>n.h!='A').length")
    page.select_option("#ver", ""); assert page.evaluate("__t.s.S.notes.filter(n=>n.h!='A').length") == full
    print("version mélodie :", mel, "notes sur", full)
    assert 0 < mel < full * .8
    page.click("#oOk")
    # partition : chaque ligne dessinée, toutes les mesures complètes
    page.click("#back")
    page.fill("#q", "marche turque")
    page.wait_for_function("document.querySelectorAll('#list .song').length === 1")
    page.click("#list .song")
    page.wait_for_selector("#play:not([hidden])")
    assert page.is_visible("#score"), "la partition doit être affichée d'office"
    page.wait_for_function("__t.sc && __t.sc.R.filter(Boolean).length >= 4", timeout=30000)
    bad = page.evaluate("""()=>{const q=__t.sc,S=q.S;let n=0;q.L.forEach(([a,b])=>{const x=new DOMParser().parseFromString(__t.lineXml(S,q.D,a,b),'text/xml');
[...x.querySelectorAll('measure')].forEach((m,j)=>{for(const k of['1','2']){let s=0;m.querySelectorAll('note').forEach(e=>{if(e.querySelector('staff').textContent==k&&!e.querySelector('chord'))s+=+e.querySelector('duration').textContent});if(s!=Math.round(S.bq[a+j]*24))n++}})});
return n+q.R.filter(l=>l&&l.bad).length}""")
    print("partition, mesures ou lignes fausses :", bad)
    assert bad == 0 and page.locator("#sLines svg").count() > 0
    page.click("#back")
    # recherche : compositeur + mot, genre, époque ; puis quelques morceaux pris dans tout le catalogue
    page.fill("#q", "chopin prelude")
    assert page.locator("#list .song").count() >= 20
    page.fill("#q", ""); page.click("#flt summary")
    page.select_option("#fG", "Jazz et ragtime"); page.select_option("#fE", "1900 à 1950")
    assert 5 <= page.locator("#list .song").count() <= 36
    page.select_option("#fE", ""); page.select_option("#fG", "Entendu au cinéma")
    assert page.locator("#list .song").count() == 8
    page.select_option("#fG", "")
    bad = page.evaluate("""async()=>{const bad=[];for(const o of __t.cat.filter((_,i)=>i%9==0)){try{const s=await __t.loadSong(o);if(!s.notes.length||!s.bars.length||s.notes.some(n=>!(n.t>=0)))bad.push(o.id)}catch(e){bad.push(o.id+e)}}return bad}""")
    assert not bad, bad

    # leçons : toutes, du début à la fin, sans erreur
    page.click('[data-t="tLes"]')
    page.click('[data-v="vLec"]')
    done = page.evaluate("""async()=>{const nap=m=>new Promise(r=>setTimeout(r,m)),$=i=>document.getElementById(i),out={};
for(const l of __t.LES){document.querySelector(`.les[data-l="${l.id}"]`).click();const t0=performance.now();
 while(__t.les&&__t.les.i<l.s.length&&performance.now()-t0<60000){const L=__t.les,s=L.s;
  if(s.r){if(!$('lGo').hidden&&!L.hit&&!L.fast){if($('lGo').textContent=='Continuer'){$('lGo').click();continue}L.fast=1;$('lGo').click();L.hit=L.exp.slice();L.ids.forEach(clearTimeout);__t.rhyEnd();L.fast=0}}
  else if(!$('lGo').hidden)$('lGo').click();
  else if(!L.lock){if(s.q||s.e)[...$('lCh').children].find(b=>b.dataset.c==L.want)?.click();else if(s.j)L.set.forEach(m=>{__send(0x90,m,90);__send(0x80,m,0)});else{const m=L.exact??(60+L.pc);__send(0x90,m,90);__send(0x80,m,0)}}
  await nap(5)}
 out[l.id]=__t.conf.les[l.id];$('lBack').click()}return out}""")
    print("leçons :", done)
    assert len(done) == 23 and all(v == 100 for v in done.values())
    # parcours : chaque étape existe, et les leçons acquises sont cochées
    steps = page.evaluate("__t.PAR.flatMap(l=>l[2]).map(__t.stepName)")
    print('parcours :', len(steps), 'étapes, suivante :', page.text_content('#pNx'))
    assert len(steps) == 30 and all(steps) and page.evaluate("[...document.querySelectorAll('#par b')].filter(b=>b.textContent=='✓').length") >= 15
    # notation européenne, américaine ou les deux
    got = []
    for n in ("us", "2", "fr"):
        page.click('[data-t="tInst"]'); page.click(f'#tInst [data-n="{n}"]'); page.click('[data-t="tLes"]')
        page.click('[data-l="p1"]'); page.click("#lGo")
        got.append([page.inner_text("#lH"), page.inner_text("#lP")[-60:]])
        assert "{" not in page.inner_text("#les")
        page.click("#lBack")
    print("notation :", got)
    assert got[0][0] == "Trouver le C" and "C4" in got[0][1] and got[1][0] == "Trouver le do (C)" and got[2][0] == "Trouver le do"
    assert not errors, errors
    b.close()
print("OK")
