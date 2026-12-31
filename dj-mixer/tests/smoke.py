"""DJ mixer smoke tests: run before every publish (GitHub Actions) or by hand.

    python3 dj-mixer/tests/smoke.py http://localhost:8765/dj-mixer/

Each check prints PASS or FAIL; the script exits with 1 if any check fails, which stops the publish.
The test tracks are generated here (no files to download, no network needed).
"""
import asyncio, json, math, os, struct, sys, tempfile, urllib.parse, wave
from playwright.async_api import async_playwright

URL = sys.argv[1] if len(sys.argv) > 1 else 'http://localhost:8765/dj-mixer/'
TMP = tempfile.mkdtemp(prefix='djtest-')
SR = 44100


def wav(path, seconds, bpm=None, tone=None):
    """A kick on every beat (bpm) and/or a steady sine tone."""
    n = int(seconds * SR)
    with wave.open(path, 'wb') as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        frames = bytearray()
        beat = 60.0 / bpm if bpm else None
        for i in range(n):
            t = i / SR
            v = 0.0
            if beat:
                ph = (t - 0.125) % beat
                if t >= 0.125 and ph < 0.25:
                    f = 150 * math.exp(-ph * 18) + 45
                    v += 0.8 * math.sin(2 * math.pi * f * ph) * math.exp(-ph * 14)
            if tone:
                v += 0.3 * math.sin(2 * math.pi * tone * t)
            s = int(max(-1, min(1, v)) * 32000)
            frames += struct.pack('<hh', s, s)
        w.writeframes(bytes(frames))
    return path


A = wav(os.path.join(TMP, 'Test Artist - Kick 124.wav'), 40, bpm=124)
B = wav(os.path.join(TMP, 'Other Artist - Kick 124b.wav'), 40, bpm=124)
T = wav(os.path.join(TMP, 'Tone Artist - Sine.wav'), 20, tone=440)

results = []


def check(name, ok, info=''):
    results.append(bool(ok))
    print(('PASS ' if ok else 'FAIL ') + name + (('  ' + str(info)) if info else ''), flush=True)


RMS_LR = """(async()=>{const S=djSplitDbg,c=djCtx;const sp=c.createChannelSplitter(2);S.mg.connect(sp);const a=[c.createAnalyser(),c.createAnalyser()];sp.connect(a[0],0);sp.connect(a[1],1);
 await new Promise(r=>setTimeout(r,200));const v=[0,0];for(let k=0;k<15;k++){await new Promise(r=>setTimeout(r,40));a.forEach((x,j)=>{const b=new Float32Array(2048);x.getFloatTimeDomainData(b);let q=0;for(const y of b)q+=y*y;v[j]=Math.max(v[j],Math.sqrt(q/b.length))})}S.mg.disconnect(sp);return v})()"""


async def page(br, w=412, h=890):
    c = await br.new_context(viewport={'width': w, 'height': h}, accept_downloads=True)
    p = await c.new_page()
    errs = []
    p.on('pageerror', lambda e: errs.append(str(e)))
    await p.goto(URL)
    await p.evaluate("localStorage.setItem('djmix.btask','1');localStorage.setItem('djmix.saver','0');localStorage.setItem('djmix.tour','1')")
    await p.reload()
    await p.wait_for_timeout(2500)
    await p.mouse.click(5, 5)
    return c, p, errs


