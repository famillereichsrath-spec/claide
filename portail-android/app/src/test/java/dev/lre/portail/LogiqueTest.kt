package dev.lre.portail

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class LogiqueTest {
    private val p = "http://192.168.1.10:8088"

    @Test fun adresses() {
        assertEquals(p, Adresse.nettoyer(" 192.168.1.10:8088/ "))
        assertEquals("http://maison.local:8088", Adresse.nettoyer("HTTP://Maison.LOCAL:8088"))
        for (x in listOf("", "javascript:alert(1)", "file:///etc", "http://", "ftp://a", "http://u:p@a", "a b", "http://a:99999"))
            assertNull(x, Adresse.nettoyer(x))
    }

    @Test fun pageDuPortail() {
        assertTrue(Adresse.estPortail("$p/#jellyfin", p))
        assertFalse(Adresse.estPortail("${p}9/", p))
        assertFalse(Adresse.estPortail("$p.pirate.fr/", p))
        assertFalse(Adresse.estPortail("http://192.168.1.10:8097/", p))
        assertFalse(Adresse.repond("http://127.0.0.1:9", 500))
    }

    @Test fun versions() {
        assertTrue(MiseAJour.plusRecente("0.10", "0.9"))
        assertFalse(MiseAJour.plusRecente("0.1", "0.1"))
        val u = "https://github.com/famillereichsrath-spec/claide/releases/download/"
        fun r(t: String, a: String) = """{"tag_name":"$t","assets":[{"browser_download_url":"$a"}]}"""
        val l = listOf(r("slack-rayban-v9.0", u + "s.apk"), r("portail-android-v0.2", u + "a.apk"), r("portail-android-v0.10", u + "b.apk"))
        assertEquals("0.10", MiseAJour.lire(l.toString(), "0.1")?.nom)
        assertNull(MiseAJour.lire(l.toString(), "0.10"))
        assertNull(MiseAJour.lire("[" + r("portail-android-v9", "https://pirate.fr/x.apk") + "]", "0.1"))
    }
}
