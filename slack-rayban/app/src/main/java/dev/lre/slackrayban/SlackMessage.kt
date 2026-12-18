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
    val mention: Boolean = false, // renseigné par le listener
) {
    /** Clé de regroupement pour la file d'attente. */
    val conversation: String get() = channel ?: sender ?: "Slack"

    companion object {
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
                val title = style.conversationTitle?.toString()
                return SlackMessage(
                    sender = person?.name?.toString(),
                    channel = if (isGroup) title?.let { if (it.startsWith("#")) it else "#$it" } else null,
                    isDm = !isGroup,
                    text = text,
                    fromMe = fromMe,
                )
            }

            // Repli : notification classique titre + texte
            val extras = n.extras
            val title = extras.getCharSequence(Notification.EXTRA_TITLE)?.toString().orEmpty()
            val text = (extras.getCharSequence(Notification.EXTRA_BIG_TEXT)
                ?: extras.getCharSequence(Notification.EXTRA_TEXT))?.toString().orEmpty()
            if (text.isBlank()) return null
            val isGroup = extras.getBoolean(Notification.EXTRA_IS_GROUP_CONVERSATION, false) ||
                title.startsWith("#")
            return SlackMessage(
                sender = if (isGroup) null else title.ifBlank { null },
                channel = if (isGroup) title.substringBefore(' ').ifBlank { null } else null,
                isDm = !isGroup,
                text = text,
                fromMe = false,
            )
        }
    }
}
