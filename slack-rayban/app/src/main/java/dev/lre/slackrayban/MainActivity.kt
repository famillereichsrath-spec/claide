package dev.lre.slackrayban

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
import android.widget.RadioButton
import android.widget.RadioGroup
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import androidx.core.app.NotificationManagerCompat

class MainActivity : Activity() {

    private lateinit var prefs: Prefs
    private lateinit var status: TextView
    private lateinit var journal: TextView
    private lateinit var root: LinearLayout
    private lateinit var channelBox: LinearLayout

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

        buildReplySection()

        button("1. Autoriser l'accès aux notifications") {
            startActivity(Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS))
        }
        button("2. Désactiver l'optimisation batterie") {
            startActivity(Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS))
        }
        button("3. Tester la voix dans les lunettes") { Speaker.test(this) }

        section("Réglages")
        val enabled = check("Lecture active", prefs.enabled)

        section("Quoi lire")
        val kindLabels = linkedMapOf(
            Kind.DM to "Messages directs",
            Kind.MENTION to "Mentions (@toi, @channel, @here)",
            Kind.THREAD to "Réponses dans mes fils",
            Kind.REACTION to "Réactions à mes messages",
            Kind.REMINDER to "Rappels Slackbot",
            Kind.CHANNEL to "Tous les messages des canaux (bruyant)",
        )
        for ((kind, label) in kindLabels) {
            check(label, prefs.isKindEnabled(kind)).setOnCheckedChangeListener { _, on ->
                prefs.setKindEnabled(kind, on)
            }
        }

        section("Canaux toujours lus")
        text("Cochés = lus même sans mention. La liste se remplit avec les canaux vus dans tes notifications.")
            .textSize = 13f
        channelBox = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; root.addView(this) }
        val newChannel = EditText(this).apply {
            hint = "Ajouter un canal (ex. delivery)"; inputType = InputType.TYPE_CLASS_TEXT; root.addView(this)
        }
        button("Ajouter ce canal") {
            prefs.addChannel(newChannel.text.toString())
            newChannel.setText("")
            refresh()
        }

        section("Autres réglages")
        val names = field("Ton prénom / pseudo Slack (pour les mentions)", prefs.mentionNames, "ex. Prénom, @pseudo")
        val quiet = field("Plage de silence (heures)", prefs.quietHours, "ex. 22-7")
        val glasses = field("Nom Bluetooth des lunettes", prefs.glassesNames, "Ray-Ban,Meta,Wayfarer")

        button("Enregistrer") {
            prefs.enabled = enabled.isChecked
            prefs.mentionNames = names.text.toString()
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
        // HyperOS & co. coupent parfois l'écoute (après une mise à jour, un nettoyage…) : on la relance
        if (NotificationManagerCompat.getEnabledListenerPackages(this).contains(packageName)) {
            android.service.notification.NotificationListenerService.requestRebind(
                android.content.ComponentName(this, SlackNotificationListener::class.java))
        }
        // l'écoute met un instant à se reconnecter : on rafraîchit tout de suite, puis une seconde après
        refresh()
        android.os.Handler(mainLooper).postDelayed({ refresh() }, 1200)
    }

    private fun refresh() {
        val access = NotificationManagerCompat.getEnabledListenerPackages(this).contains(packageName)
        val slack = try { packageManager.getPackageInfo(SlackNotificationListener.SLACK_PACKAGE, 0); true }
                    catch (e: PackageManager.NameNotFoundException) { false }
        status.text = buildString {
            append(if (access) "✓ Accès aux notifications accordé\n" else "✗ Accès aux notifications à accorder\n")
            append(if (slack) "✓ Slack installé\n" else "✗ Slack introuvable dans ce profil (profil pro ?)\n")
            append(if (Speaker.glassesConnected(this@MainActivity)) "✓ Lunettes connectées\n" else "✗ Lunettes non détectées\n")
            append(when {
                !access -> "✗ Écoute impossible sans l'accès aux notifications"
                SlackNotificationListener.connected -> "✓ Écoute des notifications active"
                else -> "⚠️ Écoute coupée : désactive puis réactive l'accès (bouton 1)"
            })
            val last = prefs.lastSlackSeen
            append("\nDernière notif Slack reçue : " + if (last == 0L) "aucune"
                   else java.text.SimpleDateFormat("dd/MM HH:mm", java.util.Locale.FRANCE).format(java.util.Date(last)))
        }
        renderChannels()
        if (::replyState.isInitialized) refreshReply()
        journal.text = prefs.journal().joinToString("\n").ifEmpty { "Rien pour l'instant." }
    }

    // ---------- réponse : désactivée / tap / mains libres ----------

    private lateinit var replyState: TextView

    private fun buildReplySection() {
        section("Réponse")
        replyState = text("").apply { textSize = 15f; setTypeface(null, Typeface.BOLD) }

        val group = RadioGroup(this).apply { orientation = RadioGroup.VERTICAL; root.addView(this) }
        val off = RadioButton(this).apply { id = View.generateViewId(); text = "Désactivée : l'appli lit seulement" }
        val tap = RadioButton(this).apply { id = View.generateViewId(); text = "Tap sur la branche après une lecture (par défaut)" }
        val free = RadioButton(this).apply { id = View.generateViewId(); text = "Mains libres : dis « réponds : … » sans toucher" }
        listOf(off, tap, free).forEach { group.addView(it) }

        text("Durée du mode mains libres, en minutes (vide = tout le temps)").textSize = 13f
        val minutes = EditText(this).apply {
            hint = "ex. 45"; inputType = InputType.TYPE_CLASS_NUMBER; root.addView(this)
        }
        val activate = button("Activer le mains libres") {
            val m = minutes.text.toString().trim().toLongOrNull()
            prefs.handsFreeUntil = if (m == null || m <= 0) Long.MAX_VALUE
                                   else System.currentTimeMillis() + m * 60_000L
            prefs.replyMode = Prefs.ReplyMode.HANDS_FREE
            group.check(free.id)
            refreshReply()
        }

        val confirm = check("Relire le message et attendre « oui » avant d'envoyer", prefs.confirmBeforeSend)
        confirm.setOnCheckedChangeListener { _, on -> prefs.confirmBeforeSend = on; refreshReply() }

        val offline = android.speech.SpeechRecognizer.isOnDeviceRecognitionAvailable(this)
        text(if (offline) "🔒 Dictée sur le téléphone : ta voix ne quitte pas l'appareil"
             else "⚠️ Dictée hors ligne indisponible sur ce téléphone").textSize = 13f
        check("Si hors ligne impossible, autoriser la dictée en ligne (Google)", prefs.allowOnlineDictation)
            .setOnCheckedChangeListener { _, on -> prefs.allowOnlineDictation = on }

        group.check(when (prefs.effectiveReplyMode()) {
            Prefs.ReplyMode.OFF -> off.id
            Prefs.ReplyMode.TAP -> tap.id
            Prefs.ReplyMode.HANDS_FREE -> free.id
        })
        group.setOnCheckedChangeListener { _, checked ->
            when (checked) {
                off.id -> prefs.replyMode = Prefs.ReplyMode.OFF
                tap.id -> prefs.replyMode = Prefs.ReplyMode.TAP
                free.id -> if (prefs.replyMode != Prefs.ReplyMode.HANDS_FREE) activate.performClick()
            }
            refreshReply()
        }
        refreshReply()
    }

    private fun refreshReply() {
        val relecture = if (prefs.confirmBeforeSend) "avec relecture" else "SANS relecture : envoi direct"
        replyState.text = when (prefs.effectiveReplyMode()) {
            Prefs.ReplyMode.OFF -> "🔇 Réponse désactivée"
            Prefs.ReplyMode.TAP -> "👆 Tap sur la branche pour répondre ($relecture)"
            Prefs.ReplyMode.HANDS_FREE -> {
                val until = prefs.handsFreeUntil
                val fin = if (until == Long.MAX_VALUE) "tout le temps"
                          else "jusqu'à " + java.text.SimpleDateFormat("HH:mm", java.util.Locale.FRANCE).format(java.util.Date(until))
                "🎙️ Mains libres $fin ($relecture)"
            }
        }
    }

    private fun renderChannels() {
        channelBox.removeAllViews()
        val selected = prefs.selectedChannels
        val all = (prefs.knownChannels + selected).sorted()
        if (all.isEmpty()) {
            channelBox.addView(TextView(this).apply {
                text = "Aucun canal vu pour l'instant."; textSize = 14f; setPadding(0, 8, 0, 8)
            })
        }
        for (name in all) {
            channelBox.addView(CheckBox(this).apply {
                text = "#$name"; isChecked = name in selected
                setOnCheckedChangeListener { _, on -> prefs.setChannelSelected(name, on) }
            })
        }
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
