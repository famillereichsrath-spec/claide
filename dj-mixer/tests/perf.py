"""DJ mixer performance test: run before every publish (GitHub Actions) or by hand.

    python3 dj-mixer/tests/perf.py http://localhost:8765/dj-mixer/

A heavy live set is played twice, once with each sound engine: the audio thread (default), then the
main-thread "compatibility" engine with its default 4096 buffer (with 2048 that engine has a few audio
gaps under this load, which is why 4096 is the default everywhere since 3.13.1): track changes while playing (both deck waveforms zoomed in), effects, three effects at once,
filter sweeps, Keys arpeggiator and sequencer, beatbox, transitions, Panic. The app's own resource monitor
(window.djMon) measures it. Any limit exceeded fails the test, which stops the publish.
"""
import asyncio, json, math, os, struct, sys, tempfile, wave
from playwright.async_api import async_playwright

URL = sys.argv[1] if len(sys.argv) > 1 else 'http://localhost:8765/dj-mixer/'
TMP = tempfile.mkdtemp(prefix='djperf-')
SR = 44100

# limits: crossing any of them fails the release
LIMITS = {
    'errors': 0,          # JavaScript errors
    'freezes': 0,         # moments where the app stopped reacting for 200 ms or more
    'lag_ms': 150,        # worst wait for the app to react
    'busy_pct': 60,       # how busy the app is (5 s window), at the worst moment
    'dropouts': 0,        # audio gaps (main-thread engine)
    'fps_min': 15,        # lowest frames per second during a phase
    'mem_growth_mb': 200, # memory added by the whole set
}


def wav(path, seconds, bpm, tone):
    n = int(seconds * SR); beat = 60.0 / bpm; fr = bytearray()
    for i in range(n):
        t = i / SR; ph = (t - 0.1) % beat; v = 0.15 * math.sin(2 * math.pi * tone * t)
        if t >= 0.1 and ph < 0.25:
            f = 150 * math.exp(-ph * 18) + 45; v += 0.7 * math.sin(2 * math.pi * f * ph) * math.exp(-ph * 14)
        s = int(max(-1, min(1, v)) * 32000); fr += struct.pack('<hh', s, s)
    with wave.open(path, 'wb') as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(bytes(fr))
    return path


TR = [wav(os.path.join(TMP, f'Perf Artist - Track {k}.wav'), 75, 124 + k, 220 + 55 * k) for k in range(4)]
results = []
report = []


def check(name, ok, info=''):
    results.append(bool(ok))
    line = ('PASS ' if ok else 'FAIL ') + name + (('  ' + str(info)) if info else '')
    print(line, flush=True); report.append(line)


