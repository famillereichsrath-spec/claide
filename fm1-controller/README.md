# Contrôleur FM-1

Contrôleur MIDI dans le navigateur pour le synthé de poche **M-VAVE FM-1**, en un seul fichier HTML.

Adresse : https://famillereichsrath-spec.github.io/claide/fm1-controller/ (Chrome ou Edge, sur Android ou ordinateur). Bouton « ⤓ Installer » pour l'avoir comme une appli, « ⟳ Mise à jour » pour chercher une nouvelle version.

- **Connexion** : USB (Web MIDI) ou Bluetooth (MIDI Bluetooth via Web Bluetooth ; sur le FM-1, appui long sur HOME). Pas sur iPhone, ni dans Firefox.
- **Jouer** : clavier 2 octaves (souris, doigt ou clavier d'ordinateur), pitch bend, molette de modulation, sustain, changement de preset.
- **Potentiomètres** : 8 CC assignables, qui suivent aussi les potentiomètres tournés sur le FM-1.
- **Séquenceur** : 4 motifs de 16 pas, enchaînables, choix de la gamme et de la tonique, vélocité et durée par pas, swing, horloge MIDI (Start / Stop, 24 tops par temps) pour caler l'arpégiateur du FM-1.
- **Enregistreur** : enregistre ce que joue le FM-1 et ce qui part de la page, exporte en fichier .mid ou le rouvre dans le lecteur.
- **Lecteur de fichiers MIDI** : choix des canaux, transposition, vitesse.
- **Éditeur de son (expérimental)** : les 6 opérateurs, l'enveloppe de hauteur, le LFO et l'algorithme, envoyés en SysEx au format DX7 ; bibliothèque « Mes sons », export et import de fichiers .syx (1 son ou banque de 32).
- **Firmwares** : liens d'installation, liste de vérification, carnet des firmwares essayés.

Les tests (`tests/smoke.py`) simulent un FM-1 en USB et en Bluetooth ; ils tournent avant chaque publication et la bloquent si un seul échoue.
