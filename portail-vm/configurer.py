#!/usr/bin/env python3
"""Cree la configuration du portail d'apres ce qui est present sur la VM."""
import glob
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import urllib.error
import urllib.request

FICHIER = "/etc/portail/config.json"


def dire(marque, texte):
    print(f"   {marque:<5} {texte}")


def adresse_ip():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 9))   # n'envoie rien : sert a connaitre l'adresse locale
            return s.getsockname()[0]
        except OSError:
            sys.exit("   !     adresse IP de la VM introuvable")


def lire(fichier):
    try:
        with open(fichier, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def passerelle():
    r = subprocess.run(["ip", "-4", "route", "show", "default"], capture_output=True, text=True)
    m = re.search(r"via (\S+)", r.stdout)
    return m.group(1) if m else None


def service_present(unite):
    r = subprocess.run(["systemctl", "show", "-p", "LoadState", unite], capture_output=True, text=True)
    return "LoadState=loaded" in r.stdout


def port_libre(port):
    with socket.socket() as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("0.0.0.0", port))
            return True
        except OSError:
            return False


def ecrire(conf):
    with open(FICHIER + ".tmp", "w", encoding="utf-8") as f:
        json.dump(conf, f, ensure_ascii=False, indent=2)
    if os.path.exists(FICHIER):
        st = os.stat(FICHIER)
        os.chown(FICHIER + ".tmp", st.st_uid, st.st_gid)
        os.chmod(FICHIER + ".tmp", st.st_mode & 0o777)
    os.replace(FICHIER + ".tmp", FICHIER)


def ajouter_prowlarr():
    """Ajoute Prowlarr (trackers) a une configuration existante, s'il est installe."""
    with open(FICHIER, encoding="utf-8") as f:
        conf = json.load(f)
    if any(a["cle"] == "prowlarr" for a in conf["applis"]):
        return
    if not service_present("prowlarr"):
        dire("!", "Prowlarr introuvable : installe-le avec dietpi-software, puis relance ce script pour l'ajouter")
        return
    donnees = "/mnt/dietpi_userdata/prowlarr"
    m = re.search(r"<Port>(\d+)</Port>", lire(donnees + "/config.xml"))
    port = int(m.group(1)) if m else 9696
    par_caddy = any(a.get("cadre") and a["cadre"] != a["port"] for a in conf["applis"])
    if par_caddy and not port_libre(8105):
        dire("!", "port 8105 deja pris : Prowlarr s'affichera dans un nouvel onglet")
        par_caddy = False
    place = next((i for i, a in enumerate(conf["applis"]) if a["cle"] == "media2hub"), len(conf["applis"]))
    conf["applis"].insert(place, {"cle": "prowlarr", "nom": "Prowlarr", "unite": "prowlarr", "port": port, "cadre": 8105 if par_caddy else port})
    base = next(l["local"] for l in conf["liens"] if l["nom"] == "Portail").rsplit(":", 1)[0]
    place = next((i for i, l in enumerate(conf["liens"]) if l["nom"] == "Media2Hub"), len(conf["liens"]))
    conf["liens"].insert(place, {"nom": "Prowlarr", "local": f"{base}:{port}"})
    if os.path.isdir(donnees) and donnees not in conf["sauvegarde"]["donnees"]:
        conf["sauvegarde"]["donnees"].append(donnees)
    ecrire(conf)
    dire("ok", f"Prowlarr ajoute (port {port})")


def caddy():
    c = json.load(open(FICHIER, encoding="utf-8"))
    print("# Cree par le portail maison. Affiche les applis dans le portail, sur le reseau local et le VPN seulement.")
    for a in c["applis"]:
        if a.get("cadre") and a["cadre"] != a["port"]:
            # Appli protegee : Caddy demande au portail si ce navigateur a le droit d'entrer. Portail arrete = acces refuse.
            garde = f"\n\t\treverse_proxy /portail-entrer 127.0.0.1:{c['port']} {{\n\t\t\theader_up X-Portail-Appli {a['cle']}\n\t\t}}\n\t\tforward_auth 127.0.0.1:{c['port']} {{\n\t\t\turi /api/passe?appli={a['cle']}\n\t\t\theader_up X-Portail-Appli {a['cle']}\n\t\t}}" if a.get("protege") else ""
            cookie = '\n\t\t\theader_up Cookie "portail_passe=[^;]*" "portail_passe=-"' if a.get("protege") else ""
            print(f"""
http://:{a['cadre']} {{
	@dehors not remote_ip 192.168.0.0/16 172.16.0.0/12 10.0.0.0/8 127.0.0.0/8
	route {{
		abort @dehors{garde}
		reverse_proxy 127.0.0.1:{a['port']} {{{cookie}
			header_down -X-Frame-Options
			header_down Content-Security-Policy "frame-ancestors[^;]*" "frame-ancestors *"
		}}
	}}
}}""")


