package dev.lre.slackrayban

import android.app.Notification
import androidx.core.app.NotificationCompat

/** Ce qu'on retient d'une notification Slack. */
data class SlackMessage(
    val sender: String?,      // auteur du dernier message, si connu
    val channel: String?,     // "#produit" pour un canal, null pour un DM
    val isDm: Boolean,
    val text: String,
    val fromMe: Boolean,      // ta propre réponse, reflétée dans la notif
    val title: String = "",   // titre brut (ex. « Thread in #produit »), pour classer
    val kind: Kind = Kind.CHANNEL, // renseigné par le listener
) {
    val mention: Boolean get() = kind == Kind.MENTION

    /** Clé de regroupement pour la file d'attente. */
    val conversation: String get() = when (kind) {
        Kind.REMINDER -> "Slackbot"
        Kind.REACTION -> "réactions"
        else -> channel ?: sender ?: "Slack"
    }

    companion object {
        private val channelRef = Regex("#([\\p{L}0-9_\\-.]+)")

        /** « Thread in #produit » ou « #produit » → « #produit ». */
        private fun channelIn(title: String?): String? =
            title?.let { channelRef.find(it)?.value }

        fun from(n: Notification): SlackMessage? {
            // Slack utilise MessagingStyle : on y trouve l'auteur, le canal et souvent le texte complet
            val style = NotificationCompat.MessagingStyle.extractMessagingStyleFromNotification(n)
            val last = style?.messages?.lastOrNull()
            if (style != null && last != null) {
                val text = last.text?.toString().orEmpty()
                if (text.isBlank()) return null
                val person = last.person
                val me = style.user.name?.toString()
                val fromMe = person == null || (me != null && person.name?.toString() == me)
                val isGroup = style.isGroupConversation
                val title = style.conversationTitle?.toString().orEmpty()
                return SlackMessage(
                    sender = person?.name?.toString(),
                    channel = if (isGroup) channelIn(title) ?: title.ifBlank { null }?.let { "#$it" } else null,
                    isDm = !isGroup,
                    text = text,
                    fromMe = fromMe,
                    title = title,
                )
            }

            // Repli : notification classique titre + texte (rappels, réactions…)
            val extras = n.extras
            val title = extras.getCharSequence(Notification.EXTRA_TITLE)?.toString().orEmpty()
            val text = (extras.getCharSequence(Notification.EXTRA_BIG_TEXT)
                ?: extras.getCharSequence(Notification.EXTRA_TEXT))?.toString().orEmpty()
            if (text.isBlank()) return null
            val channel = channelIn(title)
            val isGroup = extras.getBoolean(Notification.EXTRA_IS_GROUP_CONVERSATION, false) || channel != null
            return SlackMessage(
                sender = if (isGroup) null else title.ifBlank { null },
                channel = channel,
                isDm = !isGroup,
                text = text,
                fromMe = false,
                title = title,
            )
        }
    }
}
