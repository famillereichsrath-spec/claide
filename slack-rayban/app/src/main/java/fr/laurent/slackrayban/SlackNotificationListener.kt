package fr.laurent.slackrayban

import android.app.Notification
import android.content.ComponentName
import android.service.notification.NotificationListenerService
import android.service.notification.StatusBarNotification
import android.util.Log

class SlackNotificationListener : NotificationListenerService() {

    companion object {
        const val SLACK_PACKAGE = "com.Slack"
        private const val DEDUP_MS = 60_000L
    }

    private val seen = LinkedHashMap<String, Long>()

    override fun onNotificationPosted(sbn: StatusBarNotification) {
        if (sbn.packageName != SLACK_PACKAGE) return
        val n = sbn.notification
        // Les notifications « résumé » de groupe répètent le contenu des autres
        if (n.flags and Notification.FLAG_GROUP_SUMMARY != 0) return

        val msg = SlackMessage.from(n) ?: return
        if (msg.fromMe) return  // ta propre réponse affichée dans la notif

        // Dédup : Slack reposte la même notif à chaque nouveau message du fil
        val key = "${msg.conversation}|${msg.sender}|${msg.text}"
        val now = System.currentTimeMillis()
        if (now - (seen[key] ?: 0L) < DEDUP_MS) return
        seen[key] = now
        while (seen.size > 200) seen.remove(seen.keys.first())

        val prefs = Prefs(this)
        val label = "${msg.channel ?: "DM"} · ${msg.sender ?: "?"}"
        val reason = Filters.reject(prefs, msg)
        if (reason != null) {
            prefs.log("Ignoré ($reason) : $label")
            Log.i("SlackRayBan", "Ignoré ($reason): $label / ${msg.text}")
            return
        }
        prefs.log("À lire : $label")
        Announcer.enqueue(this, msg)
        // V2 : chercher l'action « Répondre » (RemoteInput) dans n.actions
    }

    override fun onListenerDisconnected() {
        // Le système (ou l'optimisation batterie) a coupé le service : on redemande la connexion
        requestRebind(ComponentName(this, SlackNotificationListener::class.java))
    }
}
