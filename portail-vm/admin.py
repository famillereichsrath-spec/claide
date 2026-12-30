#!/usr/bin/env python3
"""Portail maison : service d'administration (root).

Il n'ecoute que sur une prise locale (/run/portail/admin.sock). Le service web, sans
privileges, lui transmet les demandes. Toute action exige le mot de passe admin ou un
jeton de deverrouillage, verifies ici et jamais par le service web.
"""
import contextlib
import fcntl
import getpass
import email.message
import email.utils
import glob
import gzip
import hashlib
import hmac
import io
import ipaddress
import json
import os
import re
import secrets
import shutil
import smtplib
import socketserver
import sqlite3
import ssl
import stat
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import urllib.error
import urllib.request

CONFIG = os.environ.get("PORTAIL_CONFIG", "/etc/portail/config.json")
ETAT = os.environ.get("PORTAIL_ETAT", "/var/lib/portail")
PRISE = os.environ.get("PORTAIL_PRISE", "/run/portail/admin.sock")
F2B_DB = os.environ.get("PORTAIL_F2B_DB", "/var/lib/fail2ban/fail2ban.sqlite3")
DUREES = (0, 5, 10, 30, 60)
MDP_MIN = 12
NOM_ARCHIVE = re.compile(r"^reglages-\d{8}-\d{6}\.tar\.gz$")


class Refus(Exception):
    """Erreur a montrer telle quelle a l'utilisateur."""


# ---------- petits outils ----------

def lire(nom, defaut):
    try:
        with open(os.path.join(ETAT, nom), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return defaut


def ecrire(nom, valeur):
    os.makedirs(ETAT, mode=0o700, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=ETAT)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(valeur, f, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, os.path.join(ETAT, nom))


def config():
    with open(CONFIG, encoding="utf-8") as f:
        return json.load(f)


def lancer(*cmd, delai=20):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=delai, errors="replace",
                           env={**os.environ, "LC_ALL": "C.UTF-8"})
        return r.returncode, r.stdout, r.stderr
    except FileNotFoundError:
        return 127, "", cmd[0] + " introuvable"
    except subprocess.TimeoutExpired:
        return 124, "", "delai depasse"


_cache, _verrous, _verrou_cache = {}, {}, threading.Lock()


def garde(cle, duree, fonction):
    """Garde un resultat en memoire, avec un seul calcul a la fois par cle."""
    with _verrou_cache:
        verrou = _verrous.setdefault(cle, threading.Lock())
    with verrou:
        vu = _cache.get(cle)
        if vu and time.monotonic() - vu[0] < duree:
            return vu[1]
        valeur = fonction()
        _cache[cle] = (time.monotonic(), valeur)
        return valeur


_verrou_journal = threading.Lock()


def noter(texte):
    with _verrou_journal:
        lignes = lire("journal.json", [])
        lignes.append({"t": int(time.time()), "texte": texte})
        ecrire("journal.json", lignes[-100:])


# ---------- mot de passe et deverrouillage ----------

_verrou_auth = threading.Lock()
_jetons, _echecs, _empreinte_vue = {}, {}, None


def hacher(mdp, sel):
    return hashlib.scrypt(mdp.encode(), salt=sel, n=2 ** 14, r=8, p=1, dklen=32)


def definir_mdp(mdp):
    if len(mdp) < MDP_MIN:
        raise Refus(f"Le mot de passe doit faire au moins {MDP_MIN} caractères.")
    if len(mdp) > 200:
        raise Refus("Le mot de passe est trop long.")
    sel = secrets.token_bytes(16)
    ecrire("mdp.json", {"sel": sel.hex(), "hash": hacher(mdp, sel).hex()})


def correspond(mdp, ref):
    return hmac.compare_digest(hacher(mdp, bytes.fromhex(ref["sel"])).hex(), ref["hash"])


def verifier_mdp(mdp, adresse, groupe=None):
    """Leve Refus si le mot de passe est faux. Attente de 5 minutes apres 5 erreurs, comptees par appareil et par compte :
    sinon, un groupe pourrait effacer ses erreurs sur le compte admin en se connectant au sien."""
    ip = (adresse, groupe["id"] if groupe else "admin")
    if not isinstance(mdp, str) or not 0 < len(mdp) <= 200:
        raise Refus("Saisis le mot de passe." if groupe else "Saisis le mot de passe admin.")
    with _verrou_auth:
        nb, jusqua = _echecs.get(ip, (0, 0))
        reste = jusqua - time.monotonic()
        if reste > 0:
            raise Refus(f"Trop d'erreurs. Réessaie dans {int(reste // 60) + 1} min.")
        ref = groupe or lire("mdp.json", None)
        if not ref:
            raise Refus("Aucun mot de passe défini. Lance portail-motdepasse sur la VM.")
        if correspond(mdp, ref):
            _echecs.pop(ip, None)
            return
        nb += 1
        _echecs[ip] = (0, time.monotonic() + 300) if nb >= 5 else (nb, 0)
        if len(_echecs) > 500:
            _echecs.clear()
    if nb >= 5:
        noter(f"5 mots de passe faux depuis {adresse} (compte {groupe['nom'] if groupe else 'Admin'})")
        raise Refus("Trop d'erreurs. Réessaie dans 5 min.")
    raise Refus("Mot de passe incorrect.")


def reglages():
    r = {"duree": 10, "jellyfin_cle": ""}
    r.update(lire("reglages.json", {}))
    return r


def _purger():
    """Oublie les jetons expires, et tous les jetons si le mot de passe a change."""
    global _empreinte_vue
    empreinte = (lire("mdp.json", {}) or {}).get("hash")
    if empreinte != _empreinte_vue:
        _jetons.clear()
        _empreinte_vue = empreinte
    for j in [j for j, v in _jetons.items() if v["fin"] < time.monotonic()]:
        del _jetons[j]


def ouvrir(ip):
    duree = reglages()["duree"]
    with _verrou_auth:
        _purger()
        jeton = secrets.token_urlsafe(32)
        _jetons[jeton] = {"fin": time.monotonic() + (duree * 60 or 60), "unique": duree == 0, "ip": ip}
        return {"jeton": jeton, "secondes": duree * 60, "unique": duree == 0}


def exiger_jeton(jeton, ip):
    with _verrou_auth:
        _purger()
        v = _jetons.get(jeton) if isinstance(jeton, str) else None
        if not v or v["ip"] != ip:
            raise Refus("verrouille")
        if v["unique"]:
            del _jetons[jeton]


# ---------- comptes par groupe et connexions ----------

SESSION_REPOS = 30 * 86400            # une connexion inutilisee pendant 30 jours est oubliee
DUREES_ACCES = (0, 1, 3, 7)           # en jours, 0 : sans limite
_verrou_comptes = threading.RLock()
_sessions = None                      # empreinte du cookie -> {"g": groupe ou "admin", "vu": date, "e": debut du hash du mot de passe}


def droits_possibles():
    c = config()
    return [{"cle": a["cle"], "nom": a["nom"]} for a in c["applis"] if a.get("port")] + [{"cle": "lien:" + r["nom"], "nom": r["nom"]} for r in c.get("raccourcis", [])]


def groupes():
    l = lire("groupes.json", None)
    if l is None:   # premiers groupes, sans mot de passe : personne ne peut s'y connecter avant que l'admin en choisisse un
        existe = [d["cle"] for d in droits_possibles()]
        depart = (("Famille", ("jellyfin", "navidrome", "lien:DJ mixer", "media2hub")), ("Amis", ("jellyfin", "navidrome", "lien:DJ mixer")), ("Invités", ("jellyfin", "lien:DJ mixer")))
        l = [{"id": secrets.token_hex(4), "nom": n, "actif": False, "fin": None, "droits": [x for x in d if x in existe], "sel": "", "hash": ""} for n, d in depart]
        ecrire("groupes.json", l)
    return l


