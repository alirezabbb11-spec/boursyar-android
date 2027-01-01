package ir.boursyar.app

import android.app.Activity
import android.app.AlertDialog
import android.os.Bundle
import android.os.Build
import android.content.pm.PackageManager
import androidx.work.Constraints
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.NetworkType
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import java.util.concurrent.TimeUnit
import android.graphics.Color
import android.view.Gravity
import android.widget.*
import android.content.Context
import android.util.Base64
import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder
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
    private lateinit var portfolioButton: Button
    private lateinit var creditsStatus: TextView
    private lateinit var creditsButton: Button
    private lateinit var portfolioContainer: LinearLayout
    private val prefs by lazy { getSharedPreferences("boursyar_secure", Context.MODE_PRIVATE) }
    private val alias = "boursyar_access_token_key"
    @Volatile private var entryMonitorRunning = false
    @Volatile private var entryStreamConnection: HttpURLConnection? = null
    @Volatile private var entryMarketOpen = false
    @Volatile private var entryMarketStale = false
    private var entryMonitorButton: Button? = null
    private var entryStatusText: TextView? = null
    private var entryStatusCard: LinearLayout? = null
    private var entryGeneralStatus: String = "در حال آماده‌سازی پایش زنده"
    private val entrySymbolMessages = linkedMapOf<String, String>()
    private val entrySymbolStatusTexts = linkedMapOf<String, TextView>()
    private val entryExpiredSymbols = mutableSetOf<String>()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val page = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(16), dp(18), dp(16), dp(24))
            setBackgroundColor(Color.rgb(246, 243, 235))
        }
        val brand = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER
            setPadding(dp(18), dp(24), dp(18), dp(22))
            background = roundedBackground(Color.rgb(8, 29, 66), Color.rgb(190, 145, 55), 24, 1)
        }
        brand.addView(TextView(this).apply {
            text = "بورس‌یار"; textSize = 29f
            typeface = android.graphics.Typeface.create("sans-serif", android.graphics.Typeface.BOLD)
            setTextColor(Color.rgb(239, 195, 104)); gravity = Gravity.CENTER
        })
        brand.addView(TextView(this).apply {
            text = "دیده‌بان هوشمند سرمایه‌گذاری"; textSize = 13f
            setTextColor(Color.rgb(242, 238, 226)); gravity = Gravity.CENTER
            setPadding(0, dp(5), 0, 0)
        })
        page.addView(brand, LinearLayout.LayoutParams(-1, -2))
        status = TextView(this).apply {
            text = "در حال آماده‌سازی اتصال امن..."; textSize = 12f
            setTextColor(Color.rgb(70, 75, 88))
            setPadding(dp(12), dp(10), dp(12), dp(10))
            background = roundedBackground(Color.rgb(255, 253, 248), Color.rgb(226, 218, 202), 14, 1)
        }
        val statusLp = LinearLayout.LayoutParams(-1, -2).apply { setMargins(0, dp(10), 0, dp(12)) }
        page.addView(status, statusLp)
        creditsStatus = TextView(this).apply {
            text = "در حال دریافت اعتبار فاندای..."; textSize = 15f
            setTextColor(Color.rgb(8, 29, 66)); gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(16), dp(15), dp(8), dp(15))
        }
        creditsButton = Button(this).apply {
            text = "↻"; textSize = 20f; setTextColor(Color.rgb(8, 29, 66))
            backgroundTintList = android.content.res.ColorStateList.valueOf(Color.rgb(239, 195, 104))
            setOnClickListener { loadCredits(force = true) }
        }
        val creditRow = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(8), dp(6), dp(8), dp(6))
            background = roundedBackground(Color.rgb(255, 253, 248), Color.rgb(226, 218, 202), 18, 1)
            addView(creditsStatus, LinearLayout.LayoutParams(0, -2, 1f))
            addView(creditsButton, LinearLayout.LayoutParams(dp(52), dp(48)))
        }
        addPanel(page, "اعتبار و وضعیت فاندای", creditRow)
        refresh = Button(this).apply {
            text = "اسکن دستی بازار   ⌕"; textSize = 16f
            typeface = android.graphics.Typeface.create("sans-serif", android.graphics.Typeface.BOLD)
            setTextColor(Color.rgb(8, 29, 66))
            backgroundTintList = android.content.res.ColorStateList.valueOf(Color.rgb(239, 195, 104))
            setPadding(dp(12), dp(8), dp(12), dp(8))
            setOnClickListener { startDailyScan() }
        }
        content = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(2), dp(8), dp(2), dp(4))
        }
        val scanBody = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            addView(refresh, LinearLayout.LayoutParams(-1, dp(52)))
            addView(content)
        }
        addPanel(page, "سیگنال‌ها و فرصت‌های بازار", scanBody)
        portfolioButton = Button(this).apply {
            text = "＋   افزودن نماد به سبد پایش"; textSize = 15f
            typeface = android.graphics.Typeface.create("sans-serif", android.graphics.Typeface.BOLD)
            setTextColor(Color.rgb(8, 29, 66))
            backgroundTintList = android.content.res.ColorStateList.valueOf(Color.rgb(239, 195, 104))
            setOnClickListener {
                val token = readToken()
                if (token.isNullOrBlank()) askPairingCode() else showAddPositionDialog(token)
            }
        }
        portfolioContainer = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(2), dp(4), dp(2), dp(6))
        }
        val portfolioBody = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            addView(portfolioContainer)
            addView(portfolioButton, LinearLayout.LayoutParams(-1, dp(52)))
        }
        addPanel(page, "سبد پایش من", portfolioBody)
        setContentView(ScrollView(this).apply { isFillViewport = true; addView(page) })
        if (readToken().isNullOrBlank()) askPairingCode() else {
            status.text = "اتصال امن برقرار است."
            startBackgroundPortfolioMonitoring()
            requestNotificationPermissionIfNeeded()
            loadCredits(force = true); loadSavedSignals(); loadPortfolio()
        }
    }


    private fun startBackgroundPortfolioMonitoring() {
        val constraints = Constraints.Builder()
            .setRequiredNetworkType(NetworkType.CONNECTED)
            .build()
        val request = PeriodicWorkRequestBuilder<PortfolioMonitorWorker>(1, TimeUnit.HOURS)
            .setConstraints(constraints)
            .build()
        WorkManager.getInstance(applicationContext).enqueueUniquePeriodicWork(
            PortfolioMonitorWorker.UNIQUE_WORK_NAME,
            ExistingPeriodicWorkPolicy.KEEP,
            request
        )
    }

    private fun requestNotificationPermissionIfNeeded() {
        if (Build.VERSION.SDK_INT < 33) return
        if (checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED) return
        val alreadyAsked = prefs.getBoolean("notification_permission_requested", false)
        if (!alreadyAsked) {
            prefs.edit().putBoolean("notification_permission_requested", true).apply()
            requestPermissions(arrayOf(android.Manifest.permission.POST_NOTIFICATIONS), 7401)
        }
    }

    private fun addPanel(parent: LinearLayout, heading: String, body: android.view.View) {
        val panel = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(14), dp(12), dp(14), dp(14))
            background = roundedBackground(Color.rgb(255, 253, 248), Color.rgb(225, 216, 198), 20, 1)
            elevation = dp(2).toFloat()
        }
        val title = TextView(this).apply {
            text = heading; textSize = 18f
            typeface = android.graphics.Typeface.create("sans-serif", android.graphics.Typeface.BOLD)
            setTextColor(Color.rgb(8, 29, 66))
            gravity = Gravity.RIGHT or Gravity.CENTER_VERTICAL
            setPadding(dp(6), dp(5), dp(6), dp(12))
        }
        panel.addView(title); panel.addView(body)
        val lp = LinearLayout.LayoutParams(-1, -2).apply { setMargins(0, 0, 0, dp(13)) }
        parent.addView(panel, lp)
    }

    private fun dp(value: Int): Int = (value * resources.displayMetrics.density + 0.5f).toInt()

    private fun roundedBackground(fill: Int, stroke: Int = Color.TRANSPARENT, radiusDp: Int = 18, strokeDp: Int = 0): android.graphics.drawable.GradientDrawable {
        return android.graphics.drawable.GradientDrawable().apply {
            shape = android.graphics.drawable.GradientDrawable.RECTANGLE
            cornerRadius = dp(radiusDp).toFloat()
            setColor(fill)
            if (strokeDp > 0) setStroke(dp(strokeDp), stroke)
        }
    }

    override fun onDestroy() {
        entryMonitorRunning = false
        try { entryStreamConnection?.disconnect() } catch (_: Exception) {}
        entryStreamConnection = null
        super.onDestroy()
    }

    private fun loadCredits(force: Boolean) {
        val token = readToken()
        if (token.isNullOrBlank()) {
            creditsStatus.text = "اعتبار FundAI: ابتدا اتصال امن را برقرار کن."
            return
        }

        val now = System.currentTimeMillis()
        val lastChecked = prefs.getLong("fundai_credits_checked_at", 0L)
        val cachedCredits = prefs.getInt("fundai_credits_value", -1)
        if (!force && cachedCredits >= 0 && now - lastChecked < 15 * 60 * 1000L) {
            val calls = prefs.getInt("fundai_used_today", -1)
            val spent = prefs.getInt("fundai_usage_credits_today", -1)
            creditsStatus.text = "اعتبار باقی‌مانده FundAI: $cachedCredits" +
                (if (spent >= 0) "\nاعتبار مصرف‌شده امروز: $spent" else "\nگزارش مصرف اعتباری امروز در دسترس نیست") +
                (if (calls >= 0) "\nتعداد درخواست امروز: $calls" else "") +
                "\nآخرین بررسی: داده ذخیره‌شده (کمتر از ۱۵ دقیقه)"
            return
        }

        creditsButton.isEnabled = false
        creditsStatus.text = "در حال دریافت موجودی اعتبار FundAI..."
        thread {
            try {
                val json = requestJson("/credits", "GET", token, null)
                if (json.optString("status") != "ok" || !json.has("credits")) {
                    throw Exception(json.optString("detail", "وضعیت اعتبار نامشخص است"))
                }
                val credits = json.optInt("credits", -1)
                val calls = json.optInt("used_today", -1)
                val spent = json.optInt("usage_today_credits", -1)
                val usageCalls = json.optInt("usage_today_calls", -1)
                val usageStatus = json.optString("usage_status", "unavailable")
                prefs.edit()
                    .putInt("fundai_credits_value", credits)
                    .putInt("fundai_used_today", calls)
                    .putInt("fundai_usage_credits_today", if (usageStatus == "ok") spent else -1)
                    .putLong("fundai_credits_checked_at", System.currentTimeMillis())
                    .apply()
                val breakdown = StringBuilder()
                val datasets = json.optJSONArray("usage_by_dataset") ?: org.json.JSONArray()
                for (i in 0 until datasets.length()) {
                    val item = datasets.optJSONObject(i) ?: continue
                    val dataset = item.optString("dataset", "نامشخص")
                    val datasetCredits = item.optInt("credits", 0)
                    if (datasetCredits > 0) {
                        breakdown.append("\n").append(dataset).append(": ").append(datasetCredits).append(" اعتبار")
                    }
                }
                runOnUiThread {
                    creditsButton.isEnabled = true
                    creditsStatus.text = "اعتبار باقی‌مانده FundAI: $credits" +
                        (if (usageStatus == "ok" && spent >= 0) "\nاعتبار مصرف‌شده امروز: $spent" else "\nگزارش مصرف اعتباری امروز در دسترس نیست") +
                        (if (calls >= 0) "\nتعداد درخواست امروز: $calls" else "") +
                        breakdown.toString() +
                        (if (credits <= 10) "\nهشدار: اعتبار کم است؛ اسکن کامل بازار را اجرا نکن." else "")
                }
            } catch (e: Exception) {
                runOnUiThread {
                    creditsButton.isEnabled = true
                    creditsStatus.text = "دریافت موجودی اعتبار ناموفق بود؛ موجودی قبلی تغییر نکرد.\nجزئیات: " + (e.message ?: "خطای نامشخص")
                }
            }
        }
    }

    // Load stored signals on app launch without calling FundAI or starting a market scan.
    private fun loadSavedSignals() {
        val token = readToken()
        if (token.isNullOrBlank()) return
        status.text = "در حال دریافت سیگنال‌های ذخیره‌شده..."
        refresh.isEnabled = false
        thread {
            loadSignals(token, "saved_only", "", JSONObject())
        }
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
                runOnUiThread {
                    startBackgroundPortfolioMonitoring()
                    requestNotificationPermissionIfNeeded()
                    status.text = "اتصال امن برقرار شد. پایش پس‌زمینه سبد نیز زمان‌بندی شد."
                }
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
        conn.readTimeout = 180000 // Allow up to 3 minutes for a full-market scan response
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
            val queueCandidates = mutableListOf<Pair<String, Long>>()
            val todayTehran = java.text.SimpleDateFormat("yyyy-MM-dd", java.util.Locale.US).apply {
                timeZone = java.util.TimeZone.getTimeZone("Asia/Tehran")
            }.format(java.util.Date())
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
                val todaySignals = mutableListOf<JSONObject>()
                val oldPendingSignals = mutableListOf<JSONObject>()
                val archivedSignals = mutableListOf<JSONObject>()
                for (i in 0 until rows.length()) {
                    val signal = rows.optJSONObject(i) ?: continue
                    val signalDate = signal.optString("signal_date")
                    when {
                        signalDate == todayTehran -> todaySignals.add(signal)
                        signal.optString("status") == "pending" -> oldPendingSignals.add(signal)
                        else -> archivedSignals.add(signal)
                    }
                }

                fun renderSignalSection(title: String, items: List<JSONObject>, oldWarning: Boolean = false) {
                    if (items.isEmpty()) return
                    addCard(title, if (oldWarning) "این موارد مربوط به روزهای قبل‌اند؛ وضعیت pending در پایگاه داده به معنی معتبر بودن زمان ورود امروز نیست. پیش از هر تصمیم باید دوباره بررسی شوند." else "${items.size} مورد")
                    for (r in items) {
                        val signalType = when (r.optString("signal_type")) {
                            "buy" -> "خرید"; "sell" -> "فروش"; else -> "نامشخص"
                        }
                        val reasons = r.optJSONArray("reason") ?: JSONArray()
                        val reasonText = (0 until reasons.length()).joinToString("\n") { "• " + reasons.optString(it) }
                        val waitingForQueue = (0 until reasons.length()).any {
                            reasons.optString(it).contains("صف خرید قفل است")
                        }
                        val signalStatus = if (waitingForQueue) {
                            "انتظار برای باز شدن صف خرید"
                        } else when (r.optString("status")) {
                            "pending" -> if (oldWarning) "قدیمی؛ نیازمند ارزیابی مجدد" else "در انتظار ارزیابی"
                            "completed" -> "ارزیابی تکمیل شده"
                            else -> r.optString("status")
                        }
                        if (!oldWarning && r.optString("signal_type") == "buy" && r.optString("status") == "pending") {
                            queueCandidates.add(Pair(r.optString("symbol"), r.optLong("entry_price")))
                        }
                        addCard(
                            r.optString("symbol") + " - " + signalType,
                            "تاریخ: " + r.optString("signal_date") +
                            "\nقیمت ورود: " + r.optLong("entry_price") + " ریال" +
                            "\nامتیاز: " + r.optInt("score") + "/15" +
                            "\nوضعیت: " + signalStatus + "\n\n" + reasonText
                        )
                        if (!oldWarning && r.optString("signal_type") == "buy") {
                            val analyze = Button(this).apply {
                                text = "تحلیل بنیادی قبل از خرید"
                                setOnClickListener { requestFundamentalEstimate(token, r.optString("symbol")) }
                            }
                            content.addView(analyze)
                        }
                    }
                }

                if (rows.length() == 0) {
                    addCard("سیگنالی یافت نشد", "در آخرین بررسی، سیگنال معتبری ذخیره نشده است.")
                } else {
                    renderSignalSection("سیگنال‌های امروز", todaySignals)
                    if (todaySignals.isEmpty()) {
                        addCard("بدون سیگنال جدید امروز", "هیچ سیگنالی با تاریخ امروز ثبت نشده است؛ موارد قدیمی پیشنهاد ورود امروز نیستند.")
                    }
                }
                if (queueCandidates.isNotEmpty()) {
                    val monitorButton = Button(this).apply {
                        text = "شروع پایش زنده صف و قیمت (حدود ۱ اعتبار برای ۱ تا ۵ نماد در روز)"
                        setOnClickListener {
                            if (entryMonitorRunning) {
                                stopEntryMonitor("پایش زنده متوقف شد.")
                            } else {
                                startEntryMonitor(queueCandidates.toList())
                            }
                        }
                    }
                    entryMonitorButton = monitorButton
                    content.addView(monitorButton)
                    maybeAutoStartEntryMonitor(queueCandidates)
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



    private fun stopEntryMonitor(message: String) {
        entryMonitorRunning = false
        if (message.isNotBlank()) entryGeneralStatus = message
        try { entryStreamConnection?.disconnect() } catch (_: Exception) {}
        entryStreamConnection = null
        runOnUiThread {
            entryMonitorButton?.text = "شروع دوباره پایش زنده صف خرید"
            if (message.isNotBlank()) {
                refreshEntryMonitorStatus()
            }
        }
    }

    private fun maybeAutoStartEntryMonitor(candidates: List<Pair<String, Long>>) {
        if (entryMonitorRunning || candidates.isEmpty() || candidates.size > 5) return
        val tehran = java.util.Calendar.getInstance(java.util.TimeZone.getTimeZone("Asia/Tehran"))
        val day = tehran.get(java.util.Calendar.DAY_OF_WEEK)
        val hour = tehran.get(java.util.Calendar.HOUR_OF_DAY)
        val minute = tehran.get(java.util.Calendar.MINUTE)
        val marketDay = day in listOf(
            java.util.Calendar.SATURDAY,
            java.util.Calendar.SUNDAY,
            java.util.Calendar.MONDAY,
            java.util.Calendar.TUESDAY,
            java.util.Calendar.WEDNESDAY
        )
        val withinMarketHours = hour >= 9 && (hour < 13 || (hour == 13 && minute <= 10))
        if (!marketDay || !withinMarketHours) return
        val today = java.text.SimpleDateFormat("yyyy-MM-dd", java.util.Locale.US).apply {
            timeZone = java.util.TimeZone.getTimeZone("Asia/Tehran")
        }.format(java.util.Date())
        if (prefs.getString("auto_entry_monitor_started_date", "") == today) return
        entryStatusText?.text = "سیگنال‌های امروز شناسایی شدند؛ پایش خودکار صف و قیمت در حال اتصال است (حداکثر حدود ۱ اعتبار برای ۱ تا ۵ نماد در روز)."
        startEntryMonitor(candidates)
    }

    private fun startEntryMonitor(candidates: List<Pair<String, Long>>) {
        entrySymbolMessages.clear()
        entrySymbolStatusTexts.clear()
        entryExpiredSymbols.clear()
        candidates.forEach { entrySymbolMessages[it.first] = "\${it.first}: در انتظار اولین داده زنده..." }
        entryGeneralStatus = "در حال اتصال امن به داده عرضه و تقاضا..."
        val token = readToken()
        if (token.isNullOrBlank()) { askPairingCode(); return }
        if (candidates.isEmpty() || candidates.size > 5) {
            addCard("پایش صف خرید", "برای کنترل هزینه، حداکثر ۵ نماد در هر نوبت پشتیبانی می‌شود.")
            return
        }

        entryMarketOpen = false
        entryMarketStale = false
        entryMonitorRunning = true
        entryMonitorButton?.text = "توقف پایش زنده صف خرید"

        // بخش اول: پنل ثابت وضعیت کلی اتصال و بازار.
        val currentCard = entryStatusCard
        val currentText = entryStatusText
        if (currentCard == null || currentText == null || currentCard.parent !== content) {
            val statusCard = LinearLayout(this).apply {
                orientation = LinearLayout.VERTICAL
                setPadding(18, 16, 18, 16)
                setBackgroundColor(Color.WHITE)
            }
            val heading = TextView(this).apply {
                text = "وضعیت کلی پایش زنده"
                textSize = 18f
                setTextColor(Color.rgb(20, 70, 110))
            }
            val detail = TextView(this).apply {
                textSize = 14f
                setTextColor(Color.DKGRAY)
                setPadding(0, 8, 0, 0)
            }
            statusCard.addView(heading)
            statusCard.addView(detail)
            val lp = LinearLayout.LayoutParams(-1, -2)
            lp.setMargins(0, 10, 0, 0)
            content.addView(statusCard, lp)
            entryStatusCard = statusCard
            entryStatusText = detail
        }

        // بخش دوم: هر نماد کارت مستقل دارد و پیام نمادهای دیگر را بازنویسی نمی‌کند.
        for (candidate in candidates) {
            val symbol = candidate.first
            val card = LinearLayout(this).apply {
                orientation = LinearLayout.VERTICAL
                setPadding(18, 14, 18, 14)
                setBackgroundColor(Color.WHITE)
            }
            val heading = TextView(this).apply {
                text = symbol
                textSize = 17f
                setTextColor(Color.rgb(20, 70, 110))
            }
            val detail = TextView(this).apply {
                text = entrySymbolMessages[symbol] ?: "در انتظار داده زنده..."
                textSize = 14f
                setTextColor(Color.DKGRAY)
                setPadding(0, 6, 0, 0)
            }
            card.addView(heading)
            card.addView(detail)
            val lp = LinearLayout.LayoutParams(-1, -2)
            lp.setMargins(0, 8, 0, 0)
            content.addView(card, lp)
            entrySymbolStatusTexts[symbol] = detail
        }
        refreshEntryMonitorStatus()

        thread {
            try {
                val symbols = candidates.joinToString(",") { it.first }
                val encoded = java.net.URLEncoder.encode(symbols, "UTF-8")
                val conn = URL(Config.BASE_URL.trimEnd('/') + "/entry-stream?symbols=" + encoded)
                    .openConnection() as HttpURLConnection
                entryStreamConnection = conn
                conn.connectTimeout = 20000
                conn.readTimeout = 0
                conn.requestMethod = "GET"
                conn.setRequestProperty("Accept", "text/event-stream")
                conn.setRequestProperty("Cache-Control", "no-cache")
                conn.setRequestProperty("Authorization", "Bearer " + token)
                val code = conn.responseCode
                if (code in 200..299) {
                    val today = java.text.SimpleDateFormat("yyyy-MM-dd", java.util.Locale.US).apply {
                        timeZone = java.util.TimeZone.getTimeZone("Asia/Tehran")
                    }.format(java.util.Date())
                    prefs.edit().putString("auto_entry_monitor_started_date", today).apply()
                    entryGeneralStatus = "اتصال برقرار شد؛ در انتظار وضعیت بازار و داده نمادها..."
                    refreshEntryMonitorStatus()
                }
                if (code !in 200..299) {
                    val error = conn.errorStream?.bufferedReader()?.use { it.readText() } ?: "HTTP $code"
                    throw Exception(error)
                }

                var eventName = "message"
                val data = StringBuilder()
                conn.inputStream.bufferedReader(Charsets.UTF_8).use { reader ->
                    while (entryMonitorRunning) {
                        val line = reader.readLine() ?: break
                        when {
                            line.startsWith("event:") -> eventName = line.substringAfter(":").trim()
                            line.startsWith("data:") -> {
                                if (data.isNotEmpty()) data.append("\n")
                                data.append(line.substringAfter(":").trim())
                            }
                            line.isEmpty() -> {
                                if (data.isNotEmpty()) handleEntryStreamEvent(eventName, data.toString(), candidates)
                                eventName = "message"
                                data.clear()
                            }
                        }
                    }
                }
                if (entryMonitorRunning) {
                    entryGeneralStatus = "ارتباط پایش زنده قطع شد؛ برای ادامه، پایش را دوباره شروع کن."
                    refreshEntryMonitorStatus()
                }
            } catch (e: Exception) {
                if (entryMonitorRunning) {
                    val detail = e.message ?: "خطای نامشخص"
                    entryGeneralStatus = "خطا در اتصال پایش زنده: $detail\nهیچ سفارشی ثبت نشده است."
                    refreshEntryMonitorStatus()
                }
            } finally {
                entryMonitorRunning = false
                try { entryStreamConnection?.disconnect() } catch (_: Exception) {}
                entryStreamConnection = null
                runOnUiThread {
                    entryMonitorButton?.text = "شروع دوباره پایش زنده صف خرید"
                    refreshEntryMonitorStatus()
                }
            }
        }
    }

    private fun buildEntryMonitorStatusText(): String {
        return entryGeneralStatus +
            "\n\nاین پایش فقط هشدار تحلیلی است و هیچ سفارشی ثبت نمی‌کند."
    }

    private fun refreshEntryMonitorStatus() {
        val text = buildEntryMonitorStatusText()
        runOnUiThread { entryStatusText?.text = text }
    }

    private fun refreshEntrySymbolStatus(symbol: String) {
        val message = entrySymbolMessages[symbol] ?: return
        runOnUiThread { entrySymbolStatusTexts[symbol]?.text = message }
    }

    private fun handleEntryStreamEvent(
        eventName: String,
        rawData: String,
        candidates: List<Pair<String, Long>>
    ) {
        try {
            val payload = JSONObject(rawData)
            if (eventName == "error") {
                val detail = payload.optString("detail", payload.optString("error", "خطای جریان زنده"))
                entryGeneralStatus = "خطای پایش زنده: $detail"
                refreshEntryMonitorStatus()
                return
            }
            if (eventName == "status") {
                val marketOpen = payload.optBoolean("market_open", false)
                val staleValue = payload.opt("stale")
                val stale = staleValue == true || (staleValue is String && staleValue.isNotBlank() && staleValue != "false")
                entryMarketOpen = marketOpen
                entryMarketStale = stale
                val delay = payload.optInt("delay_minutes", 1)
                val message = when {
                    stale -> "داده عرضه و تقاضا تازه نیست؛ هیچ وضعیت ورود صادر نمی‌شود."
                    !marketOpen -> "بازار هنوز باز نیست یا ساعت معاملات تمام شده است؛ پایش در انتظار داده بازار است."
                    else -> "اتصال برقرار است؛ تأخیر داده حدود $delay دقیقه است. در انتظار تغییر صف نمادها..."
                }
                entryGeneralStatus = message
                refreshEntryMonitorStatus()
                return
            }
            if (eventName != "depth") return

            val symbol = payload.optString("symbol")
            val entryPrice = candidates.firstOrNull { it.first == symbol }?.second ?: 0L
            val buyQueue = payload.opt("buy_queue")
            val asks = payload.optJSONArray("asks") ?: JSONArray()
            val bidValue = payload.optDouble("bid_value_rial", 0.0)
            val askValue = payload.optDouble("ask_value_rial", 0.0)
            val readAt = payload.optString("read_at_jalali_time", payload.optString("read_at", "نامشخص"))
            val sessionOpen = payload.optBoolean("session_open", entryMarketOpen)
            val message = when {
                entryMarketStale -> "$symbol: داده عرضه و تقاضا تازه نیست؛ هیچ ورود تأیید نمی‌شود."
                !entryMarketOpen || !sessionOpen -> "$symbol: نماد در حال معامله نیست؛ منتظر باز شدن بازار می‌مانیم."
                buyQueue == true ->
                    "$symbol: صف خرید هنوز قفل است؛ منتظر می‌مانیم."
                asks.length() == 0 ->
                    if (buyQueue == JSONObject.NULL || buyQueue == null)
                        "$symbol: وضعیت صف هنوز مشخص نیست و فروشنده‌ای دیده نمی‌شود؛ برای احتیاط ورود نکن."
                    else
                        "$symbol: صف خرید باز شده، اما فعلاً سفارش فروش قابل مشاهده نیست."
                else -> {
                    val bestAsk = asks.optJSONObject(0)?.optDouble("price_rial", 0.0) ?: 0.0
                    val premium = if (entryPrice > 0) (bestAsk / entryPrice - 1.0) * 100.0 else 999.0
                    val ratio = if (askValue > 0) bidValue / askValue else if (bidValue > 0) 99.0 else 0.0
                    when {
                        bestAsk <= 0 -> "$symbol: قیمت بهترین فروشنده معتبر نیست؛ ورود تأیید نشد."
                        symbol in entryExpiredSymbols -> "$symbol: محدوده ورود سیگنال قبلی از دست رفته است؛ حتی اگر قیمت دوباره پایین بیاید، این سیگنال برای ورود معتبر نمی‌شود. ورود نکن؛ باید سیگنال تازه و ارزیابی جدید صادر شود."
                        premium > 1.0 -> {
                            entryExpiredSymbols.add(symbol)
                            "$symbol: قیمت بهترین فروشنده " + bestAsk.toLong() + " ریال و " + String.format(java.util.Locale.US, "%.2f", premium) + "٪ بالاتر از قیمت سیگنال است؛ فرصت ورود مناسب از دست رفته و سیگنال قبلی منقضی شد. ورود دیرهنگام نکن؛ نیاز به سیگنال تازه است."
                        }
                        ratio < 1.0 -> "$symbol: صف باز شده، اما ارزش سفارش‌های خرید هنوز از فروش کمتر است؛ ورود تأیید نشد."
                        else -> "$symbol: شرایط اولیه ورود برقرار است. بهترین عرضه " +
                            bestAsk.toLong() + " ریال، فاصله از قیمت سیگنال " +
                            String.format(java.util.Locale.US, "%.2f", premium) +
                            "٪ و نسبت ارزش خرید به فروش " +
                            String.format(java.util.Locale.US, "%.2f", ratio) +
                            " است. پیش از سفارش، خودت تابلو را هم بررسی کن."
                    }
                }
            }
            entrySymbolMessages[symbol] = "$message\nآخرین داده: $readAt"
            refreshEntrySymbolStatus(symbol)
        } catch (e: Exception) {
            entryGeneralStatus = "خواندن داده پایش زنده ناموفق بود؛ تا دریافت داده معتبر هیچ ورود تأیید نمی‌شود."
            refreshEntryMonitorStatus()
        }
    }

    private fun loadPortfolio() {
        val token = readToken()
        if (token.isNullOrBlank()) { askPairingCode(); return }
        status.text = "در حال بروزرسانی پایش سبد..."
        thread {
            try {
                val json = requestJson("/portfolio", "GET", token, null)
                val rows = json.optJSONArray("positions") ?: JSONArray()
                val monitor = json.optJSONObject("portfolio_monitor")
                runOnUiThread {
                    portfolioContainer.removeAllViews()
                    if (monitor != null && monitor.optString("detail").isNotBlank()) {
                        val summary = TextView(this).apply {
                            text = monitor.optString("detail")
                            textSize = 13f
                            setTextColor(Color.rgb(70, 75, 88))
                            setPadding(8, 4, 8, 12)
                        }
                        portfolioContainer.addView(summary)
                    }
                    if (rows.length() == 0) {
                        val empty = TextView(this).apply {
                            text = "هنوز سهمی در سبد پایش ثبت نشده است."
                            textSize = 15f
                            setTextColor(Color.DKGRAY)
                            setPadding(12, 18, 12, 18)
                        }
                        portfolioContainer.addView(empty)
                    }
                    for (i in 0 until rows.length()) {
                        val row = rows.getJSONObject(i)
                        val id = row.optLong("id")
                        val symbol = row.optString("symbol")
                        val currentPrice = row.optDouble("current_price_rial", 0.0)
                        val monitorStatus = when (row.optString("monitor_status")) {
                            "data_unavailable" -> "داده پایش فعلاً در دسترس نیست"
                            "symbol_not_found" -> "نماد در فهرست داده پیدا نشد"
                            else -> row.optString("alert_text").ifBlank { row.optString("monitor_status", "پایش فعال") }
                        }
                        val details = LinearLayout(this).apply {
                            orientation = LinearLayout.VERTICAL
                            setPadding(14, 14, 14, 14)
                            background = roundedBackground(Color.rgb(250, 247, 239), Color.rgb(205, 176, 112), 18, 1)
                        }
                        val name = TextView(this).apply {
                            text = symbol
                            textSize = 20f
                            setTextColor(Color.rgb(8, 29, 66))
                        }
                        val price = TextView(this).apply {
                            text = if (currentPrice > 0) "قیمت فعلی: ${currentPrice.toLong()} ریال" else "قیمت فعلی: هنوز دریافت نشده"
                            textSize = 15f
                            setTextColor(Color.rgb(35, 45, 60))
                            setPadding(0, 6, 0, 4)
                        }
                        val state = TextView(this).apply {
                            text = "وضعیت پایش: $monitorStatus"
                            textSize = 14f
                            setTextColor(if (row.optInt("sell_score", 0) >= 8) Color.rgb(170, 45, 35) else Color.rgb(25, 115, 65))
                            setPadding(0, 4, 0, 4)
                        }
                        details.addView(name)
                        details.addView(price)
                        details.addView(state)
                        if (currentPrice > 0) {
                            val score = TextView(this).apply {
                                text = "قدرت هشدار فروش: ${row.optInt("sell_score", 0)}/${row.optInt("sell_score_max", 12)}"
                                textSize = 13f
                                setTextColor(Color.rgb(70, 75, 88))
                            }
                            details.addView(score)
                            val reasons = row.optString("sell_reasons_text")
                            if (reasons.isNotBlank()) {
                                details.addView(TextView(this).apply {
                                    text = "دلایل بررسی: $reasons"
                                    textSize = 13f
                                    setTextColor(Color.rgb(70, 75, 88))
                                    setPadding(0, 4, 0, 0)
                                })
                            }
                            val marketDate = row.optString("market_date_jalali", row.optString("market_date"))
                            if (marketDate.isNotBlank()) details.addView(TextView(this).apply {
                                text = "تاریخ داده: $marketDate"
                                textSize = 12f
                                setTextColor(Color.GRAY)
                            })
                        }
                        val actions = LinearLayout(this).apply {
                            orientation = LinearLayout.HORIZONTAL
                            gravity = Gravity.CENTER
                        }
                        val remove = Button(this).apply {
                            text = "حذف از پایش"
                            setTextColor(Color.rgb(170, 45, 35))
                            setOnClickListener { confirmRemovePosition(token, id, symbol) }
                        }
                        val sell = Button(this).apply {
                            text = "ثبت فروش"
                            setOnClickListener { showClosePositionDialog(token, id, symbol) }
                        }
                        val fundamental = Button(this).apply {
                            text = "تحلیل عمیق"
                            setOnClickListener { requestFundamentalEstimate(token, symbol) }
                        }
                        actions.addView(remove, LinearLayout.LayoutParams(0, -2, 1f))
                        actions.addView(sell, LinearLayout.LayoutParams(0, -2, 1f))
                        actions.addView(fundamental, LinearLayout.LayoutParams(0, -2, 1f))
                        details.addView(actions)
                        val cardLp = LinearLayout.LayoutParams(-1, -2)
                        cardLp.setMargins(0, 6, 0, 10)
                        portfolioContainer.addView(details, cardLp)
                    }
                    status.text = "پایش سبد بروزرسانی شد."
                }
            } catch (e: Exception) {
                runOnUiThread {
                    status.text = "دریافت سبد پایش ناموفق بود: ${e.message ?: "خطای نامشخص"}"
                }
            }
        }
    }

    private fun confirmRemovePosition(token: String, id: Long, symbol: String) {
        AlertDialog.Builder(this)
            .setTitle("حذف $symbol از پایش")
            .setMessage("این نماد از سبد پایش فعال خارج می‌شود؛ سابقه خرید به‌عنوان فروش ثبت نمی‌شود.")
            .setNegativeButton("انصراف", null)
            .setPositiveButton("حذف از پایش") { _, _ ->
                thread {
                    try {
                        requestJson("/portfolio/remove-position", "POST", token, JSONObject().put("id", id))
                        runOnUiThread { loadPortfolio() }
                    } catch (e: Exception) {
                        runOnUiThread { status.text = "حذف از پایش ناموفق بود: ${e.message ?: "خطای نامشخص"}" }
                    }
                }
            }.show()
    }

    private fun requestFundamentalEstimate(token: String, symbol: String) {
        status.text = "در حال برآورد رایگان هزینه تحلیل $symbol..."
        thread {
            try {
                val encoded = URLEncoder.encode(symbol, "UTF-8")
                val estimate = requestJson("/analysis/fundamental/estimate?symbol=$encoded", "GET", token, null)
                runOnUiThread {
                    val credits = estimate.optInt("estimated_credits")
                    val remaining = estimate.optInt("credits_remaining")
                    val industry = estimate.optString("industry", "نامشخص")
                    val breakdown = estimate.optJSONObject("cost_breakdown") ?: JSONObject()
                    val detail = "صنعت: $industry\nهزینه برآوردی: $credits اعتبار\nموجودی فعلی: $remaining اعتبار\n\n" +
                        "جزئیات: نسبت‌ها ${breakdown.optInt("ratios")}، صورت‌های مالی ${breakdown.optInt("statements_ttm")}، فروش ماهانه ${breakdown.optInt("sales_raw")}، قیمت ${breakdown.optInt("prices")}، تکنیکال ${breakdown.optInt("technical")} اعتبار.\n\n" +
                        "این درخواست فقط برآورد رایگان بود و هنوز اعتباری مصرف نشده است. با تأیید شما تحلیل اجرا می‌شود."
                    val builder = AlertDialog.Builder(this).setTitle("تحلیل عمیق $symbol").setMessage(detail).setNegativeButton("انصراف", null)
                    if (estimate.optBoolean("can_run", false)) builder.setPositiveButton("شروع تحلیل") { _, _ -> runFundamentalAnalysis(token, symbol, credits) }
                    else builder.setPositiveButton("متوجه شدم", null)
                    builder.show()
                }
            } catch (e: Exception) { runOnUiThread { status.text = "برآورد هزینه ناموفق بود."; addCard("خطا", e.message ?: "خطای نامشخص") } }
        }
    }

    private fun runFundamentalAnalysis(token: String, symbol: String, maxCredits: Int) {
        status.text = "در حال تحلیل بنیادی، صنعت، نقدشوندگی و ریسک $symbol..."
        thread {
            try {
                val body = JSONObject().put("symbol", symbol).put("max_credits", maxCredits)
                val result = requestJson("/analysis/fundamental", "POST", token, body)
                runOnUiThread {
                    status.text = "گزارش تحلیل عمیق $symbol"
                    content.removeAllViews()
                    content.addView(Button(this).apply { text = "بازگشت به سبد سهام"; setOnClickListener { loadPortfolio() } })
                    addCard("جمع‌بندی", result.optString("assessment", "ارزیابی دریافت شد") + "\nامتیاز بنیادی: ${result.optInt("fundamental_score")}/${result.optInt("fundamental_score_max")}\nصنعت: ${result.optString("industry", "نامشخص")}")
                    val metrics = result.optJSONObject("metrics") ?: JSONObject()
                    fun metric(key: String, label: String, suffix: String = ""): String = if (metrics.isNull(key)) "$label: داده موجود نیست" else "$label: ${metrics.optDouble(key)}$suffix"
                    addCard("ارزش‌گذاری و سودآوری", metric("pe_ttm", "P/E") + "\n" + metric("ps_ttm", "P/S") + "\n" + metric("pb", "P/B") + "\n" + metric("roe_ttm_pct", "ROE", "٪") + "\n" + metric("roa_ttm_pct", "ROA", "٪") + "\n" + metric("gross_margin_ttm_pct", "حاشیه سود ناخالص", "٪") + "\n" + metric("net_margin_ttm_pct", "حاشیه سود خالص", "٪") + "\n" + metric("eps_ttm_rial", "EPS چهار فصل اخیر", " ریال"))
                    addCard("روند فروش و کیفیت سود", metric("sales_growth_latest_vs_oldest_pct", "تغییر فروش سه ماه اخیر", "٪") + "\n" + metric("ocf_to_net_profit_ttm", "نسبت جریان نقد عملیاتی به سود") + "\n" + metric("operating_cash_flow_ttm_million_rial", "جریان نقد عملیاتی", " میلیون ریال") + "\n" + metric("debt_to_equity", "نسبت بدهی به حقوق صاحبان سهام"))
                    addCard("نقدشوندگی و ریسک", metric("average_daily_traded_value_rial", "میانگین ارزش معاملات روزانه", " ریال") + "\n" + metric("daily_return_volatility_pct", "نوسان روزانه اخیر", "٪"))
                    addCard("وضعیت تکنیکال", metric("rsi_14", "RSI") + "\n" + metric("adx_14", "قدرت روند ADX") + "\n" + metric("macd_histogram_rial", "هیستوگرام MACD", " ریال") + "\n" + metric("atr_14_rial", "ATR ۱۴ روزه", " ریال") + "\n" + metric("sma_20_rial", "میانگین ۲۰ روزه", " ریال") + "\n" + metric("ema_20_rial", "میانگین نمایی ۲۰ روزه", " ریال"))
                    val technicalAssessment = result.optJSONObject("technical_assessment") ?: JSONObject()
                    val technicalSignals = technicalAssessment.optJSONArray("signals") ?: JSONArray()
                    val technicalSummary = technicalAssessment.optString("summary", "جمع‌بندی تکنیکال موجود نیست")
                    addCard("برداشت از شاخص‌های تکنیکال", technicalSummary + if (technicalSignals.length() > 0) "\n" + (0 until technicalSignals.length()).joinToString("\n") { "• " + technicalSignals.optString(it) } else "")
                    val dataQuality = result.optJSONObject("data_quality") ?: JSONObject()
                    addCard("کیفیت و پوشش داده", "شاخص‌های دارای داده: ${dataQuality.optInt("available_metrics")}/${dataQuality.optInt("total_metrics")}\nپوشش داده: ${dataQuality.optDouble("coverage_pct")}٪\nشاخص‌های امتیازدهی‌شده: ${dataQuality.optInt("fundamental_scored_metrics")}\n" + dataQuality.optString("note"))
                    val industryProfile = result.optJSONObject("industry_profile") ?: JSONObject()
                    addCard("روش امتیازدهی صنعت", industryProfile.optString("note", "توضیح روش امتیازدهی موجود نیست"))
                    val statements = result.optJSONArray("financial_statement_highlights") ?: JSONArray()
                    val statementText = (0 until statements.length()).joinToString("\n") {
                        val item = statements.optJSONObject(it) ?: JSONObject()
                        "• ${item.optString("title")} (${item.optString("period")}): ${item.optString("value")} ${item.optString("unit")}"
                    }
                    addCard("اقلام اصلی صورت سود و زیان چهار فصل اخیر", statementText.ifBlank { "اقلام صورت مالی در دسترس نبود." })
                    val positives = result.optJSONArray("positive_factors") ?: JSONArray()
                    addCard("نکات مثبت", (0 until positives.length()).joinToString("\n") { "• " + positives.optString(it) }.ifBlank { "داده کافی برای تأیید نکته مثبت وجود ندارد." })
                    val risks = result.optJSONArray("risk_flags") ?: JSONArray()
                    addCard("هشدارهای ریسک", (0 until risks.length()).joinToString("\n") { "• " + risks.optString(it) }.ifBlank { "هشدار مشخصی استخراج نشد؛ این به معنی بی‌ریسک بودن سهم نیست." })
                    val peers = result.optJSONArray("industry_peers") ?: JSONArray()
                    val peerText = (0 until peers.length()).joinToString("\n") { val p = peers.optJSONObject(it) ?: JSONObject(); "• ${p.optString("symbol")} - ${p.optString("name")}" }
                    addCard("شرکت‌های هم‌صنعت", "تعداد: ${result.optInt("industry_peer_count")}\n$peerText\nفهرست هم‌صنعتی‌هاست؛ رتبه‌بندی عددی هنوز انجام نشده است.")
                    addCard("هزینه و تازگی داده", "برآورد: ${result.optInt("credits_estimated")} اعتبار\nمصرف واقعی: ${result.optInt("credits_charged")} اعتبار\nمانده: ${result.optString("credits_remaining", "نامشخص")}\n" + result.optString("note"))
                }
            } catch (e: Exception) { runOnUiThread { status.text = "تحلیل عمیق کامل نشد."; addCard("خطا", e.message ?: "خطای نامشخص") } }
        }
    }
    private fun showAddPositionDialog(token: String) {
        val fields = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(24, 8, 24, 0)
        }
        fun field(hintText: String, numeric: Boolean = false): EditText {
            return EditText(this).apply {
                hint = hintText
                if (numeric) inputType = android.text.InputType.TYPE_CLASS_NUMBER or android.text.InputType.TYPE_NUMBER_FLAG_DECIMAL
                fields.addView(this)
            }
        }
        val symbol = field("نماد (مثلاً فولاد)")
        val quantity = field("تعداد سهم", true)
        val price = field("قیمت خرید به ریال", true)
        val dialog = AlertDialog.Builder(this).setTitle("افزودن سهم به سبد پایش")
            .setView(fields)
            .setNegativeButton("انصراف", null)
            .setPositiveButton("افزودن", null)
            .create()
        dialog.setOnShowListener {
            dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener {
                val symbolValue = symbol.text.toString().trim()
                val quantityValue = quantity.text.toString().trim().toDoubleOrNull()
                val priceValue = price.text.toString().trim().toDoubleOrNull()
                when {
                    symbolValue.isBlank() -> { symbol.error = "نماد را وارد کن"; symbol.requestFocus() }
                    quantityValue == null || quantityValue <= 0 -> { quantity.error = "تعداد باید بیشتر از صفر باشد"; quantity.requestFocus() }
                    priceValue == null || priceValue <= 0 -> { price.error = "قیمت خرید باید بیشتر از صفر باشد"; price.requestFocus() }
                    else -> {
                        val body = JSONObject().put("symbol", symbolValue).put("quantity", quantityValue).put("buy_price", priceValue)
                        dialog.getButton(AlertDialog.BUTTON_POSITIVE).isEnabled = false
                        thread {
                            try {
                                requestJson("/portfolio", "POST", token, body)
                                runOnUiThread { dialog.dismiss(); loadPortfolio() }
                            } catch (e: Exception) {
                                runOnUiThread {
                                    dialog.getButton(AlertDialog.BUTTON_POSITIVE).isEnabled = true
                                    status.text = "افزودن نماد ناموفق بود: ${e.message ?: "خطای نامشخص"}"
                                }
                            }
                        }
                    }
                }
            }
        }
        dialog.show()
    }

    private fun showClosePositionDialog(token: String, id: Long, symbol: String) {
        val input = EditText(this).apply {
            hint = "قیمت فروش به ریال"
            inputType = android.text.InputType.TYPE_CLASS_NUMBER or android.text.InputType.TYPE_NUMBER_FLAG_DECIMAL
        }
        val dialog = AlertDialog.Builder(this).setTitle("ثبت فروش $symbol")
            .setMessage("قیمت واقعی فروش را وارد کن تا سود یا زیان معامله محاسبه شود.")
            .setView(input)
            .setNegativeButton("انصراف", null)
            .setPositiveButton("ثبت فروش", null)
            .create()
        dialog.setOnShowListener {
            dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener {
                val sellPrice = input.text.toString().trim().toDoubleOrNull()
                if (sellPrice == null || sellPrice <= 0) {
                    input.error = "قیمت فروش باید بیشتر از صفر باشد"
                    input.requestFocus()
                } else {
                    val body = JSONObject().put("id", id).put("sell_price", sellPrice)
                    dialog.getButton(AlertDialog.BUTTON_POSITIVE).isEnabled = false
                    thread {
                        try {
                            requestJson("/portfolio/close", "POST", token, body)
                            runOnUiThread { dialog.dismiss(); loadPortfolio() }
                        } catch (e: Exception) {
                            runOnUiThread {
                                dialog.getButton(AlertDialog.BUTTON_POSITIVE).isEnabled = true
                                addCard("ثبت فروش ناموفق بود", e.message ?: "خطای نامشخص")
                            }
                        }
                    }
                }
            }
        }
        dialog.show()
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
            setPadding(dp(16), dp(14), dp(16), dp(14))
            background = roundedBackground(Color.rgb(255, 253, 248), Color.rgb(226, 218, 202), 17, 1)
        }
        val h = TextView(this).apply {
            text = heading; textSize = 17f
            typeface = android.graphics.Typeface.create("sans-serif", android.graphics.Typeface.BOLD)
            setTextColor(Color.rgb(8, 29, 66))
        }
        val d = TextView(this).apply {
            text = detail; textSize = 14f; setTextColor(Color.rgb(64, 68, 76))
            setPadding(0, dp(8), 0, 0); setLineSpacing(dp(2).toFloat(), 1f)
        }
        box.addView(h); box.addView(d)
        val lp = LinearLayout.LayoutParams(-1, -2).apply { setMargins(0, dp(8), 0, 0) }
        content.addView(box, lp)
    }
}