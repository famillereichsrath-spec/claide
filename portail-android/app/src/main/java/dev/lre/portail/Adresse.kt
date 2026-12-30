package dev.lre.portail

import java.net.HttpURLConnection
import java.net.Proxy
import java.net.URI
import java.net.URL

/** Vérifie et teste l'adresse du portail saisie par l'utilisateur. */
object Adresse {
    /** « 192.168.1.10:8088 » devient « http://192.168.1.10:8088 ». Renvoie null si l'adresse n'est pas utilisable. */
    fun nettoyer(saisie: String): String? {
        val t = saisie.trim().trimEnd('/')
        if (t.isEmpty()) return null
        val u = try { URI(if (t.contains("://")) t else "http://$t") } catch (_: Exception) { return null }
        val schema = u.scheme?.lowercase()
        if (schema != "http" && schema != "https") return null
        if (u.host.isNullOrEmpty() || u.userInfo != null || u.port == 0 || u.port > 65535) return null
        return "$schema://${u.host.lowercase()}" + if (u.port > 0) ":${u.port}" else ""
    }

    /** Vrai si l'URL est une page du portail lui-même (même protocole, même machine, même port). */
    fun estPortail(url: String, portail: String): Boolean = url == portail || url.startsWith("$portail/") || url.startsWith("$portail#")

    /** À appeler hors du fil principal. Vérifie que c'est bien le portail qui répond. */
    fun repond(portail: String, delaiMs: Int = 3000): Boolean = try {
        val c = URL("$portail/api/config").openConnection(Proxy.NO_PROXY) as HttpURLConnection
        try {
            c.connectTimeout = delaiMs; c.readTimeout = delaiMs; c.useCaches = false; c.instanceFollowRedirects = false
            c.responseCode == 200 && c.inputStream.bufferedReader().use { it.readText() }.contains("\"applis\"")
        } finally { c.disconnect() }
    } catch (_: Exception) { false }
}
