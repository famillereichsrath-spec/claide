package dev.lre.slackrayban

import android.app.Notification
import android.app.RemoteInput

/** Action « Répondre » de Slack (avec son RemoteInput), par conversation. */
object ReplyTargets {
    data class Target(
        val conversation: String,
        val label: String,           // « Paul » ou « le canal produit », pour la relecture
        val action: Notification.Action,
        val input: RemoteInput,
    )

    private val targets = HashMap<String, Target>()

    @Synchronized
    fun update(m: SlackMessage, n: Notification) {
        val action = n.actions?.firstOrNull { a ->
            a.remoteInputs?.any { it.allowFreeFormInput } == true
        } ?: return
        val input = action.remoteInputs.first { it.allowFreeFormInput }
        val label = if (m.isDm) (m.sender ?: "ton contact")
                    else m.channel?.removePrefix("#")?.let { "le canal $it" } ?: "ce canal"
        targets[m.conversation] = Target(m.conversation, label, action, input)
    }

    @Synchronized
    fun get(conversation: String): Target? = targets[conversation]

    /** Notification effacée (lue ailleurs, par exemple) : son action n'est plus valable. */
    @Synchronized
    fun removeFor(n: Notification) {
        val intents = n.actions?.map { it.actionIntent }.orEmpty()
        targets.values.removeAll { it.action.actionIntent in intents }
    }
}
