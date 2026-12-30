"""Faux portail pour les essais : les vraies pages de portail-vm/web, avec des données inventées."""
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../portail-vm/web")
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript", ".css": "text/css", ".jpg": "image/jpeg", ".png": "image/png", ".woff2": "font/woff2"}
APPLIS = [{"cle": c, "nom": n, "port": 8089, "cadre": 8089} for c, n in (("jellyfin", "Jellyfin"), ("navidrome", "Navidrome"), ("prowlarr", "Prowlarr"), ("media2hub", "Media2Hub"), ("mediahub", "Media hub"), ("uptime", "Uptime"))]
APPLIS.append({"cle": "fail2ban", "nom": "Fail2ban"})


class Page(BaseHTTPRequestHandler):
    def log_message(self, *a):
        print(self.command, self.path, self.headers.get("User-Agent"), flush=True)

    def do_GET(self):
        self.log_message()
        t, ch = "application/json", self.path.split("?")[0]
        if ch == "/api/config":
            b = {"applis": APPLIS, "liens": [], "ssh": ""}
        elif ch == "/api/etat":
            b = {"applis": [{"cle": a["cle"], "statut": "ok", "pilotable": True, "histo": None} for a in APPLIS], "bans": [], "confiance": [],
                 "evenements": [{"t": int(time.time()), "texte": "Essai"}], "duree": 10, "jellyfin": False,
                 "sauvegarde": {"dernier": {}, "archives": [], "dossier": "", "garder": 7, "heure": "04:00"},
                 "machine": {"cpu": 5, "mem_utilisee": 2 ** 30, "mem_totale": 4 * 2 ** 30, "disque_utilise": 2 ** 33, "disque_total": 2 ** 35}}
        else:
            f = os.path.join(WEB, os.path.basename(ch) or "index.html")
            if not os.path.isfile(f):
                return self.send_error(404)
            t = TYPES.get(os.path.splitext(f)[1], "application/octet-stream")
            b = open(f, "rb").read()
        b = b if isinstance(b, bytes) else json.dumps({"ok": True, "data": b}).encode()
        self.send_response(200)
        self.send_header("Content-Type", t)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_POST(self):
        self.send_error(400)




class Appli(BaseHTTPRequestHandler):
    """Fausse appli affichée dans le portail, sur un autre port : note ce que le téléphone a retenu."""
    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path.startswith("/memoire"):
            print("MEMOIRE", self.path, "cookie-recu=" + str(self.headers.get("Cookie")), flush=True)
        b = b"""<!doctype html><title>Appli</title><h1>Fausse appli</h1><script>
let l, s, e = ''; try { l = +localStorage.n || 0; localStorage.n = l + 1; s = +sessionStorage.n || 0; sessionStorage.n = s + 1; } catch (x) { e = x.name; }
const c = document.cookie; document.cookie = 'courte=oui; path=/; SameSite=Lax'; document.cookie = 'jeton=oui; max-age=999999; path=/; SameSite=Lax';
fetch('/memoire?local=' + l + '&session=' + s + '&cookie=' + (c.includes('jeton') ? 'oui' : 'non') + '&cookie_session=' + (c.includes('courte') ? 'oui' : 'non') + '&erreur=' + e);
</script>"""
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)


threading.Thread(target=ThreadingHTTPServer(("0.0.0.0", 8089), Appli).serve_forever, daemon=True).start()
ThreadingHTTPServer(("0.0.0.0", 8088), Page).serve_forever()
