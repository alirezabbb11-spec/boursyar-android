package ir.boursyar.app

import android.app.Activity
import android.app.AlertDialog
import android.os.Bundle
import android.graphics.Color
import android.view.Gravity
import android.widget.*
import android.content.Context
import android.util.Base64
import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec
import kotlin.concurrent.thread

class MainActivity : Activity() {
    private lateinit var status: TextView
    private lateinit var content: LinearLayout
    private lateinit var refresh: Button
    private val prefs by lazy { getSharedPreferences("boursyar_secure", Context.MODE_PRIVATE) }
    private val alias = "boursyar_access_token_key"

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val page = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(28, 36, 28, 24)
            setBackgroundColor(Color.rgb(248, 250, 252))
        }
        val title = TextView(this).apply {
            text = "بورس‌یار هوشمند"
            textSize = 25f
            setTextColor(Color.rgb(20, 45, 75))
            gravity = Gravity.CENTER
        }
        val disclaimer = TextView(this).apply {
            text = "نسخه آزمایشی؛ اطلاعات صرفاً برای تحلیل است و توصیه قطعی سرمایه‌گذاری یا دستور خرید و فروش نیست."
            textSize = 12f
            setPadding(8, 12, 8, 12)
            setTextColor(Color.rgb(120, 80, 20))
        }
        status = TextView(this).apply {
            text = "در حال آماده‌سازی اتصال امن..."
            textSize = 14f
            setPadding(4, 22, 4, 18)
            setTextColor(Color.DKGRAY)
        }
        refresh = Button(this).apply {
            text = "بررسی دوباره سیگنال‌ها"
            setOnClickListener { startDailyScan() }
        }
        content = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        page.addView(title); page.addView(disclaimer); page.addView(status); page.addView(refresh); page.addView(content)
        setContentView(ScrollView(this).apply { addView(page) })
        startDailyScan()
    }

    private fun startDailyScan() {
        val token = readToken()
        if (token.isNullOrBlank()) { askPairingCode(); return }
        status.text = "در حال بررسی اسکن امروز..."
        refresh.isEnabled = false
        content.removeAllViews()
        thread {
            try {
                val scan = requestJson("/scan-on-open", "POST", token, JSONObject())
                val scanStatus = scan.optString("status")
                val scanDetail = scan.optString("detail")
                if (scanStatus == "running") runOnUiThread {
                    status.text = "اسکن امروز در حال انجام است؛ از اجرای تکراری خودداری شد."
                }
                loadSignals(token, scanStatus, scanDetail, scan)
            } catch (e: Exception) {
                runOnUiThread {
                    refresh.isEnabled = true
                    status.text = "اتصال امن یا دریافت اطلاعات ناموفق بود."
                    addCard("خطا", e.message ?: "خطای نامشخص")
                    if (e.message?.contains("HTTP 401") == true) {
                        clearToken()
                        askPairingCode()
                    }
                }
            }
        }
    }

    private fun askPairingCode() {
        val input = EditText(this).apply {
            hint = "کد اتصال را وارد کنید"
            inputType = android.text.InputType.TYPE_CLASS_TEXT or android.text.InputType.TYPE_TEXT_VARIATION_PASSWORD
        }
        AlertDialog.Builder(this)
            .setTitle("اتصال امن بورس‌یار")
            .setMessage("کد اتصال اختصاصی را وارد کنید. این کد فقط برای جفت‌سازی اولیه است.")
            .setView(input)
            .setCancelable(false)
            .setPositiveButton("اتصال") { _, _ ->
                val code = input.text.toString().trim()
                if (code.isBlank()) status.text = "کد اتصال وارد نشده است." else pairDevice(code)
            }.show()
    }

    private fun pairDevice(code: String) {
        status.text = "در حال ایجاد اتصال امن..."
        thread {
            try {
                val response = requestJson("/pair", "POST", null, JSONObject().put("pairing_code", code))
                saveToken(response.getString("access_token"))
                runOnUiThread { startDailyScan() }
            } catch (e: Exception) {
                runOnUiThread {
                    status.text = "اتصال انجام نشد. کد را بررسی و دوباره وارد کنید."
                    addCard("خطای اتصال", e.message ?: "خطای نامشخص")
                    askPairingCode()
                }
            }
        }
    }

    private fun requestJson(path: String, method: String, token: String?, body: JSONObject?): JSONObject {
        val conn = URL(Config.BASE_URL.trimEnd('/') + path).openConnection() as HttpURLConnection
        conn.connectTimeout = 20000
        conn.readTimeout = 60000
        conn.requestMethod = method
        conn.setRequestProperty("Accept", "application/json")
        if (token != null) conn.setRequestProperty("Authorization", "Bearer " + token)
        if (body != null) {
            conn.doOutput = true
            conn.setRequestProperty("Content-Type", "application/json")
            conn.outputStream.bufferedWriter().use { it.write(body.toString()) }
        }
        val code = conn.responseCode
        val stream = if (code in 200..299) conn.inputStream else conn.errorStream
        val text = stream?.bufferedReader()?.use { it.readText() } ?: "{}"
        conn.disconnect()
        if (code !in 200..299) throw Exception("HTTP " + code + ": " + text)
        return JSONObject(text)
    }

    private fun loadSignals(token: String, scanStatus: String, scanDetail: String, scan: JSONObject) {
        try {
            val json = requestJson("/signals", "GET", token, null)
            val rows = json.optJSONArray("signals") ?: JSONArray()
            runOnUiThread {
                refresh.isEnabled = true
                status.text = when (scanStatus) {
                    "already_scanned" -> "اسکن امروز قبلاً انجام شده؛ اعتبار جدیدی مصرف نشد. سیگنال‌ها: " + rows.length()
                    "ok" -> "بررسی امروز انجام شد. سیگنال‌های ذخیره‌شده: " + rows.length()
                    "running" -> "اسکن امروز در حال انجام است. سیگنال‌های قبلی: " + rows.length()
                    "blocked" -> "اسکن جدید امروز انجام نشد. موارد زیر سوابق ذخیره‌شده‌اند و سیگنال جدید امروز محسوب نمی‌شوند."
                    "error", "failed" -> "در اجرای اسکن خطا رخ داد؛ جزئیات در پایین آمده است."
                    else -> "سیگنال‌های ذخیره‌شده: " + rows.length()
                }
                content.removeAllViews()
                if (scanStatus == "blocked") {
                    val estimateText = if (scan.has("estimated_market_watch_credits")) {
                        "\n\nبرآورد هزینه اسکن گسترده:" +
                        "\nدیده‌بان کل بازار: حدود " + scan.optInt("estimated_market_watch_credits") + " اعتبار" +
                        "\nتحلیل تکنیکال فهرست منتخب: حدود " + scan.optInt("estimated_technical_credits_for_shortlist") + " اعتبار" +
                        "\nذخیره احتیاطی: " + scan.optInt("technical_reserve") + " اعتبار" +
                        "\nحداقل برآورد برای این اسکن: " + scan.optInt("estimated_minimum_for_50_or_fewer_analyses") + " اعتبار" +
                        "\nاین عدد تخمینی و محافظه‌کارانه است؛ تا کافی‌بودن اعتبار هیچ درخواست پولی ارسال نمی‌شود."
                    } else ""
                    addCard(
                        "وضعیت اسکن امروز",
                        (if (scanDetail.isNotBlank()) scanDetail else "اسکن امروز انجام نشد.") +
                        estimateText +
                        "\n\nسیگنال‌های پایین فقط سوابق ذخیره‌شده هستند و تا تأیید موفق اسکن امروز، پیشنهاد امروز محسوب نمی‌شوند."
                    )
                } else if ((scanStatus == "error" || scanStatus == "failed") && scanDetail.isNotBlank()) {
                    addCard("وضعیت اسکن", scanDetail)
                }
                if (rows.length() == 0) addCard("سیگنالی یافت نشد", "در آخرین بررسی، سیگنال معتبری ذخیره نشده است.")
                for (i in 0 until rows.length()) {
                    val r = rows.getJSONObject(i)
                    val signalType = when (r.optString("signal_type")) {
                        "buy" -> "خرید"; "sell" -> "فروش"; else -> "نامشخص"
                    }
                    val reasons = r.optJSONArray("reason") ?: JSONArray()
                    val reasonText = (0 until reasons.length()).joinToString("\n") { "• " + reasons.optString(it) }
                    val signalStatus = when (r.optString("status")) {
                        "pending" -> "در انتظار ارزیابی"; "completed" -> "ارزیابی تکمیل شده"; else -> r.optString("status")
                    }
                    val headingPrefix = if (scanStatus == "blocked") "سابقه ذخیره‌شده | " else ""
                    addCard(
                        headingPrefix + r.optString("symbol") + " - " + signalType,
                        "تاریخ: " + r.optString("signal_date") +
                        "\nقیمت ورود: " + r.optLong("entry_price") + " ریال" +
                        "\nامتیاز: " + r.optInt("score") + "/15" +
                        "\nوضعیت: " + signalStatus + "\n\n" + reasonText
                    )
                }
            }
        } catch (e: Exception) {
            runOnUiThread {
                refresh.isEnabled = true
                status.text = "دریافت سیگنال‌ها ناموفق بود."
                addCard("خطا", e.message ?: "خطای نامشخص")
            }
        }
    }

    private fun getKey(): SecretKey {
        val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        val existing = store.getKey(alias, null) as? SecretKey
        if (existing != null) return existing
        val generator = KeyGenerator.getInstance("AES", "AndroidKeyStore")
        val spec = android.security.keystore.KeyGenParameterSpec.Builder(
            alias,
            android.security.keystore.KeyProperties.PURPOSE_ENCRYPT or android.security.keystore.KeyProperties.PURPOSE_DECRYPT
        ).setBlockModes(android.security.keystore.KeyProperties.BLOCK_MODE_GCM)
            .setEncryptionPaddings(android.security.keystore.KeyProperties.ENCRYPTION_PADDING_NONE)
            .setRandomizedEncryptionRequired(true).build()
        generator.init(spec)
        return generator.generateKey()
    }

    private fun saveToken(token: String) {
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.ENCRYPT_MODE, getKey())
        val encrypted = cipher.doFinal(token.toByteArray(Charsets.UTF_8))
        prefs.edit()
            .putString("token_iv", Base64.encodeToString(cipher.iv, Base64.NO_WRAP))
            .putString("token_data", Base64.encodeToString(encrypted, Base64.NO_WRAP)).apply()
    }

    private fun readToken(): String? {
        return try {
            val ivText = prefs.getString("token_iv", null) ?: return null
            val dataText = prefs.getString("token_data", null) ?: return null
            val cipher = Cipher.getInstance("AES/GCM/NoPadding")
            cipher.init(Cipher.DECRYPT_MODE, getKey(), GCMParameterSpec(128, Base64.decode(ivText, Base64.NO_WRAP)))
            String(cipher.doFinal(Base64.decode(dataText, Base64.NO_WRAP)), Charsets.UTF_8)
        } catch (_: Exception) { null }
    }

    private fun clearToken() { prefs.edit().remove("token_iv").remove("token_data").apply() }

    private fun addCard(heading: String, detail: String) {
        val box = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(18, 16, 18, 16)
            setBackgroundColor(Color.WHITE)
        }
        val h = TextView(this).apply {
            text = heading; textSize = 18f; setTextColor(Color.rgb(20, 70, 110))
        }
        val d = TextView(this).apply {
            text = detail; textSize = 14f; setTextColor(Color.DKGRAY); setPadding(0, 8, 0, 0)
        }
        box.addView(h); box.addView(d)
        val lp = LinearLayout.LayoutParams(-1, -2)
        lp.setMargins(0, 10, 0, 0)
        content.addView(box, lp)
    }
}
