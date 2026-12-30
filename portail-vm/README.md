# Portail maison (VM)

Portail web pour les services d'une VM DietPi : état, redémarrage, journaux, Fail2ban, sauvegarde sur un NAS, et chaque appli dans son interface d'origine.
Python sans dépendance, réseau local et VPN uniquement.

- `install-portail.sh` : le seul fichier à lancer sur la VM (`bash install-portail.sh`), pour installer ou mettre à jour. `--desinstaller` retire tout sauf les sauvegardes.
- `web.py` : pages web, sans privilèges. `admin.py` : actions, en root, sur une prise locale, protégées par le mot de passe admin.
- `construire.sh` : régénère `install-portail.sh` après une modification.

Mot de passe oublié : `portail-motdepasse` sur la VM.
