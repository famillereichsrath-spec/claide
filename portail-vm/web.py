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
VERBES = {"oubli", "reinitialiser", "ouvrir", "fermer", "duree", "mdp", "jellyfin", "redemarrer", "journaux", "debannir", "retirer", "adresses", "connexion", "deconnexion", "comptes", "compte_ajouter", "compte_modifier", "compte_supprimer", "sauvegarder", "restaurer", "lecture"}
with open(CONFIG, encoding="utf-8") as f:
    CONF = json.load(f)
MACHINE = {"cpu": 0}
ENTREE = """<!doctype html><html lang="fr"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Accès protégé</title>
<style nonce="%(nonce)s">*{box-sizing:border-box}body{margin:0;min-height:100vh;display:grid;place-items:center;padding:24px;background:%(fond)s;color:%(encre)s;font:16px/1.45 system-ui,sans-serif}
main{width:100%%;max-width:380px}h1{margin:0 0 8px;font-size:28px}p{margin:0;color:%(doux)s}label{display:block;margin:24px 0 6px;font-weight:600}
input,select,button{width:100%%;min-height:48px;padding:0 14px;border-radius:10px;font:inherit}input,select{border:1px solid %(bord)s;background:%(fond)s;color:inherit}
button{margin:14px 0 20px;border:0;background:%(bouton)s;color:%(sur)s;font-weight:700;cursor:pointer}a{display:inline-block;padding:10px 0;color:%(lien)s}.erreur{margin-top:10px;color:#ffb49c}</style>
<main><h1>%(titre)s</h1><p>%(texte)s</p>
<form method="post" action="/portail-entrer"><label for="compte">Compte</label><select id="compte" name="compte">%(comptes)s</select><label for="mdp">Mot de passe</label><input id="mdp" name="mdp" type="password" autocomplete="current-password" maxlength="200" required autofocus>%(erreur)s<button>Entrer</button></form>
<p><a href="http://%(portail)s/" target="_top">Ouvrir le portail</a></p></main></html>"""
COULEURS = {"sombre": {"fond": "#15181a", "encre": "#eef1f0", "doux": "#aab3b1", "bord": "#7b888b", "bouton": "#7ccbd8", "sur": "#0f2024", "lien": "#9adbe6"},
            "bresil": {"fond": "#021b47", "encre": "#f4f8ff", "doux": "#a8c0e2", "bord": "#7f9cc8", "bouton": "#ffdf00", "sur": "#002776", "lien": "#ffe566"}}
