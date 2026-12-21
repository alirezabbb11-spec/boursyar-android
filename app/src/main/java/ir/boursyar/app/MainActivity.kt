package ir.boursyar.app

import android.app.Activity
import android.os.Bundle
import android.graphics.Color
import android.view.Gravity
import android.widget.*
import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import kotlin.concurrent.thread

class MainActivity : Activity() {

    private lateinit var status: TextView
    private lateinit var content: LinearLayout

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

        status = TextView(this).apply {
            text = "برای دریافت تحلیل بازار دکمه زیر را بزنید."
            textSize = 14f
            setPadding(4, 22, 4, 18)
            setTextColor(Color.DKGRAY)
        }

        val refresh = Button(this).apply {
            text = "دریافت تحلیل جدید"
            setOnClickListener {
                loadSignals()
            }
        }

        content = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
        }

        page.addView(title)
        page.addView(status)
        page.addView(refresh)
        page.addView(content)

        setContentView(
            ScrollView(this).apply {
                addView(page)
            }
        )
    }

    private fun loadSignals() {

        status.text = "در حال دریافت اطلاعات بازار..."
        content.removeAllViews()

        thread {
            try {
                val conn = URL(
                    Config.BASE_URL.trimEnd('/') + "/signals"
                ).openConnection() as HttpURLConnection

                conn.connectTimeout = 20000
                conn.readTimeout = 30000
                conn.requestMethod = "GET"

                val body = conn.inputStream
                    .bufferedReader()
                    .use { it.readText() }

                conn.disconnect()

                val json = JSONObject(body)
                val rows = json.optJSONArray("signals") ?: JSONArray()

                runOnUiThread {

                    status.text =
                        "تعداد سیگنال‌ها: ${rows.length()}"

                    if (rows.length() == 0) {
                        addCard(
                            "سیگنالی یافت نشد",
                            "اطلاعات بازار را دوباره بررسی کنید."
                        )
                    }

                    for (i in 0 until rows.length()) {

                        val r = rows.getJSONObject(i)

val signalType = when (r.optString("signal_type")) {
    "buy" -> "خرید"
    "sell" -> "فروش"
    else -> "نامشخص"
}

val reasons = r.optJSONArray("reason") ?: JSONArray()

val reasonText = (0 until reasons.length()).joinToString("\n") {
    "• ${reasons.optString(it)}"
}

val signalStatus = when (r.optString("status")) {
    "pending" -> "در انتظار ارزیابی"
    "completed" -> "ارزیابی تکمیل شده"
    else -> r.optString("status")
}

addCard(
    "${r.optString("symbol")} - $signalType",
    "تاریخ: ${r.optString("signal_date")}\n" +
    "قیمت ورود: ${r.optLong("entry_price")} ریال\n" +
    "امتیاز: ${r.optInt("score")}/15\n" +
    "وضعیت: $signalStatus\n\n" +
    reasonText
)
                        )
                    }
                }

            } catch (e: Exception) {

                runOnUiThread {

                    status.text =
                        "اتصال به سرور برقرار نشد."

                    addCard(
                        "خطا",
                        e.message ?: "خطای نامشخص"
                    )
                }
            }
        }
    }

    private fun addCard(
        heading: String,
        detail: String
    ) {

        val box = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(18, 16, 18, 16)
            setBackgroundColor(Color.WHITE)
        }

        val h = TextView(this).apply {
            text = heading
            textSize = 18f
            setTextColor(Color.rgb(20, 70, 110))
        }

        val d = TextView(this).apply {
            text = detail
            textSize = 14f
            setTextColor(Color.DKGRAY)
            setPadding(0, 8, 0, 0)
        }

        box.addView(h)
        box.addView(d)

        val lp = LinearLayout.LayoutParams(
            -1,
            -2
        )

        lp.setMargins(0, 10, 0, 0)

        content.addView(box, lp)
    }
}
