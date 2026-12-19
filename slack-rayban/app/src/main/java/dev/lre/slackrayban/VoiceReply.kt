package dev.lre.slackrayban

import android.app.PendingIntent
import android.app.RemoteInput
import android.content.Context
import android.content.Intent
import android.media.AudioAttributes
import android.media.AudioDeviceInfo
import android.media.AudioFocusRequest
import android.media.AudioManager
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import android.util.Log
import java.util.Locale

/**
 * Dialogue de réponse, en trois temps :
 *   1. écoute 5 s : « réponds : j'arrive »  (rien ou autre chose → on s'arrête)
 *   2. relecture : « Je réponds à Paul : j'arrive. J'envoie ? »
 *   3. « oui » → envoi via l'action Répondre de Slack ; tout le reste → annulé
 *
 * Pendant le dialogue, le son passe en Bluetooth « casque » (micro des lunettes),
 * puis tout revient en A2DP à la fin.
 */
class VoiceReply(
    private val ctx: Context,
    private val target: ReplyTargets.Target,
    private val askDirectly: Boolean,   // true après un tap : on demande le message tout de suite
    private val onFinished: () -> Unit,
) {
    private enum class Step { COMMAND, MESSAGE, CONFIRM }

    private val main = Handler(Looper.getMainLooper())
    private val prefs = Prefs(ctx)
    private val am = ctx.getSystemService(AudioManager::class.java)
    private var recognizer: SpeechRecognizer? = null
    private var tts: TextToSpeech? = null
    private var step = Step.COMMAND
    private var onDevice = false
    private var draft = ""
    private var done = false
    private val watchdog = Runnable { finish("délai dépassé") }

    // Met la musique (YouTube Music, Spotify…) en pause pendant la dictée, puis la relance
    private val focus = AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN_TRANSIENT)
        .setAudioAttributes(AudioAttributes.Builder()
            .setUsage(AudioAttributes.USAGE_VOICE_COMMUNICATION)
            .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build())
        .build()

    fun begin() {
        onDevice = SpeechRecognizer.isOnDeviceRecognitionAvailable(ctx)
        if (!onDevice && !prefs.allowOnlineDictation) {
            prefs.log("Dictée hors ligne indisponible sur ce téléphone (en ligne non autorisée)")
            finish("dictée hors ligne indisponible"); return
        }
        if (!onDevice && !SpeechRecognizer.isRecognitionAvailable(ctx)) { finish("reconnaissance vocale indisponible"); return }
        main.postDelayed(watchdog, 45_000)
        routeToGlassesMic()
        tts = TextToSpeech(ctx) { status ->
            if (status == TextToSpeech.SUCCESS) {
                tts?.setLanguage(Locale.FRENCH)
                // Même canal que le micro : pas de bascule A2DP/casque au milieu du dialogue
                tts?.setAudioAttributes(AudioAttributes.Builder()
                    .setUsage(AudioAttributes.USAGE_VOICE_COMMUNICATION)
                    .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build())
            }
        }
        // Laisse au lien Bluetooth « casque » le temps de s'établir
        if (askDirectly) {
            step = Step.MESSAGE
            prefs.log("Dictée après tap (${target.label})")
            // Laisse au lien Bluetooth « casque » le temps de s'établir, puis demande le message
            main.postDelayed({ say("Que veux-tu répondre à ${target.label} ?") { listen() } }, 900)
        } else {
            prefs.log("Écoute 5 s pour « réponds… » (${target.label})")
            main.postDelayed({ listen() }, 900)
        }
    }

    fun abort() = finish("interrompu")

    // ---------- audio ----------

    private fun routeToGlassesMic() {
        am.requestAudioFocus(focus)
        val names = prefs.list(prefs.glassesNames)
        val sco = am.availableCommunicationDevices.filter { it.type == AudioDeviceInfo.TYPE_BLUETOOTH_SCO }
        val device = sco.firstOrNull { d -> names.any { d.productName?.toString()?.contains(it, true) == true } }
            ?: sco.firstOrNull()
        if (device == null) { prefs.log("Micro des lunettes introuvable : micro du téléphone"); return }
        am.mode = AudioManager.MODE_IN_COMMUNICATION
        if (!am.setCommunicationDevice(device)) prefs.log("Bascule micro lunettes refusée : micro du téléphone")
    }

    private fun restoreAudio() {
        am.clearCommunicationDevice()
        am.mode = AudioManager.MODE_NORMAL
        // Laisse le Bluetooth repasser en A2DP avant de rendre la main à la musique
        main.postDelayed({ am.abandonAudioFocusRequest(focus) }, 600)
    }

    private fun say(text: String, then: () -> Unit) {
        val engine = tts
        if (engine == null) { main.post(then); return }
        val id = System.nanoTime().toString()
        engine.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
            override fun onStart(utteranceId: String?) {}
            override fun onDone(utteranceId: String?) { if (utteranceId == id) main.post(then) }
            @Deprecated("Deprecated in Java")
            override fun onError(utteranceId: String?) { if (utteranceId == id) main.post(then) }
        })
        if (engine.speak(text, TextToSpeech.QUEUE_FLUSH, Bundle(), id) != TextToSpeech.SUCCESS) main.post(then)
    }

    // ---------- reconnaissance ----------

    private fun listen() {
        if (done) return
        recognizer?.destroy()
        // Reconnaissance 100 % sur le téléphone : ta voix ne part sur aucun serveur
        recognizer = (if (onDevice) SpeechRecognizer.createOnDeviceSpeechRecognizer(ctx)
                      else SpeechRecognizer.createSpeechRecognizer(ctx)).apply {
            setRecognitionListener(object : RecognitionListener {
                override fun onResults(results: Bundle?) {
                    val heard = results?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull().orEmpty()
                    handle(heard)
                }
                override fun onError(error: Int) {
                    // Silence ou rien compris : on s'arrête sans insister
                    when (error) {
                        SpeechRecognizer.ERROR_SPEECH_TIMEOUT, SpeechRecognizer.ERROR_NO_MATCH ->
                            if (step == Step.COMMAND) finish("pas de « réponds »") else say("Rien compris, j'annule.") { finish("non compris") }
                        SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS -> finish("micro non autorisé")
                        SpeechRecognizer.ERROR_LANGUAGE_NOT_SUPPORTED, SpeechRecognizer.ERROR_LANGUAGE_UNAVAILABLE -> {
                            // Pack de langue française hors ligne absent : on demande son téléchargement
                            if (onDevice && android.os.Build.VERSION.SDK_INT >= 33) {
                                recognizer?.triggerModelDownload(recognizerIntent())
                                prefs.log("Pack français hors ligne en téléchargement : réessaie dans quelques minutes")
                            }
                            say("La dictée hors ligne en français n'est pas encore prête.") { finish("pack de langue hors ligne manquant") }
                        }
                        else -> finish("erreur micro $error")
                    }
                }
                override fun onReadyForSpeech(params: Bundle?) {}
                override fun onBeginningOfSpeech() {}
                override fun onRmsChanged(rmsdB: Float) {}
                override fun onBufferReceived(buffer: ByteArray?) {}
                override fun onEndOfSpeech() {}
                override fun onPartialResults(partialResults: Bundle?) {}
                override fun onEvent(eventType: Int, params: Bundle?) {}
            })
            startListening(recognizerIntent())
        }
    }

    private fun recognizerIntent() = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
        putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
        putExtra(RecognizerIntent.EXTRA_LANGUAGE, "fr-FR")
        putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1)
        putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, true)
        putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_POSSIBLY_COMPLETE_SILENCE_LENGTH_MILLIS, 1500L)
    }

    private fun handle(heard: String) {
        Log.i("SlackRayBan", "Entendu ($step) : $heard")
        when (step) {
            Step.COMMAND -> {
                val message = VoiceParsing.replyText(heard)
                when {
                    message == null -> finish("pas de commande « réponds »")
                    message.isBlank() -> { step = Step.MESSAGE; say("Que veux-tu répondre ?") { listen() } }
                    else -> confirm(message)
                }
            }
            Step.MESSAGE -> if (heard.isBlank()) finish("message vide") else confirm(heard)
            Step.CONFIRM -> when (VoiceParsing.answer(heard)) {
                true -> send()
                false -> say("Annulé.") { finish("annulé") }
                null -> say("Je n'ai pas compris, j'annule.") { finish("confirmation floue") }
            }
        }
    }

    private fun confirm(message: String) {
        draft = message.trim().replaceFirstChar { it.uppercase() }
        if (!prefs.confirmBeforeSend) { send(); return }  // relecture désactivée dans les réglages
        step = Step.CONFIRM
        say("Je réponds à ${target.label} : $draft. J'envoie ?") { listen() }
    }

    // ---------- envoi ----------

    private fun send() {
        try {
            val intent = Intent()
            val results = Bundle().apply { putCharSequence(target.input.resultKey, draft) }
            RemoteInput.addResultsToIntent(arrayOf(target.input), intent, results)
            RemoteInput.setResultsSource(intent, RemoteInput.SOURCE_FREE_FORM_INPUT)
            target.action.actionIntent.send(ctx, 0, intent)
            prefs.log("Envoyé à ${target.label} : $draft")
            say(if (prefs.confirmBeforeSend) "Envoyé." else "Envoyé à ${target.label} : $draft") { finish(null) }
        } catch (e: PendingIntent.CanceledException) {
            // Slack a remplacé ou retiré la notification entre-temps
            say("Échec, la notification a expiré. Réponds depuis ton téléphone.") { finish("action expirée") }
        }
    }

    private fun finish(reason: String?) {
        if (done) return
        done = true
        main.removeCallbacks(watchdog)
        if (reason != null) prefs.log("Réponse : $reason")
        recognizer?.destroy(); recognizer = null
        tts?.shutdown(); tts = null
        restoreAudio()
        onFinished()
    }
}

/** Analyse des phrases dictées, séparée pour pouvoir la tester. */
object VoiceParsing {
    private val replyWords = Regex("^\\s*(réponds|répond|réponse|répondre|reponds|repond)\\b[\\s:,.-]*", RegexOption.IGNORE_CASE)
    private val no = Regex("\\b(non|annule|annuler|stop|laisse|pas maintenant)\\b", RegexOption.IGNORE_CASE)
    private val yes = Regex("\\b(oui|ouais|envoie|envoyer|vas-y|vas y|ok|okay|d'accord|valide|go)\\b", RegexOption.IGNORE_CASE)

    /** null = pas de commande ; "" = « réponds » seul ; sinon le texte à envoyer. */
    fun replyText(heard: String): String? {
        val m = replyWords.find(heard) ?: return null
        return heard.substring(m.range.last + 1).trim()
    }

    /** true = oui, false = non, null = pas clair. « Non » l'emporte toujours. */
    fun answer(heard: String): Boolean? = when {
        no.containsMatchIn(heard) -> false
        yes.containsMatchIn(heard) -> true
        else -> null
    }
}
