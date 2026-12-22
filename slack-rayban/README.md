# Slack → Ray-Ban (V1 : sans DAT, sans API Slack, 100 % local)

Lit tes notifications Slack dans tes lunettes, en synthèse vocale française.

## Ce que fait la V1
- Écoute les notifications de `com.Slack` (NotificationListenerService).
- Lit auteur, canal et texte au format MessagingStyle de Slack (texte plus complet que le titre seul).
- Ignore tes propres réponses, les notifications « résumé » de groupe et les doublons (60 s).
- **Quoi lire**, chaque catégorie se coche dans l'appli : messages directs, mentions (ton prénom, @channel, @here),
  réponses dans tes fils, réactions, rappels Slackbot, et tous les messages des canaux (décoché par défaut).
  Le journal indique la catégorie détectée pour chaque notification.
- **Canaux toujours lus** : liste à cocher qui se remplit avec les canaux vus dans tes notifications,
  plus un champ pour en ajouter à la main. Un canal coché est lu même sans mention.
- Plage de silence au format `22-7`.
- **File d'attente** : lit un message isolé en ~0,5 s ; une rafale est regroupée (1,2 s max) en un résumé, par exemple « 3 messages dans le canal produit. Le dernier, de Paul : … ».
  Au plus 3 conversations, puis « Et 2 autres conversations ».
- Nettoyage pour l'oral : les liens deviennent « un lien », les émojis sont retirés, les messages longs sont coupés.
- Sortie en A2DP (usage média) avec baisse temporaire de la musique.
  **Silence total** si les lunettes ne sont pas connectées.
- Journal des 15 derniers événements dans l'appli, pour voir ce qui a été lu ou ignoré et pourquoi.