def proteger():
    """Applis web ouvertes selon le compte du portail. Jellyfin et Navidrome gardent leurs propres comptes, que leurs applis de telephone et de
    television utilisent. Mettre "protege": false sur une appli dans config.json la laisse ouverte a tout le reseau local."""
    with open(FICHIER, encoding="utf-8") as f:
        conf = json.load(f)
    for a in conf["applis"]:
        if a["cle"] in ("media2hub", "mediahub", "prowlarr", "uptime") and "protege" not in a and a.get("cadre") and a["cadre"] != a["port"]:
            a["protege"] = True
    for a in conf["applis"]:   # l'adresse directe reste la meme : elle passe par la page du mot de passe
        if "protege" in a:
            for l in conf["liens"]:
                if l["nom"] == a["nom"]:
                    l["local"] = l["local"].rsplit(":", 1)[0] + ":%d" % a["port"]
    ecrire(conf)


def ports_directs():
    """Depuis un autre appareil, le port direct d'une appli protegee mene a Caddy, qui demande le mot de passe.
    La VM elle-meme (Caddy, Uptime) garde l'acces direct. Le rejet qui suit ne sert que si la redirection manquait."""
    ouvrir_ports()
    with open(FICHIER, encoding="utf-8") as f:
        protegees = [a for a in json.load(f)["applis"] if a.get("protege")]
    if not protegees:
        return
    ports = ", ".join(str(a["port"]) for a in protegees)
    if shutil.which("nft"):
        renvois = "\n".join(f'\t\tiifname != "lo" tcp dport {a["port"]} redirect to :{a["cadre"]}' for a in protegees)
        regles = f"""table inet portail {{
	chain redirection {{
		type nat hook prerouting priority -100; policy accept;
{renvois}
	}}
	chain entree {{
		type filter hook input priority -5; policy accept;
		iifname != "lo" tcp dport {{ {ports} }} reject with tcp reset
	}}
}}
"""
        r = subprocess.run(["nft", "-f", "-"], input=regles, capture_output=True, text=True)
        if r.returncode:
            sys.exit("nft : " + r.stderr.strip()[:300])
    elif shutil.which("iptables"):
        # Sans IPv6 sur la machine, ip6tables peut echouer sans consequence. Avec IPv6, son echec laisserait le port ouvert.
        for outil in ["iptables"] + (["ip6tables"] if lire("/proc/net/if_inet6").strip() else []):
            if not shutil.which(outil):
                sys.exit(outil + " est absent")
            for a in protegees:
                r = subprocess.run([outil, "-I", "INPUT", *regle_iptables(a["port"])], capture_output=True, text=True)
                if r.returncode == 0:
                    r = subprocess.run([outil, "-t", "nat", "-I", "PREROUTING", *renvoi_iptables(a)], capture_output=True, text=True)
                if r.returncode:
                    sys.exit(f"{outil} : {r.stderr.strip()[:300]}")
    else:
        sys.exit("ni nft ni iptables sur cette VM")


def regle_iptables(port):
    return ["!", "-i", "lo", "-p", "tcp", "--dport", str(port), "-m", "comment", "--comment", "portail", "-j", "REJECT", "--reject-with", "tcp-reset"]


def renvoi_iptables(a):
    return ["!", "-i", "lo", "-p", "tcp", "--dport", str(a["port"]), "-m", "comment", "--comment", "portail", "-j", "REDIRECT", "--to-ports", str(a["cadre"])]


def ouvrir_ports():
    if shutil.which("nft"):
        subprocess.run(["nft", "delete", "table", "inet", "portail"], capture_output=True)
    with open(FICHIER, encoding="utf-8") as f:
        applis = [a for a in json.load(f)["applis"] if "protege" in a]
    for outil in ("iptables", "ip6tables"):
        for a in applis if shutil.which(outil) else []:
            for regle in (["-D", "INPUT", *regle_iptables(a["port"])], ["-t", "nat", "-D", "PREROUTING", *renvoi_iptables(a)]):
                while subprocess.run([outil, *regle], capture_output=True).returncode == 0:
                    pass


def protection_active():
    """Vrai si Caddy refuse bien l'entree sans passe, et si le portail repond."""
    with open(FICHIER, encoding="utf-8") as f:
        protegees = [a for a in json.load(f)["applis"] if a.get("protege")]
    for a in protegees:
        try:
            urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f"http://127.0.0.1:{a['cadre']}/", timeout=10).close()
            return False
        except urllib.error.HTTPError as e:
            if e.code != 401:
                return False
        except OSError:
            return False
    return bool(protegees)


def ajouter_raccourcis():
    """Applis hebergees ailleurs : un lien dans le menu, sans etat ni redemarrage. La liste se modifie dans config.json."""
    with open(FICHIER, encoding="utf-8") as f:
        conf = json.load(f)
    if "raccourcis" in conf:
        return
    conf["raccourcis"] = [{"nom": "DJ mixer", "url": "https://all-intelligent.github.io/dj-mixer/"}]
    conf["liens"] += [{"nom": r["nom"], "local": r["url"], "externe": r["url"]} for r in conf["raccourcis"]]
    ecrire(conf)
    dire("ok", "DJ mixer ajoute au menu")


