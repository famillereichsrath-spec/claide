"""Prépare le site GitHub Pages, chaque appli indépendamment des autres.

- Une appli n'est testée que si son dossier a changé depuis sa version en ligne.
- Si ses tests échouent, sa version en ligne est gardée et les autres applis sont publiées quand même.
- versions.json, publié avec le site, retient le commit et la version en ligne de chaque appli.

    python .github/pages.py            teste les applis modifiées
    python .github/pages.py --tout     teste toutes les applis
"""
import datetime, glob, io, json, os, pathlib, shutil, subprocess, sys, tarfile, time, urllib.error, urllib.request
from zoneinfo import ZoneInfo

BASE = os.environ.get('SITE_EN_LIGNE', 'https://famillereichsrath-spec.github.io/claide/')
SITE = pathlib.Path('_site')
PORT = 8765
# dernier commit dont toutes les applis ont été publiées avant l'existence de versions.json
DEPART = 'd9df8f00b99ce35389d200a6b421eccef401c5a7'

APPLIS = {
    'dj-mixer': dict(
        marque='__DJV__',
        fichiers=['index.html', 'sw.js', 'manifest.webmanifest', '*.png', 'lame.min.js', 'LICENSE-lamejs.txt', 'v3/index.html'],
        tests=[  # commande, durée maximale en minutes
            ('python dj-mixer/tests/smoke.py {url}', 10),
            ('python dj-mixer/tests/background.py {url}', 3),
            ('python dj-mixer/tests/clock.py {url}', 3),
            ('node dj-mixer/tests/keylock.js', 5),
            ('python dj-mixer/tests/perf.py {url}', 15),
        ]),
    'fm1-controller': dict(
        marque='__FMV__',
        fichiers=['index.html', 'sw.js', 'manifest.webmanifest', '*.png'],
        tests=[('python fm1-controller/tests/smoke.py {url}', 5)]),
    'piano': dict(
        marque='__PIV__',
        fichiers=['index.html', 'sw.js', 'manifest.webmanifest', 'catalogue.json', 'partitions/*.json', 'mascotte/*.mp4', 'mascotte/*.jpg', 'mascotte/*.webp', 'osmd.min.js', 'LICENSE-osmd.txt', '*.png'],
        tests=[('python piano/tests/smoke.py {url}', 4), ('python piano/tests/import_micro.py {url}', 5), ('python piano/tests/comptes_jeux.py {url}', 6), ('python piano/tests/seance.py {url}', 5)]),
}


def git(*a, **k):
    return subprocess.run(['git', *a], check=True, capture_output=True, **k).stdout


def en_ligne():
    """Versions publiées. 404 : premier passage. Autre erreur : on arrête, sans toucher au site."""
    for essai in range(4):
        try:
            with urllib.request.urlopen(f'{BASE}versions.json?t={time.time()}', timeout=20) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return {a: {'commit': DEPART, 'version': None} for a in APPLIS}
        except (OSError, ValueError) as e:
            print('versions.json illisible :', e)
        time.sleep(5 * (essai + 1))
    sys.exit("Impossible de lire les versions en ligne : rien n'est publié.")


def construire(appli, commit, version, strict=False):
    """Copie dans _site l'appli telle qu'elle est dans ce commit.
    strict : tous les fichiers attendus doivent y être (un ancien commit peut ne pas avoir les plus récents)."""
    c, src, dst = APPLIS[appli], pathlib.Path('_src') / appli, SITE / appli
    shutil.rmtree(src, ignore_errors=True)
    shutil.rmtree(dst, ignore_errors=True)
    with tarfile.open(fileobj=io.BytesIO(git('archive', commit, appli))) as t:
        t.extractall('_src', filter='data')
    for motif in c['fichiers']:
        trouves = glob.glob(motif, root_dir=src)
        if not trouves and strict:
            raise SystemExit(f'{appli} : {motif} est absent du commit {commit[:7]}')
        for f in trouves:
            (dst / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(src / f, dst / f)
    for f in ('index.html', 'sw.js'):
        x = (dst / f).read_text(encoding='utf-8')
        if c['marque'] not in x:
            raise SystemExit(f"{appli}/{f} : {c['marque']} est absent")
        (dst / f).write_text(x.replace(c['marque'], version), encoding='utf-8')


def tester(appli):
    for cmd, minutes in APPLIS[appli]['tests']:
        cmd = cmd.format(url=f'http://localhost:{PORT}/{appli}/')
        print(f'::group::{cmd}', flush=True)
        try:
            ok = subprocess.run(cmd.split(), timeout=minutes * 60).returncode == 0
        except subprocess.TimeoutExpired:
            ok = False
            print('Trop long')
        print('::endgroup::', flush=True)
        print('réussi' if ok else 'ÉCHEC', ':', cmd, flush=True)
        if not ok:
            return False
    return True


def main():
    tete = git('rev-parse', 'HEAD').decode().strip()
    nouvelle = datetime.datetime.now(ZoneInfo('Europe/Paris')).strftime('%Y-%m-%d-%H%M')
    avant, apres, rates = en_ligne(), {}, []
    shutil.rmtree(SITE, ignore_errors=True)
    SITE.mkdir()
    serveur = subprocess.Popen([sys.executable, '-m', 'http.server', str(PORT), '-d', str(SITE)],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for appli in APPLIS:
            v = avant.get(appli)
            change = not v or subprocess.run(['git', 'diff', '--quiet', v['commit'], tete, '--', appli]).returncode != 0
            if not change and '--tout' not in sys.argv:
                print(f'{appli} : inchangée, pas de test')
                apres[appli] = {**v, 'version': v['version'] or nouvelle}
            else:
                construire(appli, tete, nouvelle, strict=True)
                time.sleep(1)
                if tester(appli):
                    apres[appli] = {'commit': tete, 'version': nouvelle if change or not v['version'] else v['version']}
                else:
                    rates.append(appli)
                    if not v:  # jamais publiée : on la laisse de côté
                        print(f'::error::{appli} : tests ratés, appli non publiée')
                        shutil.rmtree(SITE / appli)
                        continue
                    print(f'::error::{appli} : tests ratés, la version en ligne est gardée')
                    apres[appli] = {**v, 'version': v['version'] or nouvelle}
            construire(appli, **apres[appli])
    finally:
        serveur.terminate()
    (SITE / 'versions.json').write_text(json.dumps(apres, indent=1))
    (SITE / 'index.html').write_text('<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" content="0; url=dj-mixer/">'
                                     '<title>claide</title><a href="dj-mixer/">DJ mixer</a>\n')
    (SITE / '.nojekyll').touch()
    print('Site prêt :', json.dumps(apres, indent=1))
    if os.environ.get('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'], 'a') as f:
            f.write(f"rates={' '.join(rates)}\n")


if __name__ == '__main__':
    main()
