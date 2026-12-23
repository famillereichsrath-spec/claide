# DJ mixer

Table de mixage DJ dans le navigateur, en un seul fichier (`index.html`) : deux platines avec vinyles « scratchables », pitch et key lock, EQ, filtre, effets, sampler, beatbox synchronisée, synthé Keys, micro, automix, séparation de stems, MIDI et streaming depuis un serveur de musique.

En ligne (GitHub Pages, publié automatiquement à chaque modification de `dj-mixer/` sur `main`) :
https://famillereichsrath-spec.github.io/claide/dj-mixer/

- **Appli installée** (Chrome › Installer l'appli) : le bouton ⟳ Update propose la nouvelle version dès qu'elle est publiée.
- **Fichier téléchargé** : depuis l'appli en ligne, ou
  https://github.com/famillereichsrath-spec/claide/raw/main/dj-mixer/index.html. Le fichier vérifie au démarrage s'il existe
  une version plus récente et la télécharge en un clic (⟳ Update).
- La version (date de publication) est écrite automatiquement dans `index.html` et `sw.js` par le workflow `dj-mixer-pages`.

`netlify.toml` sert si le dossier est aussi relié à Netlify.

## Tests automatiques

`dj-mixer/tests/perf.py` (test de performance, à chaque publication) joue un set chargé avec les deux moteurs son (thread audio, puis moteur de compatibilité avec son tampon 4096 par défaut) : 3 changements de morceau pendant la lecture, écho + reverb, 3 effets ensemble + filtres, balayages de filtre, arpégiateur Keys, séquenceur, beatbox, transitions Filter + echo / Brake / Loop roll, puis Panic. Limites strictes, un seul dépassement bloque la publication : 0 erreur JavaScript, 0 blocage ≥ 200 ms, délai < 150 ms, CPU < 60 %, 0 coupure audio (moteur de compatibilité), ≥ 15 images/s, mémoire + 200 Mo max. Le détail s'affiche dans le résumé de l'action GitHub.


`dj-mixer/tests/smoke.py` vérifie 18 points (chargement, BPM, premier temps, couleurs de forme d'onde, contrôleur SMC-Mixer, lecture, boucle IN/OUT + Snap, grille, split cue, visualisation, bibliothèque, sauvegarde aller-retour, fondu écran éteint, aucune erreur JavaScript). GitHub les lance avant chaque publication : si un test échoue, la nouvelle version n'est pas publiée et l'ancienne reste en ligne. À la main : servir le dossier puis `python3 dj-mixer/tests/smoke.py http://localhost:8765/dj-mixer/`.

## Versions
- **3.22** : **journal plus complet, gardé sur l'appareil** (300 dernières entrées, même après un redémarrage ; indique si Android avait fermé l'appli) : chaque changement de tempo, de coup de vitesse, de tonalité ou de key lock de chaque platine, avec ce qui a été touché juste avant et le dernier message MIDI ; les changements de zoom d'écran, les passages en arrière-plan et les retours, les rotations.
- **3.21** : **fader de pitch** : un simple toucher ne change plus le tempo (avant, toucher la glissière la faisait sauter à cet endroit, d'où des changements de vitesse « sans raison ») ; il faut le faire glisser, et il bouge de la distance du doigt, d'où qu'on l'attrape. Chaque déplacement est noté dans le journal. **contrôle de vitesse** : l'appli compare la vitesse réellement jouée par le thread audio à la vitesse réglée de chaque platine ; si elles diffèrent plus de 0,6 s (hors scratch, brake, reverse, démarrage), elle renvoie tous les réglages de la platine au thread audio et l'écrit dans le journal. Les réglages sont aussi renvoyés à chaque retour dans l'appli (le tempo qui changeait au retour dans l'appli se corrigeait seulement en changeant de platine).
- **3.20** : zoom (3.18) et couleurs selon le son (3.16) **désactivés par défaut** pour chercher l'origine des pertes de tempo ; le code est gardé. Setup › Advanced › « Experimental: zoom and sound colours » les rallume (l'appli se recharge). Le reste de la 3.19 est inchangé.
- **3.19** : **correction des accélérations inexpliquées** : avec Sync verrouillé, le petit coup de vitesse qui recale les temps lisait les positions des deux platines à des instants différents ; quand l'écran était occupé (analyse des couleurs, redessin), il croyait les temps décalés et accélérait la platine jusqu'à ±3 %. Les deux positions sont maintenant lues au même instant, filtrées (médiane de 5 mesures) et la correction est plus douce (±2 % max, seulement au-delà de 1,5 % de temps). Le journal note quand Sync pousse la vitesse plus d'une seconde. **Horloge MIDI vers le FM-1 plus solide** : les tops sont préparés 0,25 s à l'avance (au lieu de 0,12 s) et un saut doit durer 3 mesures avant d'être suivi : un écran bloqué jusqu'à 0,25 s ne décale plus l'horloge (le test bloque volontairement l'écran 150 ms). Le Start part seulement quand la platine est à pleine vitesse et que l'heure audio/MIDI du navigateur est stable (avant, si le premier temps tombait juste au début du morceau, l'horloge partait pendant la mise en route du plateau et faisait un saut). Boutons **− / +** sur la forme d'onde des platines pour zoomer. Nouveau point du test de performance : Sync reste stable sous charge.
- **3.18** : **zoom sur la forme d'onde des platines**, en version légère : pincer pour zoomer (jusqu'à 4 s à l'écran, lignes de temps et de mesures) ; zoomé, glisser un doigt déplace la vue sans toucher la musique, toucher = sauter à cet endroit, double-toucher = morceau entier. La vue suit la musique en sautant d'une page quand la tête de lecture arrive au bord droit (3 s après le dernier déplacement), sans redessin entre deux pages. Pas de zoom : comportement inchangé. L'analyse des couleurs démarre 1,5 s après le chargement d'un morceau, par petites tranches.
- **3.17.1** : retour arrière sur la forme d'onde zoomée des platines (3.17), jugée instable ; l'appli est revenue au fonctionnement de la 3.16.
- **3.16** : **formes d'onde colorées selon le son** (basses rouge, médiums vert, aigus bleu ; sur les platines et le bandeau du haut ; à venir vif, déjà joué atténué ; réglage dans Setup › Display). **Alerte de fin de morceau** : les 30 dernières secondes, la forme d'onde et le temps restant clignotent en rouge (plus vite sous 10 s ; pas en boucle ni en Repeat ; réglage dans Setup › Display). **Potards sans fin** (encodeurs) : détectés automatiquement pendant Learn (↻ dans la liste), chaque cran bouge la commande d'un pas, plus vite si on tourne vite. **Disposition SMC-Mixer** prête à l'emploi (Setup › MIDI controller › Load SMC-Mixer layout, avec Undo et le tableau de chaque commande), mode DAW du M-VAVE SMC-Mixer. Correction : les commandes ajoutées plus tard (Panic, Record, A+B, Normalize, synchro des flèches…) peuvent maintenant être reliées à un contrôleur MIDI.
- **3.15** : ⇄ / ◀ / ▶ : **synchro de tempo au choix** — appui long (~1 s) sur une des trois flèches pour l'activer ou la couper (♩ sur les flèches = activée, réglage par défaut comme avant). Le morceau entrant démarre toujours sur le temps suivant ; synchro coupée, il garde son tempo. L'Automix suit toujours son propre réglage Tempo match.
- **3.14** : Automix › **Tempo match** (jusqu'à 2 / 4 / 6 / 8 % ou Never, 4 % par défaut, avant 8 % fixe) : au-delà, le morceau suivant garde son tempo, entre sur le 1 d'une mesure du morceau en cours (compté depuis son premier temps), et la transition choisie est raccourcie à 4 temps (Bass swap et Stems deviennent Echo out).
- **3.13.1** : tampon audio 4096 par défaut partout (ordinateurs compris) : le test de performance trouvait quelques coupures avec 2048 sur un set chargé, moteur de compatibilité. Ne concerne que ce moteur (le thread audio n'utilise pas ce réglage) ; un choix déjà fait dans Setup est conservé.
- **3.13** : **⚠ Panic** (mixer, et Setup › Advanced) : un appui coupe effets, filtres, EQ et kills, boucle, reverse, brake, arp, latch, séquenceur et beatbox, la musique continue (Gain conservé) ; second appui en moins de 2 s : tout s'arrête (platines et Automix). **Moniteur de ressources** (Setup › Advanced › Monitor & log › Show the resource monitor) : bandeau CPU, délai, coupures audio, mémoire, images/s (vert / jaune / rouge). **Journal** des erreurs et comportements inhabituels (blocages, coupures audio, son suspendu, changement de moteur, mémoire, Panic) avec ⬇ Export log en fichier texte. **Test de performance** à chaque publication (voir ci-dessus).
- **3.12** : **premier temps** (« 1st beat ») : l'appli repère où le rythme démarre (le kick, après l'intro) ; trait cyan sur la forme d'onde. Grid › ⏮ 1st beat y saute et y met le CUE ; Start here corrige si la détection se trompe (enregistré par morceau, Reset l'efface). Automix › Skip intros (coché par défaut) démarre chaque morceau sur son premier temps, et compte les phrases à partir de là. **Transitions Automix** : menu Transition propre à l'Automix (indépendant du ⇄ du mixer ; la case Bass swap devient un choix) avec 4 nouveaux styles — Brake drop, Reverb wash, Loop roll, Filter + echo (aussi dans le mixer) — et 🎲 Random (jamais deux fois le même, styles rapides si les tempos sont éloignés, Stems seulement si les deux platines sont séparées).
- **3.11.1** : ⋯ › Exit quitte directement (le menu sert déjà de confirmation ; avant, il fallait rouvrir le menu et retaper Exit en 3 s).
- **3.11** : 5 onglets au lieu de 13 — Decks (A, Mixer, B ; en paysage A⫼B / All), Music (Load, Library), Studio (Beats, Keys, Mic, Stems), Setup et ⋯ (plein écran, aide, masquer la barre, mise à jour, visite guidée, Exit). Un sélecteur en haut (portrait) ou dans la barre latérale (paysage) choisit l'écran ; chaque groupe retient le dernier écran utilisé.
- **3.10.4** : l'onglet Load remplit tout l'écran (tablettes comprises) ; la playlist utilise la place libre.
- **3.10.3** : le bouton « + From server / free music » de l'Automix s'ouvre même sans serveur Navidrome connecté : il montre alors la musique gratuite (Audius, Jamendo).
- **3.10.2** : en portrait, fader de pitch vertical à gauche du vinyle, les autres boutons (%, ↺, st, 🔒, L/R) à droite ; en paysage, une seule colonne à gauche.
- **3.10.1** : en portrait, le pitch repasse au-dessus du vinyle sur 2 lignes (vinyle à pleine taille, vers la droite = plus rapide) ; en paysage il reste vertical à gauche du vinyle (vers le bas = plus rapide).
- **3.10** : pitch vertical à gauche du vinyle (portrait et paysage), sens « pro » : vers le bas = plus rapide (comme une Technics) ; % , ↺, tonalité + / −, verrou et L/R empilés dans la colonne ; les barres de niveau L/R de la platine ne sont plus que dans le mixer.
- **3.9.2** : zoom de boucle : poignées IN / OUT plus grandes (ligne plus épaisse, onglets plus grands en bas, petit onglet en haut) et zone de prise plus large.
- **3.9.1** : correctif : la ligne blanche de la platine B restait sur le loup (taille calculée avant l'affichage) ; elle est maintenant toujours sur le disque.
- **3.9** : **visite guidée** (7 étapes, ~30 s) : musique, lecture, scratch, mix, Automix, visualisation ; elle démarre seule au premier lancement d'un nouvel utilisateur, à revoir via Setup › Display › ▶ Guided tour.
- **3.8** : vinyles : le loup reste fixe (plus petit, au centre), seuls la ligne blanche et les reflets du disque tournent (plus fluide, loup toujours lisible).
- **3.7** : Setup en sections : 🔊 Audio (sorties et casque, Split, mode Bluetooth, moteur son), 🎨 Display (apparence, écran allumé, économiseur, boutons flottants), 🎵 Music (serveur, enregistrements, sauvegarde), ⚙ Advanced (installation, mise à jour, raccourcis clavier, MIDI), All.
- **3.6.2** : le mode expert (⋯) montre aussi « BPM fix » (Tap beat, ÷2, ×2) et l'éditeur de grille ; en repassant en simple, l'éditeur se ferme. Doublon supprimé : sur téléphone, un seul bouton Exit (barre du bas).
- **3.6.1** : la ligne beat jump (◀ 4 b ▶ Slip) passe aussi derrière ⋯ (mode expert).
- **3.6** : tests automatiques avant chaque publication (voir ci-dessus).
- **3.5** : **sauvegarde** (Setup › App › Backup) : ⬇ Export backup = un fichier avec réglages, cues, beat grids, crates et notes, Historique, playlists enregistrées et liste de la bibliothèque ; option « Include the tracks » (audio inclus, gros fichier) ; identifiants serveur et clés API exclus sauf si coché. ⬆ Import backup restaure tout (pistes déjà présentes ignorées, notes et crates réattribuées) puis redémarre.
- **3.4** : platine simplifiée : hot cues 1 2 3 4 + Clear sur une ligne, boucles 1 2 4 8 + Range sur une ligne, Beat / Arp / Seq derrière le bouton ⋯ (au bout de la ligne Scratch).
- **3.3.3** : lecture et Automix continuent écran éteint : le fondu enchaîné (⇄, ◀, ▶ et Automix) ne dépend plus de l'affichage ; réglage « Let the screen turn off after … without a touch » (Setup › App, 10 min par défaut) : l'écran peut s'éteindre, la musique continue.
- **3.3.2** : option « Show the visualisation as screensaver » (Setup › App) : décochée, l'économiseur affiche un écran noir (économie de batterie) ; vérification de « Keep the screen awake » (actif par défaut, redemandé à chaque toucher).
- **3.3.1** : visualisation plein écran qui remplit vraiment l'écran, en portrait comme en paysage (plus de rotation forcée) ; **économiseur d'écran** (Setup › App, 2 min par défaut) : pendant la lecture, sans toucher l'écran, la visualisation prend tout l'écran ; un tap revient à l'appli sans déclencher de bouton. L'écran reste allumé grâce à « Keep the screen awake ».
- **3.3** : onglet **Library** : recherche, tri, notes ★ 1-5, **crates** (tags perso, ex. Warm-up / Peak), marque **✓ played** (d'après l'Historique) et filtre « Hide played », **🎧 pré-écoute** 30 s dans le casque seulement (sortie casque ou Split), A / B, NEXT A / B, + Automix, suppression, + Add files.
- **3.2.1** : platines plus compactes : Clear cues en bouton vertical à côté des hot cues 1-4, Range à côté des boucles 1-8 (une ligne de moins). Barre NEXT : appuyer sur « Next » ouvre l'onglet Load ; appuyer sur le titre montre seulement la playlist.
- **3.2** : **split cue** pour le téléphone (Setup › Outputs & headphones › Headphones output = Split) : une seule sortie, casque d'un côté (pré-écoute 🎧) et enceintes de l'autre, en mono, avec un câble Y ; côté gauche ou droit au choix ; réglage gardé au redémarrage. L'enregistrement du mix reste en stéréo.
- **3.1** : **éditeur de beat grid** (bouton Grid à côté de Tap beat) : zoom sur les temps autour de la tête de lecture numérotés 1 2 3 4, ◀ 5 ms / 5 ms ▶, BPM − / + (maintenir pour répéter), Beat here, 1 here, ♪ Click pour vérifier à l'oreille, Reset ; la correction est gardée pour chaque morceau. Copie stable de la V3 (3.0.1) sur /dj-mixer/v3/.
- **3.0.1** : visualisation en plein écran : le téléphone passe en paysage automatiquement, et revient à la normale en sortant.
- **3.0** : **visualisation** sur la bande du haut : bouton **✦ Viz** pour remplacer les deux waveforms par une image qui suit la musique (sortie principale + chaque platine, couleurs selon le crossfader), **〰 Waves** pour revenir. Styles : **Fractal** façon Winamp/MilkDrop (traînées qui zooment et tourbillonnent, waveform lumineuse, fractale de Julia), **Tunnel** (un anneau par temps de chaque platine), **Flower**, **Spectrum**. Tap = plein écran. Les waveforms reviennent quelques secondes quand on touche un pitch ou qu'une transition démarre.
- **2.9.6** : téléphone en portrait : boutons rotatifs plus gros (égaliseur 76 px en 2 × 2 par platine avec 💀 dans le coin, Gain/Filter/Master/Phones 54 px, Beat/Mic/Smp/Keys 58 px).
- **2.9.5** : boucle manuelle : repères IN / OUT jaunes sur la waveform, **🔍 Zoom** sur la boucle avec poignées IN / OUT à glisser (tap ailleurs = aller à ce point), **♩ Snap** pour caler IN et OUT sur le temps le plus proche (boucle en nombre entier de temps, aussi pendant le glissement).
- **2.9.4** : boucle manuelle **Loop IN / OUT / Exit loop (Reloop)** sous le beat jump de chaque platine (aussi assignable en MIDI) ; vinyles sans sillons et dessinés en 480 px pour une rotation plus légère.
- **2.9.3** : vinyles dessinés en 640 px maximum (au lieu de la pleine définition de l'écran, ~1000 px) pour une rotation plus légère ; lissage du mouvement plus réactif (plus de retard au play/stop/scratch).
- **2.9.2** : animation plus fluide (vinyles, waveforms, tête de lecture) : position lissée entre deux blocs audio, surtout en mode Bluetooth ; la liste des appareils audio n'est plus relue toutes les 5 s.
- **2.9.1** : nouveau logo officiel All Intelligent (loup mi-naturel mi-circuits, sans texte) sur les deux vinyles.
- **2.9** : **mode Bluetooth** (Setup › App), proposé automatiquement quand le délai de sortie est long : tampon audio plus stable (après redémarrage), micro du téléphone au lieu de celui du casque (pas de passage en qualité « appel »), commandes vocales seulement en maintenant le bouton Voice, écran (vinyle, waveforms, tête de lecture), Cue, hot cues et Tap beat recalés sur ce qu'on entend ; délai réglable (Auto ou 0–500 ms).
- **2.8.1** : les loups des vinyles ne disparaissent plus : l'image est redessinée si Android l'efface (appli en arrière-plan, mémoire).
- **2.8** : bouton **⏩ 30 s** sur les waveforms comparées du haut : les deux platines sur les 30 prochaines secondes en défilement (tête de lecture à gauche, repères +10 s / +20 s, mesures, fin du morceau en rouge, tempo réel de chaque platine). **◀ Beats** revient à la vue par temps.
- **2.7.3** : la fenêtre Load défile entièrement (barre de titre fixe), en portrait comme en paysage ; boutons A / B aussi dans « Add tracks to Automix » ; en portrait, le titre du morceau a sa propre ligne.
- **2.7.2** : le bouton 🌐 Freesound du sampler est visible (à côté de Load sounds et Sample).
- **2.7.1** : cases Setup › App pour masquer les boutons flottants ? et Voice ; icônes renommées (icon-wolf-*.png) pour forcer Android et le navigateur à prendre le nouveau logo.
- **2.7** : musique et sons gratuits
  - Fenêtre Load : sources **🎧 Audius** (gratuit, sans clé) et **🆓 Jamendo** (Creative Commons, Client ID gratuit à coller une fois). Recherche, bouton *Popular*, boutons A / B / NEXT, ajout à l'Automix, rechargement depuis l'Historique.
  - **🌐 Freesound** pour le sampler (bouton à côté de Reset, choix du pad) et le beatbox (« Find on Freesound… » dans le menu de chaque ligne). Écoute avant chargement, filtres *sons courts* et *CC0 seulement*, raccourcis Kick / Snare / Clap…, bouton *Copy credits*. Clé API Freesound gratuite.
  - Tableau *Transition by tempo* : 2 cases par ligne en portrait, une seule ligne en paysage.
- **2.6.1** : icône de l'appli (écran d'accueil, onglet) avec le loup All Intelligent.
- **2.6** : fenêtre Load plus rapide
  - Boutons **A**, **B** et **NEXT** sur chaque morceau (plus besoin de choisir la platine avant d'ouvrir).
  - Filtres **Match** : BPM à ±6 % (demi et double tempo compris) et tonalité compatible (Camelot) par rapport à l'autre platine.
  - Badge **◆ cues** sur les morceaux qui ont des cue points enregistrés.
  - Barre de chargement sur la forme d'onde (téléchargement, décodage, mesure du BPM) avec **✕ Cancel**.
  - Onglet **🕘 History** : morceaux joués au moins 30 s, rechargeables, et tracklist à copier.
- **2.5** : chargement plus léger
  - Le moteur audio garde une copie 16 bits (qualité CD) du morceau au lieu de 32 bits : environ 60 Mo de moins pour deux morceaux de 6 min.
  - Option « Fast load » du serveur : MP3 320 kbit/s fourni par le serveur au lieu du fichier d'origine (environ 4× plus rapide pour un FLAC / WAV).
  - La restauration des platines réutilise le fichier choisi au lieu d'en faire une copie.
- **2.4.6** : en haut à droite, seulement le nom « ALL INTELLIGENT » (sans le loup, qui est sur les vinyles).
- **2.4.5** : vinyles « picture disc » : loup All Intelligent blanc sur A, loup violet sur B, sur tout le disque, avec un fin anneau vert / jaune.
- **2.4.4** : la bande du haut (formes d'onde, REC, logo) prend toute la largeur, comme les platines.
- **2.4.3** : le loup All Intelligent tourne au centre des vinyles, dans l'anneau vert (A) ou jaune (B), sans lettre.
- **2.4.2** : logo All Intelligent à droite de ● REC, en haut (intégré à la page, donc visible aussi dans le fichier téléchargé).
- **2.4.1** : formes d'onde des platines plus fines (plus de place pour les boutons), ● REC à droite des formes d'onde superposées, rangée beat jump / Slip sur toute la largeur.
- **2.4** : fonctions des grandes applis DJ
  - Cue et hot cues gardés par morceau : ils reviennent chaque fois que le morceau est rechargé.
  - Beat jump (◀ / ▶, de 1 à 32 temps, la boucle suit) et mode **Slip** (scratch, boucle, reverse et frein ne font pas perdre sa place).
  - Styles de transition pour ⇄ / ◀ / ▶ et l'Automix : Fade, Echo out, Bass swap, Stem hand-off (platines séparées en stems), Filter sweep.
  - Import d'une playlist Spotify (CSV d'exportify.net ou lignes « Artiste – Titre ») : les morceaux sont cherchés dans la bibliothèque et sur le serveur de musique, puis ajoutés à la playlist.
  - Formes d'onde des deux platines superposées sur la même échelle de temps (toucher pour zoomer : 4, 8 ou 16 temps).
- **2.3.1** : les boutons flottants **?** (aide) et **Voice** se déplacent librement (glisser), un appui marche comme avant, la position est gardée ; « Reset layout » ou Setup les remet dans leur coin.
- **2.3** : on ne quitte plus l'appli par erreur
  - Le geste « retour » d'Android est désactivé ; le bouton **⏻ Exit** (deux appuis) quitte l'appli.
  - Les morceaux des platines A et B (fichiers audio, position, cue, hot cues, boucle, pitch, tonalité) sont gardés sur l'appareil et reviennent quand l'appli est rouverte, même si Android l'a fermée en arrière-plan.
  - Commandes média (notification, écran verrouillé : lecture / pause) pour qu'Android laisse l'appli jouer en arrière-plan.
- **2.2.1** : appli installable (manifeste, icônes, `sw.js`), publication GitHub Pages, vérification des mises à jour dans le fichier téléchargé, encodeur MP3 `lame.min.js` (LGPL) fourni.
- **2.2** : corrections des platines après revue de code
  - Stems : plus de réservation d'environ 160 Mo sur le fil audio au démarrage de la séparation (risque de coupure).
  - Une boucle posée dans les derniers temps d'un morceau boucle au lieu d'arrêter la lecture.
  - Sync : les deux recalages différés ne touchent plus un morceau chargé entre-temps.
  - Un « morceau terminé » venu du morceau précédent est ignoré après un nouveau chargement (Automix).
  - BPM ÷2 / ×2 limité entre 40 et 300.