def creer(port):
    ip = adresse_ip()
    applis = [
        {"cle": "jellyfin", "nom": "Jellyfin", "unite": "jellyfin", "port": 8097, "cadre": 8097, "port_externe": 8920},
        {"cle": "navidrome", "nom": "Navidrome", "unite": "navidrome", "port": 4533, "cadre": 8101, "port_externe": 8443},
        {"cle": "media2hub", "nom": "Media2Hub", "unite": "media2freebox", "port": 8787, "cadre": 8102},
        {"cle": "mediahub", "nom": "Media hub", "unite": "media-hub", "port": 8095, "cadre": 8103},
        {"cle": "uptime", "nom": "Uptime", "unite": "uptime-kuma", "port": 3002, "cadre": 8104},
        {"cle": "fail2ban", "nom": "Fail2ban", "unite": "fail2ban"},
    ]
    # Le nom de domaine et les adresses sont lus sur la VM : rien de personnel dans ce fichier.
    m = re.search(r"\b[\w-]+\.(?:freeboxos|fbxos)\.fr\b", lire("/etc/caddy/Caddyfile"))
    externe = "https://" + m.group(0) if m else None
    liens = [{"nom": "Portail", "local": f"http://{ip}:{port}"}]
    liens += [{"nom": a["nom"], "local": f"http://{ip}:{a['port']}", **({"externe": f"{externe}:{a['port_externe']}"} if externe and a.get("port_externe") else {})} for a in applis if a.get("port")]
    if passerelle():
        liens.append({"nom": "Freebox OS", "local": "http://" + passerelle()})
    m = re.search(r"^//([\d.]+)/\S* /mnt/synology/", lire("/proc/mounts"), re.M)
    if m:
        liens.append({"nom": "NAS Synology", "local": f"http://{m.group(1)}:5000"})

    kuma = next((f for m in ("/mnt/dietpi_userdata/uptime-kuma/kuma.db", "/mnt/dietpi_userdata/uptime-kuma/data/kuma.db", "/opt/uptime-kuma/data/kuma.db", "/var/lib/uptime-kuma/kuma.db") for f in glob.glob(m)), None)
    dire("ok" if kuma else "!", f"donnees d'Uptime : {kuma or 'introuvables, pas d historique sur l accueil'}")
    pistes = ["/mnt/dietpi_userdata/jellyfin", "/var/lib/jellyfin", "/etc/jellyfin", "/mnt/dietpi_userdata/navidrome", "/var/lib/navidrome", "/etc/navidrome",
              "/var/lib/media-hub", "/root/.media2freebox"] + ([os.path.dirname(kuma)] if kuma else [])
    donnees = [p for p in pistes if os.path.isdir(p) and not os.path.islink(p)]
    for p in donnees:
        dire("ok", "a sauvegarder : " + p)

    sauvegarde = {"dossier": "", "montage": "", "heure": "04:00", "garder": 7, "donnees": donnees,
                  "systeme": ["/etc", "/boot/dietpi", "/boot/dietpi.txt", "/usr/local/bin", "/usr/local/sbin", "/var/spool/cron", "/opt/media-hub", "/root/media2freebox"]}
    for m in ("/mnt/synology/4TO", "/mnt/synology/2TO"):
        if not os.path.ismount(m):
            continue
        d = m + "/Sauvegardes-DietPi"
        try:
            os.makedirs(d, exist_ok=True)
            essai = os.path.join(d, ".essai-portail")
            with open(essai, "w") as f:
                f.write("essai")
            os.unlink(essai)
        except OSError as e:
            dire("!", f"{m} n'accepte pas l'ecriture ({e.strerror})")
            continue
        sauvegarde.update(dossier=d, montage=m)
        break
    dire("ok" if sauvegarde["dossier"] else "!", "sauvegardes : " + (sauvegarde["dossier"] or "NAS non accessible en ecriture, sauvegarde desactivee"))

    conf = {"port": port, "ecoute": "0.0.0.0", "noms": [], "ssh": f"ssh root@{ip}", "applis": applis, "liens": liens, "kuma_db": kuma or "", "sauvegarde": sauvegarde}
    if subprocess.run(["sh", "-c", "command -v caddy"], capture_output=True).returncode or not os.path.isfile("/etc/caddy/Caddyfile"):
        for a in applis:
            if a.get("cadre"):
                a["cadre"] = a["port"]
    ecrire(conf)


if __name__ == "__main__":
    if sys.argv[1] == "--caddy":
        caddy()
    elif sys.argv[1] == "--prowlarr":
        ajouter_prowlarr()
    elif sys.argv[1] == "--raccourcis":
        ajouter_raccourcis()
    elif sys.argv[1] == "--proteger":
        proteger()
    elif sys.argv[1] == "--protection-active":
        sys.exit(0 if protection_active() else 1)
    elif sys.argv[1] == "--fermer-ports":
        ports_directs()
    elif sys.argv[1] == "--ouvrir-ports":
        ouvrir_ports()
    else:
        creer(int(sys.argv[1]))
