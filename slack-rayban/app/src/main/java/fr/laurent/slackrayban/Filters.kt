package fr.laurent.slackrayban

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

        val text = m.text.lowercase()
        if (broadcast.any { it in text }) return null
        if (p.list(p.mentionNames).any { text.contains(it.lowercase()) }) return null

        return "canal sans mention"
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
