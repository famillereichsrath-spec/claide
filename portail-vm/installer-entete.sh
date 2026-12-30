#!/bin/bash
# Portail maison : installation, mise a jour et desinstallation sur DietPi.
#   bash install-portail.sh                installe ou met a jour
#   bash install-portail.sh --desinstaller retire tout, sauf les sauvegardes du NAS
set -euo pipefail
export LC_ALL=C.UTF-8
PORT=8088
CADDY_ARRETE=
CADDYFILE=/etc/caddy/Caddyfile
IMPORT='import /etc/caddy/portail.caddy'

titre() { printf '\n== %s\n' "$*"; }
ok() { printf '   ok    %s\n' "$*"; }
attention() { printf '   !     %s\n' "$*"; }
echec() { printf '\nARRET : %s\n' "$*" >&2; exit 1; }

[ "$(id -u)" = 0 ] || echec "lance ce script en root."
command -v systemctl >/dev/null || echec "systemd est introuvable."

caddy_valide() { caddy validate --config "$CADDYFILE" --adapter caddyfile >/tmp/portail-caddy.log 2>&1; }
caddy_recharger() { systemctl reload caddy 2>/dev/null || systemctl restart caddy; sleep 1; systemctl is-active --quiet caddy; }

if [ "${1:-}" = "--desinstaller" ]; then
  read -r -p "Retirer le portail de cette VM ? Tape oui : " rep
  [ "$rep" = oui ] || echec "rien n'a ete change."
  systemctl disable --now portail-ports.service 2>/dev/null || true
  systemctl disable --now portail.service portail-admin.service portail-sauvegarde.timer 2>/dev/null || true
  rm -f /etc/systemd/system/portail.service /etc/systemd/system/portail-admin.service /etc/systemd/system/portail-sauvegarde.service /etc/systemd/system/portail-sauvegarde.timer /etc/systemd/system/portail-ports.service /usr/local/bin/portail-motdepasse /usr/local/bin/portail-courriel
  systemctl daemon-reload
  if [ -f "$CADDYFILE" ] && grep -qxF "$IMPORT" "$CADDYFILE"; then
    sed -i "\|^$IMPORT\$|d" "$CADDYFILE"
    rm -f /etc/caddy/portail.caddy
    caddy_recharger || attention "Caddy n'est pas reparti : journalctl -u caddy -n 30"
  fi
  rm -rf /opt/portail /etc/portail /var/lib/portail
  userdel portail 2>/dev/null || true
  echo "Portail retire. Les sauvegardes du NAS sont conservees."
  exit 0
