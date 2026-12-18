package dev.lrr.slackrayban

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.IBinder
import android.util.Log

/**
 * Service de premier plan « micro », actif seulement le temps d'une réponse
 * (une vingtaine de secondes au plus). Android l'exige pour utiliser le micro
 * quand l'appli n'est pas à l'écran.
 */
class ReplyService : Service() {

    companion object {
        private const val CHANNEL = "reply"
        private const val EXTRA_CONVERSATION = "conversation"
        @Volatile private var running = false

        fun start(ctx: Context, conversation: String) {
            if (running) return
            val i = Intent(ctx, ReplyService::class.java).putExtra(EXTRA_CONVERSATION, conversation)
            try {
                ctx.startForegroundService(i)
            } catch (e: Exception) {
                // Android 12+ peut refuser un démarrage depuis l'arrière-plan
                Prefs(ctx).log("Réponse impossible : Android a bloqué le micro (${e.javaClass.simpleName})")
                Log.w("SlackRayBan", "startForegroundService refusé", e)
            }
        }
    }

    private var session: VoiceReply? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        val conversation = intent?.getStringExtra(EXTRA_CONVERSATION)
        val target = conversation?.let { ReplyTargets.get(it) }
        startForeground(1, buildNotification(), ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE)
        if (target == null || running) { stopSelf(); return START_NOT_STICKY }

        running = true
        session = VoiceReply(this, target) {
            running = false
            session = null
            stopForeground(STOP_FOREGROUND_REMOVE)
            stopSelf()
        }.also { it.begin() }
        return START_NOT_STICKY
    }

    override fun onDestroy() {
        session?.abort()
        running = false
        super.onDestroy()
    }

    override fun onBind(intent: Intent?): IBinder? = null

    private fun buildNotification(): Notification {
        val nm = getSystemService(NotificationManager::class.java)
        if (nm.getNotificationChannel(CHANNEL) == null)
            nm.createNotificationChannel(NotificationChannel(CHANNEL, "Réponse vocale", NotificationManager.IMPORTANCE_LOW))
        return Notification.Builder(this, CHANNEL)
            .setSmallIcon(android.R.drawable.ic_btn_speak_now)
            .setContentTitle("Slack Ray-Ban écoute")
            .setContentText("Dis « réponds : … » pour répondre")
            .setOngoing(true)
            .build()
    }
}
