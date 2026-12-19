package dev.lre.slackrayban

import android.content.Context
import android.content.Intent
import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioTrack
import android.media.session.MediaSession
import android.media.session.PlaybackState
import android.os.Handler
import android.os.Looper
import android.view.KeyEvent

/**
 * Mode « tap » : après la lecture d'un message, un tap sur la branche des lunettes
 * (touche lecture/pause Bluetooth) lance la dictée pendant 8 s.
 * En dehors de cette fenêtre, on libère la session : le tap contrôle à nouveau ta musique.
 */
object TapWindow {
    private const val WINDOW_MS = 8_000L
    private val main = Handler(Looper.getMainLooper())
    private var session: MediaSession? = null
    private var conversation: String? = null
    private var silence: AudioTrack? = null
    private val closeTask = Runnable { close() }

    fun open(ctx: Context, conv: String) {
        val app = ctx.applicationContext
        main.post {
            close()
            conversation = conv
            session = MediaSession(app, "SlackRayBanTap").apply {
                setCallback(object : MediaSession.Callback() {
                    override fun onMediaButtonEvent(mediaButtonIntent: Intent): Boolean {
                        @Suppress("DEPRECATION")
                        val ev = mediaButtonIntent.getParcelableExtra<KeyEvent>(Intent.EXTRA_KEY_EVENT)
                        if (ev == null || ev.action == KeyEvent.ACTION_DOWN) tapped(app)
                        return true
                    }
                    override fun onPlay() = tapped(app)
                    override fun onPause() = tapped(app)
                })
                setPlaybackState(PlaybackState.Builder()
                    .setActions(PlaybackState.ACTION_PLAY_PAUSE or PlaybackState.ACTION_PLAY or PlaybackState.ACTION_PAUSE)
                    .setState(PlaybackState.STATE_PLAYING, 0L, 1f)
                    .build())
                isActive = true
            }
            startSilence()
            Prefs(app).log("Tape sur la branche dans les 8 s pour répondre")
            main.postDelayed(closeTask, WINDOW_MS)
        }
    }

    private fun tapped(ctx: Context) {
        val conv = conversation ?: return  // déjà traité
        close()
        Prefs(ctx).log("Tap détecté")
        ReplyService.start(ctx, conv, ReplyService.MODE_TAP)
    }

    /**
     * Android envoie la touche lecture/pause à l'appli qui a joué du son en dernier.
     * Pendant la fenêtre, on joue un son inaudible pour que ce soit nous,
     * et pas YouTube Music ou Spotify, qui reçoive le tap.
     */
    private fun startSilence() {
        try {
            val rate = 8_000
            val frames = rate / 2  // 0,5 s, rejouée en boucle
            val track = AudioTrack.Builder()
                .setAudioAttributes(AudioAttributes.Builder()
                    .setUsage(AudioAttributes.USAGE_MEDIA)
                    .setContentType(AudioAttributes.CONTENT_TYPE_UNKNOWN).build())
                .setAudioFormat(AudioFormat.Builder()
                    .setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                    .setSampleRate(rate)
                    .setChannelMask(AudioFormat.CHANNEL_OUT_MONO).build())
                .setTransferMode(AudioTrack.MODE_STATIC)
                .setBufferSizeInBytes(frames * 2)
                .build()
            track.write(ShortArray(frames), 0, frames)
            track.setLoopPoints(0, frames, -1)
            track.play()
            silence = track
        } catch (e: Exception) {
            android.util.Log.w("SlackRayBan", "Son inaudible impossible", e)
        }
    }

    private fun stopSilence() {
        silence?.let { runCatching { it.stop() }; it.release() }
        silence = null
    }

    private fun close() {
        main.removeCallbacks(closeTask)
        stopSilence()
        session?.let { it.isActive = false; it.release() }
        session = null
        conversation = null
    }
}
