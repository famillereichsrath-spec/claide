package dev.lre.slackrayban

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

        val parsed = SlackMessage.from(n) ?: return
        if (parsed.fromMe) return  // ta propre réponse affichée dans la notif
        val prefs = Prefs(this)
        val msg = parsed.copy(kind = Filters.classify(prefs, parsed))
        msg.channel?.let { prefs.rememberChannel(it) }  // alimente la liste à cocher

        // On garde toujours l'action « Répondre » la plus récente de la conversation :
        // l'ancienne devient invalide dès que Slack met la notification à jour
        ReplyTargets.update(msg, n)

        // Dédup : Slack reposte la même notif à chaque nouveau message du fil
        val key = "${msg.conversation}|${msg.sender}|${msg.text}"
        val now = System.currentTimeMillis()
        if (now - (seen[key] ?: 0L) < DEDUP_MS) return
        seen[key] = now
        while (seen.size > 200) seen.remove(seen.keys.first())

        val label = "${msg.kind.label} · ${msg.channel ?: msg.sender ?: "?"}"
        val reason = Filters.reject(prefs, msg)
        if (reason != null) {
            prefs.log("Ignoré ($reason) : $label")
            Log.i("SlackRayBan", "Ignoré ($reason): $label / ${msg.text}")
            return
        }
        prefs.log("À lire : $label")
        Announcer.enqueue(this, msg)
    }

    override fun onListenerConnected() {
        Speaker.warmUp(this)  // synthèse vocale prête avant le premier message
    }

    override fun onNotificationRemoved(sbn: StatusBarNotification) {
        if (sbn.packageName == SLACK_PACKAGE) ReplyTargets.removeFor(sbn.notification)
    }

    override fun onListenerDisconnected() {
        // Le système (ou l'optimisation batterie) a coupé le service : on redemande la connexion
        requestRebind(ComponentName(this, SlackNotificationListener::class.java))
    }
}