def accessible(g):
    return bool(g["actif"] and g["hash"] and (g["fin"] is None or g["fin"] > time.time()))


def sessions():
    global _sessions
    if _sessions is None:
        _sessions = lire("sessions.json", {})
    return _sessions


def deconnecter(qui):
    """Oublie toutes les connexions d'un compte."""
    s = sessions()
    partis = [k for k, v in s.items() if v["g"] == qui]
    for k in partis:
        del s[k]
    if partis:
        ecrire("sessions.json", s)


def empreinte(passe):
    return hashlib.sha256(passe.encode()).hexdigest() if isinstance(passe, str) and passe else ""


def session(passe, prolonger=False):
    """Compte connecte dans ce navigateur, verifie a chaque demande : None, ou {"admin", "nom", "droits"}."""
    with _verrou_comptes:
        s, k, t = sessions(), empreinte(passe), time.time()
        v = s.get(k)
        if not v:
            return None
        if v["g"] == "admin":
            ref, compte = lire("mdp.json", {}).get("hash"), {"admin": True, "nom": "Admin", "droits": [d["cle"] for d in droits_possibles()]}
        else:
            g = next((g for g in groupes() if g["id"] == v["g"]), None)
            ref = g["hash"] if g and accessible(g) else None
            compte = g and {"admin": False, "nom": g["nom"], "droits": [d["cle"] for d in droits_possibles() if d["cle"] in g["droits"]]}
        if not ref or ref[:16] != v["e"] or t - v["vu"] > SESSION_REPOS:
            del s[k]
            ecrire("sessions.json", s)
            return None
        if prolonger and t - v["vu"] > 3600:
            v["vu"] = int(t)
            ecrire("sessions.json", s)
        return compte


def exiger_session(passe):
    c = session(passe, True)
    if not c:
        raise Refus("deconnecte")
    return c


def connecter(qui, mdp, ip, avec_jeton):
    g = None
    if qui != "admin":
        g = next((g for g in groupes() if g["id"] == qui and accessible(g)), None)
        if not g:
            raise Refus("Ce compte n'est pas ouvert.")
    verifier_mdp(mdp, ip, g)
    with _verrou_comptes:
        s, passe, t = sessions(), secrets.token_urlsafe(32), int(time.time())
        for k in [k for k, v in s.items() if t - v["vu"] > SESSION_REPOS]:
            del s[k]
        s[empreinte(passe)] = {"g": qui, "vu": t, "e": (g or lire("mdp.json", {}))["hash"][:16]}
        ecrire("sessions.json", s)
    return {"passe": passe, **({"cle": ouvrir(ip)} if qui == "admin" and avec_jeton and reglages()["duree"] else {})}


def comptes():
    t = time.time()
    return {"applis": droits_possibles(), "groupes": [{"id": g["id"], "nom": g["nom"], "droits": g["droits"], "mdp": bool(g["hash"]), "fin": g["fin"],
                                                      "statut": "ouvert" if accessible(g) else "expire" if g["actif"] and g["fin"] and g["fin"] <= t else "ferme"} for g in groupes()]}


def modifier_compte(d):
    """Creation, changement et suppression : l'admin a deja prouve son mot de passe (jeton)."""
    with _verrou_comptes:
        l, verbe = groupes(), d["verbe"]
        if verbe == "compte_ajouter":
            if len(l) >= 20:
                raise Refus("20 groupes au maximum.")
            g = {"id": secrets.token_hex(4), "nom": "", "actif": True, "fin": None, "droits": [], "sel": "", "hash": ""}
        else:
            g = next((g for g in l if g["id"] == d.get("id")), None)
            if not g:
                raise Refus("Ce groupe n'existe plus.")
        if verbe == "compte_supprimer":
            ecrire("groupes.json", [x for x in l if x is not g])
            deconnecter(g["id"])
            noter(f"Compte {g['nom']} supprimé")
            return {"message": f"{g['nom']} est supprimé.", **comptes()}
        avant, message = accessible(g), f"{g['nom']} : enregistré."
        if "nom" in d:
            nom = " ".join(str(d["nom"]).split())
            if not 0 < len(nom) <= 30:
                raise Refus("Donne au groupe un nom de 30 caractères maximum.")
            if nom.casefold() in ["admin"] + [x["nom"].casefold() for x in l if x is not g]:
                raise Refus("Ce nom est déjà pris.")
            g["nom"] = nom
        if d.get("mdp"):
            mdp = d["mdp"]
            if not isinstance(mdp, str) or not MDP_MIN <= len(mdp) <= 200:
                raise Refus(f"Le mot de passe doit faire au moins {MDP_MIN} caractères.")
            ref = lire("mdp.json", None)
            if ref and correspond(mdp, ref):
                raise Refus("Choisis un mot de passe différent de celui de l'admin.")
            sel = secrets.token_bytes(16)
            g.update(sel=sel.hex(), hash=hacher(mdp, sel).hex())
            message = f"{g['nom']} : mot de passe changé, ses appareils sont déconnectés."
        if "appli" in d:   # une case a la fois : deux clics rapides ne s'annulent pas
            existe = {x["cle"]: x["nom"] for x in droits_possibles()}
            if d["appli"] not in existe:
                raise Refus("Application inconnue.")
            oui = d.get("oui") is True
            g["droits"] = [x for x in existe if (oui if x == d["appli"] else x in g["droits"])]
            message = f"{g['nom']} {'peut ouvrir' if oui else 'ne peut plus ouvrir'} {existe[d['appli']]}."
        if "jours" in d:
            if d["jours"] not in DUREES_ACCES or isinstance(d["jours"], bool):
                raise Refus("Durée non valide.")
            g["fin"] = int(time.time()) + d["jours"] * 86400 if d["jours"] else None
        if "actif" in d:
            g["actif"] = d["actif"] is True
            message = f"{g['nom']} est {'ouvert' if g['actif'] else 'désactivé. Ses appareils sont déconnectés'}."
        if g["actif"] and not g["hash"]:
            raise Refus("Choisis d'abord un mot de passe pour ce groupe.")
        if verbe == "compte_ajouter":
            l.append(g)
            message = f"{g['nom']} est ajouté. Coche maintenant ses applications."
        ecrire("groupes.json", l)
        if d.get("mdp") or not (avant and accessible(g)):   # rouvrir un compte ne reconnecte pas les anciens appareils
            deconnecter(g["id"])
        noter(f"Compte {g['nom']} " + ("ajouté" if verbe == "compte_ajouter" else "modifié"))
        return {"message": message, **comptes()}


# ---------- mot de passe oublie ----------

FOURNISSEURS = {"gmail.com": "smtp.gmail.com", "googlemail.com": "smtp.gmail.com", "free.fr": "smtp.free.fr", "orange.fr": "smtp.orange.fr", "wanadoo.fr": "smtp.orange.fr",
                "sfr.fr": "smtp.sfr.fr", "laposte.net": "smtp.laposte.net", "yahoo.fr": "smtp.mail.yahoo.com", "yahoo.com": "smtp.mail.yahoo.com"}
CODE_DUREE, CODE_ESSAIS, ENVOIS_JOUR = 900, 5, 10
_oubli = {"code": None, "fin": 0, "essais": 0, "envois": [], "demandes": {}}
_verrou_oubli = threading.Lock()


