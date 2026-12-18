package fr.laurent.slackrayban

import android.content.Context
import android.media.AudioAttributes
import android.media.AudioDeviceInfo
import android.media.AudioFocusRequest
import android.media.AudioManager
import android.os.Bundle
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import android.util.Log
import java.util.Locale
import java.util.concurrent.atomic.AtomicInteger

object Speaker {
    private var tts: TextToSpeech? = null
    @Volatile private var ready = false
    private val queue = ArrayDeque<String>()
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

    fun test(ctx: Context) =
        speak(ctx, "Test Slack Ray-Ban. Si tu entends ceci dans tes lunettes, tout fonctionne.", force = true)

    fun speak(ctx: Context, text: String, force: Boolean = false) {
        if (!force && !glassesConnected(ctx)) {
            Prefs(ctx).log("Silence (lunettes non connectées)")
            Log.i("SlackRayBan", "Lunettes absentes, silence: $text")
            return
        }
        synchronized(queue) { queue.addLast(text) }
        ensure(ctx)
    }

    private fun ensure(ctx: Context) {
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
            override fun onDone(utteranceId: String?) = finished()
            @Deprecated("Deprecated in Java")
            override fun onError(utteranceId: String?) = finished()
        })
        flush()
    }

    private fun flush() {
        if (!ready) return
        val items = synchronized(queue) { queue.toList().also { queue.clear() } }
        if (items.isEmpty()) return
        audioManager?.requestAudioFocus(focusRequest)
        for (text in items) {
            speaking.incrementAndGet()
            tts?.speak(text, TextToSpeech.QUEUE_ADD, Bundle(), System.nanoTime().toString())
        }
    }

    private fun finished() {
        if (speaking.decrementAndGet() <= 0) {
            speaking.set(0)
            audioManager?.abandonAudioFocusRequest(focusRequest)
        }
    }
}
