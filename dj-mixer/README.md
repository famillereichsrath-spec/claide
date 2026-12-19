# DJ mixer

Table de mixage DJ dans le navigateur, en un seul fichier (`index.html`) : deux platines avec vinyles « scratchables », pitch et key lock, EQ, filtre, effets, sampler, beatbox synchronisée, synthé Keys, micro, automix, séparation de stems, MIDI et streaming depuis un serveur de musique.

En ligne : https://statuesque-haupia-3ab692.netlify.app (Netlify, déployé automatiquement à chaque modification de `dj-mixer/` sur `main`, grâce à `netlify.toml`).

## Versions
- **2.2** : corrections des platines après revue de code
  - Stems : plus de réservation d'environ 160 Mo sur le fil audio au démarrage de la séparation (risque de coupure).
  - Une boucle posée dans les derniers temps d'un morceau boucle au lieu d'arrêter la lecture.
  - Sync : les deux recalages différés ne touchent plus un morceau chargé entre-temps.
  - Un « morceau terminé » venu du morceau précédent est ignoré après un nouveau chargement (Automix).
  - BPM ÷2 / ×2 limité entre 40 et 300.
