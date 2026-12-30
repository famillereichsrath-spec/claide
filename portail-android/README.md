# Portail maison (Android)

Affiche en plein écran le portail installé par [`portail-vm/`](../portail-vm/) et connecte le VPN quand il est injoignable.
Aucune adresse n'est dans le code : elle se saisit au premier lancement et reste sur le téléphone.

## VPN
L'appli pilote l'appli **WireGuard officielle**, elle ne voit ni tes clés ni ta configuration.
1. WireGuard › menu ⋮ › Paramètres : active « Autoriser les applications de contrôle à distance ».
2. Portail › **Connecter le VPN** : accepte l'autorisation demandée la première fois.
3. Le nom du tunnel doit être identique à celui de WireGuard, majuscules comprises.

Android empêche WireGuard de démarrer un VPN depuis l'arrière-plan : l'appli l'affiche alors deux secondes, puis revient.
Pour éviter ce passage : Paramètres Android › Applications › WireGuard › Batterie › Aucune restriction.

Si le tunnel ne s'active pas, **Ouvrir WireGuard** permet de le faire à la main ; l'appli réessaie au retour.
Réglages accessibles par un appui long sur l'icône, ou depuis la page Réglages du portail.

## Mises à jour
Une fois par jour, l'appli regarde les Releases du dépôt et propose le téléchargement. Obtainium n'est pas nécessaire.

Pour publier : change `VERSION` sur `main`. GitHub compile, signe (mêmes secrets que `slack-rayban`) et crée la release `portail-android-vX.Y`.
Sur les autres branches, GitHub compile et fait le parcours d'essai sur un téléphone virtuel.