async def run(br, engine):
    c = await br.new_context(viewport={'width': 1280, 'height': 900})
    p = await c.new_page(); errs = []
    p.on('pageerror', lambda e: errs.append(str(e)))
    await p.goto(URL)
    await p.evaluate("localStorage.setItem('djmix.btask','1');localStorage.setItem('djmix.saver','0');localStorage.setItem('djmix.tour','1');localStorage.setItem('djmix.engine',%s)" % json.dumps(engine))
    await p.reload(); await p.wait_for_timeout(3000); await p.mouse.click(5, 5)
    E = p.evaluate
    eng = await E('djEngine')
    await p.set_input_files('#f0', TR[0]); await p.set_input_files('#f1', TR[1]); await p.wait_for_timeout(7000)
    await E("djTab('s');const x=document.getElementById('xf');x.value=500;x.dispatchEvent(new Event('input',{bubbles:true}));djDecks[0].setRate(1.03);djDecks.forEach(d=>d.start());djMon.fps(true)")
    # both deck waveforms zoomed in for the whole set (the view pages ahead while playing)
    await E("if(window.djWZ)djWZ.forEach(z=>{z.z=8;z.v0=0;z.pan=0})")
    await p.wait_for_timeout(2000)
    mem0 = (await E('djMon.stats()'))['heapMB'] or 0
    worst = {'lag': 0, 'busy': 0, 'fps': 999, 'phase_lag': '', 'phase_busy': '', 'phase_fps': ''}

    async def phase(name, js, secs, during=None):
        await E('djMon.reset()')
        if js: await E(js)
        t = 0
        while t < secs:
            if during: await E(during)
            await p.wait_for_timeout(500); t += 0.5
        s = await E('djMon.stats()')
        if s['lagMax'] > worst['lag']: worst['lag'], worst['phase_lag'] = s['lagMax'], name
        if s['busy'] > worst['busy']: worst['busy'], worst['phase_busy'] = s['busy'], name
        if s['fps'] and s['fps'] < worst['fps']: worst['fps'], worst['phase_fps'] = s['fps'], name
        print('   %-38s CPU %3d%%  delay %4d ms  freezes %d  gaps %d  %3d fps' % (name, s['busy'], s['lagMax'], s['freezes'], s['drops'], s['fps']), flush=True)
        return s

    tot = {'freezes': 0, 'drops': 0}
    def add(s): tot['freezes'] += s['freezes']; tot['drops'] += s['drops']
    print('  engine: ' + eng, flush=True)
    add(await phase('two decks playing', '', 4))
    # track changes while the other deck plays
    for k, f in enumerate(TR[2:] + TR[:1]):
        await E('djMon.reset()'); await p.set_input_files('#f1', f)
        await p.wait_for_timeout(5000); await E('djDecks[1].start()')
        s = await E('djMon.stats()'); add(s)
        if s['lagMax'] > worst['lag']: worst['lag'], worst['phase_lag'] = s['lagMax'], 'track change'
        if s['busy'] > worst['busy']: worst['busy'], worst['phase_busy'] = s['busy'], 'track change'
        print('   %-38s CPU %3d%%  delay %4d ms  freezes %d  gaps %d' % ('track change %d (deck B)' % (k + 1), s['busy'], s['lagMax'], s['freezes'], s['drops']), flush=True)
    fx = "(i,t,m)=>{const f=djFxs[i];f.type=t;f.on=true;f.mix=m;f.apply();fxUI(i)}"
    add(await phase('effects: echo A, reverb B', f"({fx})(0,'echo',.5);({fx})(1,'rev',.5)", 5))
    add(await phase('3 effects: flanger + crusher + filters', f"({fx})(0,'flg',.6);({fx})(1,'crs',.4);applyKnob(0,'flt',-50);applyKnob(1,'flt',40)", 5))
    add(await phase('filter sweeps on both decks', '', 5, "(()=>{const t=performance.now()/1000;applyKnob(0,'flt',Math.round(80*Math.sin(t*3)));applyKnob(1,'flt',Math.round(-80*Math.sin(t*2)));applyKnob(0,'hi',Math.round(-50*Math.abs(Math.sin(t))))})()"))
    await E("djTab('k')")
    add(await phase('Keys arpeggiator', "['kyarp','kylat'].forEach(id=>{const b=document.getElementById(id);if(b.getAttribute('aria-pressed')!=='true')b.click()})", 0.5))
    for k in ['a', 'd', 'g']: await p.keyboard.down(k)
    await p.wait_for_timeout(300)
    for k in ['a', 'd', 'g']: await p.keyboard.up(k)
    add(await phase('arp latched + notes', '', 4))
    add(await phase('Keys sequencer + arp', "(()=>{const s=document.getElementById('kypat');const o=[...s.options].find(x=>x.value&&x.value[0]==='d');if(o){s.value=o.value;s.dispatchEvent(new Event('change'))}document.getElementById('kysq').click()})()", 5))
    await E("djTab('p')")
    add(await phase('beatbox + arp + seq + effects', "(()=>{const s=document.getElementById('bbpre');s.value='0';s.dispatchEvent(new Event('change'));const b=document.getElementById('bbplay');if(b.getAttribute('aria-pressed')!=='true')b.click()})()", 6))
    await E("djTab('s')")
    for sty in ['fecho', 'brake', 'roll']:
        add(await phase('everything + transition ' + sty, f"(()=>{{document.getElementById('afb').value='8';const x=document.getElementById('xf');x.value=+x.value<500?0:1000;x.dispatchEvent(new Event('input',{{bubbles:true}}));djDecks.forEach(d=>{{if(!d.playing){{d.seek(10);d.start()}}}});window.djTransNext='{sty}';document.getElementById('afade').click()}})()", 5))
    # Sync latched (B follows A) while everything runs: the speed must not be pushed around by a busy screen
    await E("""(()=>{djDecks.forEach(d=>{if(!d.playing)d.start()});if(window.psOff)psOff();const b=document.querySelector('.psy[data-psy="0"]');if(b)b.click()})()""")
    await p.wait_for_timeout(6000)
    await E("window._nd=[];window._ndt=setInterval(()=>_nd.push(djDecks[1].nudge||1),100)")
    await p.wait_for_timeout(8000)
    nd = await E("(()=>{clearInterval(_ndt);if(window.psOff)psOff();return [_nd.length,_nd.filter(x=>Math.abs(x-1)>0.005).length]})()")
    check(f'[{eng}] Sync holds the speed steady under load', nd[0] > 50 and nd[1] <= nd[0] * 0.05, '%d of %d readings nudged' % (nd[1], nd[0]))
    panic = await E("(()=>{djPanic();return [djFxs[0].on,djFxs[1].on,djKv[0].flt,djKv[1].flt,document.getElementById('bbplay').getAttribute('aria-pressed'),document.getElementById('kyarp').getAttribute('aria-pressed'),document.getElementById('kysq').getAttribute('aria-pressed'),djDecks.some(d=>d.playing)]})()")
    await p.wait_for_timeout(500)
    check(f'[{eng}] Panic cleans the sound and the music keeps playing', panic == [False, False, 0, 0, 'false', 'false', 'false', True], panic)
    s = await E('djMon.stats()'); log = await E("djLogQ.filter(e=>e.k==='error').map(e=>e.m+' '+(e.x||'').slice(0,160))")
    sp = await E("djLogQ.filter(e=>e.k==='tempo'&&/sent again/.test(e.m)).map(e=>e.m)")
    check(f'[{eng}] the sound always played at the tempo set (no speed correction needed)', not sp, sp[:3])
    mem1 = s['heapMB'] or 0
    check(f'[{eng}] no JavaScript errors', len(errs) <= LIMITS['errors'] and not log, (errs + log)[:5])
    check(f'[{eng}] no freeze of 200 ms or more', tot['freezes'] <= LIMITS['freezes'], tot['freezes'])
    check(f'[{eng}] worst delay under {LIMITS["lag_ms"]} ms', worst['lag'] < LIMITS['lag_ms'], '%d ms (%s)' % (worst['lag'], worst['phase_lag']))
    check(f'[{eng}] CPU under {LIMITS["busy_pct"]}%', worst['busy'] < LIMITS['busy_pct'], '%d%% (%s)' % (worst['busy'], worst['phase_busy']))
    if eng == 'main thread':
        check(f'[{eng}] no audio dropouts', tot['drops'] <= LIMITS['dropouts'], tot['drops'])
    check(f'[{eng}] at least {LIMITS["fps_min"]} frames per second', worst['fps'] >= LIMITS['fps_min'], '%d fps (%s)' % (worst['fps'], worst['phase_fps']))
    if mem0 and mem1:
        check(f'[{eng}] memory growth under {LIMITS["mem_growth_mb"]} MB', mem1 - mem0 < LIMITS['mem_growth_mb'], '%+d MB' % (mem1 - mem0))
    await c.close()


async def main():
    async with async_playwright() as pw:
        br = await pw.chromium.launch(args=['--autoplay-policy=no-user-gesture-required', '--use-gl=swiftshader', '--enable-webgl', '--ignore-gpu-blocklist'])
        for engine in ['auto', 'main']:
            await run(br, engine)
        await br.close()
    ok = all(results)
    tail = ('ALL %d PERFORMANCE CHECKS PASSED' % len(results)) if ok else ('%d OF %d PERFORMANCE CHECKS FAILED' % (results.count(False), len(results)))
    print(tail)
    sm = os.environ.get('GITHUB_STEP_SUMMARY')
    if sm:
        with open(sm, 'a') as f: f.write('### DJ mixer performance\n\n```\n' + '\n'.join(report) + '\n' + tail + '\n```\n')
    sys.exit(0 if ok else 1)

asyncio.run(main())