def envoyer_courriel(c, sujet, texte):
    m = email.message.EmailMessage()
    m["Subject"], m["From"], m["To"] = sujet, f"Portail maison <{c['compte']}>", c["adresse"]
    m["Date"], m["Message-ID"] = email.utils.formatdate(localtime=True), email.utils.make_msgid(domain=c["compte"].rsplit("@", 1)[-1])
    m.set_content(texte)
    contexte = ssl.create_default_context()
    if c["port"] == 465:
        s = smtplib.SMTP_SSL(c["serveur"], 465, timeout=20, context=contexte)
    else:
        s = smtplib.SMTP(c["serveur"], c["port"], timeout=20)
    with s:
        if c["port"] != 465:
            s.starttls(context=contexte)
        s.login(c["compte"], c["secret"])
        s.send_message(m)


def nouveau_code():
    return "%08d" % secrets.randbelow(10 ** 8)


def oubli(adresse, ip):
    """Meme reponse que l'adresse soit la bonne ou non, pour ne pas la reveler. L'envoi se fait a part, pour la meme raison."""
    c = lire("courriel.json", None)
    if not c:
        raise Refus("La récupération par courriel n'est pas configurée. Lance portail-courriel sur la VM.")
    t = time.monotonic()
    with _verrou_oubli:
        d = _oubli["demandes"]
        for vieux in [i for i, quand in d.items() if t - quand > 60]:
            del d[vieux]
        if ip in d:
            raise Refus("Attends une minute avant de demander un autre code.")
        d[ip] = t
        noter(f"Mot de passe oublié : code demandé depuis {ip}")   # meme texte que l'adresse soit bonne ou non
        _oubli["envois"] = [x for x in _oubli["envois"] if t - x < 86400]
        bonne = hmac.compare_digest(str(adresse).strip().casefold().encode()[:300], c["adresse"].casefold().encode())
        if bonne and len(_oubli["envois"]) < ENVOIS_JOUR:
            _oubli["envois"].append(t)
            code = nouveau_code()
            _oubli.update(code=hashlib.sha256(code.encode()).hexdigest(), fin=t + CODE_DUREE, essais=CODE_ESSAIS)

            def envoi():
                try:
                    envoyer_courriel(c, "Portail maison : code de récupération", f"Code : {code}\n\nIl permet de choisir un nouveau mot de passe admin. Il est valable 15 minutes et ne sert qu'une fois."
                                     f"\n\nDemande faite depuis l'appareil {ip}. Si ce n'est pas toi, ne donne ce code à personne : ton mot de passe actuel reste valable.\n")
                except Exception as e:
                    print("courriel :", repr(e), file=sys.stderr, flush=True)
                    noter("Le code de récupération n'a pas pu être envoyé")
            threading.Thread(target=envoi, daemon=True).start()
    return {"message": "Si c'est l'adresse enregistrée, un code arrive dans une minute."}


def reinitialiser(code, nouveau):
    if not isinstance(nouveau, str) or not MDP_MIN <= len(nouveau) <= 200:
        raise Refus(f"Le mot de passe doit faire au moins {MDP_MIN} caractères.")
    with _verrou_oubli:
        if not _oubli["code"] or time.monotonic() > _oubli["fin"]:
            raise Refus("Code expiré ou inconnu. Demande un nouveau code.")
        if not hmac.compare_digest(hashlib.sha256(re.sub(r"\s", "", str(code)).encode()).hexdigest(), _oubli["code"]):
            _oubli["essais"] -= 1
            if _oubli["essais"] <= 0:
                _oubli["code"] = None
                noter("5 codes de récupération faux : code annulé")
                raise Refus("Trop d'erreurs, ce code est annulé. Demande un nouveau code.")
            raise Refus("Code incorrect.")
        _oubli["code"] = None
        definir_mdp(nouveau)
    with _verrou_auth:
        _echecs.clear()
    noter("Mot de passe admin changé par récupération")
    c = lire("courriel.json", None)

    def avis():
        with contextlib.suppress(Exception):
            envoyer_courriel(c, "Portail maison : mot de passe changé", "Le mot de passe admin vient d'être changé avec un code de récupération.\n\nSi ce n'est pas toi, connecte-toi à la VM et lance portail-motdepasse.\n")
    threading.Thread(target=avis, daemon=True).start()
    return {"message": "Mot de passe changé. Tous les appareils admin sont déconnectés."}


def configurer_courriel():
    """Commande portail-courriel : rien n'est enregistre avant d'avoir recu un vrai courriel."""
    deja = lire("courriel.json", None)
    print("Récupération du mot de passe par courriel." + (f" Adresse actuelle : {deja['adresse']}" if deja else ""))
    adresse = input("Adresse qui recevra les codes (vide pour " + ("tout supprimer" if deja else "annuler") + ") : ").strip()
    if not adresse:
        if deja:
            os.unlink(os.path.join(ETAT, "courriel.json"))
            print("Récupération par courriel supprimée.")
        return
    forme = r"[^@\s<>,;]+@[^@\s<>,;]+\.[^@\s<>,;]+"
    if not re.fullmatch(forme, adresse):
        raise Refus("Cette adresse n'est pas valide.")
    compte = input(f"Compte qui envoie les courriels (vide pour {adresse}) : ").strip() or adresse
    if not re.fullmatch(forme, compte):
        raise Refus("Cette adresse n'est pas valide.")
    serveur = FOURNISSEURS.get(compte.rsplit("@", 1)[-1].lower())
    port = 465
    if not serveur:
        serveur = input("Serveur d'envoi SMTP (par exemple smtp.exemple.fr) : ").strip()
        port = int(input("Port, 465 ou 587 (vide pour 465) : ").strip() or 465)
        if port not in (465, 587) or not serveur:
            raise Refus("Serveur ou port non valide.")
    if serveur == "smtp.gmail.com":
        print("Gmail demande un « mot de passe d'application », pas ton mot de passe habituel : https://myaccount.google.com/apppasswords")
    c = {"adresse": adresse, "compte": compte, "serveur": serveur, "port": port, "secret": re.sub(r"\s", "", getpass.getpass("Mot de passe d'envoi (rien ne s'affiche) : "))}
    code = nouveau_code()
    print("Envoi d'un courriel d'essai...")
    try:
        envoyer_courriel(c, "Portail maison : code d'essai", f"Code : {code}\n\nRecopie-le sur la VM pour activer la récupération du mot de passe.\n")
    except smtplib.SMTPAuthenticationError:
        raise Refus("Le compte d'envoi a refusé ce mot de passe. Rien n'est enregistré.")
    except (OSError, smtplib.SMTPException) as e:
        raise Refus(f"Envoi impossible : {str(e)[:200]}. Rien n'est enregistré.")
    for _ in range(3):
        if input(f"Code reçu à {adresse} : ").strip() == code:
            ecrire("courriel.json", c)
            print("C'est prêt : « Mot de passe oublié ? » fonctionne dans le portail.")
            return
        print("Ce n'est pas le bon code.")
    raise Refus("Rien n'est enregistré.")


# ---------- services ----------

def unites():
    noms = [a["unite"] for a in config()["applis"] if a.get("unite")]
    code, sortie, _ = lancer("systemctl", "show", "-p", "Id,LoadState,ActiveState", *noms)
    res = {}
    for bloc in sortie.strip().split("\n\n"):
        d = dict(l.split("=", 1) for l in bloc.splitlines() if "=" in l)
        if d.get("Id"):
            res[d["Id"].removesuffix(".service")] = d
    return res


def repond(port, relais=False):
    """Une page de connexion (401, 403) est une appli en marche, une erreur 5xx non. Pour Caddy (relais), toute reponse suffit."""
    try:
        urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f"http://127.0.0.1:{port}/", timeout=4).close()
        return True
    except urllib.error.HTTPError as e:
        return relais or e.code < 500
    except Exception:
        return False


