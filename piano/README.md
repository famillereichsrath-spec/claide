# Apprendre le piano

Appli web pour apprendre des morceaux avec des notes qui tombent sur un clavier, en un seul fichier HTML.

Adresse : https://famillereichsrath-spec.github.io/claide/piano/ (Chrome, sur Android ou ordinateur).

- **Jouer avec** : l'écran tactile, les lettres d'un clavier d'ordinateur, un clavier MIDI (USB ou Bluetooth) ou un piano écouté au micro.
- **Modes** : écouter, pas à pas (les notes attendent), en rythme (avance et retard mesurés), entraînement guidé (par passages : main droite, main gauche, deux mains, puis en rythme et enchaînés).
- **Mains séparées** : gauche, droite ou les deux, dans tous les modes ; l'appli joue l'autre main (sauf au micro).
- **Clavier** : largeur automatique ou réglable, de 2 octaves à 88 touches.
- **Correction** : fausses notes, notes manquées, score, puis reprise en boucle des mesures les moins réussies.
- **Morceaux** : 10 airs du domaine public arrangés pour l'appli, 47 partitions du projet Mutopia (domaine public, voir [MUTOPIA.md](MUTOPIA.md)) et import de n'importe quel fichier MIDI (gardé sur l'appareil).
- **Import** : choix du rôle de chaque piste, séparation automatique des deux mains, recalage des jeux sans métronome, version simplifiée, transposition, récupération des fichiers abîmés, correction des notes une par une.
- **Micro** : calibrage en une minute (bruit de la pièce, sensibilité, accord du piano, accords, retard).
- **Limites** : pas de doigtés ni de leçons ; la durée de tenue des notes n'est pas évaluée.

`tests/smoke.py` joue un morceau avec un clavier MIDI simulé ; `tests/import_micro.py` vérifie l'import de fichiers amateurs, la correction de notes et le calibrage avec un piano simulé. Ils tournent avant chaque publication de l'appli et la bloquent si un seul échoue.
