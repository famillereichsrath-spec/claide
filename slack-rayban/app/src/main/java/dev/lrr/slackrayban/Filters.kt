package dev.lrr.slackrayban

import java.util.Calendar

object Filters {
    private val broadcast = listOf("@channel", "@here", "@everyone", "@canal", "@ici")

    /** Renvoie null si le message doit être lu, sinon la raison du filtrage. */
    fun reject(p: Prefs, m: SlackMessage): String? {
        if (!p.enabled) return "appli en pause"
        if (inQuietHours(p.quietHours)) return "plage de silence"
        if (m.isDm || p.readAll) return null

        val channel = m.channel?.removePrefix("#")?.lowercase()
        if (channel != null && p.list(p.priorityChannels).any { it.lowercase() == channel }) return null

        if (isMention(p, m)) return null

        return "canal sans mention"
    }

    /** Message qui te vise : @toi, @channel, @here… */
    fun isMention(p: Prefs, m: SlackMessage): Boolean {
        val text = m.text.lowercase()
        return broadcast.any { it in text } || p.list(p.mentionNames).any { text.contains(it.lowercase()) }
    }

    /** "22-7" = de 22 h à 7 h. Gère le passage de minuit. */
    private fun inQuietHours(raw: String): Boolean {
        val parts = raw.split('-').mapNotNull { it.trim().toIntOrNull() }
        if (parts.size != 2) return false
        val (start, end) = parts
        val h = Calendar.getInstance().get(Calendar.HOUR_OF_DAY)
        return if (start <= end) h in start until end else h >= start || h < end
    }
}