## Lancer
1. Ouvre le dossier dans Android Studio et laisse Gradle synchroniser (accepte s'il propose de mettre à jour une version).
2. Installe sur le téléphone (Android 12 minimum) et accepte la permission Bluetooth.
3. Dans l'appli, suis les boutons 1, 2 et 3.
4. Réglages : saisis ton prénom ou pseudo Slack (pour les mentions), puis **Enregistrer**.
5. Bouton « Voir les appareils audio » avec les lunettes connectées : si elles ne sont pas reconnues, copie le nom affiché dans « Nom Bluetooth des lunettes ».
6. Envoie-toi un DM Slack de test depuis un autre compte.

## Si rien ne se passe
- Le statut affiche « ⚠️ Écoute coupée » ou une « Dernière notif Slack reçue » trop ancienne :
  Android (souvent HyperOS / Xiaomi) a coupé l'écoute. L'appli la relance à chaque ouverture.
  Si ça persiste : bouton 1, désactive puis réactive Slack Ray-Ban, active le démarrage automatique
  et verrouille l'appli dans les applis récentes.
- Statut « Slack introuvable dans ce profil » : Slack est sans doute dans ton profil pro.
  Dans ce cas, l'appli doit être installée dans ce même profil, si ta boîte le permet.
- Rien dans le journal : vérifie l'accès aux notifications et l'optimisation batterie.
  Sur Xiaomi, Oppo ou Samsung, il faut aussi autoriser le démarrage auto ou l'activité en arrière-plan.
- Le journal indique « Ignoré (canal sans mention) » alors que tu étais mentionné : Slack écrit peut-être ton nom autrement dans la notif.
  Ajoute la variante dans le champ prénom, séparée par une virgule.

## Réponse dictée
Trois modes, à choisir en haut de l'appli :
- **Désactivée** : l'appli lit seulement.
- **Tap sur la branche** (par défaut) : après la lecture d'un DM, d'une mention ou d'une réponse dans un fil,
  tu as 8 s pour taper sur la branche des lunettes. L'appli demande « Que veux-tu répondre ? » et tu dictes.
  Passé ce délai, le tap redevient lecture/pause de la musique.
- **Mains libres** : pendant la durée choisie (en minutes, vide = tout le temps), l'appli écoute 5 s après chaque lecture.
  Dis « **réponds : j'arrive dans cinq minutes** ». À la fin de la durée, l'appli repasse en mode tap.

**Relecture** (activée par défaut) : l'appli relit le message et attend « oui » / « envoie » / « vas-y ».
« non », le silence ou une réponse floue annulent. Sans relecture, le message part tout de suite après la dictée.

**Dictée hors ligne** : la reconnaissance vocale se fait sur le téléphone, donc ta voix n'est envoyée à aucun serveur.
Si le téléphone ne le permet pas, la dictée est refusée, sauf si tu coches « autoriser la dictée en ligne (Google) ».
La première fois, Android peut avoir à télécharger le pack de langue française hors ligne : réessaie quelques minutes plus tard.

L'envoi passe par l'action « Répondre » de la notification Slack : pas de token, pas d'API.
Pendant le dialogue, le son bascule en Bluetooth « casque », donc la musique coupe quelques secondes.

Points à vérifier au premier test (tout est noté dans le journal) :
- Le journal indique « Tape sur la branche… » mais jamais « Tap détecté » : une autre appli (musique)
  capte encore le tap. Pendant les 8 s, l'appli joue un son inaudible pour devenir prioritaire,
  mais ce n'est pas garanti sur tous les téléphones. Le mode mains libres évite ce cas.
- Musique pendant la dictée : elle est mise en pause, puis relancée automatiquement à la fin.
- « Android a bloqué le micro » : Android a refusé de lancer le micro en arrière-plan.
  Ça dépend de la version et du constructeur. Dis-moi ce qu'affiche le journal.
- « Micro des lunettes introuvable » : l'appli utilise le micro du téléphone.
- « action expirée » : Slack a remplacé la notification entre la lecture et ton « oui ».
- « Pas de bouton Répondre » : cette notification Slack ne permet pas de répondre (c'est le cas des rappels Slackbot).
  Fais le test avec un vrai message direct.

## Mises à jour (GitHub Actions + Obtainium)
Chaque changement du fichier `slack-rayban/VERSION` sur `main` compile un APK signé et le publie dans les Releases du dépôt, avec le tag `slack-rayban-vX.Y`.

**Une seule fois :**
1. Crée une clé de signature sur ton PC et **garde-la précieusement** : sans elle, plus de mise à jour possible.
   ```
   keytool -genkeypair -v -keystore slack-rayban.jks -alias slackrayban -keyalg RSA -keysize 2048 -validity 10000
   base64 -w0 slack-rayban.jks > keystore.txt     # macOS : base64 -i slack-rayban.jks > keystore.txt
   ```
2. GitHub › dépôt › Settings › Secrets and variables › Actions, puis ajoute 4 secrets :
   `KEYSTORE_BASE64` (contenu de keystore.txt), `KEYSTORE_PASSWORD`, `KEY_ALIAS` (`slackrayban`), `KEY_PASSWORD`.
3. Installe **Obtainium** sur le téléphone, puis Add App avec l'URL du dépôt.
   Mets le filtre APK sur `slack-rayban`, car le dépôt contiendra d'autres projets.
4. Désinstalle la version installée depuis Android Studio : elle n'a pas la même signature.
   Installe ensuite celle d'Obtainium.

**Pour publier une version :** change le numéro dans `slack-rayban/VERSION` (par exemple `0.3`), même depuis l'éditeur web de GitHub. Ou bien Actions › slack-rayban release › Run workflow pour recompiler la version actuelle.
Le bouton « Chercher une mise à jour » de l'appli ouvre Obtainium.

## Prochaines étapes
- V2 : DAT Meta (`mwdat-core`) pour savoir si les lunettes sont portées et pour l'invocation vocale.
  Sessions courtes, car le DAT peut perturber l'A2DP.