def appli(cle):
    for a in config()["applis"]:
        if a["cle"] == cle:
            return a
    raise Refus("Service inconnu.")


def redemarrer(cle):
    a = appli(cle)
    if unites().get(a.get("unite") or "", {}).get("LoadState") != "loaded":
        raise Refus(f"{a['nom']} n'a pas de service à redémarrer sur cette VM.")
    code, _, err = lancer("systemctl", "restart", a["unite"], delai=120)
    _cache.pop("etat", None)
    if code:
        noter(f"Échec du redémarrage de {a['nom']}")
        raise Refus(f"{a['nom']} n'a pas redémarré : {err.strip()[:200] or 'voir les journaux'}")
    noter(f"{a['nom']} redémarré depuis le portail")
    return {"message": f"{a['nom']} a redémarré."}


SECRET = re.compile(r"(?i)((?:api[_-]?key|access[_-]?token|token|password|passwd|secret|authorization)[\"']?\s*[=:]\s*[\"']?)([^\s\"'&,;]+)")


def journaux(cle):
    a = appli(cle)
    if not a.get("unite"):
        raise Refus("Pas de journal pour ce service.")
    _, sortie, err = lancer("journalctl", "-u", a["unite"], "-n", "120", "--no-pager", "-o", "short-iso")
    return {"texte": SECRET.sub(r"\1***", sortie or err)[-60000:] or "Aucune ligne."}


# ---------- Uptime Kuma (lecture seule) ----------

def base_kuma():
    pistes = ["/mnt/dietpi_userdata/uptime-kuma", "/opt/uptime-kuma/data", "/var/lib/uptime-kuma"]
    if config().get("kuma_db"):
        pistes.insert(0, config()["kuma_db"])
    for p in pistes:
        for c in (p, p + "/kuma.db", p + "/data/kuma.db"):
            if os.path.isfile(c):
                return c
    return None


def heure_kuma(texte):
    with contextlib.suppress(ValueError, TypeError):
        import calendar
        return calendar.timegm(time.strptime(str(texte)[:19].replace("T", " "), "%Y-%m-%d %H:%M:%S"))
    return 0


@contextlib.contextmanager
def sqlite_ro(chemin):
    c = sqlite3.connect(f"file:{urllib.request.pathname2url(chemin)}?mode=ro", uri=True, timeout=5)
    try:
        yield c
    finally:
        c.close()


def kuma_moniteurs(c):
    """Associe chaque appli a sa surveillance : par port local, puis port externe, puis nom."""
    cols = {l[1] for l in c.execute("PRAGMA table_info(monitor)")}
    champs = [x if x in cols else "NULL" for x in ("id", "name", "url", "port", "active")]
    tous = [m for m in c.execute(f"SELECT {','.join(champs)} FROM monitor") if m[4] in (1, None)]
    res = {}
    for a in config()["applis"]:
        def note(m):
            url, nom = str(m[2] or ""), str(m[1] or "").lower().replace(" ", "")
            if a.get("port") and (re.search(rf":{a['port']}(/|$)", url) or m[3] == a["port"]):
                return 3
            if a.get("port_externe") and re.search(rf":{a['port_externe']}(/|$)", url):
                return 2
            return 1 if nom.startswith(a["nom"].lower().replace(" ", "")) else 0
        meilleur = max(tous, key=note, default=None)
        if meilleur and note(meilleur):
            res[a["cle"]] = meilleur[0]
    return res


def kuma_direct():
    chemin = base_kuma()
    if not chemin:
        return {}
    try:
        with sqlite_ro(chemin) as c:
            res = {}
            for cle, mid in kuma_moniteurs(c).items():
                l = c.execute("SELECT status, time FROM heartbeat WHERE monitor_id=? ORDER BY time DESC LIMIT 1", (mid,)).fetchone()
                if l:
                    res[cle] = {"statut": l[0], "t": heure_kuma(l[1])}
            return res
    except sqlite3.Error:
        return {}


