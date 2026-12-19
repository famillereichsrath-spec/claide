package dev.lre.slackrayban

import android.content.Context
import android.media.AudioAttributes
import android.media.AudioDeviceInfo
import android.media.AudioFocusRequest
import android.media.AudioManager
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import android.util.Log
import java.util.Locale
import java.util.concurrent.atomic.AtomicInteger

object Speaker {
    private var tts: TextToSpeech? = null
    @Volatile private var ready = false
    private class Item(val text: String, val onDone: (() -> Unit)?)
    private val queue = ArrayDeque<Item>()
    private val callbacks = java.util.concurrent.ConcurrentHashMap<String, () -> Unit>()
    private val main = Handler(Looper.getMainLooper())
    private val speaking = AtomicInteger(0)
    private var audioManager: AudioManager? = null

    // Usage MEDIA => routage A2DP haute qualité vers les lunettes (pas de SCO)
    private val attrs: AudioAttributes = AudioAttributes.Builder()
        .setUsage(AudioAttributes.USAGE_MEDIA)
        .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
        .build()

    // Baisse la musique pendant la lecture au lieu de la couper
    private val focusRequest: AudioFocusRequest =
        AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN_TRANSIENT_MAY_DUCK)
            .setAudioAttributes(attrs)
            .build()

    /** Sorties A2DP connectées : sert à trouver le nom exact de tes lunettes. */
    fun a2dpDevices(ctx: Context): List<String> =
        ctx.getSystemService(AudioManager::class.java)
            .getDevices(AudioManager.GET_DEVICES_OUTPUTS)
            .filter { it.type == AudioDeviceInfo.TYPE_BLUETOOTH_A2DP }
            .map { it.productName?.toString().orEmpty() }

    fun glassesConnected(ctx: Context): Boolean {
        val p = Prefs(ctx)
        val names = p.list(p.glassesNames)
        return a2dpDevices(ctx).any { device -> names.any { device.contains(it, ignoreCase = true) } }
    }

    /**
     * Prépare la synthèse vocale à l'avance (appelé quand le service démarre) :
     * évite 0,5 à 2 s d'initialisation au premier message. Coût batterie nul au repos.
     */
    fun warmUp(ctx: Context) = ensure(ctx)

    fun test(ctx: Context) =
        speak(ctx, "Test Slack Ray-Ban. Si tu entends ceci dans tes lunettes, tout fonctionne.", force = true)

    /** [onDone] est appelé sur le thread principal une fois la phrase entièrement lue. */
    fun speak(ctx: Context, text: String, force: Boolean = false, onDone: (() -> Unit)? = null) {
        if (!force && !glassesConnected(ctx)) {
            Prefs(ctx).log("Silence (lunettes non connectées)")
            Log.i("SlackRayBan", "Lunettes absentes, silence: $text")
            return
        }
        synchronized(queue) { queue.addLast(Item(text, onDone)) }
        ensure(ctx)
    }

    private var appCtx: Context? = null

    private fun ensure(ctx: Context) {
        appCtx = ctx.applicationContext
        audioManager = ctx.getSystemService(AudioManager::class.java)
        if (tts != null) { flush(); return }
        tts = TextToSpeech(ctx.applicationContext) { status ->
            ready = status == TextToSpeech.SUCCESS
            if (ready) onTtsReady() else Log.e("SlackRayBan", "TTS indisponible ($status)")
        }
    }

    private fun onTtsReady() {
        tts?.setLanguage(Locale.FRENCH)
        tts?.setAudioAttributes(attrs)
        tts?.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
            override fun onStart(utteranceId: String?) {}
            override fun onDone(utteranceId: String?) = finished(utteranceId)
            @Deprecated("Deprecated in Java")
            override fun onError(utteranceId: String?) = finished(utteranceId)
        })
        flush()
    }

    private fun flush() {
        if (!ready) return
        val items = synchronized(queue) { queue.toList().also { queue.clear() } }
        if (items.isEmpty()) return
        val idle = speaking.get() == 0
        audioManager?.requestAudioFocus(focusRequest)
        // Le lien Bluetooth A2DP met un instant à se réveiller : un court blanc évite
        // que le début de la phrase soit coupé dans les lunettes
        if (idle) { speaking.incrementAndGet(); tts?.playSilentUtterance(250, TextToSpeech.QUEUE_ADD, "lead-in") }
        for ((index, item) in items.withIndex()) {
            speaking.incrementAndGet()
            val id = System.nanoTime().toString()
            item.onDone?.let { callbacks[id] = it }
            val result = tts?.speak(item.text, TextToSpeech.QUEUE_ADD, Bundle(), id)
            if (result == TextToSpeech.ERROR) {
                // Moteur arrêté par le système : on le recrée et on relance la file
                speaking.decrementAndGet()
                synchronized(queue) { items.drop(index).asReversed().forEach { queue.addFirst(it) } }
                restart()
                return
            }
        }
    }

    private fun restart() {
        val ctx = appCtx ?: return
        tts?.shutdown(); tts = null; ready = false
        ensure(ctx)
    }

    private fun finished(utteranceId: String?) {
        if (speaking.decrementAndGet() <= 0) {
            speaking.set(0)
            audioManager?.abandonAudioFocusRequest(focusRequest)
        }
        utteranceId?.let { callbacks.remove(it) }?.let { cb -> main.post(cb) }
    }
}