fi
[ $# = 0 ] || echec "option inconnue : $1"

titre "Verifications"
command -v python3 >/dev/null || echec "python3 est absent. Lance : apt install python3"
python3 -I -c 'import sys,ssl,sqlite3,hashlib; assert sys.version_info>=(3,9); hashlib.scrypt(b"a",salt=b"b",n=2,r=1,p=1)' 2>/dev/null || echec "Python 3.9 ou plus recent, complet, est necessaire."
ok "Python $(python3 -c 'import platform;print(platform.python_version())')"
if [ ! -d /opt/portail ]; then
  for p in $PORT 8101 8102 8103 8104 8105; do
    if ! python3 -I -c "import socket,sys; s=socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); s.bind(('0.0.0.0', int(sys.argv[1])))" $p 2>/dev/null; then echec "le port $p est deja utilise. Envoie-moi : ss -tlnp | grep $p"; fi
  done
  ok "ports $PORT et 8101 a 8105 libres"
fi

titre "Copie des fichiers"
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
sed '1,/^__ARCHIVE__$/d' "$0" | base64 -d > "$TMP/p.tgz" || echec "fichier incomplet, telecharge-le de nouveau."
[ "$(sha256sum < "$TMP/p.tgz" | cut -d' ' -f1)" = "@SOMME@" ] || echec "fichier incomplet ou abime, telecharge-le de nouveau."
mkdir "$TMP/portail"; tar xzf "$TMP/p.tgz" -C "$TMP/portail" --no-same-owner
id portail >/dev/null 2>&1 || useradd --system --user-group --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin portail
rm -rf /opt/portail.nouveau; cp -r "$TMP/portail" /opt/portail.nouveau
chown -R root:root /opt/portail.nouveau; chmod -R u=rwX,go=rX /opt/portail.nouveau
rm -rf /opt/portail; mv /opt/portail.nouveau /opt/portail
mkdir -p /etc/portail; install -d -m 700 /var/lib/portail
ok "/opt/portail"

titre "Configuration"
if [ -f /etc/portail/config.json ]; then
  ok "configuration existante conservee : /etc/portail/config.json"
else
  python3 -I /opt/portail/configurer.py $PORT || echec "la configuration n'a pas pu etre creee."
fi
python3 -I /opt/portail/configurer.py --prowlarr || attention "Prowlarr n'a pas pu etre ajoute"
python3 -I /opt/portail/configurer.py --raccourcis || attention "les raccourcis n'ont pas pu etre ajoutes"
python3 -I /opt/portail/configurer.py --proteger || attention "Media2Hub n'a pas pu etre protege"
chown -R root:portail /etc/portail; chmod 750 /etc/portail; chmod 640 /etc/portail/config.json

titre "Mot de passe admin"
printf '#!/bin/sh\nexec python3 -I /opt/portail/admin.py motdepasse\n' > /usr/local/bin/portail-motdepasse
printf '#!/bin/sh\nexec python3 -I /opt/portail/admin.py courriel\n' > /usr/local/bin/portail-courriel
chmod 755 /usr/local/bin/portail-motdepasse /usr/local/bin/portail-courriel
if [ -f /var/lib/portail/mdp.json ]; then ok "mot de passe existant conserve"; else portail-motdepasse; fi

titre "Services"
cat > /etc/systemd/system/portail-admin.service <<'EOF'
[Unit]
Description=Portail maison, administration
After=network.target fail2ban.service

[Service]
ExecStart=/usr/bin/python3 -I /opt/portail/admin.py servir
Group=portail
RuntimeDirectory=portail
RuntimeDirectoryMode=0750
Restart=on-failure
RestartSec=3
PrivateTmp=yes

[Install]
WantedBy=multi-user.target
EOF
cat > /etc/systemd/system/portail.service <<'EOF'
[Unit]
Description=Portail maison, pages web
After=network.target portail-admin.service
Wants=portail-admin.service

[Service]
ExecStart=/usr/bin/python3 -I /opt/portail/web.py
User=portail
Group=portail
Restart=on-failure
RestartSec=3
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
PrivateDevices=yes
CapabilityBoundingSet=
RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6
MemoryMax=200M

[Install]
WantedBy=multi-user.target
EOF
cat > /etc/systemd/system/portail-sauvegarde.service <<'EOF'
[Unit]
Description=Portail maison, sauvegarde des reglages sur le NAS

[Service]
Type=oneshot
ExecStart=/usr/bin/python3 -I /opt/portail/admin.py sauvegarder
Nice=15
IOSchedulingClass=idle
EOF
cat > /etc/systemd/system/portail-ports.service <<'EOF'
[Unit]
Description=Portail maison, mot de passe a l'adresse directe des applis protegees
After=network.target nftables.service

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/bin/python3 -I /opt/portail/configurer.py --fermer-ports
ExecStop=/usr/bin/python3 -I /opt/portail/configurer.py --ouvrir-ports

[Install]
WantedBy=multi-user.target
EOF
HEURE=$(python3 -I -c 'import json;print(json.load(open("/etc/portail/config.json"))["sauvegarde"].get("heure","04:00"))')
cat > /etc/systemd/system/portail-sauvegarde.timer <<EOF
[Unit]
Description=Portail maison, sauvegarde chaque nuit

[Timer]
OnCalendar=*-*-* $HEURE:00

[Install]
WantedBy=timers.target
EOF
systemctl daemon-reload
systemctl enable -q portail-admin.service portail.service portail-sauvegarde.timer
systemctl restart portail-admin.service; sleep 1
systemctl restart portail.service portail-sauvegarde.timer
for i in 1 2 3 4 5 6 7 8 9 10; do
  if python3 -I /opt/portail/verifier.py portail $PORT; then break; fi
  [ $i = 10 ] && echec "le portail ne repond pas. Envoie-moi : journalctl -u portail -u portail-admin -n 40 --no-pager"
  sleep 1
done
ok "portail en marche"

titre "Affichage des applis dans le portail (Caddy)"
if command -v caddy >/dev/null && [ -f "$CADDYFILE" ]; then
  # Tout ou rien : si Caddy refuse la nouvelle configuration, ses deux fichiers reviennent comme avant.
  python3 -I /opt/portail/configurer.py --caddy > "$TMP/portail.caddy" || echec "la configuration de Caddy n'a pas pu etre preparee. Caddy n'a pas ete touche."
  cp -p "$CADDYFILE" "$TMP/Caddyfile.avant"
  if [ -f /etc/caddy/portail.caddy ]; then cp -p /etc/caddy/portail.caddy "$TMP/portail.avant"; fi
  install -m 644 "$TMP/portail.caddy" /etc/caddy/portail.caddy
  if ! grep -qxF "$IMPORT" "$CADDYFILE"; then
    cp -p "$CADDYFILE" "$CADDYFILE.avant-portail"
    printf '\n%s\n' "$IMPORT" >> "$CADDYFILE"
  fi
  if caddy_valide && caddy_recharger; then
    ok "applis affichees dans le portail, sur le reseau local et le VPN seulement"
  else
    tail -3 /tmp/portail-caddy.log
    cp -p "$TMP/Caddyfile.avant" "$CADDYFILE"
    if [ -f "$TMP/portail.avant" ]; then cp -p "$TMP/portail.avant" /etc/caddy/portail.caddy; else rm -f /etc/caddy/portail.caddy; fi
    if caddy_recharger; then attention "Caddy a refuse la nouvelle configuration. L'ancienne est remise et Caddy fonctionne. Envoie-moi les lignes ci-dessus."
    else CADDY_ARRETE=1; attention "Caddy ne redemarre pas, meme avec son ancienne configuration."; fi
  fi
else
  attention "Caddy est absent : utilise le bouton Nouvel onglet du portail pour les applis qui ne s'affichent pas."
fi

titre "Media2Hub derriere le mot de passe admin"
if ! grep -q '"protege": true' /etc/portail/config.json; then
  systemctl disable -q --now portail-ports.service 2>/dev/null || true
  attention "protection desactivee ou impossible sans Caddy : Media2Hub reste ouvert sur le reseau local"
elif ! python3 -I /opt/portail/configurer.py --protection-active; then
  systemctl disable -q --now portail-ports.service 2>/dev/null || true
  attention "le passage par Caddy ne marche pas : le port direct de Media2Hub reste ouvert. Envoie-moi : journalctl -u caddy -n 30"
elif systemctl enable -q portail-ports.service && systemctl restart portail-ports.service; then
  ok "mot de passe demande, dans le portail comme a son adresse directe"
else
  attention "l'adresse directe de Media2Hub n'a pas pu etre protegee. Envoie-moi : journalctl -u portail-ports -n 20"
fi

titre "Controle"
systemctl restart portail-admin.service; sleep 1   # oublie les controles faits pendant l'installation
python3 -I /opt/portail/verifier.py tout $PORT || true
if [ -n "$CADDY_ARRETE" ]; then echec "CADDY EST ARRETE : l'acces depuis Internet ne marche plus. Envoie-moi : journalctl -u caddy -n 30 --no-pager"; fi
exit 0
__ARCHIVE__
