#!/usr/bin/env python3
"""Controle apres installation : ce que le portail voit, en clair."""
import json
import sys
import time
import urllib.error
import urllib.request

ouvrir = urllib.request.build_opener(urllib.request.ProxyHandler({})).open
base = f"http://127.0.0.1:{sys.argv[2]}"


def lire(chemin):
    with ouvrir(base + chemin, timeout=60) as r:
        return json.load(r)


try:
    conf, etat = lire("/api/config")["data"], lire("/api/etat")
except Exception:
    sys.exit(1)
if not etat["ok"]:
    sys.exit(1)
if sys.argv[1] == "portail":
    sys.exit(0)
etat = etat["data"]
for _ in range(8):   # laisse finir le controle des disques
    if not (etat["infra"] or {}).get("en_cours"):
        break
    time.sleep(2)
    etat = lire("/api/etat")["data"]
if (etat["infra"] or {}).get("en_cours"):
    etat["infra"] = None
MOTS = {"ok": "en ligne", "panne": "NE REPOND PAS", "arrete": "ARRETE", "demarrage": "demarrage"}
for a, e in zip(conf["applis"], etat["applis"]):
    notes = []
    if not e["pilotable"]:
        notes.append(f"service {a['unite']} introuvable, pas de redemarrage possible")
    if a.get("port") and not e["histo"]:
        notes.append("pas d'historique dans Uptime")
    if a.get("cadre"):
        try:
            r = ouvrir(f"http://127.0.0.1:{a['cadre']}/", timeout=10)
        except urllib.error.HTTPError as err:
            r = err
        except Exception:
            r = None
        if a.get("protege") and r is not None:
            notes.append("demande le mot de passe admin" if r.status == 401 else "PROTECTION INACTIVE")
        elif r is None:
            notes.append(f"affichage dans le portail impossible (port {a['cadre']})")
        elif r.headers.get("X-Frame-Options") or "frame-ancestors" in (r.headers.get("Content-Security-Policy") or "").replace("frame-ancestors *", ""):
            notes.append("refuse l'affichage dans le portail")
    print(f"   {a['nom']:<11}{MOTS[e['statut']]:<15}{' ; '.join(notes)}")
inf = etat["infra"]
print(f"   Caddy : {MOTS.get(inf['caddy'], 'non utilise') if inf else 'controle impossible'}")
for d in inf["disques"] if inf else []:
    print(f"   Disque {d['nom']} : " + (f"{d['libre'] / 1e9:.0f} Go libres sur {d['total'] / 1e9:.0f}" if d["statut"] == "ok" else "ABSENT"))
print("\n   Adresses directes, testees depuis la VM")
for l in json.load(open("/etc/portail/config.json", encoding="utf-8"))["liens"]:
    for url in dict.fromkeys(u for u in (l.get("local"), l.get("externe")) if u):
        try:
            ouvrir(url, timeout=8).close()
            bon = True
        except urllib.error.HTTPError as err:
            bon = err.code < 500
        except Exception:
            bon = False
        print(f"   {'ok' if bon else 'SANS REPONSE':<13}{l['nom']:<13}{url}")
print(f"\n   Fail2ban : {len(etat['bans'])} ban(s) en cours")
print(f"   Sauvegarde : {etat['sauvegarde']['dossier'] or 'NON CONFIGUREE'}")
print("   Mot de passe oublie : " + ("actif, par courriel" if etat["recuperation"] else "pas encore actif, lance : portail-courriel"))
print(f"\nPortail pret : {next(l['local'] for l in json.load(open('/etc/portail/config.json', encoding='utf-8'))['liens'] if l['nom'] == 'Portail')}")
