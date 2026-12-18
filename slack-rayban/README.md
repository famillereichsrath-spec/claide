# Slack → Ray-Ban (V1 : sans DAT, sans API Slack, 100 % local)

Lit tes notifications Slack dans tes lunettes, en synthèse vocale française.

## Ce que fait la V1
- Écoute les notifications de `com.Slack` (NotificationListenerService).
- Lit auteur, canal et texte au format MessagingStyle de Slack (texte plus complet que le titre seul).
- Ignore tes propres réponses, les notifications « résumé » de groupe et les doublons (60 s).
- **Filtres** : DM, mentions (ton prénom, @channel, @here) et canaux prioritaires seulement.
  Une case « Tout lire » existe, mais fais attention avec les canaux actifs. Plage de silence au format `22-7`.
- **File d'attente** : attend 2,5 s puis lit un résumé, par exemple « 3 messages dans le canal produit. Le dernier, de Paul : … ».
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
- Statut « Slack introuvable dans ce profil » : Slack est sans doute dans ton profil pro.
  Dans ce cas, l'appli doit être installée dans ce même profil, si ta boîte le permet.
- Rien dans le journal : vérifie l'accès aux notifications et l'optimisation batterie.
  Sur Xiaomi, Oppo ou Samsung, il faut aussi autoriser le démarrage auto ou l'activité en arrière-plan.
- Le journal indique « Ignoré (canal sans mention) » alors que tu étais mentionné : Slack écrit peut-être ton nom autrement dans la notif.
  Ajoute la variante dans le champ prénom, séparée par une virgule.

## Prochaines étapes
- V1.1 : réponse dictée via l'action « Répondre » (RemoteInput), avec relecture avant envoi.
- V2 : DAT Meta (`mwdat-core`) pour savoir si les lunettes sont portées et pour l'invocation vocale.
  Sessions courtes, car le DAT peut perturber l'A2DP.
