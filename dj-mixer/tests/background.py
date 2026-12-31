"""Another app in front: the phone stops the DJ mixer for a while, then lets it run again.

    python3 dj-mixer/tests/background.py http://localhost:8765/dj-mixer/

The browser's page process is really stopped (SIGSTOP) for 5 s while both decks play. When it runs again the browser rushes
through the audio it is late on: before 3.25.1 the decks then played 4 to 6 times too fast. They must never move faster than
the clock, go on from where they stopped, stay in step, and keep their sound engine. Linux only.
"""
import asyncio, json, math, os, signal, struct, subprocess, sys, tempfile, wave
from playwright.async_api import async_playwright

URL = sys.argv[1] if len(sys.argv) > 1 else 'http://localhost:8765/dj-mixer/'
TMP = tempfile.mkdtemp(prefix='djbg-')
ok_all = []


def wav(name, seconds, tone):
    p = os.path.join(TMP, name)
    with wave.open(p, 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(44100)
        w.writeframes(b''.join(struct.pack('<h', int(9000 * math.sin(6.2832 * tone * i / 44100) * (1 if i % 22050 < 6000 else .3))) for i in range(seconds * 44100)))
    return p


def renderers(root):
    kids, todo, out = {}, [root], []
    for l in subprocess.run(['ps', '-eo', 'pid,ppid,args'], capture_output=True, text=True).stdout.splitlines()[1:]:
        a = l.split(None, 2); kids.setdefault(int(a[1]), []).append((int(a[0]), a[2] if len(a) > 2 else ''))
    while todo:
        for pid, args in kids.get(todo.pop(), []):
            todo.append(pid)
            if '--type=renderer' in args: out.append(pid)
    return out


def check(name, ok, info=''):
    ok_all.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + name + '  ' + str(info), flush=True)


async def run(br, engine, tracks):
    c = await br.new_context(viewport={'width': 1280, 'height': 900}); p = await c.new_page(); errs = []
    p.on('pageerror', lambda e: errs.append(str(e)))
    await p.goto(URL)
    await p.evaluate("e=>{for(const [k,v] of Object.entries({btask:'1',saver:'0',tour:'1',engine:e}))localStorage.setItem('djmix.'+k,v)}", engine)
    await p.reload(); await p.wait_for_timeout(3000); await p.mouse.click(5, 5)
    for i in (0, 1): await p.set_input_files(f'#f{i}', tracks[i])
    await p.wait_for_timeout(5000)
    eng = await p.evaluate("djDecks.forEach(d=>d.start()),djEngine"); await p.wait_for_timeout(3000)
    # position of both decks against the wall clock, every 50 ms
    await p.evaluate("()=>{window._r=[];setInterval(()=>_r.push([performance.now()/1000,...djDecks.map(d=>d.idx/d.buf.sampleRate)]),50)}")
    await p.wait_for_timeout(500)
    pids = renderers(os.getpid())
    for x in pids: os.kill(x, signal.SIGSTOP)
    await asyncio.sleep(5)
    for x in pids: os.kill(x, signal.SIGCONT)
    await p.wait_for_timeout(5000)
    r = await p.evaluate('_r'); now = await p.evaluate('djEngine')
    k = max(range(1, len(r)), key=lambda i: r[i][0] - r[i - 1][0]); a = r[k:]
    lead = max(x[1] - a[0][1] - (x[0] - a[0][0]) for x in a)       # how far the music ran ahead of the clock
    speed = (a[-1][1] - a[-40][1]) / (a[-1][0] - a[-40][0])
    apart = max(abs((x[2] - x[1]) - (r[k - 1][2] - r[k - 1][1])) for x in a[-20:])
    info = dict(ahead_s=round(lead, 2), speed_after=round(speed, 2), apart_ms=round(apart * 1000), slept=round(a[0][0] - r[k - 1][0], 1), errors=errs)
    check(f'back from another app, {eng}: no fast forward, same place, decks in step',
          info['slept'] > 4 and lead < 0.35 and 0.9 < speed < 1.1 and apart < 0.12 and now == eng and not errs, info)
    await c.close()


async def main():
    tracks = [wav('A - One.wav', 60, 220), wav('B - Two.wav', 60, 330)]
    async with async_playwright() as pw:
        br = await pw.chromium.launch(args=['--autoplay-policy=no-user-gesture-required'])
        for e in ('auto', 'main'): await run(br, e, tracks)
        await br.close()
    print('BACKGROUND TEST ' + ('PASSED' if all(ok_all) else 'FAILED')); sys.exit(0 if all(ok_all) else 1)

asyncio.run(main())
