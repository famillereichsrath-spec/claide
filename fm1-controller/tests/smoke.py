"""Contrôleur FM-1 : tests automatiques, lancés avant chaque publication (GitHub Actions) ou à la main.

    python3 fm1-controller/tests/smoke.py http://localhost:8765/fm1-controller/

Un faux FM-1 remplace le vrai : il simule le MIDI USB (Web MIDI) et le MIDI Bluetooth (Web Bluetooth),
garde tout ce que la page envoie et peut renvoyer des messages comme le ferait le synthé.
Chaque vérification affiche PASS ou FAIL ; le script sort avec 1 si une seule échoue, ce qui bloque la publication.
"""
import sys
from playwright.sync_api import sync_playwright

URL = sys.argv[1] if len(sys.argv) > 1 else 'http://localhost:8765/fm1-controller/'

FAKE = r"""
(() => {
  const usb = [], ble = [];
  window.__usb = usb; window.__ble = ble;
  let inPort = null, notify = null;
  const outPort = {id: 'o1', name: 'FM-1 MIDI', send(d, t) { usb.push({d: [...d], t: t || performance.now()}); }};
  inPort = {id: 'i1', name: 'FM-1 MIDI', onmidimessage: null};
  const access = {outputs: new Map([['o1', outPort]]), inputs: new Map([['i1', inPort]]), onstatechange: null};
  navigator.requestMIDIAccess = async () => access;
  window.__usbIn = d => inPort.onmidimessage && inPort.onmidimessage({data: new Uint8Array(d)});
  const chr = {async startNotifications() {}, addEventListener(t, f) { notify = f; },
    async writeValueWithoutResponse(b) { ble.push([...b]); await new Promise(r => setTimeout(r, 4)); }};
  const dev = {name: 'FM-1', gatt: {async connect() { return {async getPrimaryService() { return {async getCharacteristic() { return chr; }}; }}; }},
    addEventListener(t, f) { window.__bleLost = f; }};
  navigator.bluetooth = {async requestDevice() { return dev; }};
  window.__bleIn = d => { const b = new Uint8Array(d); notify({target: {value: new DataView(b.buffer)}}); };
})();
"""

fails = 0
def check(name, ok, detail=''):
    global fails
    print(('PASS ' if ok else 'FAIL ') + name + (('  (' + str(detail) + ')') if detail != '' else ''))
    if not ok:
        fails += 1

