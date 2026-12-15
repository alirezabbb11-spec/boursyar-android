
from datetime import datetime, timezone

import math
import requests
from fastapi import FastAPI, HTTPException

app = FastAPI(title="Boursyar API")

BASE_URL = "https://cdn.tsetmc.com/api"

HEADERS = {
    "User-Agent": "Mozilla/5.0"
}


def number(value):
    try:
        result = float(value or 0)
        return result if math.isfinite(result) else 0
    except (ValueError, TypeError):
        return 0


@app.get("/health")
def health():
    return {
        "status": "ok",
        "service": "Boursyar"
    }


@app.get("/signals")
def signals():
    try:
        params = {
            "market": 0,
            "paperTypes[0]": 1,
            "paperTypes[1]": 2,
            "paperTypes[2]": 3,
            "paperTypes[3]": 4,
            "paperTypes[4]": 5,
            "paperTypes[5]": 6,
            "paperTypes[6]": 7,
            "paperTypes[7]": 8,
            "paperTypes[8]": 9,
            "withBestLimits": "false",
            "hEven": 0,
            "RefID": 0
        }

        response = requests.get(
            BASE_URL + "/ClosingPrice/GetMarketWatch",
            params=params,
            headers=HEADERS,
            timeout=30
        )
        response.raise_for_status()

        data = response.json()
        rows = data.get("marketwatch", [])

        if isinstance(rows, dict):
            rows = rows.get("marketwatch", [])

        if not isinstance(rows, list):
            raise ValueError("ساختار اطلاعات بازار قابل شناسایی نیست")

        candidates = []

        for item in rows:
            symbol = item.get("lVal18AFC")
            close = number(item.get("pClosing"))
            last = number(item.get("pDrCotVal"))
            yesterday = number(item.get("priceYesterday"))
            volume = number(item.get("qTotTran5J"))
            value = number(item.get("qTotCap"))
            trades = number(item.get("zTotTran"))
            base_volume = number(item.get("baseVol"))

            if not symbol or close <= 0 or yesterday <= 0:
                continue

            change = ((close / yesterday) - 1) * 100

            if value <= 0 or trades <= 0:
                continue

            volume_ratio = (
                volume / base_volume
                if base_volume > 0 else 0
            )

            if change >= 0.5 and last >= close:
                action = "بررسی خرید"
                direction_score = min(change, 5) * 6

            elif change <= -0.5 and last <= close:
                action = "احتیاط / بررسی فروش"
                direction_score = min(abs(change), 5) * 6

            else:
                continue

            activity_score = min(volume_ratio, 3) * 5

            score = min(
                95,
                int(50 + direction_score + activity_score)
            )

            if score < 60:
                continue

            candidates.append({
                "symbol": str(symbol).strip(),
                "action": action,
                "score": score,
                "reason": (
                    f"تغییر قیمت پایانی: {change:.2f} درصد"
                    f" | نسبت حجم به حجم مبنا: "
                    f"{volume_ratio:.2f}"
                    f" | تعداد معاملات: {int(trades)}"
                ),
                "price_change": round(change, 2),
                "volume_ratio": round(volume_ratio, 2)
            })

        candidates.sort(
            key=lambda item: item["score"],
            reverse=True
        )

        return {
            "updated_at": datetime.now(
                timezone.utc
            ).isoformat(),
            "market_rows": len(rows),
            "top_level_keys": list(data.keys()),
"first_row_keys": list(rows[0].keys()) if rows and isinstance(rows[0], dict) else [],
"first_row_sample": rows[0] if rows and isinstance(rows[0], dict) else {},
            "valid_rows": sum(
                1 for item in rows
                if item.get("lVal18AFC")
                and number(item.get("pClosing")) > 0
                and number(item.get("priceYesterday")) > 0
            ),
            "signals": candidates[:2],
            "notice": (
                "این رتبه‌بندی آزمایشی و مبتنی بر داده‌های "
                "تابلوی بازار است؛ پیش‌بینی قطعی یا توصیه "
                "سرمایه‌گذاری نیست."
            )
        }

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=str(error)
        )
