plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

val releaseStorePath = System.getenv("BOURSYAR_RELEASE_STORE_FILE") ?: "missing-release-key.jks"
val releaseStorePassword = System.getenv("BOURSYAR_RELEASE_STORE_PASSWORD") ?: ""
val releaseKeyAlias = System.getenv("BOURSYAR_RELEASE_KEY_ALIAS") ?: ""
val releaseKeyPassword = System.getenv("BOURSYAR_RELEASE_KEY_PASSWORD") ?: ""

dependencies {
    implementation("androidx.work:work-runtime-ktx:2.10.1")
}

android {
    namespace = "ir.boursyar.app"
    compileSdk = 35

    defaultConfig {
        applicationId = "ir.boursyar.app.v3"
        minSdk = 23
        targetSdk = 35
        versionCode = 10
        versionName = "1.1.0"
    }

    signingConfigs {
        create("release") {
            storeFile = file(releaseStorePath)
            storePassword = releaseStorePassword
            keyAlias = releaseKeyAlias
            keyPassword = releaseKeyPassword
        }
    }

    buildTypes {
        getByName("release") {
            signingConfig = signingConfigs.getByName("release")
            isMinifyEnabled = false
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    kotlinOptions {
        jvmTarget = "17"
    }
}