with sync_playwright() as pw:
    b = pw.chromium.launch(args=['--autoplay-policy=no-user-gesture-required'])
    pg = b.new_page(viewport={'width': 1280, 'height': 900})
    errors = []
    pg.on('pageerror', lambda e: errors.append(str(e)))
    pg.add_init_script(FAKE)
    pg.goto(URL)
    pg.wait_for_timeout(800)
    pg.evaluate("localStorage.clear()")
    pg.reload(); pg.wait_for_timeout(800)

    # USB
    pg.click('#connect'); pg.wait_for_timeout(200)
    check('USB : connexion', 'FM-1' in pg.text_content('#ledtxt'), pg.text_content('#ledtxt'))
    k = pg.locator('#kb .w').first.bounding_box()
    pg.mouse.move(k['x'] + k['width'] / 2, k['y'] + k['height'] - 20); pg.mouse.down(); pg.wait_for_timeout(60); pg.mouse.up()
    sent = pg.evaluate("__usb.map(x=>x.d)")
    check('USB : une touche envoie Note on puis Note off', any(d[0] & 0xF0 == 0x90 for d in sent) and any(d[0] & 0xF0 == 0x80 for d in sent), sent[:3])

    # two-way sync: a knob turned on the FM-1 moves the page knob
    pg.evaluate("__usbIn([0xB0,74,99])"); pg.wait_for_timeout(50)
    vals = pg.evaluate("[...document.querySelectorAll('.knob')].map(k=>k.querySelector('.nm').value+'='+k.querySelector('.val').textContent)")
    check('Synchro : le CC 74 du FM-1 bouge le potentiomètre Brillance', 'Brillance=99' in vals, vals)
    pg.evaluate("__usbIn([0xC0,9])"); pg.wait_for_timeout(50)
    check('Synchro : changement de preset du FM-1 affiché', pg.text_content('#pgv') == '10', pg.text_content('#pgv'))

    # sequencer with MIDI clock
    pg.evaluate("__usb.length=0")
    pg.fill('#bpm', '120'); pg.check('#clk')
    pg.click('#play'); pg.wait_for_timeout(2100); pg.click('#play'); pg.wait_for_timeout(100)
    ev = pg.evaluate("__usb")
    clocks = [e['t'] for e in ev if e['d'] == [0xF8]]
    starts = [e for e in ev if e['d'] == [0xFA]]; stops = [e for e in ev if e['d'] == [0xFC]]
    ivals = [b2 - a2 for a2, b2 in zip(clocks, clocks[1:])]
    avg = sum(ivals) / len(ivals) if ivals else 0
    check('Horloge MIDI : Start, tops réguliers (24 par temps), Stop', starts and stops and abs(avg - 500 / 24) < 0.5 and max(ivals) - min(ivals) < 0.5, '%d tops, %.2f ms' % (len(clocks), avg))
    notes = sorted(e['t'] for e in ev if e['d'][0] & 0xF0 == 0x90 and e['d'][2] > 0)
    steps = sorted(set(round((t - notes[0]) / 125, 2) for t in notes)) if notes else []
    check('Séquenceur : notes calées sur la grille de doubles croches', notes and all(abs(s - round(s)) < 0.02 for s in steps), steps[:8])
    offs = sum(1 for e in ev if e['d'][0] & 0xF0 == 0x80)
    check('Séquenceur : chaque note a sa fin', offs >= len(notes), '%d on / %d off' % (len(notes), offs))
    # patterns + chain
    pg.click('#pats button[data-p="1"]')
    check('Séquenceur : motif B vide sélectionné', pg.evaluate("document.querySelectorAll('#grid button.on').length") == 0)
    pg.click('#pats button[data-p="0"]'); pg.click('#dup')
    check('Séquenceur : copie du motif A vers B', pg.evaluate("JSON.parse(localStorage.getItem('fm1c.seq2')).pats[1].some(s=>s.n.some(Boolean))"))

    # recorder: what the FM-1 plays, exported as a standard MIDI file
    pg.click('#rec')
    pg.evaluate("__usbIn([0x90,60,100])"); pg.wait_for_timeout(250); pg.evaluate("__usbIn([0x80,60,0])")
    pg.evaluate("__usbIn([0x90,64,90])"); pg.wait_for_timeout(250); pg.evaluate("__usbIn([0x80,64,0])")
    pg.click('#rec'); pg.wait_for_timeout(50)
    info = pg.text_content('#recinfo')
    check('Enregistreur : 2 notes enregistrées', '2 notes' in info, info)
    with pg.expect_download() as dl:
        pg.click('#recdl')
    data = open(dl.value.path(), 'rb').read()
    check('Enregistreur : fichier .mid valide', data[:4] == b'MThd' and b'MTrk' in data, data[:14])
    pg.click('#recplay'); pg.wait_for_timeout(200)
    check('Enregistreur : réouvert dans le lecteur', not pg.is_hidden('#player') and '2 notes' in pg.text_content('#fmeta'), pg.text_content('#fmeta'))

    # sound editor: SysEx parameter change in DX7 format
    pg.evaluate("__usb.length=0")
    pg.evaluate("document.getElementById('edalg').value=5;document.getElementById('edalg').dispatchEvent(new Event('input'))"); pg.wait_for_timeout(80)
    sx = [e['d'] for e in pg.evaluate("__usb") if e['d'][0] == 0xF0]
    check('Éditeur : algorithme 5 → F0 43 10 01 06 04 F7', [0xF0, 0x43, 0x10, 0x01, 0x06, 0x04, 0xF7] in sx, sx)
    pg.click('#edtabs button[data-t="op1"]')
    pg.evaluate("const r=document.querySelector('#edgrid input[data-p=\"121\"]');r.value=80;r.dispatchEvent(new Event('input',{bubbles:true}))"); pg.wait_for_timeout(80)
    sx = [e['d'] for e in pg.evaluate("__usb") if e['d'][0] == 0xF0]
    check('Éditeur : niveau de sortie OP1 = 80 → paramètre 121', [0xF0, 0x43, 0x10, 0x00, 121, 80, 0xF7] in sx, sx[-1:])
    pg.evaluate("__usb.length=0"); pg.click('#edsend'); pg.wait_for_timeout(100)
    check('Éditeur : « Envoyer tout » envoie 156 réglages', len([1 for e in pg.evaluate("__usb") if e['d'][0] == 0xF0]) == 156)
    # library: export one voice, import it back
    with pg.expect_download() as dl:
        pg.click('#edexp')
    syx = open(dl.value.path(), 'rb').read()
    check('Éditeur : export .syx d\'un son (163 octets)', len(syx) == 163 and syx[0] == 0xF0 and syx[-1] == 0xF7, len(syx))
    pg.set_input_files('#edimp', dl.value.path()); pg.wait_for_timeout(200)
    check('Éditeur : import du .syx dans « Mes sons »', pg.evaluate("document.querySelectorAll('#edlib .ent').length") == 1)
    # a 32-voice bank
    bank = bytearray([0xF0, 0x43, 0x00, 0x09, 0x20, 0x00]) + bytes(4096) + bytes([0, 0xF7])
    for v in range(32):
        bank[6 + v * 128 + 110] = v  # algorithm
        bank[6 + v * 128 + 118:6 + v * 128 + 128] = ('VOICE %02d   ' % (v + 1)).encode()[:10]
    import tempfile, os
    p = os.path.join(tempfile.mkdtemp(), 'bank.syx'); open(p, 'wb').write(bank)
    pg.set_input_files('#edimp', p); pg.wait_for_timeout(200)
    check('Éditeur : import d\'une banque de 32 sons', pg.evaluate("document.querySelectorAll('#edlib .ent').length") == 33)
    pg.click('#edlib .ent:nth-child(32) button[data-x="load"]'); pg.wait_for_timeout(80)
    check('Éditeur : son de banque chargé (algorithme 32)', pg.input_value('#edalg') == '32', pg.input_value('#edalg'))

    # Bluetooth
    pg.click('#bt'); pg.wait_for_timeout(300)
    check('Bluetooth : connexion', 'Bluetooth' in pg.text_content('#ledtxt'), pg.text_content('#ledtxt'))
    pg.evaluate("__ble.length=0")
    pg.evaluate("document.getElementById('edfb').value=7;document.getElementById('edfb').dispatchEvent(new Event('input'))"); pg.wait_for_timeout(120)
    pk = pg.evaluate("__ble")
    flat = [x for p_ in pk for x in p_[1:]]
    check('Bluetooth : SysEx découpé au format BLE MIDI', pk and 0xF0 in flat and 0xF7 in flat and max(len(p_) for p_ in pk) <= 20, pk)
    pg.evaluate("__bleIn([0x80,0x81,0xB0,7,33])"); pg.wait_for_timeout(50)
    vals = pg.evaluate("[...document.querySelectorAll('.knob')].map(k=>k.querySelector('.nm').value+'='+k.querySelector('.val').textContent)")
    check('Bluetooth : le volume du FM-1 bouge le potentiomètre', 'Volume=33' in vals, vals)

    # algorithm diagram, sound generator
    pg.evaluate("document.getElementById('edalg').value=16;document.getElementById('edalg').dispatchEvent(new Event('input'))"); pg.wait_for_timeout(50)
    lab = pg.get_attribute('#algsvg', 'aria-label') or ''
    check('Éditeur : schéma de l\'algorithme 16 (on entend l\'opérateur 1)', "l'opérateur 1" in lab and pg.evaluate("document.querySelectorAll('#algsvg rect').length") == 6, lab)
    pg.evaluate("__ble.length=0")
    pg.click('#edrnd'); pg.wait_for_timeout(400)
    v1 = pg.evaluate("JSON.parse(localStorage.getItem('fm1c.voice'))")
    check('Générateur : nouveau son créé et envoyé', v1[145:148] == [83, 79, 78] and len(pg.evaluate('__ble')) > 20, v1[145:155])
    pg.click('#edmut'); pg.wait_for_timeout(300)
    v2 = pg.evaluate("JSON.parse(localStorage.getItem('fm1c.voice'))")
    check('Générateur : « Muter » change le son', v2 != v1 and all(0 <= x <= 127 for x in v2))
    pg.click('#edundo'); pg.wait_for_timeout(300)
    check('Générateur : « Annuler » revient au son d\'avant', pg.evaluate("JSON.parse(localStorage.getItem('fm1c.voice'))") == v1)

    # scale-locked keyboard and chords
    pg.select_option('#scale', 'maj'); pg.select_option('#root', '0')
    pg.select_option('#kblock', 'scale'); pg.select_option('#kbchord', 'tri')
    pg.evaluate("__ble.length=0")
    pg.locator('#kb').scroll_into_view_if_needed(); pg.wait_for_timeout(100)
    kb = pg.locator('#kb [data-i="1"]').bounding_box()
    pg.mouse.move(kb['x'] + kb['width'] / 2, kb['y'] + kb['height'] / 2); pg.mouse.down(); pg.wait_for_timeout(150)
    rw = [x for p_ in pg.evaluate('__ble') for x in p_]
    on = sorted(rw[i + 1] for i in range(len(rw) - 2) if rw[i] == 0x90 and rw[i + 2] > 0)
    check('Clavier : Do# hors gamme joue l\'accord Do-Mi-Sol de la gamme', on == [60, 64, 67], (on, rw[:40]))
    pg.mouse.up(); pg.wait_for_timeout(80)
    pg.select_option('#kbchord', 'none'); pg.select_option('#kblock', 'all')

    # sequencer knob lane
    pg.click('#pats button[data-p="0"]')
    for _ in range(5): pg.click('#grid [data-x="c"][data-s="0"]')
    pg.evaluate("__ble.length=0"); pg.click('#play'); pg.wait_for_timeout(500); pg.click('#play'); pg.wait_for_timeout(80)
    raw = [x for p_ in pg.evaluate('__ble') for x in p_]
    hit = any(raw[i] == 0xB0 and raw[i + 1] == 74 and raw[i + 2] == 127 for i in range(len(raw) - 2))
    check('Séquenceur : la ligne « Potar » envoie CC 74 = 127 au pas 1', hit)

    # installable app
    check('Appli : manifeste présent', pg.evaluate("!!document.querySelector('link[rel=manifest]')"))
    check('Aucune erreur JavaScript', not errors, errors[:3])
    b.close()

print('\n' + ('Tout est bon.' if not fails else '%d vérification(s) en échec.' % fails))
sys.exit(1 if fails else 0)
