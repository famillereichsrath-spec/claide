package dev.lrr.slackrayban

import android.Manifest
import android.app.Activity
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Typeface
import android.os.Bundle
import android.provider.Settings
import android.text.InputType
import android.view.View
import android.widget.Button
import android.widget.CheckBox
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import androidx.core.app.NotificationManagerCompat

class MainActivity : Activity() {

    private lateinit var prefs: Prefs
    private lateinit var status: TextView
    private lateinit var journal: TextView
    private lateinit var root: LinearLayout

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        prefs = Prefs(this)
        val needed = arrayOf(Manifest.permission.BLUETOOTH_CONNECT, Manifest.permission.RECORD_AUDIO,
                             Manifest.permission.POST_NOTIFICATIONS)
            .filter { checkSelfPermission(it) != PackageManager.PERMISSION_GRANTED }
        if (needed.isNotEmpty()) requestPermissions(needed.toTypedArray(), 1)

        root = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(48, 64, 48, 64) }

        heading("Slack → Ray-Ban")
        status = text("")

        button("1. Autoriser l'accès aux notifications") {
            startActivity(Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS))
        }
        button("2. Désactiver l'optimisation batterie") {
            startActivity(Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS))
        }
        button("3. Tester la voix dans les lunettes") { Speaker.test(this) }

        section("Réglages")
        val enabled = check("Lecture active", prefs.enabled)
        val readAll = check("Tout lire (sinon : DM, mentions et canaux prioritaires)", prefs.readAll)
        val reply = check("Réponse vocale après un DM ou une mention (« réponds : … »)", prefs.replyEnabled)
        val names = field("Ton prénom / pseudo Slack (pour les mentions)", prefs.mentionNames, "ex. Prénom, @pseudo")
        val channels = field("Canaux prioritaires", prefs.priorityChannels, "ex. delivery, urgent")
        val quiet = field("Plage de silence (heures)", prefs.quietHours, "ex. 22-7")
        val glasses = field("Nom Bluetooth des lunettes", prefs.glassesNames, "Ray-Ban,Meta,Wayfarer")

        button("Enregistrer") {
            prefs.enabled = enabled.isChecked
            prefs.readAll = readAll.isChecked
            prefs.replyEnabled = reply.isChecked
            prefs.mentionNames = names.text.toString()
            prefs.priorityChannels = channels.text.toString()
            prefs.quietHours = quiet.text.toString()
            prefs.glassesNames = glasses.text.toString()
            Toast.makeText(this, "Enregistré", Toast.LENGTH_SHORT).show()
            refresh()
        }
        button("Voir les appareils audio Bluetooth connectés") {
            val list = Speaker.a2dpDevices(this)
            val msg = if (list.isEmpty()) "Aucun appareil A2DP connecté"
                      else "Connectés : " + list.joinToString(", ") +
                           if (Speaker.glassesConnected(this)) "\n✓ reconnu comme tes lunettes"
                           else "\n✗ non reconnu : copie ce nom dans « Nom Bluetooth des lunettes »"
            Toast.makeText(this, msg, Toast.LENGTH_LONG).show()
        }

        section("Mise à jour")
        text("Version installée : $versionName")
        button("Chercher une mise à jour (Obtainium)") { openUpdater() }

        section("Journal (derniers événements)")
        journal = text("").apply { typeface = Typeface.MONOSPACE; textSize = 12f }

        setContentView(ScrollView(this).apply { addView(root) })
    }

    private val versionName: String
        get() = try { packageManager.getPackageInfo(packageName, 0).versionName ?: "?" }
                catch (e: PackageManager.NameNotFoundException) { "?" }

    /** Ouvre Obtainium s'il est installé, sinon sa page pour l'installer. */
    private fun openUpdater() {
        val launch = packageManager.getLaunchIntentForPackage("dev.imranr.obtainium")
        if (launch != null) { startActivity(launch); return }
        Toast.makeText(this, "Installe d'abord Obtainium, puis ajoute le dépôt (voir README)", Toast.LENGTH_LONG).show()
        startActivity(Intent(Intent.ACTION_VIEW, android.net.Uri.parse("https://github.com/ImranR98/Obtainium/releases/latest")))
    }

    override fun onResume() {
        super.onResume()
        refresh()
    }

    private fun refresh() {
        val access = NotificationManagerCompat.getEnabledListenerPackages(this).contains(packageName)
        val slack = try { packageManager.getPackageInfo(SlackNotificationListener.SLACK_PACKAGE, 0); true }
                    catch (e: PackageManager.NameNotFoundException) { false }
        status.text = buildString {
            append(if (access) "✓ Accès aux notifications accordé\n" else "✗ Accès aux notifications à accorder\n")
            append(if (slack) "✓ Slack installé\n" else "✗ Slack introuvable dans ce profil (profil pro ?)\n")
            append(if (Speaker.glassesConnected(this@MainActivity)) "✓ Lunettes connectées" else "✗ Lunettes non détectées")
        }
        journal.text = prefs.journal().joinToString("\n").ifEmpty { "Rien pour l'instant." }
    }

    // --- petits helpers d'interface, sans XML ---

    private fun heading(t: String) = text(t).apply { textSize = 24f; setTypeface(null, Typeface.BOLD) }

    private fun section(t: String) = text(t).apply {
        textSize = 18f; setTypeface(null, Typeface.BOLD); setPadding(0, 40, 0, 8)
    }

    private fun text(t: String) = TextView(this).apply {
        text = t; textSize = 16f; setPadding(0, 8, 0, 8); root.addView(this)
    }

    private fun button(label: String, onClick: (View) -> Unit) = Button(this).apply {
        text = label; isAllCaps = false; setOnClickListener(onClick); root.addView(this)
    }

    private fun check(label: String, value: Boolean) = CheckBox(this).apply {
        text = label; isChecked = value; root.addView(this)
    }

    private fun field(label: String, value: String, hint: String): EditText {
        text(label).textSize = 14f
        return EditText(this).apply {
            setText(value); this.hint = hint
            inputType = InputType.TYPE_CLASS_TEXT
            root.addView(this)
        }
    }
}
