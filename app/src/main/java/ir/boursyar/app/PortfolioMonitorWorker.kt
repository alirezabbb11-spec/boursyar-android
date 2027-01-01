package ir.boursyar.app

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.media.AudioAttributes
import android.media.RingtoneManager
import android.os.Build
import android.util.Base64
import androidx.work.Worker
import androidx.work.WorkerParameters
import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

class PortfolioMonitorWorker(
    context: Context,
    params: WorkerParameters
) : Worker(context, params) {

    override fun doWork(): Result {
        if (Build.VERSION.SDK_INT >= 33 &&
            applicationContext.checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS) !=
            android.content.pm.PackageManager.PERMISSION_GRANTED
        ) return Result.success()
        val token = readToken() ?: return Result.success()
        return try {
            val response = fetchPortfolio(token)
            val positions = response.optJSONArray("positions") ?: JSONArray()
            val prefs = applicationContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            val manager = applicationContext.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
            ensureChannels(manager)

            for (index in 0 until positions.length()) {
                val row = positions.optJSONObject(index) ?: continue
                if (row.optString("status") != "open") continue
                if (row.optString("monitor_status") != "ok" || row.optBoolean("data_is_stale", true)) continue

                val symbol = row.optString("symbol").trim()
                val alertCode = row.optString("alert_code")
                if (symbol.isBlank() || alertCode !in ALERT_CODES) continue

                val marketDate = row.optString("market_date")
                if (marketDate.isBlank()) continue
                val signature = "$symbol|$marketDate|$alertCode"
                val key = "last_sell_alert_" + symbol
                if (prefs.getString(key, null) == signature) continue

                val alertText = row.optString("alert_text", "وضعیت سهم نیازمند بررسی است.")
                val referencePrice = row.optDouble("exit_reference_price_rial", 0.0)
                val body = buildString {
                    append(alertText)
                    if (referencePrice > 0) {
                        append("\nقیمت مرجع بررسی: ")
                        append(referencePrice.toLong())
                        append(" ریال")
                    }
                    append("\nتاریخ داده: ")
                    append(row.optString("market_date_jalali", marketDate))
                    append("\nاین هشدار توصیه قطعی فروش نیست؛ وضعیت را در بورس‌یار بررسی کن.")
                }

                val critical = alertCode in CRITICAL_ALERT_CODES
                val channelId = if (critical) CRITICAL_CHANNEL_ID else CAUTION_CHANNEL_ID
                val titlePrefix = if (critical) "هشدار مهم فروش" else "هشدار احتیاط"

                val intent = Intent(applicationContext, MainActivity::class.java).apply {
                    flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP
                }
                val pendingIntent = PendingIntent.getActivity(
                    applicationContext,
                    symbol.hashCode(),
                    intent,
                    PendingIntent.FLAG_UPDATE_CURRENT or
                        (if (Build.VERSION.SDK_INT >= 23) PendingIntent.FLAG_IMMUTABLE else 0)
                )
                val builder = if (Build.VERSION.SDK_INT >= 26) {
                    Notification.Builder(applicationContext, channelId)
                } else {
                    @Suppress("DEPRECATION")
                    Notification.Builder(applicationContext).apply {
                        setSound(
                            RingtoneManager.getDefaultUri(
                                if (critical) RingtoneManager.TYPE_ALARM else RingtoneManager.TYPE_NOTIFICATION
                            )
                        )
                        setDefaults(Notification.DEFAULT_VIBRATE)
                    }
                }
                val notification = builder
                    .setSmallIcon(android.R.drawable.ic_dialog_alert)
                    .setContentTitle("$titlePrefix بورس‌یار: $symbol")
                    .setContentText(alertText)
                    .setStyle(Notification.BigTextStyle().bigText(body))
                    .setContentIntent(pendingIntent)
                    .setAutoCancel(true)
                    .build()

                if (Build.VERSION.SDK_INT < 33 ||
                    applicationContext.checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS) ==
                    android.content.pm.PackageManager.PERMISSION_GRANTED
                ) {
                    manager.notify(symbol.hashCode(), notification)
                    prefs.edit().putString(key, signature).apply()
                }
            }
            Result.success()
        } catch (_: java.io.IOException) {
            Result.retry()
        } catch (_: Exception) {
            Result.retry()
        }
    }

    private fun fetchPortfolio(token: String): JSONObject {
        val connection = (URL(Config.BASE_URL.trimEnd('/') + "/portfolio").openConnection() as HttpURLConnection)
        connection.connectTimeout = 20000
        connection.readTimeout = 180000
        connection.requestMethod = "GET"
        connection.setRequestProperty("Accept", "application/json")
        connection.setRequestProperty("Authorization", "Bearer $token")
        try {
            val code = connection.responseCode
            val stream = if (code in 200..299) connection.inputStream else connection.errorStream
            val text = stream?.bufferedReader()?.use { it.readText() } ?: "{}"
            if (code !in 200..299) throw java.io.IOException("HTTP $code")
            return JSONObject(text)
        } finally {
            connection.disconnect()
        }
    }

    private fun readToken(): String? {
        return try {
            val prefs = applicationContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            val ivText = prefs.getString("token_iv", null) ?: return null
            val dataText = prefs.getString("token_data", null) ?: return null
            val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
            val key = store.getKey(KEY_ALIAS, null) as? SecretKey ?: return null
            val cipher = Cipher.getInstance("AES/GCM/NoPadding")
            cipher.init(
                Cipher.DECRYPT_MODE,
                key,
                GCMParameterSpec(128, Base64.decode(ivText, Base64.NO_WRAP))
            )
            String(cipher.doFinal(Base64.decode(dataText, Base64.NO_WRAP)), Charsets.UTF_8)
        } catch (_: Exception) {
            null
        }
    }

    private fun ensureChannels(manager: NotificationManager) {
        if (Build.VERSION.SDK_INT >= 26) {
            val notificationAudio = AudioAttributes.Builder()
                .setUsage(AudioAttributes.USAGE_NOTIFICATION)
                .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
                .build()
            val alarmAudio = AudioAttributes.Builder()
                .setUsage(AudioAttributes.USAGE_ALARM)
                .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
                .build()

            val cautionChannel = NotificationChannel(
                CAUTION_CHANNEL_ID,
                "هشدار احتیاط بورس‌یار",
                NotificationManager.IMPORTANCE_DEFAULT
            ).apply {
                description = "صدای کوتاه برای نزدیک‌شدن سهم به محدوده‌های حساس"
                setSound(RingtoneManager.getDefaultUri(RingtoneManager.TYPE_NOTIFICATION), notificationAudio)
            }
            val criticalChannel = NotificationChannel(
                CRITICAL_CHANNEL_ID,
                "هشدار مهم فروش بورس‌یار",
                NotificationManager.IMPORTANCE_HIGH
            ).apply {
                description = "صدای هشدار متمایز برای سیگنال‌های مهم فروش"
                setSound(
                    RingtoneManager.getDefaultUri(RingtoneManager.TYPE_ALARM)
                        ?: RingtoneManager.getDefaultUri(RingtoneManager.TYPE_NOTIFICATION),
                    alarmAudio
                )
            }
            manager.createNotificationChannel(cautionChannel)
            manager.createNotificationChannel(criticalChannel)
        }
    }

    companion object {
        const val PREFS = "boursyar_secure"
        const val KEY_ALIAS = "boursyar_access_token_key"
        const val CAUTION_CHANNEL_ID = "boursyar_sell_caution_v2"
        const val CRITICAL_CHANNEL_ID = "boursyar_sell_critical_v2"
        const val UNIQUE_WORK_NAME = "boursyar_portfolio_sell_monitor"
        val ALERT_CODES = setOf(
            "stop_loss",
            "target_reached",
            "near_stop_loss",
            "near_target",
            "strong_sell_warning",
            "sell_watch"
        )
        val CRITICAL_ALERT_CODES = setOf(
            "stop_loss",
            "target_reached",
            "strong_sell_warning",
            "sell_watch"
        )
    }
}
