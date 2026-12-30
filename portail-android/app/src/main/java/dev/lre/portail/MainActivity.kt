package dev.lre.portail

import android.annotation.SuppressLint
import android.app.Activity
import android.app.AlertDialog
import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.content.SharedPreferences
import android.content.pm.PackageManager
import android.content.res.ColorStateList
import android.graphics.Color
import android.graphics.Typeface
import android.net.Uri
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.Message
import android.text.InputType
import android.view.Gravity
import android.view.View
import android.view.ViewGroup.LayoutParams.MATCH_PARENT
import android.view.ViewGroup.LayoutParams.WRAP_CONTENT
import android.view.WindowInsets
import android.view.WindowInsetsController
import android.view.WindowManager
import android.view.inputmethod.InputMethodManager
import android.webkit.CookieManager
import android.webkit.WebChromeClient
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Button
import android.widget.CheckBox
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import kotlin.concurrent.thread

/** Affiche le portail en plein écran et propose de connecter le VPN quand il est injoignable. */
class MainActivity : Activity() {
    private val fil = Handler(Looper.getMainLooper())
    private lateinit var prefs: SharedPreferences
    private lateinit var racine: FrameLayout
    private lateinit var web: WebView
    private lateinit var panneau: ScrollView
    private var video: View? = null
    private var finVideo: WebChromeClient.CustomViewCallback? = null
    private var charge = false          // le portail est affiché
    private var essai = 0               // annule les vérifications dépassées
    private var visible = false
    private var enConfig = false        // l'écran de réglage est ouvert
    private var vpnEnCours = false      // un ordre vient de partir vers WireGuard, ou l'autorisation est demandée

    private var adresse: String
        get() = prefs.getString("adresse", "") ?: ""
        set(v) = prefs.edit().putString("adresse", v).apply()
    private var tunnel: String
        get() = prefs.getString("tunnel", "Freebox") ?: ""
        set(v) = prefs.edit().putString("tunnel", v).apply()
    private var auto: Boolean
        get() = prefs.getBoolean("auto", false)
        set(v) = prefs.edit().putBoolean("auto", v).apply()

    override fun onCreate(etat: Bundle?) {
        super.onCreate(etat)
        prefs = getSharedPreferences("portail", Context.MODE_PRIVATE)
        racine = FrameLayout(this).apply { setBackgroundColor(FOND) }
        web = creerWeb()
        panneau = ScrollView(this).apply { isFillViewport = true; setBackgroundColor(FOND) }
        racine.addView(web, plein()); racine.addView(panneau, plein())
        racine.setOnApplyWindowInsetsListener { v, i ->
            val m = i.getInsets(WindowInsets.Type.systemBars() or WindowInsets.Type.displayCutout() or WindowInsets.Type.ime())
            if (video == null) v.setPadding(m.left, m.top, m.right, m.bottom) else v.setPadding(0, 0, 0, 0)
            WindowInsets.CONSUMED
        }
        setContentView(racine)
        if (adresse.isEmpty() || intent.action == ACTION_CONNEXION) configurer() else verifier(auto)
    }

    override fun onNewIntent(i: Intent) {
        super.onNewIntent(i)
        if (i.action == ACTION_CONNEXION) configurer()
    }

    override fun onPause() {
        visible = false
        CookieManager.getInstance().flush() // sinon une connexion toute récente se perd si l'appli est fermée aussitôt
        super.onPause()
    }

    override fun onResume() {
        super.onResume()
        visible = true
        // Retour dans l'appli : le téléphone a pu quitter la maison, ou le VPN être activé entre-temps.
        if (adresse.isNotEmpty() && !enConfig && !vpnEnCours) verifier(auto)
    }

    override fun onDestroy() {
        essai++
        fil.removeCallbacksAndMessages(null)
        racine.removeAllViews(); web.destroy()
        super.onDestroy()
    }

    @Deprecated("Deprecated in Java")
    override fun onBackPressed() {
        when {
            video != null -> web.webChromeClient?.onHideCustomView()
            enConfig && charge -> { enConfig = false; panneau.visibility = View.GONE }
            charge && panneau.visibility != View.VISIBLE && web.canGoBack() -> web.goBack()
            else -> moveTaskToBack(true) // l'appli reste ouverte : la musique continue
        }
    }

    // ---------- page web ----------

