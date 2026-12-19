package dev.lre.slackrayban

import android.content.Context
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/** Réglages simples, modifiables depuis l'écran principal. */
class Prefs(ctx: Context) {
    private val sp = ctx.applicationContext.getSharedPreferences("slack_rayban", Context.MODE_PRIVATE)

    init { migrate() }

    var enabled: Boolean
        get() = sp.getBoolean("enabled", true)
        set(v) = sp.edit().putBoolean("enabled", v).apply()

    /** Écoute « réponds… » après la lecture d'un DM, d'une mention ou d'une réponse dans un fil. */
    var replyEnabled: Boolean
        get() = sp.getBoolean("reply_enabled", true)
        set(v) = sp.edit().putBoolean("reply_enabled", v).apply()

    // ---------- catégories ----------

    private fun defaultFor(kind: Kind) = when (kind) {
        Kind.DM, Kind.MENTION, Kind.THREAD, Kind.REMINDER -> true
        Kind.REACTION, Kind.CHANNEL -> false
    }

    fun isKindEnabled(kind: Kind): Boolean = sp.getBoolean("kind_${kind.name}", defaultFor(kind))
    fun setKindEnabled(kind: Kind, on: Boolean) = sp.edit().putBoolean("kind_${kind.name}", on).apply()

    // ---------- canaux ----------

    /** Canaux vus dans les notifications (la liste se remplit toute seule). */
    val knownChannels: Set<String>
        get() = sp.getStringSet("known_channels", emptySet())!!.toSet()

    /** Canaux cochés : toujours lus. */
    var selectedChannels: Set<String>
        get() = sp.getStringSet("selected_channels", emptySet())!!.toSet()
        set(v) = sp.edit().putStringSet("selected_channels", v.toSet()).apply()

    fun rememberChannel(name: String) {
        val n = normalize(name) ?: return
        val known = knownChannels
        if (n !in known) sp.edit().putStringSet("known_channels", known + n).apply()
    }

    fun addChannel(name: String) {
        val n = normalize(name) ?: return
        rememberChannel(n)
        selectedChannels = selectedChannels + n
    }

    fun setChannelSelected(name: String, on: Boolean) {
        selectedChannels = if (on) selectedChannels + name else selectedChannels - name
    }

    private fun normalize(raw: String): String? =
        raw.trim().removePrefix("#").lowercase().ifBlank { null }

    // ---------- autres réglages ----------

    /** Noms qui comptent comme une mention, séparés par des virgules. */
    var mentionNames: String
        get() = sp.getString("mention_names", "") ?: ""
        set(v) = sp.edit().putString("mention_names", v).apply()

    /** Plage de silence au format "22-7" (vide = jamais). */
    var quietHours: String
        get() = sp.getString("quiet_hours", "") ?: ""
        set(v) = sp.edit().putString("quiet_hours", v).apply()

    /** Mots qui identifient tes lunettes dans le nom Bluetooth. */
    var glassesNames: String
        get() = sp.getString("glasses_names", "Ray-Ban,Meta,Wayfarer") ?: ""
        set(v) = sp.edit().putString("glasses_names", v).apply()

    fun list(raw: String): List<String> =
        raw.split(',').map { it.trim().removePrefix("#").removePrefix("@") }.filter { it.isNotEmpty() }

    /** Reprend les réglages de la 0.2 (« Tout lire », canaux prioritaires en texte). */
    private fun migrate() {
        if (sp.getBoolean("migrated_03", false)) return
        val e = sp.edit()
        if (sp.contains("read_all")) e.putBoolean("kind_${Kind.CHANNEL.name}", sp.getBoolean("read_all", false))
        val old = list(sp.getString("priority_channels", "") ?: "").map { it.lowercase() }.toSet()
        if (old.isNotEmpty()) {
            e.putStringSet("selected_channels", old)
            e.putStringSet("known_channels", old)
        }
        e.putBoolean("migrated_03", true).apply()
    }

    /** Petit journal visible dans l'appli, pour régler les filtres sans logcat. */
    fun log(line: String) {
        val stamp = SimpleDateFormat("HH:mm", Locale.FRANCE).format(Date())
        val lines = (listOf("$stamp  $line") + journal()).take(15)
        sp.edit().putString("journal", lines.joinToString("\n")).apply()
    }

    fun journal(): List<String> =
        (sp.getString("journal", "") ?: "").split('\n').filter { it.isNotBlank() }
}
