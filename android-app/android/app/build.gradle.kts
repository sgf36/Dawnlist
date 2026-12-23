import java.util.Properties

plugins {
    id("com.android.application")
    id("dev.flutter.flutter-gradle-plugin")
}

// Play UPLOAD key. Not the app signing key: Play App Signing holds that.
// android/key.properties is git-ignored. Environment is how CI would sign.
val keyProperties = Properties().apply {
    val f = rootProject.file("key.properties")
    if (f.exists()) f.inputStream().use { load(it) }
}

fun signingMaterial(property: String, variable: String): String? =
    keyProperties.getProperty(property) ?: System.getenv(variable)

val uploadStorePath = signingMaterial("storeFile", "ANDROID_KEYSTORE_PATH")
val uploadStorePassword = signingMaterial("storePassword", "ANDROID_KEYSTORE_PASSWORD")
val uploadKeyAlias = signingMaterial("keyAlias", "ANDROID_KEY_ALIAS")
val uploadKeyPassword = signingMaterial("keyPassword", "ANDROID_KEY_PASSWORD")
val canSignRelease = listOf(
    uploadStorePath,
    uploadStorePassword,
    uploadKeyAlias,
    uploadKeyPassword,
).all { !it.isNullOrBlank() } && uploadStorePath != null && file(uploadStorePath).exists()

android {
    namespace = "com.spencerfields.dawnlist"
    compileSdk = 36
    ndkVersion = flutter.ndkVersion

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    defaultConfig {
        applicationId = "com.spencerfields.dawnlist"
        minSdk = flutter.minSdkVersion
        targetSdk = flutter.targetSdkVersion
        versionCode = flutter.versionCode
        versionName = flutter.versionName
    }

    signingConfigs {
        if (canSignRelease) {
            create("upload") {
                storeFile = file(uploadStorePath!!)
                storePassword = uploadStorePassword
                keyAlias = uploadKeyAlias
                keyPassword = uploadKeyPassword
            }
        }
    }

    buildTypes {
        release {
            signingConfig = signingConfigs.findByName("upload")
        }
    }
}

kotlin {
    compilerOptions {
        jvmTarget = org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17
    }
}

gradle.taskGraph.whenReady {
    if (allTasks.any { it.name.contains("Release") } && !canSignRelease) {
        logger.warn("Dawnlist: RELEASE has no upload key. Play will refuse an unsigned bundle.")
    }
}

flutter {
    source = "../.."
}
