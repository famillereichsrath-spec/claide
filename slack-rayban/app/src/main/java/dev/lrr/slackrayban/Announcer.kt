package dev.lrr.slackrayban

import android.content.Context
import android.os.Handler
import android.os.Looper

/**
 * File d'attente : on attend 2,5 s après le dernier message reçu, puis on lit
 * un résumé par conversation plutôt que chaque message mot à mot.
 */
object Announcer {
    private const val DEBOUNCE_MS = 2_500L
    private const val MAX_CHARS = 220
    private const val MAX_CONVERSATIONS = 3

    private val handler = Handler(Looper.getMainLooper())
    private val pending = LinkedHashMap<String, MutableList<SlackMessage>>()
    private var appCtx: Context? = null
    private val flushTask = Runnable { flush() }

    fun enqueue(ctx: Context, m: SlackMessage) {
        handler.post {
            appCtx = ctx.applicationContext
            pending.getOrPut(m.conversation) { mutableListOf() }.add(m)
            handler.removeCallbacks(flushTask)
            handler.postDelayed(flushTask, DEBOUNCE_MS)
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

        // Réponse possible à la dernière conversation lue, si c'est un DM ou une mention
        val last = spoken.last().last()
        val target = if (Prefs(ctx).replyEnabled && (last.isDm || last.mention))
            ReplyTargets.get(last.conversation) else null
        Speaker.speak(ctx, phrases.joinToString(" "),
            onDone = target?.let { t -> { ReplyService.start(ctx, t.conversation) } })
    }

    private fun describe(msgs: List<SlackMessage>): String {
        val last = msgs.last()
        val who = last.sender ?: "quelqu'un"
        val text = clean(last.text)
        return when {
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
