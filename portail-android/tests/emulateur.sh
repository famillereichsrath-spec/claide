#!/bin/bash
# Parcours complet sur un téléphone virtuel : réglage, portail injoignable, puis portail affiché.
set -euo pipefail
cd "$(dirname "$0")/.."
P=dev.lre.portail; mkdir -p captures-essai
photo() { adb exec-out screencap -p > "captures-essai/$1.png"; }
textes() { adb shell uiautomator dump /sdcard/e.xml >/dev/null 2>&1 || true; adb exec-out cat /sdcard/e.xml 2>/dev/null || true; }
attendre() { for _ in $(seq 40); do if textes | grep -qF "$1"; then echo "OK  $1"; return 0; fi; sleep 1; done; photo echec; textes; echo "KO  $1"; adb logcat -d -t 200; exit 1; }
toucher() { local b; b=$(textes | grep -oP "text=\"$1\"[^>]*?bounds=\"\K[^\"]+" | head -1); [ -n "$b" ] || { echo "KO  bouton $1"; exit 1; }
  IFS=$'[],' read -r _ a b1 _ c d _ <<< "$b"; adb shell input tap $(((a + c) / 2)) $(((b1 + d) / 2)); }

adb install -r app/build/outputs/apk/debug/app-debug.apk
adb logcat -c
adb shell am start -W -n $P/.MainActivity
attendre "Adresse du portail"; photo 1-reglage

adb shell am force-stop $P
printf '%s' '<?xml version="1.0" encoding="utf-8" standalone="yes" ?><map><string name="adresse">http://10.0.2.2:8088</string><string name="tunnel">Freebox</string></map>' > /tmp/portail.xml
adb push /tmp/portail.xml /data/local/tmp/portail.xml; adb shell chmod 644 /data/local/tmp/portail.xml
adb shell "run-as $P sh -c 'mkdir -p shared_prefs && cat /data/local/tmp/portail.xml > shared_prefs/portail.xml'"
adb shell am start -W -n $P/.MainActivity
attendre "Portail injoignable"; photo 2-injoignable

python3 tests/faux_portail.py > /tmp/portail.log 2>&1 & S=$!; trap 'kill $S' EXIT; sleep 2
toucher "Réessayer"
for _ in $(seq 40); do grep -q "/api/etat .*PortailAndroid" /tmp/portail.log && break; sleep 1; done
grep -q "/api/etat .*PortailAndroid" /tmp/portail.log || { photo echec; cat /tmp/portail.log; echo "KO  portail non affiché"; exit 1; }
echo "OK  portail affiché"; sleep 4; photo 3-portail

adb shell am start -W -a $P.CONNEXION -n $P/.MainActivity
attendre "Nom du tunnel WireGuard"; photo 4-connexion
adb shell input keyevent BACK; sleep 2; photo 5-retour
# Avec la vraie appli WireGuard : autorisation, envoi de l'ordre, puis message clair si le tunnel ne monte pas.
B=https://download.wireguard.com/android-client/
WG=$(curl -fsSL "$B" | grep -oE 'com\.wireguard\.android-[0-9.]+\.apk' | sort -V | tail -1)
curl -fsSL -o /tmp/wg.apk "$B$WG"; echo "WireGuard : $WG"
adb install -r /tmp/wg.apk
kill $S; sleep 1
adb shell am force-stop $P; adb shell am start -W -n $P/.MainActivity
attendre "Connecter le VPN"; photo 6-vpn
toucher "Connecter le VPN"
attendre "Allow"; photo 7-autorisation
toucher "Allow"
attendre "Connexion du VPN"
sleep 3
adb shell dumpsys activity broadcasts history | grep -m1 "SET_TUNNEL_UP" || { echo "KO  ordre non envoyé"; exit 1; }
echo "OK  ordre envoyé à WireGuard"
attendre "Autoriser le contrôle"; photo 8-explication

# Le portail revient (VPN activé à la main dans WireGuard) : un simple retour dans l'appli suffit.
python3 tests/faux_portail.py > /tmp/portail2.log 2>&1 & S=$!; sleep 2
adb shell input keyevent HOME; sleep 1; adb shell am start -W -n $P/.MainActivity
for _ in $(seq 30); do grep -q "/api/etat .*PortailAndroid" /tmp/portail2.log && break; sleep 1; done
grep -q "/api/etat .*PortailAndroid" /tmp/portail2.log || { photo echec; echo "KO  pas de reprise au retour"; exit 1; }
echo "OK  reprise au retour dans l'appli"; sleep 2; photo 9-reprise
# Le portail disparaît pendant que l'appli est ouverte (départ de la maison).
kill $S; sleep 1; adb shell input keyevent HOME; sleep 1; adb shell am start -W -n $P/.MainActivity
attendre "Connecter le VPN"

if adb logcat -d | grep -A15 "FATAL EXCEPTION"; then echo "KO  plantage"; exit 1; fi
echo "OK  aucun plantage"