async def main():
    async with async_playwright() as pw:
        br = await pw.chromium.launch(args=['--autoplay-policy=no-user-gesture-required', '--use-gl=swiftshader', '--enable-webgl', '--ignore-gpu-blocklist'])
        c, p, errs = await page(br)
        E = p.evaluate

        check('page loads with its version stamp', await E("!!document.querySelector('meta[name=djv]')&&!!window.djDecks&&djDecks.length===2"))

        await p.set_input_files('#f0', A)
        await p.set_input_files('#f1', B)
        await p.wait_for_timeout(6000)
        bpm = await E("[djDecks[0].bpm,djDecks[1].bpm]")
        check('BPM detected on both decks (124)', all(x and abs(x - 124) < 1.5 for x in bpm), bpm)

        fb = await E("djFirstBeatAsync(djDecks[0]).then(f=>f&&+f.t.toFixed(3))")
        check('first beat found on the first kick', fb is not None and abs(fb - 0.125) < 0.03, fb)

        await p.wait_for_timeout(2500)
        bd = await E("(b=>b&&b.done?[b.at(1,2),b.n]:null)(djBands(djDecks[0].buf))")
        check('waveform colours worked out (bass / mids / highs)', bd is not None and bd[0].startswith('rgb('), bd)
        zm = await E("""(()=>{const q=document.querySelector('#w0 .wzq'),p=djDecks[0].pos();q.querySelector('[data-z="+"]').click();const z=djWZ[0].z;q.querySelector('[data-z="-"]').click();return [djWCol,z,djWZ[0].z,Math.abs(djDecks[0].pos()-p)<0.2,!document.getElementById('expchk')]})()""")
        check('waveform zoom and sound colours are standard', zm == [True, 2, 1, True, True], zm)
        sl = await E("""[0,1].map(i=>{const b=document.querySelector(`.deck[data-d="${i}"] .loop4 .djslip`);if(!b)return false;b.click();const on=b.getAttribute('aria-pressed')==='true';b.click();return on&&b.textContent==='S'&&b.getAttribute('aria-pressed')==='false'})""")
        check('Slip (S) is in the loop row of both decks and switches', all(sl), sl)
        sz = await E("""(async()=>{const w=ms=>new Promise(r=>setTimeout(r,ms)),d=djDecks[0],b=document.querySelector('.deck[data-d="0"] .djslip'),was=d.playing,z=()=>[b.offsetWidth,b.offsetHeight].join('x');djTab('a');await w(300);const a=z();
            d.loop=null;d.seek(2);if(!was)d.start();b.click();await w(200);d.toggleLoop(1);await w(400);const h=b.classList.contains('slheld'),c=z();d.toggleLoop(0);await w(200);b.click();if(!was)d.stop();return [h,a,c]})()""")
        check('Slip button keeps its size while it holds the place', sz[0] and sz[1] == sz[2] and not sz[1].startswith('0'), sz)
        smc = await E("""(()=>{const M=a=>onMidi({data:Uint8Array.from(a)});const b=document.getElementById('smcgo');b.click();b.click();
            M([0xE0,0x7F,0x7F]);const v=+document.querySelector('[data-fad="0"]').value;const x0=+document.getElementById('xf').value;for(let k=0;k<5;k++)M([0xB0,19,1]);
            const x1=+document.getElementById('xf').value;M([0x90,0x5D,127]);M([0x90,0x5D,0]);const pn=djLogQ.some(e=>e.k==='panic');
            document.getElementById('smcun').click();return [v,x1-x0,pn]})()""")
        check('SMC-Mixer layout: fader, endless knob and Panic button work', smc[0] == 100 and smc[1] > 0 and smc[2], smc)
        # a hold whose "finger up" never comes (another app in front, touch lost) must not stay stuck
        hold = await E("""(async()=>{const w=ms=>new Promise(r=>setTimeout(r,ms)),d=djDecks[0],q=s=>document.querySelector('.deck[data-d="0"] '+s),pe=(el,t,id,y)=>el.dispatchEvent(new PointerEvent(t,{bubbles:true,cancelable:true,pointerId:id,pointerType:'mouse',clientX:5,clientY:y||5}));
            const out=[];for(const ev of ['blur','pagehide','pointercancel']){pe(q('[data-a=nu]'),'pointerdown',71);await w(120);const a=d.nudge;dispatchEvent(new Event(ev));out.push(a===1.04&&d.nudge===1)}
            pe(q('[data-a=nd]'),'pointerdown',72);await w(120);const n=d.nudge;act(0,'rst',{});out.push(n===0.96&&d.nudge===1);dispatchEvent(new Event('blur'));
            const pt=document.getElementById('pt0'),v0=pt.value;pe(pt,'pointerdown',73,100);pe(pt,'lostpointercapture',73);pe(pt,'pointermove',73,160);out.push(pt.value===v0);return out})()""")
        check('holds let go when the touch is lost, on another app and on Reset; fader too', all(hold), hold)

        await E("djTab('a');djDecks[0].start()")
        p0 = await E("djDecks[0].pos()")
        await p.wait_for_timeout(1500)
        p1 = await E("djDecks[0].pos()")
        check('deck A plays (position moves)', 1.0 < p1 - p0 < 2.2, round(p1 - p0, 2))

        # manual loop with snap: a whole number of beats
        await E("localStorage.setItem('djmix.lsnap','1')")
        await E("document.querySelector('[data-la=\"0\"]').click()")
        await p.wait_for_timeout(1300)
        await E("document.querySelector('[data-lb=\"0\"]').click()")
        lp = await E("(()=>{const d=djDecks[0];if(!d.loop)return null;const bt=60/d.bpm;return +((d.loop[1]-d.loop[0])/bt).toFixed(3)})()")
        check('loop IN / OUT snaps to whole beats', lp is not None and abs(lp - round(lp)) < 0.01 and lp >= 1, lp)
        await E("document.querySelector('[data-lx=\"0\"]').click()")
        check('exit loop', await E("djDecks[0].loop===null"))

        # beat grid editor: nudge is applied and saved
        g0 = await E("djDecks[0].grid||0")
        await E("document.querySelector('.grb[data-gr=\"0\"]').click()")
        for _ in range(2):
            await E("document.querySelector('.djgr[data-gd=\"0\"] [data-ga=\"late\"]').click()")
        g1 = await E("djDecks[0].grid||0")
        saved = await E("Object.keys(JSON.parse(localStorage.getItem('djmix.grid')||'{}')).length")
        check('beat grid nudge applied and saved', abs((g1 - g0) % (60 / 124) - 0.010) < 0.002 and saved == 1, [round(g0, 4), round(g1, 4)])
        await E("document.querySelector('.djgr[data-gd=\"0\"] [data-ga=\"reset\"]').click();document.querySelector('.djgr[data-gd=\"0\"] [data-ga=\"done\"]').click()")

        # split cue: cue only on the headphones side, main mix on the other
        await E("const x=document.getElementById('xf');x.value=0;x.dispatchEvent(new Event('input',{bubbles:true}));djDecks[0].start();djDecks[1].start()")
        await E("const h=document.getElementById('hpdev');h.value='split';h.dispatchEvent(new Event('change'))")
        off = await E(RMS_LR)
        await E("document.querySelector('[data-pfl=\"1\"]').click()")
        on = await E(RMS_LR)
        check('split cue: no cue, headphones side silent', off[0] < 0.005 and off[1] > 0.05, [round(v, 4) for v in off])
        check('split cue: cue reaches the headphones side only', on[0] > 0.01 and on[1] > 0.05, [round(v, 4) for v in on])
        await E("document.querySelector('[data-pfl=\"1\"]').click();const h=document.getElementById('hpdev');h.value='off';h.dispatchEvent(new Event('change'))")

        # visualisation: every style draws without an error
        await E("document.getElementById('vzb').click()")
        n0 = len(errs)
        for _ in range(4):
            await p.wait_for_timeout(700)
            await E("document.getElementById('vzs').click()")
        check('visualisation styles run without errors', len(errs) == n0, errs[n0:])
        await E("document.getElementById('vzb').click()")

        # library: add a track, rate it, filter
        await E("djTab('l')")
        await p.set_input_files('#lbf', [T])
        await p.wait_for_timeout(4000)
        rows = await E("document.querySelectorAll('.lbrow').length")
        check('library: track added', rows >= 1, rows)
        await E("document.querySelector('.lbrow [data-ed]').click();document.querySelector('.lbed [data-rt=\"4\"]').click()")
        await E("const r=document.getElementById('lbr');r.value='5';r.dispatchEvent(new Event('change'))")
        r5 = await E("document.querySelectorAll('.lbrow').length")
        await E("const r=document.getElementById('lbr');r.value='4';r.dispatchEvent(new Event('change'))")
        r4 = await E("document.querySelectorAll('.lbrow').length")
        check('library: rating filter', r5 == 0 and r4 == 1, [r5, r4])

        # backup: export, import on a fresh browser, ratings follow the track
        await E("djTab('c')")
        await E("document.getElementById('bktr').checked=true")
        async with p.expect_download() as dl:
            await E("document.getElementById('bkex').click()")
        d = await dl.value
        path = os.path.join(TMP, 'backup.json')
        await d.save_as(path)
        B_ = json.load(open(path))
        check('backup: file has settings and the track audio', B_.get('app') == 'DJ mixer backup' and len(B_['lib']) == 1 and bool(B_['lib'][0].get('b64')))
        c2, p2, errs2 = await page(br)
        await p2.evaluate("djTab('c')")
        await p2.set_input_files('#bkf', path)
        await p2.wait_for_timeout(7000)
        lib2 = await p2.evaluate("djLibAll().then(a=>a.map(x=>x.id))")
        meta2 = await p2.evaluate("JSON.parse(localStorage.getItem('djmix.libmeta')||'{}')")
        check('backup: import restores the track and its rating', len(lib2) == 1 and meta2.get(str(lib2[0]), {}).get('r') == 4, [lib2, meta2])
        await c2.close()

        # crossfade must finish even when the screen does not redraw (screen off): own page, redraws blocked
        c3, p3, errs3 = await page(br)
        E3 = p3.evaluate
        await p3.set_input_files('#f0', A)
        await p3.set_input_files('#f1', B)
        await p3.wait_for_timeout(6000)
        await E3("djDecks[0].start()")
        if True:
            await E3("const x=document.getElementById('xf');x.value=0;x.dispatchEvent(new Event('input',{bubbles:true}));document.getElementById('afb').value='4'")
            await E3("window._raf=window.requestAnimationFrame;window.requestAnimationFrame=()=>0")
            await E3("document.getElementById('afade').click()")
            await p.wait_for_timeout(5500)
            xf = await E3("[+document.getElementById('xf').value,djDecks[1].playing]")
            await E3("window.requestAnimationFrame=window._raf")
            check('crossfade completes with the screen off', xf[0] == 1000 and xf[1], xf)

        await c3.close()

        # very large screen: going from Decks to All must not keep the space that centres the Decks view
        c4, p4, errs4 = await page(br, 3200, 2046)
        await p4.evaluate("document.querySelector('.ston').click()")
        gaps = []
        for t in 'sds':
            await p4.evaluate("t=>djTab(t)", t)
            await p4.evaluate("djFit()")
            await p4.wait_for_timeout(700)
            gaps.append(await p4.evaluate("Math.round(document.querySelector('.deck').getBoundingClientRect().top-document.querySelector('.wov').getBoundingClientRect().bottom)"))
        check('no empty band above the decks in All on a very large screen', gaps[2] == gaps[0] and gaps[1] > gaps[0] and not errs4, gaps)
        await c4.close()

        # a pasted list of tracks saved as Navidrome playlists (fake server)
        c5, p5, errs5 = await page(br, 1280, 900)
        lib = [('1', 'September', 'Earth, Wind & Fire'), ('2', "J't'emmène au vent", 'Louise Attaque'), ('3', 'Faith', 'Limp Bizkit'),
               ('4', 'Thriller (Live)', 'Michael Jackson'), ('5', 'Thriller', 'Michael Jackson'), ('6', 'Toxic', 'Britney Spears')]
        saved = []
        async def fake(route):
            u = urllib.parse.urlparse(route.request.url)
            body = {'status': 'ok', 'version': '1.16.1'}
            if 'search3' in u.path:
                q = urllib.parse.parse_qs(u.query)
                body['searchResult3'] = {'song': [dict(id=i, title=t, artist=a, duration=200) for i, t, a in lib] if q.get('songOffset') == ['0'] else []}
            elif 'getPlaylists' in u.path:
                body['playlists'] = {'playlist': [{'id': 'old', 'name': 'NIGHT', 'owner': 'me', 'songCount': 9}, {'id': 'x', 'name': 'PARTY', 'owner': 'other'}]}
            elif 'createPlaylist' in u.path:
                saved.append({k: v for k, v in urllib.parse.parse_qs(route.request.post_data).items() if k in ('name', 'playlistId', 'songId')})
            await route.fulfill(json={'subsonic-response': body}, headers={'Access-Control-Allow-Origin': '*'})
        await p5.route('http://navi.test/**', fake)
        p5.on('dialog', lambda d: asyncio.ensure_future(d.accept()))
        await p5.evaluate("""()=>{for(const [i,v] of Object.entries({stype:'sub',surl:'http://navi.test',suser:'me',spass:'x'}))document.getElementById(i).value=v;document.getElementById('sform').requestSubmit()}""")
        await p5.wait_for_function("document.getElementById('sstat').textContent.startsWith('Connected')", timeout=15000)
        await p5.evaluate("""()=>{document.getElementById('spdlg').hidden=false;
          document.getElementById('sptxt').value='*PARTY — 3 h*\\n1. September — Earth, Wind & Fire\\n2. J’t’emmène au vent — Louise Attaque\\n3. Faith — George Michael\\n\\n*NIGHT*\\n1. Thriller — Michael Jackson\\n2. Toxic — Britney Spears';
          document.getElementById('spgo').click()}""")
        await p5.wait_for_function("document.getElementById('spst').textContent.startsWith('Found')", timeout=15000)
        found = await p5.evaluate("document.getElementById('spst').textContent")
        await p5.evaluate("document.getElementById('spsave').click()")
        await p5.wait_for_function("/^(Saved|Could)/.test(document.getElementById('spst').textContent)", timeout=15000)
        check('track list saved as Navidrome playlists (right artist, studio version, order kept)', found.startswith('Found 4 of 5') and not errs5
              and saved == [{'name': ['PARTY'], 'songId': ['1', '2']}, {'playlistId': ['old'], 'songId': ['5', '6']}], [found, saved, errs5])
        await c5.close()

        check('no JavaScript errors', not errs and not errs2, errs + errs2)
        await br.close()
    ok = all(results)
    print(('ALL %d CHECKS PASSED' % len(results)) if ok else ('%d OF %d CHECKS FAILED' % (results.count(False), len(results))))
    sys.exit(0 if ok else 1)

asyncio.run(main())
