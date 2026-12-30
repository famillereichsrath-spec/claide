# Portail maison (VM)

Portail web pour les services d'une VM DietPi : état, redémarrage, journaux, Fail2ban, sauvegarde sur un NAS, et chaque appli dans son interface d'origine.
Python sans dépendance, réseau local et VPN uniquement.

- `install-portail.sh` : le seul fichier à lancer sur la VM (`bash install-portail.sh`), pour installer ou mettre à jour. `--desinstaller` retire tout sauf les sauvegardes.
- `web.py` : pages web, sans privilèges. `admin.py` : actions, en root, sur une prise locale, protégées par le mot de passe admin.
- `construire.sh` : régénère `install-portail.sh` après une modification.

Mot de passe oublié : `portail-motdepasse` sur la VM.

L'accueil surveille aussi Caddy, les disques (fstab et partages réseau montés) et l'âge de la dernière sauvegarde.

Media2Hub n'a pas de mot de passe à lui : il passe derrière celui du portail (Caddy, `forward_auth`), et son port direct est fermé aux autres appareils par le service `portail-ports`. Pour revenir en arrière : `"protege": false` sur Media2Hub dans `/etc/portail/config.json`, puis relancer l'installateur.
