from datetime import datetime, timezone

import requests
from fastapi import FastAPI, HTTPException

app = FastAPI(title="Boursyar API")

BASE_URL = "https://cdn.tsetmc.com/api"

HEADERS = {
    "User-Agent": "Mozilla/5.0"
}


@app.get("/health")
def health():
    return {
        "status": "ok",
        "service": "Boursyar"
    }


@app.get("/signals")
def signals():

    try:

        url = BASE_URL + "/ClosingPrice/GetMarketWatch"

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
            url,
            params=params,
            headers=HEADERS,
            timeout=25
        )

        response.raise_for_status()

        data = response.json()

        rows = data.get("marketwatch", [])

        if isinstance(rows, dict):
            rows = rows.get("marketwatch", [])

        results = []

        for item in rows:

            symbol = item.get("lVal18AFC")
            last = float(item.get("pDrCotVal") or 0)
            close = float(item.get("pClosing") or 0)
            yesterday = float(item.get("priceYesterday") or 0)
            volume = float(item.get("qTotTran5J") or 0)

            if not symbol or yesterday <= 0:
                continue

            change = (
                (close / yesterday) - 1
            ) * 100

            if change > 0.5:
                action = "خرید احتمالی"

            elif change < -0.5:
                action = "فروش / احتیاط"

            else:
                continue

            score = min(
                100,
                int(50 + abs(change) * 5)
            )

            results.append({
                "symbol": symbol,
                "action": action,
                "score": score,
                "reason": (
                    f"تغییر قیمت: {change:.2f} درصد"
                    f" | حجم: {int(volume)}"
                )
            })

        results.sort(
            key=lambda x: x["score"],
            reverse=True
        )

        return {
            "updated_at": datetime.now(
                timezone.utc
            ).isoformat(),

            "market_rows": len(rows),

            "signals": results[:2],

            "notice": (
                "سیگنال‌ها آزمایشی هستند "
                "و توصیه قطعی سرمایه‌گذاری نیستند."
            )
        }

    except Exception as error:

        raise HTTPException(
            status_code=500,
            detail=str(error)
        )
