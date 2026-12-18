package dev.lrr.slackrayban

import android.content.Context
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/** Réglages simples, modifiables depuis l'écran principal. */
class Prefs(ctx: Context) {
    private val sp = ctx.applicationContext.getSharedPreferences("slack_rayban", Context.MODE_PRIVATE)

    var enabled: Boolean
        get() = sp.getBoolean("enabled", true)
        set(v) = sp.edit().putBoolean("enabled", v).apply()

    /** false = DM + mentions + canaux prioritaires seulement (recommandé). */
    var readAll: Boolean
        get() = sp.getBoolean("read_all", false)
        set(v) = sp.edit().putBoolean("read_all", v).apply()

    /** Écoute « réponds… » après la lecture d'un DM ou d'une mention. */
    var replyEnabled: Boolean
        get() = sp.getBoolean("reply_enabled", true)
        set(v) = sp.edit().putBoolean("reply_enabled", v).apply()

    /** Noms qui comptent comme une mention, séparés par des virgules. */
    var mentionNames: String
        get() = sp.getString("mention_names", "") ?: ""
        set(v) = sp.edit().putString("mention_names", v).apply()

    /** Canaux toujours lus, sans #, séparés par des virgules. */
    var priorityChannels: String
        get() = sp.getString("priority_channels", "") ?: ""
        set(v) = sp.edit().putString("priority_channels", v).apply()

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

    /** Petit journal visible dans l'appli, pour régler les filtres sans logcat. */
    fun log(line: String) {
        val stamp = SimpleDateFormat("HH:mm", Locale.FRANCE).format(Date())
        val lines = (listOf("$stamp  $line") + journal()).take(15)
        sp.edit().putString("journal", lines.joinToString("\n")).apply()
    }

    fun journal(): List<String> =
        (sp.getString("journal", "") ?: "").split('\n').filter { it.isNotBlank() }
}
