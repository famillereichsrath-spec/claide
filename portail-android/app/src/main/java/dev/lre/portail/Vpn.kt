package dev.lre.portail

import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.ConnectivityManager
import android.net.NetworkCapabilities

/** Pilote l'appli WireGuard officielle. Aucune clé ni configuration VPN ne passe par le portail. */
object Vpn {
    const val WIREGUARD = "com.wireguard.android"
    const val PERMISSION = "com.wireguard.android.permission.CONTROL_TUNNELS"

    fun installe(c: Context): Boolean = c.packageManager.getLaunchIntentForPackage(WIREGUARD) != null

    fun autorise(c: Context): Boolean = c.checkSelfPermission(PERMISSION) == PackageManager.PERMISSION_GRANTED

    /** Un VPN est actif sur le téléphone, quel qu'il soit. */
    fun actif(c: Context): Boolean {
        val cm = c.getSystemService(ConnectivityManager::class.java) ?: return false
        return cm.getNetworkCapabilities(cm.activeNetwork)?.hasTransport(NetworkCapabilities.TRANSPORT_VPN) == true
    }

    fun commander(c: Context, tunnel: String, monter: Boolean) {
        c.sendBroadcast(Intent("$WIREGUARD.action." + if (monter) "SET_TUNNEL_UP" else "SET_TUNNEL_DOWN")
            .setPackage(WIREGUARD).putExtra("tunnel", tunnel)
            // Sans ce second indicateur, Android ignore WireGuard si le téléphone l'a fermée de force (fréquent sur Xiaomi).
            .addFlags(Intent.FLAG_RECEIVER_FOREGROUND or Intent.FLAG_INCLUDE_STOPPED_PACKAGES))
    }

    fun ouvrir(c: Context): Boolean {
        val i = c.packageManager.getLaunchIntentForPackage(WIREGUARD) ?: return false
        c.startActivity(i)
        return true
    }
}
