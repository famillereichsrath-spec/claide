#!/bin/bash
# Assemble install-portail.sh, le fichier unique a lancer sur la VM.
set -euo pipefail
cd "$(dirname "$0")"
tmp=$(mktemp); trap 'rm -f "$tmp"' EXIT
tar --sort=name --mtime=@0 --owner=0 --group=0 --numeric-owner --mode='u=rwX,go=rX' --exclude=__pycache__ -cf - admin.py web.py configurer.py verifier.py LICENCE-police.txt web | gzip -9n > "$tmp"
somme=$(sha256sum < "$tmp" | cut -d' ' -f1)
{ sed "s/@SOMME@/$somme/" installer-entete.sh; base64 -w 100 "$tmp"; } > install-portail.sh
bash -n <(sed '/^__ARCHIVE__$/,$d' install-portail.sh)
wc -c install-portail.sh
