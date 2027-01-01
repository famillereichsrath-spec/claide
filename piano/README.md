# Apprendre le piano

Appli web pour apprendre des morceaux avec des notes qui tombent sur un clavier, en un seul fichier HTML.

Adresse : https://famillereichsrath-spec.github.io/claide/piano/ (Chrome, sur Android ou ordinateur).

- **Jouer avec** : l'écran tactile, les lettres d'un clavier d'ordinateur, un clavier MIDI (USB ou Bluetooth) ou un piano écouté au micro.
- **Modes** : écouter, pas à pas (les notes attendent), en rythme (avance et retard mesurés).
- **Correction** : fausses notes, notes manquées, score, puis reprise en boucle des mesures les moins réussies.
- **Morceaux** : 10 airs du domaine public, arrangés pour l'appli, et import de fichiers .mid (gardés sur l'appareil).
- **Limites** : pas de doigtés ni de leçons ; la durée de tenue des notes n'est pas évaluée.

`tests/smoke.py` joue un morceau avec un clavier MIDI simulé ; il tourne avant chaque publication et la bloque s'il échoue.
