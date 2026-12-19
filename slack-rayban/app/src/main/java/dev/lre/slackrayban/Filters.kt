package dev.lre.slackrayban

import java.util.Calendar

/** Catégories de notifications Slack, chacune activable dans les réglages. */
enum class Kind(val label: String) {
    DM("message direct"),
    MENTION("mention"),
    THREAD("réponse dans un fil"),
    REACTION("réaction"),
    REMINDER("rappel Slackbot"),
    CHANNEL("message de canal"),
}

object Filters {
    private val broadcast = listOf("@channel", "@here", "@everyone", "@canal", "@ici")

    // Heuristiques sur le texte des notifications Slack (anglais et français).
    // Le journal affiche la catégorie détectée : à ajuster si Slack formule autrement.
    private val reminder = Regex(
        "you asked me to remind you|reminder:|vous m'avez demandé de vous rappeler|^rappel",
        RegexOption.IGNORE_CASE)
    private val reaction = Regex(
        "\\breacted\\b|\\ba réagi\\b|\\bréagi à\\b|réaction à votre",
        RegexOption.IGNORE_CASE)
    private val thread = Regex(
        "\\bthread\\b|\\bfil\\b|replied to|a répondu",
        RegexOption.IGNORE_CASE)

    fun isMention(p: Prefs, m: SlackMessage): Boolean {
        val text = m.text.lowercase()
        return broadcast.any { it in text } || p.list(p.mentionNames).any { text.contains(it.lowercase()) }
    }

    /** Détermine la catégorie. L'ordre compte : un rappel ou une réaction peut arriver comme un DM. */
    fun classify(p: Prefs, m: SlackMessage): Kind {
        val haystack = "${m.title} ${m.text}"
        return when {
            m.sender.equals("Slackbot", ignoreCase = true) || reminder.containsMatchIn(haystack) -> Kind.REMINDER
            reaction.containsMatchIn(haystack) -> Kind.REACTION
            isMention(p, m) -> Kind.MENTION
            thread.containsMatchIn(m.title) -> Kind.THREAD
            m.isDm -> Kind.DM
            else -> Kind.CHANNEL
        }
    }

    /** null si le message doit être lu, sinon la raison du filtrage. */
    fun reject(p: Prefs, m: SlackMessage): String? {
        if (!p.enabled) return "appli en pause"
        if (inQuietHours(p.quietHours)) return "plage de silence"

        // Un canal coché est toujours lu, quelle que soit la catégorie
        val channel = m.channel?.removePrefix("#")?.lowercase()
        if (channel != null && channel in p.selectedChannels) return null

        return if (p.isKindEnabled(m.kind)) null else "${m.kind.label} désactivé"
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
