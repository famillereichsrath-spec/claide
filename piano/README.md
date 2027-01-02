# Apprendre le piano

Appli web pour apprendre des morceaux avec des notes qui tombent sur un clavier, sans compte ni serveur.

Adresse : https://famillereichsrath-spec.github.io/claide/piano/ (Chrome, sur Android ou ordinateur).

- **Jouer avec** : l'écran tactile, les lettres d'un clavier d'ordinateur, un clavier MIDI (USB ou Bluetooth) ou un piano écouté au micro.
- **Modes** : écouter, pas à pas (les notes attendent), en rythme (avance et retard mesurés), entraînement guidé (par passages : main droite, main gauche, deux mains, puis en rythme et enchaînés).
- **Partition** : affichée au-dessus ou à la place des notes qui tombent, avec un repère qui avance. Elle est déduite du fichier MIDI, donc simplifiée (une voix par main). Dessin : [OpenSheetMusicDisplay](https://opensheetmusicdisplay.org/) 1.9.2, licence BSD-3 (`osmd.min.js`, `LICENSE-osmd.txt`).
- **Mains séparées** : gauche, droite ou les deux, dans tous les modes ; l'appli joue l'autre main (sauf au micro).
- **Clavier** : largeur automatique ou réglable, de 2 octaves à 88 touches.
- **Correction** : fausses notes, notes manquées, score, puis reprise en boucle des mesures les moins réussies.
- **Onglets** : Accueil, Morceaux, Apprendre (parcours, leçons, technique), Jeux, Moi.
- **Comptes** : plusieurs comptes sur un même appareil, sans serveur ; export en JSON et restauration, avec fusion des meilleurs scores.
- **Technique** : 21 exercices avec doigtés (gammes, arpèges, accords, doigts), jouables dans tous les modes.
- **Jeux** : note éclair, lecture éclair, chasse aux accords, écho, pluie de notes.
- **Doigtés** sur les dix airs de départ et la technique, à l'écran et sur la partition (`RF` et `LF` dans `SONGS`).
- **Clavier MIDI** : force de frappe et pédale (CC 64), quand l'appli joue le son.
- **Échauffement** : une gamme, un jeu de 40 secondes et un passage à reprendre, enchaînés (`seance`, `echauffement`).
- **Mesures difficiles** : les erreurs sont gardées mesure par mesure (`st.dur`) ; les trois pires se rejouent depuis « Moi ».
- **Partition colorée** : vert pour une note juste, rouge pour une note manquée ou corrigée.
- **Jeu libre** : nomme la note, l'intervalle ou l'accord joué. **Moniteur micro** : note entendue et écart en cents.
- **Installer, mettre à jour** : boutons dans « Moi » ; un bandeau prévient quand une nouvelle version est publiée.
- **Voix** : lecture des leçons et annonce de la prochaine note (voix du navigateur, coupée au micro pendant le jeu).
- **Plein écran**, voyant du métronome, visites guidées et aide.
- **Morceaux** : 10 airs arrangés pour l'appli et 571 partitions pour clavier du projet Mutopia, chacune sous sa licence libre (voir [MUTOPIA.md](MUTOPIA.md)). Recherche par titre, compositeur, niveau, genre et époque, et liens vers d'autres sites. Un morceau ouvert une fois reste disponible hors ligne.
- **Leçons** : un parcours en trois paliers (leçons et morceaux alternés), 10 leçons de bases du piano et 13 de solfège, avec exercices (touches, lecture de notes, rythme, oreille), jouables à l'écran, au clavier MIDI ou au micro.
- **Version** : complète, mélodie et basse, ou mélodie seule pour tous les morceaux.
- **Mascotte** : de petits films (`mascotte/`) à l'accueil, dans les leçons, avec les résultats et pendant le jeu (belle série, erreurs répétées, longue pause) ; on peut les masquer dans Instrument.
- **Notation** : do ré mi, C D E, ou les deux, partout dans l'appli.
- **Mes morceaux** : import de n'importe quel fichier MIDI (gardé sur l'appareil).
- **Import** : choix du rôle de chaque piste, séparation automatique des deux mains, recalage des jeux sans métronome, version simplifiée, transposition, récupération des fichiers abîmés, correction des notes une par une.
- **Micro** : calibrage en une minute (bruit de la pièce, sensibilité, accord du piano, accords, retard).
- **Limites** : pas de doigtés dans les morceaux ; la durée de tenue des notes n'est pas évaluée.

`tests/smoke.py` joue un morceau avec un clavier MIDI simulé ; `tests/seance.py` vérifie l'échauffement, les mesures difficiles, le jeu libre et le moniteur micro. `tests/comptes_jeux.py` vérifie les comptes, l'export, la technique, les jeux, la voix et le plein écran. `tests/import_micro.py` vérifie l'import de fichiers amateurs, la correction de notes et le calibrage avec un piano simulé. Ils tournent avant chaque publication de l'appli et la bloquent si un seul échoue.
