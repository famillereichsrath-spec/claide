#!/usr/bin/env python3
"""Portail maison : service web, sans privileges. Reseau local et VPN uniquement."""
import ipaddress
import json
import os
import secrets
import shutil
import socket
import sys
import threading
import time
import urllib.parse
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

CONFIG = os.environ.get("PORTAIL_CONFIG", "/etc/portail/config.json")
PRISE = os.environ.get("PORTAIL_PRISE", "/run/portail/admin.sock")
WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".jpg": "image/jpeg", ".png": "image/png", ".woff2": "font/woff2", ".webmanifest": "application/manifest+json"}
FICHIERS = {"/" + n: n for n in os.listdir(WEB) if os.path.splitext(n)[1] in TYPES}
FICHIERS["/"] = "index.html"
VERBES = {"oubli", "reinitialiser", "ouvrir", "fermer", "duree", "mdp", "jellyfin", "redemarrer", "journaux", "debannir", "retirer", "adresses", "acces", "sauvegarder", "restaurer", "lecture"}
with open(CONFIG, encoding="utf-8") as f:
    CONF = json.load(f)
MACHINE = {"cpu": 0}
ENTREE = """<!doctype html><html lang="fr"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Accès protégé</title>
<style nonce="%(nonce)s">*{box-sizing:border-box}body{margin:0;min-height:100vh;display:grid;place-items:center;padding:24px;background:#15181a;color:#eef1f0;font:16px/1.45 system-ui,sans-serif}
main{width:100%%;max-width:380px}h1{margin:0 0 8px;font-size:28px}p{margin:0;color:#aab3b1}label{display:block;margin:24px 0 6px;font-weight:600}
input,button{width:100%%;min-height:48px;padding:0 14px;border-radius:10px;font:inherit}input{border:1px solid #7b888b;background:#15181a;color:inherit}
button{margin:14px 0 20px;border:0;background:#7ccbd8;color:#0f2024;font-weight:700;cursor:pointer}a{display:inline-block;padding:10px 0;color:#9adbe6}.erreur{margin-top:10px;color:#ffb49c}</style>
<main><h1>Accès protégé</h1><p>Cette application demande le mot de passe admin du portail.</p>
<form method="post" action="/portail-entrer"><label for="mdp">Mot de passe admin</label><input id="mdp" name="mdp" type="password" autocomplete="current-password" maxlength="200" required autofocus>%(erreur)s<button>Entrer</button></form>
<p><a href="http://%(portail)s/" target="_top">Ouvrir le portail</a></p><p><a href="http://%(portail)s/#oubli" target="_top">Mot de passe oublié ?</a></p></main></html>"""
COOKIE = "portail_passe=%s; Path=/; HttpOnly; SameSite=Strict; Max-Age=%d"


def mesurer():
    """Charge du processeur, toutes les 5 secondes."""
    avant = None
    while True:
        with open("/proc/stat") as f:
            v = [int(x) for x in f.readline().split()[1:9]]
        if avant:
            total = sum(v) - sum(avant)
            repos = v[3] + v[4] - avant[3] - avant[4]
            MACHINE["cpu"] = round(100 * (total - repos) / total) if total > 0 else 0
        avant = v
        time.sleep(5)


def machine():
    m = {}
    with open("/proc/meminfo") as f:
        for l in f:
            k, v = l.split(":")
            m[k] = int(v.split()[0]) * 1024
    d = shutil.disk_usage("/")
    return {"cpu": MACHINE["cpu"], "mem_utilisee": m["MemTotal"] - m["MemAvailable"], "mem_totale": m["MemTotal"],
            "disque_utilise": d.used, "disque_total": d.total}


def admin(demande):
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
        s.settimeout(150)
        s.connect(PRISE)
        s.sendall(json.dumps(demande).encode() + b"\n")
        with s.makefile("rb") as f:
            return json.loads(f.readline())


def adresse_locale(ip):
    a = ipaddress.ip_address(ip)
    return a.is_private or a.is_loopback