    @SuppressLint("SetJavaScriptEnabled")
    private fun creerWeb() = WebView(this).apply {
        setBackgroundColor(FOND)
        settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true
            mediaPlaybackRequiresUserGesture = false
            allowFileAccess = false
            allowContentAccess = false
            setSupportMultipleWindows(true)
            userAgentString = "$userAgentString PortailAndroid/$version"
        }
        webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(v: WebView, r: WebResourceRequest): Boolean {
                if (!r.isForMainFrame) return r.url.scheme != "http" && r.url.scheme != "https" // les applis affichées dans le portail
                if (r.url.scheme == "portail") { if (r.hasGesture()) configurer(); return true }
                if (Adresse.estPortail(r.url.toString(), adresse)) return false
                if (r.hasGesture()) dehors(r.url)
                return true
            }

            override fun onReceivedError(v: WebView, r: WebResourceRequest, e: WebResourceError) {
                if (r.isForMainFrame) { charge = false; if (!enConfig) injoignable(null) }
            }

            override fun onRenderProcessGone(v: WebView, d: android.webkit.RenderProcessGoneDetail): Boolean {
                // Android a coupé la page pour libérer de la mémoire : on repart proprement.
                recreate()
                return true
            }
        }
        webChromeClient = object : WebChromeClient() {
            override fun onShowCustomView(v: View, fin: CustomViewCallback) {
                if (video != null) { fin.onCustomViewHidden(); return }
                video = v; finVideo = fin
                racine.addView(v, plein())
                window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
                window.insetsController?.apply {
                    systemBarsBehavior = WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
                    hide(WindowInsets.Type.systemBars())
                }
                racine.requestApplyInsets()
            }

            override fun onHideCustomView() {
                val v = video ?: return
                video = null
                racine.removeView(v)
                window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
                window.insetsController?.show(WindowInsets.Type.systemBars())
                racine.requestApplyInsets()
                finVideo?.onCustomViewHidden(); finVideo = null
            }

            /** Les liens « nouvel onglet » s'ouvrent dans le navigateur du téléphone. */
            override fun onCreateWindow(v: WebView, dialogue: Boolean, geste: Boolean, m: Message): Boolean {
                if (!geste) return false
                val relais = WebView(this@MainActivity)
                relais.webViewClient = object : WebViewClient() {
                    override fun shouldOverrideUrlLoading(w: WebView, r: WebResourceRequest): Boolean {
                        dehors(r.url); w.post { w.destroy() }
                        return true
                    }
                }
                (m.obj as WebView.WebViewTransport).webView = relais
                m.sendToTarget()
                return true
            }
        }
        setDownloadListener { url, _, _, _, _ -> dehors(Uri.parse(url)) }
    }

    private fun dehors(u: Uri) {
        if (u.scheme != "http" && u.scheme != "https") return
        try { startActivity(Intent(Intent.ACTION_VIEW, u).addCategory(Intent.CATEGORY_BROWSABLE)) }
        catch (_: ActivityNotFoundException) { dire("Aucun navigateur trouvé.") }
    }

    // ---------- connexion ----------

    private fun afficherPortail() {
        enConfig = false
        if (!charge) { charge = true; web.loadUrl("$adresse/") }
        panneau.visibility = View.GONE
        chercherMiseAJour(false)
    }

    /** Teste le portail. S'il ne répond pas, connecte le VPN si demandé, sinon affiche les choix. */
    private fun verifier(connecter: Boolean) {
        val n = ++essai
        val cible = adresse
        if (!charge) message("Connexion au portail…")
        thread {
            val ok = Adresse.repond(cible)
            fil.post {
                if (n != essai || isDestroyed) return@post
                when {
                    ok -> afficherPortail()
                    connecter && !Vpn.actif(this) && Vpn.installe(this) && Vpn.autorise(this) && tunnel.isNotEmpty() -> connecterVpn()
                    else -> injoignable(null)
                }
            }
        }
    }

    private fun connecterVpn() {
        if (!Vpn.installe(this)) return injoignable("L'appli WireGuard n'est pas installée.")
        if (tunnel.isEmpty()) return configurer()
        vpnEnCours = true
        if (!Vpn.autorise(this)) return requestPermissions(arrayOf(Vpn.PERMISSION), DEMANDE_VPN)
        val n = ++essai
        val cible = adresse
        message("Connexion du VPN « $tunnel »…")
        Vpn.commander(this, tunnel, true)
        thread {
            val debut = System.currentTimeMillis()
            var ok = false
            var secours = false
            while (!ok && n == essai && System.currentTimeMillis() - debut < 20000) {
                Thread.sleep(700); ok = Adresse.repond(cible, 1500)
                if (!ok && !secours && System.currentTimeMillis() - debut > 3000) {
                    secours = true
                    if (!Vpn.actif(this)) fil.post { if (n == essai && visible) passerParWireGuard() }
                }
            }
            fil.post {
                vpnEnCours = false
                if (n != essai || isDestroyed) return@post
                if (ok) afficherPortail()
                else injoignable(if (Vpn.actif(this)) "Le VPN est actif, mais le portail ne répond pas. Vérifie que la VM est allumée."
                                 else "Le VPN ne s'est pas activé. Dans WireGuard, ouvre ⋮ puis Paramètres, et active « Autoriser les applications de contrôle à distance ». Vérifie aussi que le tunnel s'appelle bien « $tunnel ».")
            }
        }
    }

    /**
     * Android interdit à WireGuard de démarrer un VPN depuis l'arrière-plan, sauf si sa batterie est « sans restriction ».
     * On l'affiche donc un court instant par-dessus cet écran, on renvoie l'ordre, puis on referme sa fenêtre.
     */
    @Suppress("DEPRECATION")
    private fun passerParWireGuard() {
        val i = packageManager.getLaunchIntentForPackage(Vpn.WIREGUARD) ?: return
        startActivityForResult(i.apply { flags = 0 }, FENETRE_WIREGUARD)
        fil.postDelayed({ Vpn.commander(this, tunnel, true) }, 1500)
        fil.postDelayed({ if (!isDestroyed) finishActivity(FENETRE_WIREGUARD) }, 3500)
    }

    override fun onRequestPermissionsResult(code: Int, noms: Array<out String>, r: IntArray) {
        vpnEnCours = false
        if (enConfig) return
        if (r.firstOrNull() == PackageManager.PERMISSION_GRANTED) { if (!charge) connecterVpn() }
        else if (!charge) { vpnEnCours = true; fil.postDelayed({ vpnEnCours = false }, 1000); injoignable("Sans cette autorisation, l'appli ne peut pas activer le VPN. Tu peux l'accorder dans les paramètres Android, ou activer le tunnel toi-même dans WireGuard.") }
    }

    // ---------- écrans ----------

    private fun ecran(titre: String, texte: String?, logo: Boolean = true): LinearLayout {
        val l = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; gravity = Gravity.CENTER; setPadding(dp(24), dp(24), dp(24), dp(24)) }
        if (logo) l.addView(ImageView(this).apply { setImageResource(R.drawable.loup) }, LinearLayout.LayoutParams(dp(132), dp(132)))
        l.addView(texte(titre, 26f, Color.WHITE).apply { typeface = Typeface.DEFAULT_BOLD; gravity = Gravity.CENTER; isAccessibilityHeading = true })
        if (texte != null) l.addView(texte(texte, 16f, DOUX).apply { gravity = Gravity.CENTER; setPadding(0, dp(8), 0, dp(12)) })
        panneau.removeAllViews(); panneau.addView(l, FrameLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT)); panneau.scrollTo(0, 0)
        panneau.visibility = View.VISIBLE
        (getSystemService(Context.INPUT_METHOD_SERVICE) as InputMethodManager).hideSoftInputFromWindow(racine.windowToken, 0)
        return l
    }

    private fun message(t: String) { enConfig = false; ecran(t, null) }

    private fun injoignable(detail: String?) {
        enConfig = false
        val actif = Vpn.actif(this)
        val l = ecran("Portail injoignable", detail ?: if (actif) "Un VPN est actif, mais le portail ne répond pas." else "Tu n'es sans doute pas sur le Wi-Fi de la maison.")
        if (!actif && Vpn.installe(this)) l.bouton("Connecter le VPN", true) { connecterVpn() }
        l.bouton("Réessayer", actif || !Vpn.installe(this)) { verifier(false) }
        if (Vpn.installe(this)) l.bouton("Ouvrir WireGuard") { enConfig = false; Vpn.ouvrir(this) }
        l.bouton("Réglages") { configurer() }
    }

    private fun configurer() {
        essai++
        val l = ecran("Connexion et VPN", if (adresse.isEmpty()) "À régler une seule fois." else null, logo = false)
        enConfig = true
        val a = l.champ("Adresse du portail", adresse, "http://192.168.1.x:8088", InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_URI)
        val t = l.champ("Nom du tunnel WireGuard", tunnel, "Respecte les majuscules", InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS)
        val c = CheckBox(this).apply {
            text = "Connecter le VPN tout seul quand le portail est injoignable"; textSize = 16f; setTextColor(Color.WHITE)
            isChecked = auto; minHeight = dp(48); buttonTintList = ColorStateList.valueOf(CYAN)
        }
        l.addView(c, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT).apply { topMargin = dp(12) })
        l.bouton("Enregistrer", true) {
            val propre = Adresse.nettoyer(a.text.toString())
            if (propre == null) { a.error = "Adresse non valide"; a.requestFocus() }
            else {
                if (propre != adresse) { charge = false; adresse = propre }
                tunnel = t.text.toString().trim(); auto = c.isChecked
                if (c.isChecked && Vpn.installe(this) && !Vpn.autorise(this)) { enConfig = false; vpnEnCours = true; requestPermissions(arrayOf(Vpn.PERMISSION), DEMANDE_AUTO) }
                if (charge) afficherPortail() else verifier(auto)
            }
        }
        if (Vpn.installe(this)) {
            if (Vpn.autorise(this) && Vpn.actif(this) && tunnel.isNotEmpty())
                l.bouton("Déconnecter le VPN") { Vpn.commander(this, tunnel, false); enConfig = false; dire("Demande envoyée à WireGuard."); fil.postDelayed({ if (!isDestroyed) verifier(false) }, 1500) }
            l.bouton("Ouvrir WireGuard") { enConfig = false; Vpn.ouvrir(this) }
        }
        l.bouton("Chercher une mise à jour") { chercherMiseAJour(true) }
        l.addView(texte("Version $version", 14f, DOUX).apply { setPadding(0, dp(16), 0, 0) })
    }

    /** Une fois par jour sans rien dire, ou à la demande. Le téléchargement passe par le navigateur. */
    private fun chercherMiseAJour(demande: Boolean) {
        val jour = System.currentTimeMillis() / 86_400_000
        if (!demande && prefs.getLong("maj", 0) == jour) return
        thread {
            val r = runCatching { MiseAJour.chercher(version) }
            fil.post {
                if (isDestroyed) return@post
                val v = r.getOrNull()
                if (r.isSuccess) prefs.edit().putLong("maj", jour).apply()
                when {
                    v != null -> AlertDialog.Builder(this).setTitle("Version ${v.nom} disponible")
                        .setMessage("Tu as la version $version. Ouvre le fichier une fois téléchargé pour l'installer.")
                        .setPositiveButton("Télécharger") { _, _ -> dehors(Uri.parse(v.apk)) }.setNegativeButton("Plus tard", null).show()
                    demande -> dire(if (r.isSuccess) "L'appli est à jour." else "GitHub ne répond pas.")
                }
            }
        }
    }

    // ---------- petits outils ----------

    private val version: String get() = packageManager.getPackageInfo(packageName, 0).versionName ?: "0"

    private fun plein() = FrameLayout.LayoutParams(MATCH_PARENT, MATCH_PARENT)
    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()
    private fun dire(t: String) = Toast.makeText(this, t, Toast.LENGTH_LONG).show()
    private fun texte(t: String, taille: Float, couleur: Int) = TextView(this).apply { text = t; textSize = taille; setTextColor(couleur) }

    private fun LinearLayout.bouton(t: String, fort: Boolean = false, action: () -> Unit) {
        addView(Button(context).apply {
            text = t; isAllCaps = false; textSize = 16f; minHeight = dp(52)
            setTextColor(if (fort) Color.rgb(15, 32, 36) else Color.WHITE)
            backgroundTintList = ColorStateList.valueOf(if (fort) CYAN else Color.rgb(44, 51, 54))
            setOnClickListener { action() }
        }, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT).apply { topMargin = dp(8) })
    }

    private fun LinearLayout.champ(nom: String, valeur: String, aide: String, type: Int): EditText {
        val e = EditText(context).apply {
            id = View.generateViewId(); setText(valeur); hint = aide; inputType = type; textSize = 17f; minHeight = dp(52); isSingleLine = true
            setTextColor(Color.WHITE); setHintTextColor(DOUX); backgroundTintList = ColorStateList.valueOf(CYAN)
        }
        addView(texte(nom, 15f, DOUX).apply { labelFor = e.id }, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT).apply { topMargin = dp(16) })
        addView(e, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
        return e
    }

    private companion object {
        const val ACTION_CONNEXION = "dev.lre.portail.CONNEXION"
        const val DEMANDE_VPN = 1
        const val DEMANDE_AUTO = 2
        const val FENETRE_WIREGUARD = 3
        val FOND = Color.rgb(7, 11, 20)
        val CYAN = Color.rgb(124, 203, 216)
        val DOUX = Color.rgb(170, 179, 177)
    }
}
