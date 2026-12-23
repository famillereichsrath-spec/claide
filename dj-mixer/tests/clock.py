import asyncio,sys,os
# MIDI clock out test: a fake USB synth receives the clock while deck A plays a 124 BPM kick; the screen is frozen 150 ms in the middle (a busy tablet), the ticks must stay even
from playwright.async_api import async_playwright
import wave,struct,math,tempfile
def wav(path,sec,bpm=124):
    sr=44100;n=int(sr*sec)
    with wave.open(path,'wb') as w:
        w.setnchannels(1);w.setsampwidth(2);w.setframerate(sr)
        fr=bytearray()
        for i in range(n):
            t=i/sr;ph=(t*bpm/60)%1;v=math.sin(2*math.pi*60*t)*math.exp(-ph*20)*0.8
            fr+=struct.pack('<h',int(v*32000))
        w.writeframes(bytes(fr))
    return path
A=wav(os.path.join(tempfile.mkdtemp(),'Kick 124.wav'),30)
MOCK="""window.__out=[];const o={id:'o1',name:'FM-1',send(d,t){__out.push({d:[...d],t:t||performance.now()})}};
navigator.requestMIDIAccess=async()=>({inputs:new Map(),outputs:new Map([['o1',o]]),onstatechange:null,addEventListener(){}})"""
async def main():
    async with async_playwright() as pw:
        b=await pw.chromium.launch(args=['--autoplay-policy=no-user-gesture-required']);p=await b.new_page()
        errs=[];p.on('pageerror',lambda e:errs.append(str(e)))
        await p.add_init_script(MOCK);await p.goto(sys.argv[1]);await p.wait_for_timeout(1500)
        await p.evaluate("document.getElementById('mconn').click()");await p.wait_for_timeout(500)
        opts=await p.evaluate("[...document.querySelectorAll('#mclk option')].map(o=>o.value+':'+o.textContent)");print('options',opts)
        await p.evaluate("(()=>{const s=document.getElementById('mclk');s.value='o1';s.dispatchEvent(new Event('change'))})()")
        await p.set_input_files('#f0',A);await p.wait_for_timeout(6000)
        await p.evaluate("__out.length=0")
        await p.evaluate("djTab('a');djDecks[0].start()")
        await p.wait_for_timeout(2000)
        await p.evaluate("(()=>{const t=performance.now();while(performance.now()-t<150){}})()")
        await p.wait_for_timeout(2000)
        ev=await p.evaluate("__out");st=await p.text_content('#mclkst')
        ck=[e['t'] for e in ev if e['d']==[0xF8]];fa=[e for e in ev if e['d']==[0xFA]]
        iv=[b_-a for a,b_ in zip(ck,ck[1:])]
        ok=len(fa)==1 and len(ck)>80 and iv and abs(sum(iv)/len(iv)-60000/124/24)<0.3 and max(iv)-min(iv)<2 and not errs and 'o1:FM-1' in opts
        print(('PASS' if ok else 'FAIL')+' MIDI clock out: Start, then 24 even ticks per beat at the deck tempo');print('status',st,'start',len(fa),'ticks',len(ck),'avg',sum(iv)/len(iv) if iv else None,'expect',60000/124/24,'spread',(max(iv)-min(iv)) if iv else None)
        print('errors',errs[:3]);await b.close();sys.exit(0 if ok else 1)
asyncio.run(main())
