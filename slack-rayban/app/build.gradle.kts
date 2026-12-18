plugins { id("com.android.application"); id("org.jetbrains.kotlin.android") }

// Versions et signature fournies par GitHub Actions ; valeurs par défaut en local
val ciVersionCode = System.getenv("VERSION_CODE")?.toIntOrNull() ?: 2
val ciVersionName = System.getenv("VERSION_NAME") ?: "0.2-dev"
val keystorePath: String? = System.getenv("KEYSTORE_PATH")

android {
    namespace = "dev.lre.slackrayban"
    compileSdk = 35
    defaultConfig {
        applicationId = "dev.lre.slackrayban"
        minSdk = 31; targetSdk = 35
        versionCode = ciVersionCode; versionName = ciVersionName
    }
    signingConfigs {
        if (keystorePath != null) create("release") {
            storeFile = file(keystorePath)
            storePassword = System.getenv("KEYSTORE_PASSWORD")
            keyAlias = System.getenv("KEY_ALIAS")
            keyPassword = System.getenv("KEY_PASSWORD")
        }
    }
    buildTypes {
        release {
            isMinifyEnabled = false
            if (keystorePath != null) signingConfig = signingConfigs.getByName("release")
        }
    }
    compileOptions { sourceCompatibility = JavaVersion.VERSION_17; targetCompatibility = JavaVersion.VERSION_17 }
    kotlinOptions { jvmTarget = "17" }
}
dependencies { implementation("androidx.core:core-ktx:1.15.0") }
