package dev.lre.portail

import org.json.JSONArray
import java.net.HttpURLConnection
import java.net.URL

/** Cherche une version plus récente dans les Releases du dépôt GitHub (public, sans compte). */
object MiseAJour {
    private const val DEPOT = "famillereichsrath-spec/claide"
    private const val PREFIXE = "portail-android-v"

    class Version(val nom: String, val apk: String)

    /** Compare « 0.10 » et « 0.9 » nombre par nombre. */
    fun plusRecente(a: String, b: String): Boolean {
        fun n(v: String) = v.substringBefore('-').split('.').map { it.toIntOrNull() ?: 0 }
        val x = n(a); val y = n(b)
        for (i in 0 until maxOf(x.size, y.size)) {
            val d = (x.getOrNull(i) ?: 0) - (y.getOrNull(i) ?: 0)
            if (d != 0) return d > 0
        }
        return false
    }

    /** À appeler hors du fil principal. Renvoie null si l'appli est à jour ; lève une exception si GitHub ne répond pas. */
    fun chercher(actuelle: String): Version? {
        val c = URL("https://api.github.com/repos/$DEPOT/releases?per_page=50").openConnection() as HttpURLConnection
        try {
            c.connectTimeout = 8000; c.readTimeout = 8000
            c.setRequestProperty("Accept", "application/vnd.github+json")
            check(c.responseCode == 200) { "GitHub : ${c.responseCode}" }
            return lire(c.inputStream.bufferedReader().use { it.readText() }, actuelle)
        } finally { c.disconnect() }
    }

    fun lire(json: String, actuelle: String): Version? {
        var mieux: Version? = null
        val l = JSONArray(json)
        for (i in 0 until l.length()) {
            val r = l.getJSONObject(i)
            val tag = r.optString("tag_name")
            if (!tag.startsWith(PREFIXE) || r.optBoolean("draft") || r.optBoolean("prerelease")) continue
            val nom = tag.removePrefix(PREFIXE)
            if (!plusRecente(nom, mieux?.nom ?: actuelle)) continue
            val f = r.optJSONArray("assets") ?: continue
            for (j in 0 until f.length()) {
                val u = f.getJSONObject(j).optString("browser_download_url")
                if (u.startsWith("https://github.com/$DEPOT/releases/download/") && u.endsWith(".apk")) mieux = Version(nom, u)
            }
        }
        return mieux
    }
}