class Page(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 60
    server_version, sys_version = "Portail", ""

    def log_message(self, *a):
        pass

    def hote(self):
        """Nom demande, ou None s'il n'est pas a nous (protege contre le DNS rebinding)."""
        h = self.headers.get("Host", "")
        nom = h.rsplit(":", 1)[0] if ":" in h else h
        try:
            ipaddress.IPv4Address(nom)
            return nom
        except ValueError:
            n = nom.lower()
            return n if n in {"localhost", socket.gethostname().lower(), socket.gethostname().lower() + ".local"} | set(CONF.get("noms", [])) else None

    def repondre(self, code, corps, type_="application/json; charset=utf-8", cache="no-store", entetes=None, cadre=False, nonce=None):
        self.send_response(code)
        self.send_header("Content-Type", type_)
        self.send_header("Content-Length", str(len(corps)))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        if not cadre:
            self.send_header("X-Frame-Options", "DENY")
        for k, v in (entetes or {}).items():
            self.send_header(k, v)
        # Avec no-referrer, le navigateur masque l'origine du formulaire et l'entree serait refusee.
        self.send_header("Referrer-Policy", "same-origin" if cadre else "no-referrer")
        h = self.hote()
        parent = f"http://{h}:{CONF['port']}" if cadre and h else "'none'"
        cadres = " ".join(f"http://{h}:{a['cadre']}" for a in CONF["applis"] if a.get("cadre")) if h else "'none'"
        self.send_header("Content-Security-Policy", f"default-src 'none'; script-src 'self'; style-src 'self'{f" 'nonce-{nonce}'" if nonce else ''}; img-src 'self'; font-src 'self'; "
                         f"connect-src 'self'; manifest-src 'self'; frame-src {cadres}; frame-ancestors {parent}; base-uri 'none'; form-action {chr(39) + ('self' if cadre else 'none') + chr(39)}")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(corps)

    def json(self, code, valeur, entetes=None):
        self.repondre(code, json.dumps(valeur, ensure_ascii=False).encode(), entetes=entetes)

    def passe(self):
        """Passe d'acces aux applis protegees, garde dans un cookie illisible par les pages."""
        for c in self.headers.get("Cookie", "").split(";"):
            k, _, v = c.strip().partition("=")
            if k == "portail_passe":
                return v[:100]
        return None

    def passe_valide(self, prolonger):
        try:
            return admin({"verbe": "passe", "passe": self.passe(), "prolonger": prolonger})["data"]["valide"]
        except (OSError, ValueError, KeyError):
            return False

    def permis(self):
        if adresse_locale(self.client_address[0]) and self.hote():
            return True
        self.close_connection = True
        self.json(403, {"ok": False, "erreur": "Accès réservé au réseau local ou au VPN."})
        return False

    def page_entree(self, erreur=""):
        """Demande le mot de passe a l'adresse directe d'une appli protegee."""
        nonce = secrets.token_urlsafe(16)
        page = ENTREE % {"nonce": nonce, "portail": f"{self.hote()}:{CONF['port']}", "erreur": f'<p class="erreur" role="alert">{escape(erreur)}</p>' if erreur else ""}
        self.repondre(401, page.encode(), "text/html; charset=utf-8", cadre=True, nonce=nonce)

    def entrer(self, taille):
        """Formulaire de cette page, transmis par Caddy : l'adresse du visiteur est celle que Caddy a vue."""
        ip = self.client_address[0]
        if ipaddress.ip_address(ip).is_loopback:
            ip = self.headers.get("X-Forwarded-For", ip).split(",")[-1].strip()[:64]
        mdp = urllib.parse.parse_qs(self.rfile.read(taille).decode("utf-8", "replace")).get("mdp", [""])[0]
        try:
            r = admin({"verbe": "entrer", "mdp": mdp, "ip_client": ip})
        except (OSError, ValueError):
            r = {"ok": False, "erreur": "Le service d'administration ne répond pas."}
        if not r["ok"]:
            return self.page_entree(r["erreur"])
        self.repondre(303, b"", "text/plain", entetes={"Location": "/", "Set-Cookie": COOKIE % (r["data"]["passe"], 43200)})

    def demander(self, d):
        entetes = None
        try:
            if d["verbe"] == "fermer":
                d = {**d, "passe": self.passe()}
                entetes = {"Set-Cookie": COOKIE % ("", 0)}
            r = admin({**d, "ip_client": self.client_address[0]})
            if d["verbe"] == "acces" and r["ok"]:
                entetes = {"Set-Cookie": COOKIE % (r["data"].pop("passe"), 43200)}
            self.json(200, r, entetes)
        except (OSError, ValueError):
            self.json(200, {"ok": False, "erreur": "Le service d'administration ne répond pas."})

    def do_GET(self):
        if not self.permis():
            return
        chemin = self.path.split("?")[0]
        if chemin == "/api/config":
            return self.json(200, {"ok": True, "data": {"applis": [{k: a[k] for k in ("cle", "nom", "port", "cadre", "protege") if k in a} for a in CONF["applis"]],
                                                     "raccourcis": [{"nom": r["nom"], "url": r["url"]} for r in CONF.get("raccourcis", []) if r["url"].startswith("https://")]}})
        if chemin == "/api/passe":   # question posee par Caddy avant chaque acces a une appli protegee
            if self.passe_valide(True):
                return self.repondre(200, b"", "text/plain")
            return self.page_entree()
        if chemin == "/portail-entrer":
            return self.repondre(303, b"", "text/plain", entetes={"Location": "/"})
        if chemin == "/api/acces":
            return self.json(200, {"ok": True, "data": {"valide": self.passe_valide(False)}})
        if chemin == "/api/etat":
            try:
                r = admin({"verbe": "etat", "ip_client": self.client_address[0]})
            except (OSError, ValueError):
                r = {"ok": False, "erreur": "Le service d'administration ne répond pas."}
            if r["ok"]:
                r["data"]["machine"] = machine()
            return self.json(200, r)
        nom = FICHIERS.get(chemin)
        if not nom:
            return self.json(404, {"ok": False, "erreur": "Page introuvable."})
        with open(os.path.join(WEB, nom), "rb") as f:
            ext = os.path.splitext(nom)[1]
            self.repondre(200, f.read(), TYPES[ext], "max-age=86400" if ext in (".jpg", ".png", ".woff2") else "no-cache")

    do_HEAD = do_GET

    def do_POST(self):
        if not self.permis():
            return
        # Une page d'un autre site ne peut pas envoyer ce type de demande sans l'accord du portail.
        origine = self.headers.get("Origin")
        taille = self.headers.get("Content-Length", "")
        if self.path == "/portail-entrer" and self.headers.get_content_type() == "application/x-www-form-urlencoded" \
                and origine == "http://" + self.headers.get("Host", "") and taille.isdigit() and int(taille) <= 4096:
            return self.entrer(int(taille))
        if self.headers.get_content_type() != "application/json" or (origine and origine != "http://" + self.headers.get("Host", "")) \
                or not taille.isdigit() or int(taille) > 16384:
            self.close_connection = True
            return self.json(400, {"ok": False, "erreur": "Demande refusée."})
        try:
            d = json.loads(self.rfile.read(int(taille)))
            assert isinstance(d, dict)
        except (ValueError, AssertionError):
            return self.json(400, {"ok": False, "erreur": "Demande illisible."})
        verbe = self.path.removeprefix("/api/")
        if verbe not in VERBES:
            return self.json(404, {"ok": False, "erreur": "Demande inconnue."})
        self.demander({**d, "verbe": verbe})


class Serveur(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 64

    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
            super().handle_error(request, client_address)


if __name__ == "__main__":
    threading.Thread(target=mesurer, daemon=True).start()
    Serveur((CONF.get("ecoute", "0.0.0.0"), CONF["port"]), Page).serve_forever()