def kuma_historique():
    chemin = base_kuma()
    if not chemin:
        return {}
    auj = int(time.time() // 86400)
    try:
        with sqlite_ro(chemin) as c:
            tables = {l[0] for l in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            res = {}
            for cle, mid in kuma_moniteurs(c).items():
                jours = {}
                if "stat_daily" in tables:
                    for t, up, down in c.execute("SELECT timestamp, up, down FROM stat_daily WHERE monitor_id=? AND timestamp>=?", (mid, (auj - 29) * 86400)):
                        jours[int(t) // 86400] = (up or 0, down or 0)
                if not jours:
                    depuis = time.strftime("%Y-%m-%d", time.gmtime((auj - 29) * 86400))
                    for j, up, down in c.execute("SELECT substr(time,1,10), SUM(status=1), SUM(status=0) FROM heartbeat WHERE monitor_id=? AND time>=? GROUP BY 1", (mid, depuis)):
                        jours[heure_kuma(j + " 00:00:00") // 86400] = (up or 0, down or 0)
                up = sum(v[0] for v in jours.values())
                down = sum(v[1] for v in jours.values())
                if up + down:
                    res[cle] = {"jours": ["" if auj - 29 + i not in jours else "panne" if jours[auj - 29 + i][1] else "ok" for i in range(30)],
                                "pct": round(100 * up / (up + down), 2)}
            return res
    except sqlite3.Error:
        return {}


def kuma_evenements():
    chemin = base_kuma()
    if not chemin:
        return []
    noms = {a["cle"]: a["nom"] for a in config()["applis"]}
    res = []
    try:
        with sqlite_ro(chemin) as c:
            for cle, mid in kuma_moniteurs(c).items():
                for s, t in c.execute("SELECT status, time FROM heartbeat WHERE monitor_id=? AND important=1 ORDER BY time DESC LIMIT 5", (mid,)):
                    if s in (0, 1):
                        res.append({"t": heure_kuma(t), "texte": noms[cle] + (" de nouveau en ligne" if s else " ne répond plus")})
    except sqlite3.Error:
        pass
    return res


# ---------- Fail2ban ----------

def f2b_prisons():
    code, sortie, _ = lancer("fail2ban-client", "status")
    m = re.search(r"Jail list:\s*(.*)", sortie)
    return [j.strip() for j in m.group(1).split(",") if j.strip()] if code == 0 and m else []


def f2b_bans():
    echecs = {}
    with contextlib.suppress(sqlite3.Error, OSError):
        with sqlite_ro(F2B_DB) as c:
            for jail, ip, t, data in c.execute("SELECT jail, ip, timeofban, data FROM bans ORDER BY timeofban"):
                with contextlib.suppress(ValueError, TypeError, AttributeError):
                    echecs[(jail, ip)] = json.loads(data if isinstance(data, str) else data.decode()).get("failures")
    res = []
    for jail in f2b_prisons():
        code, sortie, _ = lancer("fail2ban-client", "get", jail, "banip", "--with-time")
        for l in sortie.splitlines() if code == 0 else []:
            m = re.match(r"\s*(\S+)\s+(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) \+ (-?\d+) =", l)
            if not m:
                continue
            debut = int(time.mktime(time.strptime(m.group(2), "%Y-%m-%d %H:%M:%S")))
            duree = int(m.group(3))
            res.append({"ip": m.group(1), "prison": jail, "debut": debut, "fin": None if duree < 0 else debut + duree,
                        "echecs": echecs.get((jail, m.group(1)))})
    return sorted(res, key=lambda b: -b["debut"])


def ip_valide(texte):
    try:
        return str(ipaddress.ip_address(str(texte).strip()))
    except ValueError:
        raise Refus("Adresse IP non valide.")


def debannir(ip, prison, confiance):
    ip = ip_valide(ip)
    if prison not in f2b_prisons():
        raise Refus("Règle Fail2ban inconnue.")
    cibles = [prison]
    if confiance:
        # La liste d'abord : sinon l'adresse pourrait etre rebannie aussitot.
        liste = lire("confiance.json", [])
        if ip not in liste:
            ecrire("confiance.json", liste + [ip])
        appliquer_confiance()
        cibles = sorted({b["prison"] for b in f2b_bans() if b["ip"] == ip} | {prison})
    for j in cibles:
        code, _, err = lancer("fail2ban-client", "set", j, "unbanip", ip)
        if code:
            raise Refus("Fail2ban a refusé : " + err.strip()[:200])
    _cache.pop("bans", None)
    noter(f"{ip} débannie" + (" et ne sera plus bannie" if confiance else ""))
    return {"message": f"{ip} est débannie" + (" et ne sera plus bannie." if confiance else ".")}


def ignorees(jail):
    code, sortie, _ = lancer("fail2ban-client", "get", jail, "ignoreip")
    return set(re.findall(r"[-`]\s*(\S+)", sortie)) if code == 0 else set()


def appliquer_confiance():
    """Fail2ban oublie cette liste a chaque redemarrage : on la lui redonne."""
    liste = lire("confiance.json", [])
    if liste:
        for j in f2b_prisons():
            deja = ignorees(j)
            for ip in liste:
                if ip not in deja:
                    lancer("fail2ban-client", "set", j, "addignoreip", ip)


def retirer_confiance(ip):
    ip = ip_valide(ip)
    liste = lire("confiance.json", [])
    if ip not in liste:
        raise Refus("Cette adresse n'est pas dans la liste.")
    ecrire("confiance.json", [x for x in liste if x != ip])
    for j in f2b_prisons():
        lancer("fail2ban-client", "set", j, "delignoreip", ip)
    noter(f"{ip} retirée des IP jamais bannies")
    return {"message": f"{ip} pourra de nouveau être bannie."}


# ---------- Jellyfin ----------

def jellyfin_sessions():
    cle = reglages()["jellyfin_cle"]
    port = next((a["port"] for a in config()["applis"] if a["cle"] == "jellyfin"), None)
    if not cle or not port:
        return None
    req = urllib.request.Request(f"http://127.0.0.1:{port}/Sessions", headers={"Authorization": f'MediaBrowser Token="{cle}"'})
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=4) as r:
            return [s for s in json.load(r) if s.get("NowPlayingItem")]
    except Exception:
        return None


def lecture(ip):
    s = garde("jellyfin", 2, jellyfin_sessions)
    if s is None:
        return {"connu": False, "nombre": 0, "ici": False}
    ici = any(str(x.get("RemoteEndPoint", "")).removeprefix("::ffff:").split("%")[0] == ip
              and x["NowPlayingItem"].get("MediaType") == "Video" and "Web" in str(x.get("Client", "")) for x in s)
    return {"connu": True, "nombre": len(s), "ici": ici}


# ---------- sauvegarde ----------

def dossier_sauvegarde():
    """Refuse d'ecrire si le NAS n'est pas monte, pour ne pas remplir le disque de la VM."""
    c = config()["sauvegarde"]
    if not c.get("dossier"):
        raise Refus("Aucun dossier de sauvegarde n'est configuré.")
    if c.get("montage") and not os.path.ismount(c["montage"]):
        raise Refus(f"Le NAS n'est pas accessible ({c['montage']}).")
    return c["dossier"]


EXCLUS_DOSSIERS = {"cache", "transcodes", "log", "logs", "node_modules", "__pycache__", ".git"}
EXCLUS_CHEMINS = re.compile(r"^/etc/(g?shadow-?|ssh/ssh_host_.*_key|dropbear/.*_key)$")


PETIT = 64 << 20


class Vus(set):
    """Chemins deja copies, et fichiers qui ont change pendant leur copie."""

    def __init__(self):
        super().__init__()
        self.instables = []


def lire_stable(f):
    """Lit un fichier en entier, et recommence s'il change pendant la lecture. Renvoie (contenu, stable)."""
    for _ in range(4):
        avant = os.fstat(f.fileno())
        f.seek(0)
        contenu = f.read()
        apres = os.fstat(f.fileno())
        if (avant.st_size, avant.st_mtime_ns) == (apres.st_size, apres.st_mtime_ns) and len(contenu) == apres.st_size:
            return contenu, True
        time.sleep(0.3)
    return contenu, False


class Complete:
    """Gros fichier dont la taille peut baisser pendant la copie : le format tar oblige a completer. Le cas est signale."""

    def __init__(self, f, taille):
        self.f, self.reste = f, taille

    def read(self, n=-1):
        n = self.reste if n < 0 else min(n, self.reste)
        bloc = self.f.read(n)
        bloc += b"\0" * (n - len(bloc))
        self.reste -= n
        return bloc


def est_sqlite(chemin):
    with open(chemin, "rb") as f:
        return f.read(16) == b"SQLite format 3\0"


def ajouter(tar, chemin, vus):
    """Ajoute un fichier ou un dossier, sans suivre les liens ni changer de disque."""
    chemin = os.path.abspath(chemin)
    if chemin in vus or EXCLUS_CHEMINS.match(chemin):
        return
    try:
        st = os.lstat(chemin)
    except OSError:
        return
    if not (stat.S_ISREG(st.st_mode) or stat.S_ISDIR(st.st_mode) or stat.S_ISLNK(st.st_mode)):
        return
    vus.add(chemin)
    if stat.S_ISREG(st.st_mode):
        if chemin.endswith(("-wal", "-shm", "-journal")):
            return
        with contextlib.suppress(FileNotFoundError, PermissionError):
            if est_sqlite(chemin):
                # Copie coherente d'une base en cours d'utilisation, sans arreter le service.
                with tempfile.TemporaryDirectory(dir=ETAT) as d:
                    copie = os.path.join(d, "base")
                    with sqlite_ro(chemin) as src, contextlib.closing(sqlite3.connect(copie)) as dst:
                        src.backup(dst)
                        dst.execute("PRAGMA journal_mode=DELETE")
                    info = tar.gettarinfo(chemin)
                    info.type, info.linkname, info.size = tarfile.REGTYPE, "", os.path.getsize(copie)
                    with open(copie, "rb") as f:
                        tar.addfile(info, f)
                return
            with open(chemin, "rb") as f:
                info = tar.gettarinfo(chemin)
                avant = os.fstat(f.fileno())
                info.type, info.linkname, info.size = tarfile.REGTYPE, "", avant.st_size
                if avant.st_size <= PETIT:
                    contenu, stable = lire_stable(f)
                    info.size = len(contenu)
                    tar.addfile(info, io.BytesIO(contenu))
                else:
                    tar.addfile(info, Complete(f, info.size))
                    apres = os.fstat(f.fileno())
                    stable = (avant.st_size, avant.st_mtime_ns) == (apres.st_size, apres.st_mtime_ns)
                if not stable:
                    vus.instables.append(chemin)
        return
    tar.add(chemin, recursive=False)
    if stat.S_ISDIR(st.st_mode) and not os.path.ismount(chemin):
        for nom in sorted(os.listdir(chemin)):
            if nom not in EXCLUS_DOSSIERS or not os.path.isdir(os.path.join(chemin, nom)):
                ajouter(tar, os.path.join(chemin, nom), vus)


def racines():
    """Dossiers de donnees des applis, restaurables depuis le portail."""
    return [os.path.abspath(r) for r in config()["sauvegarde"]["donnees"] if os.path.isdir(r) and not os.path.islink(r)]


@contextlib.contextmanager
def seul():
    with open(os.path.join(ETAT, "sauvegarde.lock"), "w") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise Refus("Une sauvegarde ou une restauration est déjà en cours.")
        yield


def archives():
    try:
        d = dossier_sauvegarde()
        noms = sorted((n for n in os.listdir(d) if NOM_ARCHIVE.match(n)), reverse=True)
        return [{"nom": n, "t": int(time.mktime(time.strptime(n[9:24], "%Y%m%d-%H%M%S"))), "taille": os.path.getsize(os.path.join(d, n))} for n in noms]
    except (Refus, OSError):
        return []


def _sauvegarder(garder=None):
    d = dossier_sauvegarde()
    os.makedirs(d, exist_ok=True)
    for vieux in glob.glob(os.path.join(d, "reglages-*.partiel")):
        os.unlink(vieux)
    nom = time.strftime("reglages-%Y%m%d-%H%M%S.tar.gz")
    final, tmp = os.path.join(d, nom), os.path.join(d, nom + ".partiel")
    try:
        with gzip.open(tmp, "wb", compresslevel=3) as gz, tarfile.open(fileobj=gz, mode="w|", format=tarfile.PAX_FORMAT) as tar:
            vus = Vus()
            for r in racines() + config()["sauvegarde"]["systeme"]:
                ajouter(tar, r, vus)
        # Relecture complete depuis le NAS avant de considerer la copie comme bonne.
        with tarfile.open(tmp, "r|gz") as tar:
            nb = sum(1 for _ in tar)
        if not nb:
            raise Refus("La sauvegarde est vide.")
        os.replace(tmp, final)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise
    for a in archives()[garder or config()["sauvegarde"].get("garder", 7):]:
        with contextlib.suppress(OSError):
            os.unlink(os.path.join(d, a["nom"]))
    if vus.instables:
        noter(f"Sauvegarde : {len(vus.instables)} fichier(s) en cours d'écriture pendant la copie ({', '.join(vus.instables[:3])})")
    return nom


def sauvegarder():
    with seul():
        ecrire("sauvegarde.json", {"etat": "en cours", "t": int(time.time())})
        try:
            nom = _sauvegarder()
        except Exception as e:
            ecrire("sauvegarde.json", {"etat": "erreur", "t": int(time.time()), "detail": str(e)[:300]})
            noter("Échec de la sauvegarde sur le NAS")
            raise
        ecrire("sauvegarde.json", {"etat": "ok", "t": int(time.time()), "nom": nom})
        noter("Sauvegarde des réglages sur le NAS")


def _extraire(chemin, bases):
    """N'ecrit que dans les dossiers des applis, sans jamais passer par un lien."""
    nb = 0
    with tarfile.open(chemin, "r|gz") as tar:
        for m in tar:
            cible = os.path.normpath("/" + m.name)
            base = next((b for b in bases if cible == b or cible.startswith(b + "/")), None)
            if not base or not (m.isreg() or m.isdir() or m.issym()):
                continue
            parent = os.path.dirname(cible) if cible != base else base
            if os.path.realpath(parent) != parent:
                continue
            if m.isdir():
                if os.path.islink(cible) or (os.path.exists(cible) and not os.path.isdir(cible)):
                    continue
                os.makedirs(cible, exist_ok=True)
            else:
                os.makedirs(parent, exist_ok=True)
                if os.path.isdir(cible) and not os.path.islink(cible):
                    continue
                tmp = cible + ".portail-tmp"
                with contextlib.suppress(FileNotFoundError):
                    os.unlink(tmp)
                if m.issym():
                    os.symlink(m.linkname, tmp)
                else:
                    try:
                        with tar.extractfile(m) as src, open(tmp, "xb") as dst:
                            shutil.copyfileobj(src, dst, 1 << 20)
                    except BaseException:
                        with contextlib.suppress(OSError):
                            os.unlink(tmp)
                        raise
                os.lchown(tmp, m.uid, m.gid)
                if not m.issym():
                    os.chmod(tmp, m.mode & 0o777)
                    for suffixe in ("-wal", "-shm", "-journal"):
                        with contextlib.suppress(FileNotFoundError):
                            os.unlink(cible + suffixe)
                os.replace(tmp, cible)
            if m.isdir():
                os.chown(cible, m.uid, m.gid)
                os.chmod(cible, m.mode & 0o777)
            nb += 1
    return nb


def verifier_archive(chemin, bases):
    """Lit l'archive en entier, et verifie que le disque a la place, avant de toucher a quoi que ce soit."""
    besoin, plus_gros = {}, 0
    with tarfile.open(chemin, "r|gz") as tar:
        for m in tar:
            cible = os.path.normpath("/" + m.name)
            base = next((b for b in bases if cible.startswith(b + "/")), None)
            if base and m.isreg():
                try:
                    deja = os.lstat(cible).st_size
                except OSError:
                    deja = 0
                disque = os.stat(base).st_dev
                besoin[disque] = (besoin.get(disque, (0, base))[0] + max(0, m.size - deja), base)
                plus_gros = max(plus_gros, m.size)
    for octets, base in besoin.values():
        if shutil.disk_usage(base).free < octets + plus_gros + (100 << 20):
            raise Refus("Pas assez de place sur le disque de la VM pour restaurer. Rien n'a été modifié.")


def restaurer(nom):
    if not NOM_ARCHIVE.match(str(nom)):
        raise Refus("Sauvegarde inconnue.")
    with seul():
        chemin = os.path.join(dossier_sauvegarde(), nom)
        ecrire("sauvegarde.json", {"etat": "restauration", "t": int(time.time())})
        arretes = []
        try:
            verifier_archive(chemin, racines())
            secours = _sauvegarder(garder=config()["sauvegarde"].get("garder", 7) + 1)
            connues = unites()
            a_arreter = [a["unite"] for a in config()["applis"] if a.get("unite") and a["cle"] != "fail2ban"
                         and connues.get(a["unite"], {}).get("ActiveState") == "active"]
            for u in a_arreter:
                arretes.append(u)
                code, _, err = lancer("systemctl", "stop", u, delai=120)
                if code:
                    raise Refus(f"{u} ne s'est pas arrêté : {err.strip()[:150]}")
            try:
                nb = _extraire(chemin, racines())
            except Exception as e:
                # Donnees a moitie remplacees : on remet la copie faite juste avant. Si cela echoue aussi, les applis restent arretees.
                try:
                    _extraire(os.path.join(dossier_sauvegarde(), secours), racines())
                except Exception:
                    arretes.clear()
                    raise Refus(f"{str(e)[:120]}. Le retour en arrière a échoué aussi : les applis restent arrêtées pour protéger leurs données. Copie intacte : {secours}")
                raise Refus(f"{str(e)[:150]}. Les données d'avant ont été remises.")
        except Exception as e:
            ecrire("sauvegarde.json", {"etat": "erreur", "t": int(time.time()), "detail": "Restauration : " + str(e)[:300]})
            noter("Échec d'une restauration")
            raise
        finally:
            for u in arretes:
                lancer("systemctl", "start", u, delai=120)
        ecrire("sauvegarde.json", {"etat": "ok", "t": int(time.time()), "detail": f"{nb} éléments restaurés depuis {nom}"})
        noter(f"Réglages restaurés depuis {nom}")


def en_fond(fonction, *args):
    def corps():
        with contextlib.suppress(Exception):
            fonction(*args)
    threading.Thread(target=corps, daemon=True).start()


def verifier_libre():
    dossier_sauvegarde()
    with seul():
        pass


# ---------- etat general ----------

# ---------- Caddy et disques ----------

DISTANTS = {"cifs", "smb3", "nfs", "nfs4", "fuse.sshfs", "davfs", "fuse.davfs2"}
_bloques, _infra, _verrou_infra = {}, {"t": None, "valeur": None, "calcul": None}, threading.Lock()


def montages(fichier):
    """Lignes (source, dossier, type, options) d'un fichier fstab ou /proc/mounts."""
    clair = lambda x: re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), x)
    res = []
    with contextlib.suppress(OSError), open(fichier, encoding="utf-8", errors="replace") as f:
        for l in f:
            c = l.split()
            if len(c) >= 4 and not l.lstrip().startswith("#"):
                res.append((clair(c[0]), clair(c[1]).rstrip("/") or "/", c[2], c[3].split(",")))
    return res


def disques_attendus():
    """Disques declares dans fstab, disques reseau montes, et dossier de sauvegarde."""
    l = [d for _, d, t, o in montages("/etc/fstab") if d.startswith(("/mnt/", "/media/")) and t not in ("tmpfs", "swap") and "bind" not in o
         and ("noauto" not in o or "x-systemd.automount" in o)]
    l += [d for _, d, t, _ in montages("/proc/mounts") if t in DISTANTS]
    if config()["sauvegarde"].get("montage"):
        l.append(config()["sauvegarde"]["montage"].rstrip("/"))
    return sorted(set(l))


def voir_disque(dossier):
    """Un disque reseau perdu peut bloquer toute lecture : elle se fait dans un processus a part, qu'on n'attend jamais plus de 8 s."""
    d = {"nom": re.sub(r"^/(mnt|media)/", "", dossier).replace("/", " · "), "dossier": dossier, "statut": "absent"}
    vieux = _bloques.get(dossier)
    if vieux and vieux.poll() is None:
        return d
    p = _bloques[dossier] = subprocess.Popen(["stat", "-f", "-c", "%S %b %a", "--", dossier], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    try:
        p.wait(8)
    except subprocess.TimeoutExpired:
        p.kill()
        return d
    sortie = p.stdout.read().split()
    p.stdout.close()
    # Le dossier repond aussi quand rien n'est monte dessus : il faut un vrai montage.
    if p.returncode == 0 and any(m == dossier and t != "autofs" for _, m, t, _ in montages("/proc/mounts")):
        bloc, total, libre = map(int, sortie)
        d.update(statut="ok", total=bloc * total, libre=bloc * libre)
    return d


def voir_infra():
    disques = disques_attendus()
    res = [None] * len(disques)

    def voir(i, dossier):
        res[i] = voir_disque(dossier)
    fils = [threading.Thread(target=voir, args=x, daemon=True) for x in enumerate(disques)]
    for f in fils:
        f.start()
    for f in fils:
        f.join()
    caddy = None
    relayes = [a["cadre"] for a in config()["applis"] if a.get("cadre") and a["cadre"] != a.get("port")]
    if relayes:
        actif = lancer("systemctl", "is-active", "--quiet", "caddy")[0] == 0
        caddy = "arrete" if not actif else "ok" if repond(relayes[0], relais=True) else "panne"
    return {"caddy": caddy, "disques": regrouper([d for d in res if d])}


def regrouper(disques):
    """Plusieurs partages d'un meme volume du NAS : une seule ligne."""
    serveur = {m: s.split("/")[2] for s, m, t, _ in montages("/proc/mounts") if t in DISTANTS and s.startswith("//")}
    res = []
    for d in disques:
        meme = next((x for x in res if d["statut"] == x["statut"] == "ok" and serveur.get(d["dossier"]) and serveur.get(d["dossier"]) == serveur.get(x["dossier"])
                     and d["total"] == x["total"] and abs(d["libre"] - x["libre"]) < 50 << 20), None)
        if meme:
            meme["nom"] += ", " + d["nom"].rsplit(" · ", 1)[-1]
            meme["dossiers"].append(d["dossier"])
        else:
            res.append({**d, "dossiers": [d["dossier"]]})
    return res


def infra():
    """Dernier controle connu, ou {"en_cours": True} s'il n'y en a pas de recent. N'attend jamais plus de 2 s. Controle refait toutes les 60 s (15 s en cas de souci) en arriere-plan tant que le portail est consulte."""
    def calculer():
        try:
            valeur = voir_infra()
        except Exception as e:
            print("controle des disques :", repr(e), file=sys.stderr, flush=True)
            valeur = None
        with _verrou_infra:
            _infra.update(t=time.monotonic(), valeur=valeur, calcul=None)
    with _verrou_infra:
        age = time.monotonic() - _infra["t"] if _infra["t"] is not None else 1e9
        v = _infra["valeur"]
        sain = v and v["caddy"] in (None, "ok") and all(d["statut"] == "ok" for d in v["disques"])
        if age > (60 if sain else 15) and not _infra["calcul"]:
            _infra["calcul"] = threading.Thread(target=calculer, daemon=True)
            _infra["calcul"].start()
        calcul = _infra["calcul"]
    if calcul and age > 150:   # rien de recent a montrer : un controle normal finit en moins de 2 s
        calcul.join(2)
        with _verrou_infra:
            return {"en_cours": True} if _infra["calcul"] else _infra["valeur"]
    return _infra["valeur"]


def etat():
    conf = config()
    connues = unites()
    direct = garde("kuma", 20, kuma_direct)
    histo = garde("histo", 600, kuma_historique)
    applis = []
    for a in conf["applis"]:
        u = connues.get(a.get("unite") or "", {})
        installe = u.get("LoadState") == "loaded"
        marche = u.get("ActiveState") == "active" if installe else None
        k = direct.get(a["cle"])
        source = "portail"
        if marche is False:
            statut = "demarrage" if u.get("ActiveState") == "activating" else "arrete"
        elif k and time.time() - k["t"] < 600 and k["statut"] in (0, 1):
            statut, source = ("ok" if k["statut"] else "panne"), "uptime"
        elif a.get("port"):
            statut = "ok" if garde("port%s" % a["port"], 15, lambda p=a["port"]: repond(p)) else "panne"
        else:
            statut = "ok" if marche else "arrete"
        applis.append({"cle": a["cle"], "statut": statut, "source": source, "pilotable": installe, "histo": histo.get(a["cle"])})
    return applis


def tout():
    ev = lire("journal.json", [])[-10:] + garde("kumaev", 60, kuma_evenements)
    bans = garde("bans", 15, f2b_bans)
    ev += [{"t": b["debut"], "texte": f"{b['ip']} bannie ({b['prison']})"} for b in bans[:5]]
    sv = config()["sauvegarde"]
    inf = infra()
    # NAS absent : ne pas lire son dossier, la lecture pourrait bloquer la page.
    nas_absent = not inf or "en_cours" in inf or any((sv.get("montage") or "").rstrip("/") in x["dossiers"] and x["statut"] != "ok" for x in inf["disques"])
    return {"admin": True, "droits": [x["cle"] for x in droits_possibles()], "infra": inf if not inf or "en_cours" in inf else {**inf, "disques": [{k: v for k, v in x.items() if k not in ("dossier", "dossiers")} for x in inf["disques"]]},
            "applis": garde("etat", 5, etat), "bans": bans, "confiance": lire("confiance.json", []),
            "evenements": sorted(ev, key=lambda e: -e["t"])[:8],
            "sauvegarde": {"dernier": lire("sauvegarde.json", {}), "archives": [] if nas_absent else garde("archives", 20, archives),
                           "dossier": sv.get("dossier"), "garder": sv.get("garder", 7), "heure": sv.get("heure", "04:00")},
            "duree": reglages()["duree"], "jellyfin": bool(reglages()["jellyfin_cle"]), "recuperation": os.path.exists(os.path.join(ETAT, "courriel.json"))}


# ---------- demandes recues du service web ----------

def traiter(d):
    verbe, ip = d.get("verbe"), str(d.get("ip_client", ""))[:64]
    if verbe == "moi":
        c = session(d.get("passe"), True)
        ouverts = [{"id": g["id"], "nom": g["nom"]} for g in groupes() if accessible(g)]
        return {"connecte": bool(c), "recuperation": os.path.exists(os.path.join(ETAT, "courriel.json")), **((not d.get("sans") and c) or {"comptes": ouverts + [{"id": "admin", "nom": "Admin"}]})}
    if verbe == "passe":
        c = session(d.get("passe"), True)
        return {"connecte": bool(c), "nom": c and c["nom"], "valide": bool(c and d.get("appli") in c["droits"])}
    if verbe == "connexion":
        return connecter(d.get("compte"), d.get("mdp"), ip, d.get("jeton") is not False)
    if verbe == "deconnexion":
        with _verrou_auth:
            _jetons.pop(d.get("jeton"), None)
        with _verrou_comptes:
            if sessions().pop(empreinte(d.get("passe")), None):
                ecrire("sessions.json", sessions())
        return {"message": "Déconnecté."}
    if verbe == "etat":
        c = {"admin": True} if d.get("interne") is True else exiger_session(d.get("passe"))
        if c["admin"]:
            return tout()
        return {"admin": False, "droits": c["droits"], "applis": [{"cle": a["cle"], "statut": a["statut"]} for a in garde("etat", 5, etat) if a["cle"] in c["droits"]],
                "jellyfin": "jellyfin" in c["droits"] and bool(reglages()["jellyfin_cle"])}
    if verbe == "lecture":
        c = exiger_session(d.get("passe"))
        if "jellyfin" not in c["droits"]:
            raise Refus("Accès refusé.")
        l = lecture(ip)
        return l if c["admin"] else {**l, "connu": False, "nombre": 0}   # un groupe sait seulement si lui-meme regarde un film
    if verbe == "ouvrir":
        verifier_mdp(d.get("mdp"), ip)
        return ouvrir(ip)
    if verbe == "oubli":
        return oubli(d.get("adresse", ""), ip)
    if verbe == "reinitialiser":
        return reinitialiser(d.get("code", ""), d.get("nouveau"))
    if verbe == "fermer":
        with _verrou_auth:
            _jetons.pop(d.get("jeton"), None)
        return {}
    # Reglages de securite : toujours le mot de passe, meme si le portail est deverrouille.
    if verbe == "duree":
        if d.get("duree") not in DUREES or isinstance(d.get("duree"), bool):
            raise Refus("Durée non valide.")
        verifier_mdp(d.get("mdp"), ip)
        ecrire("reglages.json", {**reglages(), "duree": d["duree"]})
        with _verrou_auth:
            _jetons.clear()
        return {"message": "Durée enregistrée."}
    if verbe == "mdp":
        verifier_mdp(d.get("mdp"), ip)
        definir_mdp(str(d.get("nouveau", "")))
        noter("Mot de passe admin changé")
        return {"message": "Mot de passe changé. Tous les appareils admin sont déconnectés."}
    if verbe == "jellyfin":
        cle = str(d.get("cle", "")).strip()
        if cle and not re.fullmatch(r"[0-9a-fA-F]{32}", cle):
            raise Refus("Une clé API Jellyfin fait 32 caractères, de 0 à 9 et de a à f.")
        verifier_mdp(d.get("mdp"), ip)
        ecrire("reglages.json", {**reglages(), "jellyfin_cle": cle})
        _cache.pop("jellyfin", None)
        if cle and jellyfin_sessions() is None:
            return {"message": "Clé enregistrée, mais Jellyfin ne l'accepte pas ou ne répond pas."}
        return {"message": "Clé Jellyfin enregistrée." if cle else "Clé Jellyfin supprimée."}
    # Actions : jeton de deverrouillage exige.
    if verbe not in ("redemarrer", "journaux", "debannir", "retirer", "adresses", "comptes", "compte_ajouter", "compte_modifier", "compte_supprimer", "sauvegarder", "restaurer"):
        raise Refus("Demande inconnue.")
    exiger_jeton(d.get("jeton"), ip)
    if verbe == "redemarrer":
        return redemarrer(d.get("appli"))
    if verbe == "journaux":
        return journaux(d.get("appli"))
    if verbe == "debannir":
        return debannir(d.get("adresse"), d.get("prison"), d.get("confiance") is True)
    if verbe == "retirer":
        return retirer_confiance(d.get("adresse"))
    if verbe == "adresses":
        return {"liens": config().get("liens", []), "ssh": config().get("ssh", "")}
    if verbe == "comptes":
        return comptes()
    if verbe.startswith("compte_"):
        return modifier_compte(d)
    verifier_libre()
    if verbe == "sauvegarder":
        en_fond(sauvegarder)
        return {"message": "Sauvegarde lancée."}
    if d.get("nom") not in [a["nom"] for a in archives()]:
        raise Refus("Sauvegarde inconnue.")
    en_fond(restaurer, d["nom"])
    return {"message": "Restauration lancée. Les applis vont s'arrêter un moment."}


class Demande(socketserver.StreamRequestHandler):
    timeout = 10

    def handle(self):
        try:
            ligne = self.rfile.readline(65536)
            rep = {"ok": True, "data": traiter(json.loads(ligne))}
        except Refus as e:
            rep = {"ok": False, "erreur": str(e)}
        except Exception as e:
            print("erreur interne :", repr(e), file=sys.stderr, flush=True)
            rep = {"ok": False, "erreur": "Erreur interne. Voir : journalctl -u portail-admin"}
        with contextlib.suppress(OSError):
            self.wfile.write(json.dumps(rep, ensure_ascii=False).encode() + b"\n")


class Serveur(socketserver.ThreadingUnixStreamServer):
    daemon_threads = True


def servir():
    os.umask(0o077)
    os.makedirs(ETAT, mode=0o700, exist_ok=True)
    if lire("sauvegarde.json", {}).get("etat") in ("en cours", "restauration"):
        ecrire("sauvegarde.json", {"etat": "erreur", "t": int(time.time()), "detail": "Interrompue par un redémarrage."})
    with contextlib.suppress(FileNotFoundError):
        os.unlink(PRISE)
    srv = Serveur(PRISE, Demande)
    os.chmod(PRISE, 0o660)
    if os.environ.get("PORTAIL_GROUPE", "portail"):
        shutil.chown(PRISE, group=os.environ.get("PORTAIL_GROUPE", "portail"))

    def boucle():
        while True:
            with contextlib.suppress(Exception):
                appliquer_confiance()
            time.sleep(60)
    threading.Thread(target=boucle, daemon=True).start()
    srv.serve_forever()


def demander_mdp():
    print(f"Mot de passe admin du portail ({MDP_MIN} caractères minimum, différent de celui de la VM).")
    while True:
        a = getpass.getpass("Nouveau mot de passe : ")
        if len(a) < MDP_MIN:
            print("Trop court, recommence.")
            continue
        if a != getpass.getpass("Encore une fois : "):
            print("Les deux saisies sont différentes, recommence.")
            continue
        definir_mdp(a)
        print("Mot de passe enregistré.")
        return


if __name__ == "__main__":
    action = sys.argv[1] if len(sys.argv) > 1 else "servir"
    os.umask(0o077)
    try:
        {"servir": servir, "motdepasse": demander_mdp, "courriel": configurer_courriel, "sauvegarder": sauvegarder}[action]()
    except Refus as e:
        sys.exit(str(e))
    except KeyboardInterrupt:
        sys.exit("\nAnnulé.")
