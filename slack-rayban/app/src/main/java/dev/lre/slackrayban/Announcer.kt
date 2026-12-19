package dev.lre.slackrayban

import android.content.Context
import android.os.Handler
import android.os.Looper

/**
 * File d'attente : on attend un court instant (Slack poste souvent plusieurs notifs
 * d'affilée pour un même message), puis on lit un résumé par conversation.
 * Fenêtre glissante de 500 ms, plafonnée à 1,2 s après le premier message :
 * un message isolé est lu quasi immédiatement, une rafale reste regroupée.
 */
object Announcer {
    private const val QUIET_MS = 500L
    private const val MAX_WAIT_MS = 1_200L
    private const val MAX_CHARS = 220
    private const val MAX_CONVERSATIONS = 3

    private val handler = Handler(Looper.getMainLooper())
    private val pending = LinkedHashMap<String, MutableList<SlackMessage>>()
    private var appCtx: Context? = null
    private val flushTask = Runnable { flush() }
    private var firstArrival = 0L

    fun enqueue(ctx: Context, m: SlackMessage) {
        handler.post {
            appCtx = ctx.applicationContext
            val now = android.os.SystemClock.uptimeMillis()
            if (pending.isEmpty()) firstArrival = now
            pending.getOrPut(m.conversation) { mutableListOf() }.add(m)
            handler.removeCallbacks(flushTask)
            val deadline = firstArrival + MAX_WAIT_MS
            handler.postAtTime(flushTask, minOf(now + QUIET_MS, deadline))
        }
    }

    private fun flush() {
        val ctx = appCtx ?: return
        if (pending.isEmpty()) return
        val groups = pending.values.toList()
        pending.clear()

        val spoken = groups.take(MAX_CONVERSATIONS)
        val phrases = spoken.map { describe(it) }.toMutableList()
        val others = groups.size - MAX_CONVERSATIONS
        if (others > 0) phrases += "Et $others autre${if (others > 1) "s" else ""} conversation${if (others > 1) "s" else ""}."

        // Réponse possible à la dernière conversation lue : DM, mention ou réponse dans un fil
        val last = spoken.last().last()
        val prefs = Prefs(ctx)
        val mode = prefs.effectiveReplyMode()
        val replyable = mode != Prefs.ReplyMode.OFF && last.kind in setOf(Kind.DM, Kind.MENTION, Kind.THREAD)
        val target = if (replyable) ReplyTargets.get(last.conversation) else null
        if (replyable && target == null)
            prefs.log("Pas de bouton « Répondre » dans cette notif : réponse vocale impossible")

        val afterReading: (() -> Unit)? = target?.let { t ->
            when (mode) {
                Prefs.ReplyMode.HANDS_FREE -> { { ReplyService.start(ctx, t.conversation, ReplyService.MODE_HANDS_FREE) } }
                Prefs.ReplyMode.TAP -> { { TapWindow.open(ctx, t.conversation) } }
                Prefs.ReplyMode.OFF -> null
            }
        }
        Speaker.speak(ctx, phrases.joinToString(" "), onDone = afterReading)
    }

    private fun describe(msgs: List<SlackMessage>): String {
        val last = msgs.last()
        val who = last.sender ?: "quelqu'un"
        val text = clean(last.text)
        return when {
            last.kind == Kind.REMINDER -> "Rappel Slack : $text"
            last.kind == Kind.REACTION ->
                if (msgs.size == 1) "Réaction : $text" else "${msgs.size} réactions. La dernière : $text"
            last.kind == Kind.THREAD && msgs.size == 1 -> "Réponse de $who dans un fil${last.channel?.let { " de ${spoken(it)}" } ?: ""} : $text"
            msgs.size == 1 && last.isDm -> "Message de $who : $text"
            msgs.size == 1 -> "$who dans ${spoken(last.channel)} : $text"
            last.isDm -> "${msgs.size} messages de $who. Le dernier : $text"
            else -> "${msgs.size} messages dans ${spoken(last.channel)}. Le dernier, de $who : $text"
        }
    }

    private fun spoken(channel: String?) = channel?.removePrefix("#")?.let { "le canal $it" } ?: "un canal"

    /** Liens, émojis et longueurs excessives ne passent pas bien à l'oral. */
    private fun clean(raw: String): String {
        var t = raw.replace(Regex("https?://\\S+"), "un lien")
            .replace(Regex("\\p{So}|\\p{Cs}"), "")
            .replace(Regex(":[a-z0-9_+\\-]+:"), "")
            .replace(Regex("\\s+"), " ")
            .trim()
        if (t.length > MAX_CHARS) t = t.take(MAX_CHARS).substringBeforeLast(' ') + "… la suite est sur ton téléphone."
        return t
    }
}
