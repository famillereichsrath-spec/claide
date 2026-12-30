# Portail maison (VM)

Portail web pour les services d'une VM DietPi : état, redémarrage, journaux, Fail2ban, sauvegarde sur un NAS, et chaque appli dans son interface d'origine.
Python sans dépendance, réseau local et VPN uniquement.

- `install-portail.sh` : le seul fichier à lancer sur la VM (`bash install-portail.sh`), pour installer ou mettre à jour. `--desinstaller` retire tout sauf les sauvegardes.
- `web.py` : pages web, sans privilèges. `admin.py` : actions, en root, sur une prise locale, protégées par le mot de passe admin.
- `construire.sh` : régénère `install-portail.sh` après une modification.

Mot de passe oublié : bouton dans le portail, qui envoie un code à la seule adresse enregistrée avec `portail-courriel` sur la VM. Sinon, `portail-motdepasse` sur la VM.

L'accueil surveille aussi Caddy, les disques (fstab et partages réseau montés) et l'âge de la dernière sauvegarde.

Chaque groupe (Famille, Amis, Invités…) a son compte, ses applications, et une durée si besoin. Seul l'admin les gère, dans la page Comptes. Media2Hub, Media hub, Prowlarr et Uptime vérifient ce compte à chaque accès (Caddy, `forward_auth`), y compris à leur adresse directe (service `portail-ports`). Jellyfin et Navidrome gardent leurs propres comptes. Pour revenir en arrière : `"protege": false` sur l'application dans `/etc/portail/config.json`, puis relancer l'installateur.

Deux thèmes, Sombre et Brésil (la palette du DJ mixer), au choix sur chaque appareil. Les couleurs sont des variables en tête de `web/style.css`.