COOKIE = "portail_passe=%s; Path=/; HttpOnly; SameSite=Strict; Max-Age=%d"
MOIS = 30 * 86400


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

    def cookie(self, nom):
        for c in self.headers.get("Cookie", "").split(";"):
            k, _, v = c.strip().partition("=")
            if k == nom:
                return v[:100]
        return None

    def passe(self):
        """Connexion de ce navigateur, gardee dans un cookie illisible par les pages."""
        return self.cookie("portail_passe")

    def theme(self):
        t = self.cookie("portail_theme")
        return t if t in COULEURS else "sombre"

    def demande_admin(self, d):
        """Transmet une demande avec le cookie de connexion. Le navigateur ne peut pas fournir lui-meme ces champs."""
        ip = self.client_address[0]
        if ipaddress.ip_address(ip).is_loopback and "X-Portail-Appli" in self.headers:   # transmise par Caddy, qui a vu le vrai visiteur
            ip = self.headers.get("X-Forwarded-For", ip).split(",")[-1].strip()[:64]
        try:
            return admin({**{k: v for k, v in d.items() if k != "interne"}, "passe": self.passe(), "ip_client": ip})
        except (OSError, ValueError):
            return {"ok": False, "erreur": "Le service d'administration ne répond pas."}

    def permis(self):
        if adresse_locale(self.client_address[0]) and self.hote():
            return True
        self.close_connection = True
        self.json(403, {"ok": False, "erreur": "Accès réservé au réseau local ou au VPN."})
        return False

    def page_entree(self, code, titre, texte, erreur=""):
        """Page de connexion, a l'adresse directe d'une appli protegee."""
        r = self.demande_admin({"verbe": "moi", "sans": True})
        comptes = (r["data"].get("comptes") if r["ok"] else None) or [{"id": "admin", "nom": "Admin"}]
        nonce = secrets.token_urlsafe(16)
        page = ENTREE % {**COULEURS[self.theme()], "nonce": nonce, "portail": f"{self.hote()}:{CONF['port']}", "titre": escape(titre), "texte": escape(texte), "erreur": f'<p class="erreur" role="alert">{escape(erreur)}</p>' if erreur else "",
                         "comptes": "".join(f'<option value="{escape(c["id"])}">{escape(c["nom"])}</option>' for c in comptes)}
        self.repondre(code, page.encode(), "text/html; charset=utf-8", cadre=True, nonce=nonce)

    def garder(self, cle):
        """Reponse a Caddy, avant chaque acces a une appli protegee."""
        r = self.demande_admin({"verbe": "passe", "appli": cle})
        if r["ok"] and r["data"]["valide"]:
            return self.repondre(200, b"", "text/plain")
        nom = next((a["nom"] for a in CONF["applis"] if a["cle"] == cle), "Cette application")
        if r["ok"] and r["data"]["connecte"]:
            return self.page_entree(403, "Accès refusé", f"Le compte {r['data']['nom']} n'a pas accès à {nom}. Connecte-toi avec un autre compte.")
        self.page_entree(401, "Connexion", f"{nom} demande un compte du portail.")

    def entrer(self, taille):
        """Formulaire de cette page, transmis par Caddy."""
        champs = urllib.parse.parse_qs(self.rfile.read(taille).decode("utf-8", "replace"))
        r = self.demande_admin({"verbe": "connexion", "compte": champs.get("compte", [""])[0], "mdp": champs.get("mdp", [""])[0], "jeton": False})
        if not r["ok"]:
            return self.page_entree(401, "Connexion", "Cette application demande un compte du portail.", r["erreur"])
        self.repondre(303, b"", "text/plain", entetes={"Location": "/", "Set-Cookie": COOKIE % (r["data"]["passe"], MOIS)})

    def demander(self, d):
        r, entetes = self.demande_admin(d), None
        if d["verbe"] == "connexion" and r["ok"]:
            entetes = {"Set-Cookie": COOKIE % (r["data"].pop("passe"), MOIS)}
        elif d["verbe"] == "deconnexion":
            entetes = {"Set-Cookie": COOKIE % ("", 0)}
        self.json(200, r, entetes)

    def do_GET(self):
        if not self.permis():
            return
        chemin = self.path.split("?")[0]
        if chemin == "/api/config":   # l'appli Android reconnait le portail au champ "applis"
            r = self.demande_admin({"verbe": "moi"})
            if r["ok"]:
                droits = r["data"].pop("droits", [])
                voit = droits + (["fail2ban"] if r["data"].get("admin") else [])
                r["data"]["applis"] = [{k: a[k] for k in ("cle", "nom", "port", "cadre", "protege") if k in a} for a in CONF["applis"] if a["cle"] in voit]
                r["data"]["raccourcis"] = [{"nom": x["nom"], "url": x["url"]} for x in CONF.get("raccourcis", []) if x["url"].startswith("https://") and "lien:" + x["nom"] in droits]
                r["data"]["droits"] = droits
            return self.json(200, r)
        if chemin == "/api/passe":
            return self.garder(urllib.parse.parse_qs(self.path.partition("?")[2]).get("appli", [""])[0])
        if chemin == "/portail-entrer":
            return self.repondre(303, b"", "text/plain", entetes={"Location": "/"})
        if chemin == "/api/etat":
            r = self.demande_admin({"verbe": "etat"})
            if r["ok"] and r["data"]["admin"]:
                r["data"]["machine"] = machine()
            return self.json(200, r)
        nom = FICHIERS.get(chemin)
        if not nom:
            return self.json(404, {"ok": False, "erreur": "Page introuvable."})
        with open(os.path.join(WEB, nom), "rb") as f:
            ext = os.path.splitext(nom)[1]
            corps = f.read()
            if nom == "index.html" and self.theme() == "bresil":   # des la premiere image, sans passer par le theme sombre
                corps = corps.replace(b'<html lang="fr">', b'<html lang="fr" data-theme="bresil">', 1).replace(b'content="#070b14"', b'content="#011232"', 1)
            self.repondre(200, corps, TYPES[ext], "max-age=86400" if ext in (".jpg", ".png", ".woff2") else "no-cache")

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
