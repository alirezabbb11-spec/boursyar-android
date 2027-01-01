import os
import json
import time
fundai_cache = {}
from datetime import datetime, date, timezone
from zoneinfo import ZoneInfo
import math
import socket
import hmac
import hashlib
import requests
from fastapi import FastAPI, HTTPException, Header, Request
from fastapi.responses import JSONResponse, StreamingResponse


app = FastAPI(title="Boursyar API")


@app.middleware("http")
async def restrict_public_api(request: Request, call_next):
    # Public API surface is deliberately allow-listed. All diagnostics,
    # test routes, and internal maintenance endpoints remain inaccessible.
    allowed_paths = {
        "/health",
        "/credits",
        "/signals",
        "/pair",
        "/scan-on-open",
        "/entry-stream",
        "/portfolio",
        "/portfolio/remove",
        "/portfolio/remove-position",
        "/portfolio/close",
        "/analysis/fundamental/estimate",
        "/analysis/fundamental",
        "/evaluate-signals",
    }
    if request.url.path not in allowed_paths:
        return JSONResponse(status_code=404, content={"detail": "Not found"})
    return await call_next(request)


@app.get("/test-tsetmc")
def test_tsetmc():
    try:
        ip = socket.gethostbyname("cdn.tsetmc.com")
        return {"status": "ok", "ip": ip}
    except Exception as e:
        return {"status": "error", "detail": str(e)}


@app.get("/test-https")
def test_https():
    try:
        response = requests.get(
            "https://cdn.tsetmc.com/api/ClosingPrice/GetMarketWatch",
            timeout=15
        )
        return {
            "status": "ok",
            "http_status": response.status_code,
            "content_length": len(response.content)
        }
    except Exception as e:
        return {
            "status": "error",
            "detail": str(e)
        }

@app.get("/test-google")
def test_google():
    try:
        response = requests.get(
            "https://www.google.com",
            timeout=15
        )
        return {
            "status": "ok",
            "http_status": response.status_code
        }
    except Exception as e:
        return {
            "status": "error",
            "detail": str(e)
        }


@app.get("/test-tsetmc-main")
def test_tsetmc_main():
    try:
        response = requests.get(
            "https://www.tsetmc.com",
            timeout=15
        )
        return {
            "status": "ok",
            "http_status": response.status_code
        }
    except Exception as e:
        return {
            "status": "error",
            "detail": str(e)
        }

@app.get("/test-http")
def test_http():
    try:
        response = requests.get(
            "http://cdn.tsetmc.com",
            timeout=15,
            allow_redirects=False
        )
        return {
            "status": "ok",
            "http_status": response.status_code,
            "location": response.headers.get("Location")
        }
    except Exception as e:
        return {
            "status": "error",
            "detail": str(e)
        }
BASE_URL = "https://cdn.tsetmc.com/api"
HEADERS = {"User-Agent": "Mozilla/5.0"}


def number(value):
    try:
        result = float(value or 0)
        return result if math.isfinite(result) else 0
    except (ValueError, TypeError):
        return 0


def get_value(item, *keys):
    for key in keys:
        value = item.get(key)
        if value is not None and value != "":
            return value
    return 0


@app.get("/health")
def health():
    return {"status": "ok", "service": "Boursyar"}

@app.get("/signals")
def get_signals(authorization: str = Header(default="")):
    if not _valid_app_token(authorization):
        raise HTTPException(status_code=401, detail="دسترسی غیرمجاز")
    supabase_url = os.getenv("SUPABASE_URL", "").strip()
    supabase_key = os.getenv("SUPABASE_SECRET_KEY", "").strip()

    if not supabase_url or not supabase_key:
        raise HTTPException(
            status_code=500,
            detail="تنظیمات Supabase ناقص است"
        )

    try:
        response = requests.get(
            f"{supabase_url}/rest/v1/signals",
            headers={
                "apikey": supabase_key,
                "Authorization": f"Bearer {supabase_key}",
                "Accept": "application/json"
            },
            params={
                "select": "id,symbol,signal_type,signal_date,entry_price,score,reason,status,created_at",
                "order": "signal_date.desc,score.desc",
                "limit": 20
            },
            timeout=20
        )

        response.raise_for_status()
        signals = response.json()

        return {
            "status": "ok",
            "total": len(signals),
            "signals": signals
        }

    except requests.RequestException:
        raise HTTPException(
            status_code=502,
            detail="خطا در دریافت سیگنال‌ها از Supabase"
        )

@app.get("/test-fundai")
def test_fundai():
    try:
        response = requests.get(
            "https://fundai.ir",
            timeout=15
        )
        return {
            "status": "ok",
            "http_status": response.status_code
        }
    except Exception as e:
        return {
            "status": "error",
            "detail": str(e)
        }
@app.get("/test-fundai-api")
def test_fundai_api():
    try:
        api_key = os.getenv("FUNDAI_API_KEY")

        if not api_key:
            return {
                "status": "error",
                "detail": "API key not found"
            }

        response = requests.get(
            "https://fundai.ir/api/data/v1/me/",
            headers={
                "Authorization": f"Bearer {api_key}"
            },
            timeout=20
        )

        return {
            "status": "ok" if response.status_code == 200 else "error",
            "http_status": response.status_code,
            "data": response.json()
        }

    except Exception as e:
        return {
            "status": "error",
            "detail": str(e)
        }
@app.get("/credits")
def get_fundai_credit_status(authorization: str = Header(default="")):
    """Read FundAI account balance without running any paid market-data request."""
    if not _valid_app_token(authorization):
        raise HTTPException(status_code=401, detail="دسترسی غیرمجاز")

    api_key = os.getenv("FUNDAI_API_KEY", "").strip()
    if not api_key:
        return {"status": "error", "detail": "کلید FundAI تنظیم نشده است."}

    try:
        response = requests.get(
            "https://fundai.ir/api/data/v1/me/",
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=15
        )
        response.raise_for_status()
        payload = response.json()
        account = payload.get("data") or {}
        if not isinstance(account, dict):
            account = {}
        credits = account.get("credits")
        if credits is None:
            raise ValueError("موجودی اعتبار در پاسخ FundAI موجود نیست")

        # FundAI's used_today is a request counter, not consumed credits.
        # The free /usage/ endpoint is the authoritative daily credit ledger.
        usage_today_credits = None
        usage_today_calls = None
        usage_today_charged_calls = None
        usage_today_errors = None
        usage_by_dataset = []
        usage_status = "unavailable"
        try:
            usage_response = requests.get(
                "https://fundai.ir/api/data/v1/usage/",
                headers={"Authorization": f"Bearer {api_key}"},
                params={"days": 1},
                timeout=15
            )
            usage_response.raise_for_status()
            usage_payload = usage_response.json()
            usage_rows = usage_payload.get("data") or []
            today_tehran = datetime.now(ZoneInfo("Asia/Tehran")).date().isoformat()
            today_rows = [
                row for row in usage_rows
                if isinstance(row, dict) and row.get("date") == today_tehran
            ]
            usage_today_credits = sum(int(row.get("credits") or 0) for row in today_rows)
            usage_today_calls = sum(int(row.get("calls") or 0) for row in today_rows)
            usage_today_charged_calls = sum(int(row.get("charged_calls") or 0) for row in today_rows)
            usage_today_errors = sum(int(row.get("errors") or 0) for row in today_rows)
            usage_by_dataset = [
                {
                    "dataset": row.get("dataset") or "رایگان/نامشخص",
                    "calls": int(row.get("calls") or 0),
                    "charged_calls": int(row.get("charged_calls") or 0),
                    "credits": int(row.get("credits") or 0),
                    "errors": int(row.get("errors") or 0)
                }
                for row in today_rows
            ]
            usage_status = "ok"
        except Exception:
            # Keep the live balance available even if the free usage ledger is temporarily unavailable.
            pass

        return {
            "status": "ok",
            "credits": credits,
            "used_today": account.get("used_today"),
            "usage_today_credits": usage_today_credits,
            "usage_today_calls": usage_today_calls,
            "usage_today_charged_calls": usage_today_charged_calls,
            "usage_today_errors": usage_today_errors,
            "usage_by_dataset": usage_by_dataset,
            "usage_status": usage_status,
            "tier": (account.get("limits") or {}).get("tier"),
            "checked_at": datetime.now(timezone.utc).isoformat()
        }
    except Exception:
        # Never return the API key, request headers, or raw provider response.
        return {"status": "error", "detail": "دریافت موجودی اعتبار از FundAI ناموفق بود."}


@app.get("/check-fundai-credits")
def check_fundai_credits():
    api_key = os.getenv("FUNDAI_API_KEY")

    if not api_key:
        return {
            "status": "error",
            "credits": 0,
            "can_scan": False,
            "detail": "API key not found"
        }

    try:
        response = requests.get(
            "https://fundai.ir/api/data/v1/me/",
            headers={
                "Authorization": f"Bearer {api_key}"
            },
            timeout=20
        )

        response.raise_for_status()

        result = response.json()
        account = result.get("data", {})
        credits = account.get("credits", 0)

        return {
            "status": "ok",
            "credits": credits,
            "can_scan": credits > 0
        }

    except Exception as e:
        return {
            "status": "error",
            "credits": 0,
            "can_scan": False,
            "detail": str(e)
        }
@app.get("/test-fundai-company")
def test_fundai_company(symbol: str = "فولاد"):
    try:
        api_key = os.getenv("FUNDAI_API_KEY")

        response = requests.get(
            "https://fundai.ir/api/data/v1/companies/",
            headers={
                "Authorization": f"Bearer {api_key}"
            },
            params={
    "symbol": symbol
},
            timeout=20
        )

        return {
            "status": "ok" if response.status_code == 200 else "error",
            "http_status": response.status_code,
            "data": response.json()
        }

    except Exception as e:
        return {
            "status": "error",
            "detail": str(e)
        }
def test_fundai_price():
    try:
        api_key = os.getenv("FUNDAI_API_KEY")

        response = requests.get(
            "https://fundai.ir/api/data/v1/companies/foulad/prices/",
            headers={
                "Authorization": f"Bearer {api_key}"
            },
            params={
                "limit": 30,
                "adjusted": "true"
            },
            timeout=20
        )

        return {
            "status": "ok" if response.status_code == 200 else "error",
            "http_status": response.status_code,
            "credits_charged": response.headers.get("X-Credits-Charged"),
            "data": response.json()
        }

    except Exception as e:
        return {
            "status": "error",
            "detail": str(e)
        }
@app.get("/test-fundai-datasets")
def test_fundai_datasets():
    try:
        api_key = os.getenv("FUNDAI_API_KEY")

        response = requests.get(
            "https://fundai.ir/api/data/v1/datasets/",
            headers={
                "Authorization": f"Bearer {api_key}"
            },
            timeout=20
        )

        return {
            "status": "ok" if response.status_code == 200 else "error",
            "http_status": response.status_code,
            "data": response.json()
        }

    except Exception as e:
        return {
            "status": "error",
            "detail": str(e)
        }
@app.get("/test-fundai-companies")
def test_fundai_companies():
    try:
        api_key = os.getenv("FUNDAI_API_KEY")

        response = requests.get(
            "https://fundai.ir/api/data/v1/companies/",
            headers={
                "Authorization": f"Bearer {api_key}"
            },
            params={"limit": 10},
            timeout=20
        )

        return {
            "status": "ok" if response.status_code == 200 else "error",
            "http_status": response.status_code,
            "data": response.json()
        }

    except Exception as e:
        return {
            "status": "error",
            "detail": str(e)
        }
@app.get("/test-fundai-technical")
def test_fundai_technical():
    try:
        api_key = os.getenv("FUNDAI_API_KEY")

        response = requests.get(
            "https://fundai.ir/api/data/v1/companies/foulad/technical/",
            headers={
                "Authorization": f"Bearer {api_key}"
            },
            timeout=20
        )

        return {
            "status": "ok" if response.status_code == 200 else "error",
            "http_status": response.status_code,
            "data": response.json()
        }

    except Exception as e:
        return {
            "status": "error",
            "detail": str(e)
        }
@app.get("/test-fundai-trading-state")
def test_fundai_trading_state():
    try:
        api_key = os.getenv("FUNDAI_API_KEY")

        response = requests.get(
            "https://fundai.ir/api/data/v1/market/trading-state/",
            headers={
                "Authorization": f"Bearer {api_key}"
            },
            timeout=20
        )

        return {
            "status": "ok" if response.status_code == 200 else "error",
            "http_status": response.status_code,
            "data": response.json()
        }

    except Exception as e:
        return {
            "status": "error",
            "detail": str(e)
        }
@app.get("/test-fundai-trading-state-next")
def test_fundai_trading_state_next():
    try:
        api_key = os.getenv("FUNDAI_API_KEY")

        response = requests.get(
            "https://fundai.ir/api/data/v1/market/trading-state/",
            headers={
                "Authorization": f"Bearer {api_key}"
            },
            params={
                "cursor": "WzExNDNd"
            },
            timeout=20
        )

        return {
            "status": "ok" if response.status_code == 200 else "error",
            "http_status": response.status_code,
            "data": response.json()
        }

    except Exception as e:
        return {
            "status": "error",
            "detail": str(e)
        }
@app.get("/test-fundai-count")
def test_fundai_count():
    try:
        api_key = os.getenv("FUNDAI_API_KEY")
        headers = {"Authorization": f"Bearer {api_key}"}
        url = "https://fundai.ir/api/data/v1/market/trading-state/"

        rows = []

        response = requests.get(url, headers=headers, timeout=20)
        response.raise_for_status()

        result = response.json()
        rows.extend(result.get("data", []))

        cursor = result.get("next_cursor")

        if cursor:
            response2 = requests.get(
                url,
                headers=headers,
                params={"cursor": cursor},
                timeout=20
            )
            response2.raise_for_status()
            result2 = response2.json()
            rows.extend(result2.get("data", []))

        trading = sum(
            1 for x in rows
            if x.get("trading_state") == "trading"
        )

        halted = sum(
            1 for x in rows
            if x.get("trading_state") == "halted"
        )

        return {
            "status": "ok",
            "total": len(rows),
            "trading": trading,
            "halted": halted,
            "other": len(rows) - trading - halted
        }

    except Exception as e:
        return {"status": "error", "detail": str(e)}
@app.get("/test-fundai-companies-count")
def test_fundai_companies_count():
    try:
        api_key = os.getenv("FUNDAI_API_KEY")
        headers = {"Authorization": f"Bearer {api_key}"}
        url = "https://fundai.ir/api/data/v1/companies/"

        rows = []
        cursor = None
        pages = 0

        while True:
            params = {"limit": 1000}
            if cursor:
                params["cursor"] = cursor

            response = requests.get(
                url,
                headers=headers,
                params=params,
                timeout=30
            )
            response.raise_for_status()

            result = response.json()
            rows.extend(result.get("data", []))
            pages += 1

            cursor = result.get("next_cursor")
            if not cursor:
                break

        return {
            "status": "ok",
            "total_companies": len(rows),
            "pages": pages,
            "sample": rows[:5]
        }

    except Exception as e:
        return {"status": "error", "detail": str(e)}
@app.get("/test-fundai-industry-count")
def test_fundai_industry_count():
    try:
        api_key = os.getenv("FUNDAI_API_KEY")
        headers = {"Authorization": f"Bearer {api_key}"}
        url = "https://fundai.ir/api/data/v1/companies/"

        rows = []
        cursor = None

        while True:
            params = {}
            if cursor:
                params["cursor"] = cursor

            response = requests.get(
                url,
                headers=headers,
                params=params,
                timeout=30
            )
            response.raise_for_status()

            result = response.json()
            rows.extend(result.get("data", []))

            cursor = result.get("next_cursor")
            if not cursor:
                break

        industries = {}

        for item in rows:
            industry = item.get("industry") or {}
            name = industry.get("name") or "نامشخص"

            if name not in industries:
                industries[name] = {
                    "total": 0,
                    "trading": 0,
                    "halted": 0,
                    "other": 0
                }

            industries[name]["total"] += 1

            state = item.get("trading_state")

            if state == "trading":
                industries[name]["trading"] += 1
            elif state == "halted":
                industries[name]["halted"] += 1
            else:
                industries[name]["other"] += 1

        return {
            "status": "ok",
            "total": len(rows),
            "industries": industries
        }

    except Exception as e:
        return {
            "status": "error",
            "detail": str(e)
        }
@app.get("/test-fundai-stock-universe")
def test_fundai_stock_universe():
    try:
        api_key = os.getenv("FUNDAI_API_KEY")
        headers = {"Authorization": f"Bearer {api_key}"}
        url = "https://fundai.ir/api/data/v1/companies/"

        rows = []
        cursor = None

        while True:
            params = {}
            if cursor:
                params["cursor"] = cursor

            response = requests.get(
                url,
                headers=headers,
                params=params,
                timeout=30
            )
            response.raise_for_status()

            result = response.json()
            rows.extend(result.get("data", []))

            cursor = result.get("next_cursor")
            if not cursor:
                break

        funds = []
        stocks = []
        excluded = []

        for item in rows:
            industry = item.get("industry") or {}
            industry_name = industry.get("name", "")
            state = item.get("trading_state")

            is_fund = (
                industry_name.strip().startswith("صندوق")
                or bool(item.get("fund_type"))
            )

            if state != "trading":
                excluded.append(item)
            elif is_fund:
                funds.append(item)
            else:
                stocks.append(item)
        etkam_check = [
            {
                "symbol": x.get("symbol"),
                "industry": (x.get("industry") or {}).get("name"),
                "fund_type": x.get("fund_type")
            }
            for x in rows if x.get("symbol") == "اتکام"
        ]
        insurance_check = []

        for x in rows:
            industry = x.get("industry") or {}
            industry_name = industry.get("name", "")

            if "بیمه" in industry_name:
                is_fund = (
                    industry_name.strip().startswith("صندوق")
                    or bool(x.get("fund_type"))
                )

                insurance_check.append({
                    "symbol": x.get("symbol"),
                    "industry": industry_name,
                    "fund_type": x.get("fund_type"),
                    "classified_as": "fund" if is_fund else "stock"
                })
                


        fund_type_counts = {}
        for x in funds:
            if x.get("symbol") == "افق ملت":
                x["fund_type"] = "در سهام"

        for x in funds:
            fund_type = x.get("fund_type")

            if not fund_type:
                industry_name = (x.get("industry") or {}).get("name", "")
                fund_name = x.get("name") or ""

                if "بخشی" in industry_name or "بخشی" in fund_name:
                    fund_type = "در سهام-بخشی"
                elif "درآمد ثابت" in industry_name or "درآمد ثابت" in fund_name:
                    fund_type = "در اوراق بهادار با درآمد ثابت"
                elif "جسورانه" in industry_name or "جسورانه" in fund_name:
                    fund_type = "جسورانه"
                elif "سهامی" in industry_name or "سهام" in fund_name:
                    fund_type = "در سهام"
                else:
                    fund_type = "نامشخص"

            fund_type_counts[fund_type] = (
                fund_type_counts.get(fund_type, 0) + 1
            )


        classified_funds = []

        for x in funds:
            fund_type = x.get("fund_type")

            if not fund_type:
                industry_name = (x.get("industry") or {}).get("name", "")
                fund_name = x.get("name") or ""

                if "بخشی" in industry_name or "بخشی" in fund_name:
                    fund_type = "در سهام-بخشی"
                elif "درآمد ثابت" in industry_name or "درآمد ثابت" in fund_name:
                    fund_type = "در اوراق بهادار با درآمد ثابت"
                elif "جسورانه" in industry_name or "جسورانه" in fund_name:
                    fund_type = "جسورانه"
                elif "سهامی" in industry_name or "سهام" in fund_name:
                    fund_type = "در سهام"
                else:
                    fund_type = "نامشخص"

            classified_funds.append({
                "symbol": x.get("symbol"),
                "name": x.get("name"),
                "fund_type": fund_type
            })
        missing_fund_type = []

        for x in funds:
            if not x.get("fund_type"):
                missing_fund_type.append({
                    "symbol": x.get("symbol"),
                    "name": x.get("name")
                })
        fund_type_source_check = []

        for x in funds:
            fund_name = x.get("name") or ""
            industry_name = (x.get("industry") or {}).get("name") or ""
            fund_type = x.get("fund_type") or ""

            if not fund_type:
                continue

            mismatch = False

            if "سهامی بخشی" in industry_name and "بخشی" not in fund_type:
                mismatch = True
            elif "صندوق های سهامی" in industry_name and "در سهام" not in fund_type:
                mismatch = True
            elif "درآمد ثابت" in industry_name and "درآمد ثابت" not in fund_type:
                mismatch = True
            elif industry_name.strip() == "صندوق های جسورانه" and "جسورانه" not in fund_type:
                mismatch = True

            if mismatch:
                fund_type_source_check.append({
                    "symbol": x.get("symbol"),
                    "name": fund_name,
                    "industry": industry_name,
                    "fund_type": fund_type
                })
        unknown_funds = [
            {
                "symbol": x.get("symbol"),
                "name": x.get("name"),
                "industry": (x.get("industry") or {}).get("name"),
                "fund_type": x.get("fund_type")
            }
            for x in funds
            if not x.get("fund_type")
        ]
        industry_counts = {}

        for x in stocks:
            industry_name = (x.get("industry") or {}).get("name") or "نامشخص"
            industry_counts[industry_name] = (
                industry_counts.get(industry_name, 0) + 1
            )
        industry_total = sum(industry_counts.values()) 
        return {
            "status": "ok",
            "total": len(rows),
            "active_stocks": len(stocks),
            "active_funds": len(funds),
            "excluded": len(excluded),
            "etkam_check": etkam_check,
            "insurance_check": insurance_check,
            "fund_type_counts": fund_type_counts,
            "classified_funds": classified_funds,
            "missing_fund_type": missing_fund_type,
            "missing_fund_type_count": len(missing_fund_type),
            "fund_type_source_check": fund_type_source_check,
            "unknown_funds": unknown_funds,
            "industry_counts": industry_counts,
            "industry_total": industry_total,
            "stock_samples": [
                x.get("symbol") for x in stocks[:10]
            ],
"stock_details_samples": [
    {
        "symbol": x.get("symbol"),
        "name": x.get("name"),
        "industry": (x.get("industry") or {}).get("name"),
        "trading_state": x.get("trading_state"),
        "slug": x.get("slug"),
        "board": x.get("board"),
        "board_code": x.get("board_code"),
        "state": x.get("state"),
        "state_code": x.get("state_code")
    }
    for x in stocks[:10]
],
            "fund_samples": [
                x.get("symbol") for x in funds[:10]
            ]
        }
    except Exception as e:
        return {
            "status": "error",
            "detail": str(e)
        }

    except Exception as e:
        return {
            "status": "error",
            "detail": str(e)
        }
@app.get("/test-fundai-money-flow")
def test_fundai_money_flow():
    try:
        api_key = os.getenv("FUNDAI_API_KEY")

        response = requests.get(
            "https://fundai.ir/api/data/v1/market/money-flow/",
            headers={
                "Authorization": f"Bearer {api_key}"
            },
            params={
                "limit": 10
            },
            timeout=20
        )

        result = response.json()

        if response.status_code != 200:
            return {
                "status": "error",
                "http_status": response.status_code,
                "data": result
            }

        rows = result.get("data") or []

        if not rows:
            return {
                "status": "error",
                "detail": "داده جریان پول خالی است"
            }

        latest = rows[0]

        net_flow = latest.get("individual_net_flow_rial") or 0
        buyer_power = latest.get("individual_buyer_power") or 0
        advancers = latest.get("advancers") or 0
        decliners = latest.get("decliners") or 0

        positive_score = 0

        if net_flow > 0:
            positive_score += 1

        if buyer_power > 1:
            positive_score += 1

        if advancers > decliners:
            positive_score += 1

        if positive_score == 3:
            market_status = "مثبت"
        elif positive_score == 0:
            market_status = "منفی"
        else:
            market_status = "متعادل"

        return {
            "status": "ok",
            "market_status": market_status,
            "positive_score": positive_score,
            "latest_date": latest.get("date_jalali"),
            "individual_net_flow_toman": net_flow / 10,
            "individual_buyer_power": buyer_power,
            "advancers": advancers,
            "decliners": decliners,
            "credits_charged": response.headers.get("X-Credits-Charged")
        }

    except Exception as e:
        return {
            "status": "error",
            "detail": str(e)
        }
def calculate_technical_score(price, technical):

    score = 0
    reasons = []

    close = price.get("close_rial") or 0

    rsi = technical.get("rsi_14") or 0
    macd_hist = technical.get("macd_histogram_rial") or 0
    sma20 = technical.get("sma_20_rial") or 0
    ema20 = technical.get("ema_20_rial") or 0
    adx = technical.get("adx_14") or 0
    plus_di = technical.get("plus_di_14") or 0
    minus_di = technical.get("minus_di_14") or 0

    if close > sma20 > 0:
        score += 2
        reasons.append("قیمت بالاتر از SMA20")

    if close > ema20 > 0:
        score += 2
        reasons.append("قیمت بالاتر از EMA20")

    if 50 < rsi < 70:
        score += 2
        reasons.append("قدرت مناسب RSI")

    if macd_hist > 0:
        score += 2
        reasons.append("هیستوگرام MACD مثبت")

    if adx > 25 and plus_di > minus_di:
        score += 2
        reasons.append("روند صعودی قدرتمند")

    return {
        "technical_score": score,
        "technical_reasons": reasons
    }
def calculate_sell_score(price, technical):

    score = 0
    reasons = []

    close = price.get("close_rial") or 0

    rsi = technical.get("rsi_14") or 0
    macd_hist = technical.get("macd_histogram_rial") or 0
    sma20 = technical.get("sma_20_rial") or 0
    ema20 = technical.get("ema_20_rial") or 0
    adx = technical.get("adx_14") or 0
    plus_di = technical.get("plus_di_14") or 0
    minus_di = technical.get("minus_di_14") or 0

    if 0 < sma20 and close < sma20:
        score += 2
        reasons.append("قیمت پایین‌تر از SMA20")

    if 0 < ema20 and close < ema20:
        score += 2
        reasons.append("قیمت پایین‌تر از EMA20")

    if 0 < rsi < 50:
        score += 2
        reasons.append("ضعف RSI")

    if macd_hist < 0:
        score += 2
        reasons.append("هیستوگرام MACD منفی")

    if adx > 25 and minus_di > plus_di:
        score += 2
        reasons.append("روند نزولی قدرتمند")

    # Money-flow confirmation is included only when FundAI supplies it.
    # Missing flow fields never create a negative score by default.
    net_flow = price.get("individual_net_flow_rial")
    buyer_power = price.get("individual_buyer_power")
    if net_flow is not None and number(net_flow) < 0:
        score += 1
        reasons.append("خروج پول حقیقی")
    if buyer_power is not None and number(buyer_power) > 0 and number(buyer_power) < 1:
        score += 1
        reasons.append("قدرت فروشنده حقیقی بیشتر از خریدار")

    return {
        "sell_score": score,
        "sell_reasons": reasons,
        "sell_score_max": 12
    }

def determine_signal_type(price, technical):

    buy_result = calculate_technical_score(
        price,
        technical
    )

    sell_result = calculate_sell_score(
        price,
        technical
    )

    buy_score = buy_result["technical_score"]
    sell_score = sell_result["sell_score"]

    if buy_score >= 6 and buy_score > sell_score:
        return {
            "signal_type": "buy",
            "technical_score": buy_score,
            "technical_reasons": buy_result["technical_reasons"]
        }

    if sell_score >= 6 and sell_score > buy_score:
        return {
            "signal_type": "sell",
            "technical_score": sell_score,
            "technical_reasons": sell_result["sell_reasons"]
        }

    return {
        "signal_type": None,
        "technical_score": max(buy_score, sell_score),
        "technical_reasons": []
    }

def calculate_money_flow_score(price):

    score = 0
    reasons = []

    net_flow = price.get("individual_net_flow_rial") or 0
    buyer_power = price.get("individual_buyer_power") or 0

    if net_flow > 0:
        score += 3
        reasons.append("ورود پول حقیقی")

    if buyer_power > 1:
        score += 2
        reasons.append("قدرت خریدار حقیقی بیشتر از فروشنده")

    return {
        "money_flow_score": score,
        "money_flow_reasons": reasons
    }
def calculate_total_score(price, technical):

    technical_result = calculate_technical_score(
        price,
        technical
    )

    money_result = calculate_money_flow_score(price)

    total_score = (
        technical_result["technical_score"]
        + money_result["money_flow_score"]
    )

    return {
        "total_score": total_score,
        "technical_score": technical_result["technical_score"],
        "money_flow_score": money_result["money_flow_score"],
        "reasons": (
            technical_result["technical_reasons"]
            + money_result["money_flow_reasons"]
        )
    }

def test_score_foulad():

    try:
        api_key = os.getenv("FUNDAI_API_KEY")

        headers = {
            "Authorization": f"Bearer {api_key}"
        }

        def fetch_price():
            response = requests.get(
                "https://fundai.ir/api/data/v1/companies/foulad/prices/",
                headers=headers,
                params={
                    "limit": 1,
                    "adjusted": "true"
                },
                timeout=20
            )
            response.raise_for_status()
            return response.json()

        def fetch_technical():
            response = requests.get(
                "https://fundai.ir/api/data/v1/companies/foulad/technical/",
                headers=headers,
                timeout=20
            )
            response.raise_for_status()
            return response.json()

        price_result, price_cached = get_cached_data(
            "foulad_price_adjusted",
            fetch_price
        )

        technical_result, technical_cached = get_cached_data(
            "foulad_technical_adjusted",
            fetch_technical
        )

        price_data = price_result.get("data") or []
        technical_data = technical_result.get("data") or []

        if not price_data or not technical_data:
            return {
                "status": "error",
                "detail": "داده قیمت یا تکنیکال خالی است"
            }

        price = price_data[0]
        technical = technical_data[0]

        result = calculate_total_score(price, technical)

        return {
            "status": "ok",
            "symbol": "فولاد",
            "date": price.get("date_jalali"),
            "adjusted": price_result.get("meta", {}).get("adjusted"),
            "price_cached": price_cached,
            "technical_cached": technical_cached,
            "total_score": result["total_score"],
            "technical_score": result["technical_score"],
            "money_flow_score": result["money_flow_score"],
            "reasons": result["reasons"]
        }

    except Exception as e:
        return {
            "status": "error",
            "detail": str(e)
        }

def get_supabase_cache(cache_key, ttl=900):

    supabase_url = os.getenv("SUPABASE_URL")
    secret_key = os.getenv("SUPABASE_SECRET_KEY")

    if not supabase_url or not secret_key:
        raise Exception("تنظیمات Supabase برای Cache موجود نیست")

    try:
        response = requests.get(
            f"{supabase_url}/rest/v1/fundai_cache",
            headers={
                "apikey": secret_key,
                "Authorization": f"Bearer {secret_key}"
            },
            params={
                "select": "cache_data,fetched_at",
                "cache_key": f"eq.{cache_key}",
                "limit": 1
            },
            timeout=10
        )

        response.raise_for_status()
        rows = response.json()

        if not rows:
            return None

        fetched_at = datetime.fromisoformat(
            rows[0]["fetched_at"].replace("Z", "+00:00")
        ).timestamp()

        if time.time() - fetched_at >= ttl:
            return None

        return rows[0]["cache_data"]

    except Exception as e:
        raise Exception(f"خواندن Cache از Supabase ناموفق بود: {str(e)}")


def save_supabase_cache(cache_key, data):

    supabase_url = os.getenv("SUPABASE_URL")
    secret_key = os.getenv("SUPABASE_SECRET_KEY")

    if not supabase_url or not secret_key:
        return False

    try:
        response = requests.post(
            f"{supabase_url}/rest/v1/fundai_cache",
            headers={
                "apikey": secret_key,
                "Authorization": f"Bearer {secret_key}",
                "Content-Type": "application/json",
                "Prefer": "resolution=merge-duplicates,return=minimal"
            },
            params={
                "on_conflict": "cache_key"
            },
            json={
                "cache_key": cache_key,
                "cache_data": data,
                "fetched_at": datetime.now().astimezone().isoformat()
            },
            timeout=10
        )

        response.raise_for_status()
        return True

    except Exception:
        return False
def get_cached_data(cache_key, fetch_function, ttl=900):

    now = time.time()

    cached = fundai_cache.get(cache_key)

    if cached and now - cached["time"] < ttl:
        return cached["data"], True

    persistent_data = get_supabase_cache(
        cache_key,
        ttl
    )

    if persistent_data is not None:

        fundai_cache[cache_key] = {
            "time": now,
            "data": persistent_data
        }

        return persistent_data, True

    data = fetch_function()

    # Persist paid API results before treating them as safely cached.
    # If persistence fails, stop instead of silently risking a duplicate
    # paid request after a server restart.
    if not save_supabase_cache(cache_key, data):
        raise Exception("ذخیره پایدار داده FundAI در Supabase ناموفق بود؛ برای جلوگیری از هزینه تکراری اسکن متوقف شد.")

    fundai_cache[cache_key] = {
        "time": now,
        "data": data
    }

    return data, False

@app.get("/test-scanner-list")
def test_scanner_list():

    stocks = [
        "فولاد",
        "فملی",
        "شپنا",
        "شبندر",
        "شتران",
        "خودرو",
        "خساپا",
        "وبملت",
        "وتجارت",
        "وبصادر",
        "فارس",
        "کگل",
        "کچاد",
        "ذوب",
        "رمپنا",
        "پارسان",
        "نوری",
        "تاپیکو",
        "شپدیس",
        "وغدیر"
    ]

    return {
        "status": "ok",
        "scanner_symbols": stocks,
        "total_symbols": len(stocks)
    }
def was_stock_analyzed_today(symbol):

    supabase_url = os.getenv("SUPABASE_URL")
    secret_key = os.getenv("SUPABASE_SECRET_KEY")

    if not supabase_url or not secret_key:
        raise Exception("تنظیمات Supabase موجود نیست")

    today = datetime.now(
        ZoneInfo("Asia/Tehran")
    ).date().isoformat()

    try:
        response = requests.get(
            f"{supabase_url}/rest/v1/stock_daily_analysis",
            headers={
                "apikey": secret_key,
                "Authorization": f"Bearer {secret_key}"
            },
            params={
                "select": "symbol",
                "symbol": f"eq.{symbol}",
                "analysis_date": f"eq.{today}",
                "limit": 1
            },
            timeout=10
        )

        response.raise_for_status()

        return len(response.json()) > 0

    except Exception as e:
        raise Exception(
            f"بررسی تحلیل روزانه در Supabase ناموفق بود: {str(e)}"
        )
def mark_stock_analyzed_today(symbol):

    supabase_url = os.getenv("SUPABASE_URL")
    secret_key = os.getenv("SUPABASE_SECRET_KEY")

    if not supabase_url or not secret_key:
        return False

    today = datetime.now(
        ZoneInfo("Asia/Tehran")
    ).date().isoformat()

    try:
        response = requests.post(
            f"{supabase_url}/rest/v1/stock_daily_analysis",
            headers={
                "apikey": secret_key,
                "Authorization": f"Bearer {secret_key}",
                "Content-Type": "application/json",
                "Prefer": "resolution=ignore-duplicates,return=minimal"
            },
            params={
                "on_conflict": "symbol,analysis_date"
            },
            json={
                "symbol": symbol,
                "analysis_date": today
            },
            timeout=10
        )

        response.raise_for_status()
        return True

    except Exception:
        return False
@app.get("/test-daily-analysis")
def test_daily_analysis():

    test_symbol = "TEST_CACHE"

    first_check = was_stock_analyzed_today(test_symbol)

    saved = mark_stock_analyzed_today(test_symbol)

    second_check = was_stock_analyzed_today(test_symbol)

    return {
        "status": "ok" if saved and second_check else "error",
        "first_check": first_check,
        "saved": saved,
        "second_check": second_check
    }
def analyze_stock(symbol, slug):

    api_key = os.getenv("FUNDAI_API_KEY")

    headers = {
        "Authorization": f"Bearer {api_key}"
    }

    def fetch_price():
        response = requests.get(
            f"https://fundai.ir/api/data/v1/companies/{slug}/prices/",
            headers=headers,
            params={
                "limit": 1,
                "adjusted": "true"
            },
            timeout=20
        )
        response.raise_for_status()

        credits = response.headers.get(
            "X-Credits-Charged",
            "0"
        )

        return {
            "data": response.json(),
            "credits_charged": credits
        }

    def fetch_technical():
        response = requests.get(
            f"https://fundai.ir/api/data/v1/companies/{slug}/technical/",
            headers=headers,
            timeout=20
        )
        response.raise_for_status()
        return response.json()

    price_result, price_cached = get_cached_data(
        f"{slug}_price_adjusted",
        fetch_price,
        ttl=3600
    )

    technical_result, technical_cached = get_cached_data(
        f"{slug}_technical_adjusted",
        fetch_technical,
        ttl=21600
    )

    price_data = price_result.get("data", {}).get("data") or []
    technical_data = technical_result.get("data") or []

    if not price_data or not technical_data:
        return None

    price = price_data[0]
    technical = technical_data[0]

    signal_result = determine_signal_type(
        price,
        technical
    )

    signal_type = signal_result["signal_type"]
    technical_score = signal_result["technical_score"]
    reasons = list(signal_result["technical_reasons"])

    net_flow = price.get("individual_net_flow_rial")
    buyer_power = price.get("individual_buyer_power")

    money_flow_score = 0

    if signal_type == "buy":

        if net_flow is None or net_flow <= 0:
            signal_type = None
        else:
            money_flow_score += 3
            reasons.append("ورود پول حقیقی")

            if buyer_power is not None and buyer_power > 1:
                money_flow_score += 2
                reasons.append(
                    "قدرت خریدار حقیقی بیشتر از فروشنده"
                )

    elif signal_type == "sell":

        if net_flow is None or net_flow >= 0:
            signal_type = None
        else:
            money_flow_score += 3
            reasons.append("خروج پول حقیقی")

            if buyer_power is not None and buyer_power < 1:
                money_flow_score += 2
                reasons.append(
                    "قدرت فروشنده حقیقی بیشتر از خریدار"
                )

    total_score = technical_score + money_flow_score

    return {
        "symbol": symbol,
        "slug": slug,
        "date": price.get("date_jalali"),
        "signal_date": price.get("date"),
        "signal_type": signal_type,
        "total_score": total_score,
        "technical_score": technical_score,
        "money_flow_score": money_flow_score,
        "individual_net_flow_rial": net_flow,
        "individual_buyer_power": buyer_power,
        "price_cached": price_cached,
        "technical_cached": technical_cached,
        "price_credits_charged": price_result.get(
            "credits_charged",
            "0"
        ),
        "entry_price": price.get("close_rial") or price.get("last_rial"),
        "signal_save_result": None,
        "reasons": reasons
    }
@app.get("/test-scanner-slugs")
def test_scanner_slugs():

    try:
        api_key = os.getenv("FUNDAI_API_KEY")

        response = requests.get(
            "https://fundai.ir/api/data/v1/companies/",
            headers={
                "Authorization": f"Bearer {api_key}"
            },
            timeout=20
        )

        response.raise_for_status()

        data = response.json().get("data") or []

        symbols = {
            "فولاد", "فملی", "شپنا", "شبندر", "شتران",
            "خودرو", "خساپا", "وبملت", "وتجارت", "وبصادر",
            "فارس", "کگل", "کچاد", "ذوب", "رمپنا",
            "پارسان", "نوری", "تاپیکو", "شپدیس", "وغدیر"
        }

        results = []

        for item in data:
            if item.get("symbol") in symbols:
                results.append({
                    "symbol": item.get("symbol"),
                    "slug": item.get("slug"),
                    "trading_state": item.get("trading_state"),
                    "fund_type": item.get("fund_type")
                })

        return {
            "status": "ok",
            "total_found": len(results),
            "stocks": results
        }

    except Exception as e:
        return {
            "status": "error",
            "detail": str(e)
        }
SCANNER_STOCKS = [
    {"symbol": "فولاد", "slug": "foulad"},
    {"symbol": "فملی", "slug": "femely"},
    {"symbol": "شپنا", "slug": "shapna"},
    {"symbol": "شبندر", "slug": "shebander"},
    {"symbol": "شتران", "slug": "shetran"},
    {"symbol": "خودرو", "slug": "khodro"},
    {"symbol": "خساپا", "slug": "khsapa"},
    {"symbol": "وبملت", "slug": "vbemellat"},
    {"symbol": "وتجارت", "slug": "vtejarat"},
    {"symbol": "وبصادر", "slug": "vbesader"},
    {"symbol": "فارس", "slug": "fars"},
    {"symbol": "کگل", "slug": "kegol"},
    {"symbol": "کچاد", "slug": "kechad"},
    {"symbol": "ذوب", "slug": "zob"},
    {"symbol": "رمپنا", "slug": "mapna"},
    {"symbol": "پارسان", "slug": "parsan"},
    {"symbol": "نوری", "slug": "nouri"},
    {"symbol": "تاپیکو", "slug": "tapiko"},
    {"symbol": "شپدیس", "slug": "shapdis"},
    {"symbol": "وغدیر", "slug": "vghadir"}
]

def get_fundai_company_catalog():
    """Free, paginated company catalogue; cached to keep requests low."""
    def fetch_catalog():
        api_key = os.getenv("FUNDAI_API_KEY", "").strip()
        if not api_key:
            raise Exception("FUNDAI_API_KEY تنظیم نشده است")
        headers = {"Authorization": f"Bearer {api_key}"}
        url = "https://fundai.ir/api/data/v1/companies/"
        rows = []
        cursor = None
        while True:
            params = {"limit": 1000}
            if cursor:
                params["cursor"] = cursor
            response = requests.get(url, headers=headers, params=params, timeout=30)
            response.raise_for_status()
            payload = response.json()
            rows.extend(payload.get("data") or [])
            cursor = payload.get("next_cursor")
            if not cursor:
                break
        if not rows:
            raise Exception("فهرست نمادهای FundAI خالی است")
        return rows

    rows, _ = get_cached_data("boursyar_company_catalog_v1", fetch_catalog, ttl=86400)
    return rows


def _get_daily_market_watch_snapshot(market_date, api_key):
    """Reuse the paid market-wide snapshot across retries and server restarts."""
    cache_key = f"boursyar_market_watch_{market_date}"
    cached = get_supabase_cache(cache_key, ttl=3 * 86400)
    if cached is not None:
        return cached, True

    response = requests.get(
        "https://fundai.ir/api/data/v1/market/watch/",
        headers={"Authorization": f"Bearer {api_key}"},
        timeout=40
    )
    response.raise_for_status()
    snapshot = {
        "payload": response.json(),
        "original_credits_charged": number(response.headers.get("X-Credits-Charged", 0)),
        "credits_remaining": response.headers.get("X-Credits-Remaining")
    }
    # Do not silently proceed if the paid snapshot cannot be persisted:
    # otherwise a retry after a restart could pay for the same market data again.
    if not save_supabase_cache(cache_key, snapshot):
        raise Exception("ذخیره پایدار دیده‌بان بازار در Supabase ناموفق بود؛ برای جلوگیری از هزینه تکراری اسکن متوقف شد.")
    return snapshot, False


def _has_daily_market_watch_snapshot(market_date):
    try:
        return get_supabase_cache(f"boursyar_market_watch_{market_date}", ttl=3 * 86400) is not None
    except Exception:
        return False


def _market_candidate_rank(row):
    value = max(0, number(row.get("value_rial")))
    flow = abs(number(row.get("individual_net_flow_rial")))
    power = row.get("individual_buyer_power")
    power_strength = abs(number(power) - 1) if power is not None else 0
    return 0.45 * math.log1p(value) + 0.45 * math.log1p(flow) + 0.10 * math.log1p(power_strength)


def _analyze_market_candidate(stock, market_date, api_key):
    symbol = stock["symbol"]
    slug = stock["slug"]
    headers = {"Authorization": f"Bearer {api_key}"}

    def fetch_technical():
        response = requests.get(
            f"https://fundai.ir/api/data/v1/companies/{slug}/technical/",
            headers=headers,
            params={"limit": 1},
            timeout=25
        )
        response.raise_for_status()
        return {
            "payload": response.json(),
            "credits_charged": number(response.headers.get("X-Credits-Charged", 0)),
            "credits_remaining": response.headers.get("X-Credits-Remaining")
        }

    technical_result, technical_cached = get_cached_data(
        f"{slug}_technical_market_{market_date}",
        fetch_technical,
        ttl=86400
    )
    technical_rows = (technical_result.get("payload") or {}).get("data") or []
    if not technical_rows:
        return None
    technical = technical_rows[0]
    if technical.get("date") != market_date:
        return None

    price = {
        "date": stock.get("date"),
        "date_jalali": stock.get("date_jalali"),
        "close_rial": stock.get("close_price_rial"),
        "last_rial": stock.get("last_price_rial"),
        "individual_net_flow_rial": stock.get("individual_net_flow_rial"),
        "individual_buyer_power": stock.get("individual_buyer_power")
    }
    signal_result = determine_signal_type(price, technical)
    signal_type = signal_result["signal_type"]
    technical_score = signal_result["technical_score"]
    reasons = list(signal_result["technical_reasons"])
    net_flow = price.get("individual_net_flow_rial")
    buyer_power = price.get("individual_buyer_power")
    money_flow_score = 0

    if signal_type == "buy":
        if net_flow is None or net_flow <= 0:
            signal_type = None
        else:
            money_flow_score += 3
            reasons.append("ورود پول حقیقی")
            if buyer_power is not None and buyer_power > 1:
                money_flow_score += 2
                reasons.append("قدرت خریدار حقیقی بیشتر از فروشنده")
    elif signal_type == "sell":
        if net_flow is None or net_flow >= 0:
            signal_type = None
        else:
            money_flow_score += 3
            reasons.append("خروج پول حقیقی")
            if buyer_power is not None and buyer_power < 1:
                money_flow_score += 2
                reasons.append("قدرت فروشنده حقیقی بیشتر از خریدار")

    # A locked buy queue is not an executable entry. Keep the candidate visible,
    # but clearly label it as waiting for the queue to open.
    buy_queue_value = stock.get("buy_queue")
    buy_queue_locked = (
        buy_queue_value is True
        or str(buy_queue_value).strip().lower() in ("true", "1", "yes")
    )
    if signal_type == "buy" and buy_queue_locked:
        reasons.append("صف خرید قفل است؛ وضعیت ورود: انتظار برای باز شدن صف")

    return {
        "symbol": symbol,
        "slug": slug,
        "date": price.get("date_jalali"),
        "signal_date": market_date,
        "signal_type": signal_type,
        "total_score": technical_score + money_flow_score,
        "technical_score": technical_score,
        "money_flow_score": money_flow_score,
        "individual_net_flow_rial": net_flow,
        "individual_buyer_power": buyer_power,
        "technical_cached": technical_cached,
        "technical_credits_charged": technical_result.get("credits_charged", 0),
        "entry_price": price.get("close_rial") or price.get("last_rial"),
        "signal_save_result": None,
        "reasons": reasons
    }


def test_scanner(credit_check=None):
    if os.getenv("BOURSYAR_FULL_MARKET_SCAN_ENABLED", "false").strip().lower() != "true":
        return {
            "status": "blocked",
            "detail": "اسکن کل بازار هنوز فعال نشده است؛ برای جلوگیری از هزینه ناخواسته هیچ درخواست پولی ارسال نشد.",
            "total_scanned": 0
        }

    if credit_check is None:
        credit_check = check_fundai_credits()
    if credit_check.get("status") != "ok":
        return {"status": "error", "detail": "بررسی اعتبار FundAI ناموفق بود", "credit_check": credit_check, "total_scanned": 0}

    market_date = datetime.now(ZoneInfo("Asia/Tehran")).date().isoformat()
    available_credits = int(credit_check.get("credits", 0) or 0)
    retry_snapshot_exists = _has_daily_market_watch_snapshot(market_date)
    technical_reserve = max(0, int(os.getenv("BOURSYAR_TECHNICAL_CREDIT_RESERVE", "5")))
    retry_minimum = technical_reserve + 1
    if retry_snapshot_exists and available_credits < retry_minimum:
        return {
            "status": "blocked",
            "detail": "اعتبار برای ادامه امن اسکن نیمه‌تمام کافی نیست؛ هیچ درخواست پولی ارسال نشد.",
            "credits": available_credits,
            "minimum_required": retry_minimum,
            "market_snapshot_cached": True,
            "total_scanned": 0
        }

    api_key = os.getenv("FUNDAI_API_KEY", "").strip()
    if not api_key:
        return {"status": "error", "detail": "کلید FundAI در سرور تنظیم نشده است.", "total_scanned": 0}

    try:
        catalog = get_fundai_company_catalog()
        companies = {
            item.get("symbol"): item
            for item in catalog
            if item.get("symbol") and item.get("slug")
            # Trading activity is validated against today's market/watch rows below.
            and not item.get("fund_type")
            and item.get("is_primary_listing", True)
        }

        # FundAI charges market/watch by returned symbol count (0.5 credit
        # per symbol, with a 25-credit minimum). Estimate conservatively from
        # the complete free catalogue BEFORE making the paid market-wide call.
        if not retry_snapshot_exists:
            estimated_market_rows = min(len(catalog), 2000)
            estimated_market_cost = min(100, max(25, math.ceil(estimated_market_rows * 0.5)))
            minimum_credits = estimated_market_cost + technical_reserve + 1
            if available_credits < minimum_credits:
                return {
                    "status": "blocked",
                    "detail": "اعتبار برای دریافت امن تصویر کل بازار و حداقل یک تحلیل تکنیکال کافی نیست؛ هیچ درخواست پولی ارسال نشد.",
                    "credits": available_credits,
                    "catalog_symbols": len(catalog),
                    "estimated_market_cost_with_buffer": estimated_market_cost,
                    "technical_reserve": technical_reserve,
                    "minimum_required": minimum_credits,
                    "market_snapshot_cached": False,
                    "total_scanned": 0
                }

        market_snapshot, market_snapshot_cached = _get_daily_market_watch_snapshot(market_date, api_key)
        market_payload = market_snapshot.get("payload") or {}
        market_rows = market_payload.get("data") or []
        market_meta = market_payload.get("meta") or {}
        # Cached snapshots cost zero on this attempt; original charge is for audit only.
        market_charged = 0 if market_snapshot_cached else number(market_snapshot.get("original_credits_charged", 0))
        if market_snapshot_cached:
            remaining_after_market = available_credits
        else:
            header_remaining = market_snapshot.get("credits_remaining")
            remaining_after_market = number(header_remaining) if header_remaining not in (None, "") else max(0, available_credits - market_charged)
        if remaining_after_market < technical_reserve + 1:
            return {
                "status": "blocked",
                "detail": "پس از دریافت دیده‌بان بازار، اعتبار کافی برای حداقل یک تحلیل تکنیکال و ذخیره امن باقی نماند.",
                "market_credits_charged": market_charged,
                "credits_remaining": remaining_after_market,
                "technical_reserve": technical_reserve,
                "total_scanned": 0
            }

        if not market_rows or not any(row.get("date") == market_date for row in market_rows):
            return {
                "status": "blocked",
                "detail": "داده معاملاتی مربوط به امروز در دیده‌بان کل بازار موجود نیست؛ سیگنال قدیمی تولید نشد.",
                "market_date": market_meta.get("date"),
                "total_scanned": 0,
                "market_credits_charged": market_charged,
                "market_snapshot_cached": market_snapshot_cached
            }

        candidates = []
        for row in market_rows:
            symbol = row.get("symbol")
            company = companies.get(symbol)
            if (
                row.get("group") != "stock"
                or row.get("date") != market_date
                or number(row.get("volume")) <= 0
                or number(row.get("value_rial")) <= 0
                or row.get("individual_net_flow_rial") is None
                or not company
            ):
                continue
            candidates.append({**row, "symbol": symbol, "slug": company["slug"]})

        candidates.sort(key=_market_candidate_rank, reverse=True)
        technical_cap = min(50, max(1, int(os.getenv("BOURSYAR_MAX_TECHNICAL_PER_SCAN", "50"))))
        technical_budget = max(0, int(remaining_after_market) - technical_reserve)
        shortlist_size = min(len(candidates), technical_cap, technical_budget)
        shortlist = candidates[:shortlist_size]
        if not shortlist:
            return {
                "status": "blocked",
                "detail": "هیچ سهم واجد شرایط با معامله امروز پیدا نشد.",
                "market_date": market_date,
                "market_symbols": len(market_rows),
                "eligible_stocks": 0,
                "total_scanned": 0,
                "market_credits_charged": market_charged,
                "market_snapshot_cached": market_snapshot_cached
            }

        if technical_budget < len(shortlist):
            return {
                "status": "blocked",
                "detail": "مانده اعتبار برای تعداد تحلیل‌های برنامه‌ریزی‌شده کافی نیست؛ تحلیل تکنیکال شروع نشد.",
                "market_credits_charged": market_charged,
                "credits_remaining": remaining_after_market,
                "technical_requests_planned": len(shortlist),
                "technical_credit_budget": technical_budget,
                "total_scanned": 0
            }

        results = []
        errors = []
        skipped = []
        technical_credits = 0

        for stock in shortlist:
            symbol = stock["symbol"]
            try:
                if was_stock_analyzed_today(symbol):
                    skipped.append(symbol)
                    continue
                result = _analyze_market_candidate(stock, market_date, api_key)
                if not result:
                    errors.append({"symbol": symbol, "detail": "داده تکنیکال امروز موجود نیست"})
                    continue
                technical_credits += number(result.get("technical_credits_charged", 0))
                # Daily completion is recorded only after selected signals
                # have been persisted successfully (see below).
                results.append(result)
            except Exception as e:
                errors.append({"symbol": symbol, "detail": str(e)})

        signal_candidates = [
            item for item in results
            if item.get("signal_type") in ("buy", "sell")
            and item.get("signal_date") and item.get("entry_price")
        ]
        signal_candidates.sort(key=lambda item: item["total_score"], reverse=True)

        # Enforce the maximum of two buy/sell signals across the entire
        # Tehran trading date, including safe retries after partial failures.
        daily_signal_response = requests.get(
            f"{os.getenv('SUPABASE_URL', '').strip()}/rest/v1/signals",
            headers={
                "apikey": os.getenv("SUPABASE_SECRET_KEY", "").strip(),
                "Authorization": f"Bearer {os.getenv('SUPABASE_SECRET_KEY', '').strip()}"
            },
            params={
                "select": "symbol,signal_type",
                "signal_date": f"eq.{market_date}",
                "signal_type": "in.(buy,sell)",
                "limit": 10
            },
            timeout=15
        )
        daily_signal_response.raise_for_status()
        existing_daily_signals = daily_signal_response.json()
        remaining_signal_slots = max(0, 2 - len(existing_daily_signals))
        top_signals = signal_candidates[:remaining_signal_slots]
        saved_signals = []

        for item in top_signals:
            save_result = save_signal_to_supabase({
                "symbol": item["symbol"],
                "signal_type": item["signal_type"],
                "signal_date": item["signal_date"],
                "entry_price": item["entry_price"],
                "score": item["total_score"],
                "reason": item["reasons"],
                "status": "pending"
            })
            item["signal_save_result"] = save_result
            saved_signals.append({
                "symbol": item["symbol"],
                "signal_type": item["signal_type"],
                "score": item["total_score"],
                "save_result": save_result
            })
            if save_result.get("status") != "ok":
                errors.append({
                    "symbol": item["symbol"],
                    "detail": "ذخیره سیگنال در Supabase ناموفق بود؛ تحلیل روزانه این نماد ثبت نهایی نمی‌شود."
                })

        # Mark symbols only after their signal persistence has been attempted
        # and all selected signals were saved (or confirmed as duplicates).
        if not any(item.get("signal_save_result", {}).get("status") != "ok" for item in top_signals):
            for item in results:
                if not mark_stock_analyzed_today(item["symbol"]):
                    errors.append({
                        "symbol": item["symbol"],
                        "detail": "ثبت تحلیل روزانه در Supabase ناموفق بود."
                    })
                else:
                    item["daily_analysis_saved"] = True

        return {
            "status": "error" if errors else "ok",
            "market_date": market_date,
            "market_symbols": len(market_rows),
            "eligible_stocks": len(candidates),
            "shortlist_size": len(shortlist),
            "technical_credit_budget": technical_budget,
            "market_snapshot_cached": market_snapshot_cached,
            "market_snapshot_original_credits_charged": market_snapshot.get("original_credits_charged", 0),
            "total_scanned": len(results),
            "total_skipped": len(skipped),
            "skipped_symbols": skipped,
            "total_candidates": len(signal_candidates),
            "selected_count": len(top_signals),
            "selected_signals": top_signals,
            "saved_signals": saved_signals,
            "market_credits_charged": market_charged,
            "technical_credits_charged": technical_credits,
            "credits_before_scan": available_credits,
            "errors": errors
        }
    except Exception as e:
        return {"status": "error", "detail": f"خطا در اسکن کل بازار: {str(e)}", "total_scanned": 0}

def _make_app_token(expiry):
    secret = os.getenv("EVALUATION_SECRET", "").strip()
    payload = str(expiry)
    signature = hmac.new(secret.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{payload}.{signature}"


def _valid_app_token(authorization):
    if not authorization.startswith("Bearer "):
        return False
    token = authorization[7:].strip()
    try:
        expiry_text, signature = token.split(".", 1)
        expiry = int(expiry_text)
    except (ValueError, TypeError):
        return False
    if expiry < int(time.time()):
        return False
    expected = _make_app_token(expiry)
    return hmac.compare_digest(token, expected)


@app.post("/pair")
async def pair_app(request: Request):
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="درخواست نامعتبر است")
    supplied = str(body.get("pairing_code", ""))
    expected = os.getenv("APP_PAIRING_CODE", "").strip()
    if not expected or not hmac.compare_digest(supplied, expected):
        raise HTTPException(status_code=403, detail="کد اتصال نادرست است")
    if not os.getenv("EVALUATION_SECRET", "").strip():
        raise HTTPException(status_code=500, detail="تنظیم امنیتی سرور ناقص است")
    expiry = int(time.time()) + 31536000
    return {"status": "ok", "access_token": _make_app_token(expiry), "expires_at": expiry}



@app.get("/entry-stream")
def entry_stream(symbols: str = "", authorization: str = Header(default="")):
    """Proxy FundAI's live order-book stream for today's locked buy candidates only."""
    if not _valid_app_token(authorization):
        raise HTTPException(status_code=401, detail="دسترسی غیرمجاز")

    requested = list(dict.fromkeys(x.strip() for x in symbols.split(",") if x.strip()))
    if not requested or len(requested) > 5:
        raise HTTPException(status_code=400, detail="برای پایش زنده، ۱ تا ۵ نماد لازم است.")

    supabase_url = os.getenv("SUPABASE_URL", "").strip()
    secret_key = os.getenv("SUPABASE_SECRET_KEY", "").strip()
    api_key = os.getenv("FUNDAI_API_KEY", "").strip()
    if not supabase_url or not secret_key or not api_key:
        raise HTTPException(status_code=500, detail="تنظیمات اتصال سرور ناقص است.")

    now_tehran = datetime.now(ZoneInfo("Asia/Tehran"))
    if now_tehran.strftime("%H:%M") > "13:10":
        raise HTTPException(status_code=409, detail="ساعت پایش صف سهام امروز تمام شده است؛ در روز معاملاتی بعد شروع کن.")
    today = now_tehran.date().isoformat()
    try:
        signal_response = requests.get(
            f"{supabase_url}/rest/v1/signals",
            headers={
                "apikey": secret_key,
                "Authorization": f"Bearer {secret_key}",
                "Accept": "application/json"
            },
            params={
                "select": "symbol,signal_type,signal_date,reason,status",
                "signal_date": f"eq.{today}",
                "signal_type": "eq.buy",
                "status": "eq.pending",
                "limit": 10
            },
            timeout=15
        )
        signal_response.raise_for_status()
        signal_rows = signal_response.json()
    except requests.RequestException as e:
        raise HTTPException(status_code=502, detail=f"دریافت سیگنال‌های امروز ناموفق بود: {str(e)}")

    allowed = {
        str(row.get("symbol", "")).strip()
        for row in signal_rows
        if str(row.get("symbol", "")).strip()
    }

    if any(symbol not in allowed for symbol in requested):
        raise HTTPException(status_code=400, detail="فقط نمادهای خرید امروز که در انتظار باز شدن صف هستند قابل پایش‌اند.")

    # FundAI charges 0.2 credit per symbol per trading day (1 credit for 1–5).
    # Check the free balance endpoint before opening a stream that may be charged at market open.
    credit_check = check_fundai_credits()
    if credit_check.get("status") != "ok":
        raise HTTPException(status_code=503, detail="بررسی موجودی اعتبار ناموفق بود؛ پایش زنده باز نشد.")
    minimum_credits = math.ceil(len(requested) / 5)
    available_credits = int(credit_check.get("credits", 0) or 0)
    if available_credits < minimum_credits:
        raise HTTPException(
            status_code=402,
            detail=f"برای پایش زنده این نمادها حداقل {minimum_credits} اعتبار لازم است؛ موجودی فعلی {available_credits} است."
        )

    try:
        upstream = requests.get(
            "https://fundai.ir/api/data/v1/stream/depth/",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Accept": "text/event-stream",
                "Cache-Control": "no-cache"
            },
            params={"symbols": ",".join(requested)},
            stream=True,
            timeout=(15, None)
        )
        if upstream.status_code >= 400:
            try:
                detail = upstream.json().get("detail", upstream.text)
            except Exception:
                detail = upstream.text
            upstream.close()
            raise HTTPException(status_code=upstream.status_code, detail=str(detail))
    except HTTPException:
        raise
    except requests.RequestException as e:
        raise HTTPException(status_code=502, detail=f"اتصال به جریان زنده FundAI برقرار نشد: {str(e)}")

    def forward_events():
        seen_market_open = False
        close_after_status = False
        current_event = ""
        try:
            for line in upstream.iter_lines(decode_unicode=True, chunk_size=1):
                if line is None:
                    continue
                if isinstance(line, bytes):
                    line = line.decode("utf-8", errors="replace")
                yield line + "\n"
                if line.startswith("event:"):
                    current_event = line.split(":", 1)[1].strip()
                elif line.startswith("data:") and current_event == "status":
                    try:
                        status_payload = json.loads(line.split(":", 1)[1].strip())
                        if status_payload.get("market_open") is True:
                            seen_market_open = True
                        elif seen_market_open:
                            close_after_status = True
                    except Exception:
                        pass
                elif line == "" and close_after_status:
                    break
        except requests.RequestException:
            yield 'event: error\ndata: {"detail":"اتصال جریان زنده قطع شد"}\n\n'
        finally:
            upstream.close()

    return StreamingResponse(
        forward_events(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive"
        }
    )


@app.post("/scan-on-open")
def scan_on_open(authorization: str = Header(default="")):
    if not _valid_app_token(authorization):
        raise HTTPException(status_code=401, detail="اتصال امن اپ منقضی یا نامعتبر است")

    supabase_url = os.getenv("SUPABASE_URL", "").strip()
    secret_key = os.getenv("SUPABASE_SECRET_KEY", "").strip()
    if not supabase_url or not secret_key:
        raise HTTPException(status_code=500, detail="تنظیمات پایگاه داده ناقص است")

    # Check credits before taking today's lock. A zero-credit attempt must not
    # consume the daily slot, so the user can retry after topping up.
    credit_check = check_fundai_credits()
    if credit_check.get("status") != "ok":
        return {"status": "error", "detail": "بررسی اعتبار FundAI ناموفق بود؛ اسکن انجام نشد."}
    if not credit_check.get("can_scan"):
        # The company catalogue is a free FundAI endpoint. Use it only to
        # estimate a safe budget; never call a paid endpoint when credits are zero.
        estimate = {}
        try:
            catalog = get_fundai_company_catalog()
            catalogue_count = len(catalog)
            estimated_market_cost = min(
                100,
                max(25, math.ceil(min(catalogue_count, 2000) * 0.5))
            )
            technical_target = min(
                50,
                sum(
                    1 for item in catalog
                    if item.get("symbol")
                    and item.get("slug")
                    and not item.get("fund_type")
                    and item.get("is_primary_listing", True)
                )
            )
            reserve = max(0, int(os.getenv("BOURSYAR_TECHNICAL_CREDIT_RESERVE", "5")))
            estimate = {
                "catalog_symbols": catalogue_count,
                "estimated_market_watch_credits": estimated_market_cost,
                "estimated_technical_credits_for_shortlist": technical_target,
                "technical_reserve": reserve,
                "estimated_minimum_for_50_or_fewer_analyses": estimated_market_cost + technical_target + reserve
            }
        except Exception:
            estimate = {"estimate_available": False}
        return {
            "status": "blocked",
            "detail": "اعتبار FundAI صفر یا ناکافی است؛ هیچ درخواست پولی ارسال نشد و قفل روزانه ثبت نشد.",
            "credits": credit_check.get("credits", 0),
            **estimate
        }

    if os.getenv("BOURSYAR_FULL_MARKET_SCAN_ENABLED", "false").strip().lower() != "true":
        return {
            "status": "blocked",
            "detail": "نسخه اسکن کل بازار هنوز فعال نشده است؛ هیچ اعتبار پولی مصرف نشد و قفل روزانه ثبت نشد."
        }

    today = datetime.now(ZoneInfo("Asia/Tehran")).date().isoformat()
    # Detailed preflight happens inside test_scanner after the free catalogue
    # is loaded, so a fresh full-market request is never sent on an estimate
    # based on a fixed, potentially unsafe credit threshold.

    headers = {
        "apikey": secret_key,
        "Authorization": f"Bearer {secret_key}",
        "Content-Type": "application/json"
    }
    try:
        # Atomic database lock: only one request can acquire today's scan.
        # Failed scans can retry, and abandoned running locks expire after 30 minutes.
        lock_response = requests.post(
            f"{supabase_url}/rest/v1/rpc/acquire_daily_scan_lock",
            headers=headers,
            json={"p_scan_date": today, "p_stale_after_minutes": 30},
            timeout=15
        )
        lock_response.raise_for_status()
        acquired = lock_response.json()

        if not acquired:
            existing_response = requests.get(
                f"{supabase_url}/rest/v1/scan_runs",
                headers=headers,
                params={"select": "status,scanned_count,error_detail,started_at", "scan_date": f"eq.{today}", "limit": 1},
                timeout=15
            )
            existing_response.raise_for_status()
            rows = existing_response.json()
            state = rows[0] if rows else {"status": "unknown"}
            if state.get("status") == "completed":
                return {"status": "already_scanned", "scan_date": today, "signals": get_signals(authorization)["signals"]}
            return {
                "status": state.get("status", "unknown"),
                "scan_date": today,
                "detail": "اسکن امروز در حال اجراست؛ برای جلوگیری از مصرف تکراری اعتبار، درخواست جدید اجرا نشد."
            }

        result = test_scanner(credit_check=credit_check)
        scan_status = "completed" if result.get("status") == "ok" else "failed"
        scanned_count = int(result.get("total_scanned", 0) or 0)
        requests.patch(
            f"{supabase_url}/rest/v1/scan_runs",
            headers={**headers, "Prefer": "return=minimal"},
            params={"scan_date": f"eq.{today}"},
            json={
                "status": scan_status,
                "completed_at": datetime.now(timezone.utc).isoformat() if scan_status == "completed" else None,
                "scanned_count": scanned_count,
                "error_detail": None if scan_status == "completed" else str(result.get("detail", result.get("status", "scan failed")))
            },
            timeout=15
        ).raise_for_status()
        result["scan_date"] = today
        return result
    except requests.RequestException as e:
        raise HTTPException(status_code=503, detail=f"خطای ارتباط با پایگاه داده: {str(e)}")


@app.get("/test-cache")
def test_cache():

    test_key = "boursyar_cache_test"

    test_data = {
        "message": "آزمایش Cache موفق",
        "value": 12345
    }

    saved = save_supabase_cache(
        test_key,
        test_data
    )

    if not saved:
        return {
            "status": "error",
            "step": "save",
            "detail": "ذخیره Cache ناموفق بود"
        }

    loaded = get_supabase_cache(
        test_key,
        ttl=900
    )

    return {
        "status": "ok" if loaded == test_data else "error",
        "saved": saved,
        "loaded_data": loaded,
        "match": loaded == test_data
    }
@app.get("/test-cache-read")
def test_cache_read():

    fetch_calls = []

    def blocked_fetch():
        fetch_calls.append("called")
        raise Exception("Fetch should not run")

    results = {}

    for cache_key in [
        "boursyar_test_price",
        "boursyar_test_technical"
    ]:

        try:
            data, cached = get_cached_data(
                cache_key,
                blocked_fetch,
                ttl=86400
            )

            results[cache_key] = {
                "found": data is not None,
                "cached": cached
            }

        except Exception as e:
            results[cache_key] = {
                "found": False,
                "cached": False,
                "error": str(e)
            }

    return {
        "status": "ok" if not fetch_calls else "error",
        "fetch_called": len(fetch_calls),
        "results": results
    }
@app.get("/test-supabase")
def test_supabase():
    try:
        supabase_url = os.getenv("SUPABASE_URL")
        secret_key = os.getenv("SUPABASE_SECRET_KEY")

        response = requests.get(
            f"{supabase_url}/rest/v1/signals",
            headers={
                "apikey": secret_key,
                "Authorization": f"Bearer {secret_key}"
            },
            params={"select": "id", "limit": 1},
            timeout=20
        )

        return {
            "status": "ok" if response.status_code == 200 else "error",
            "http_status": response.status_code,
            "detail": response.text
        }

    except Exception as e:
        return {
            "status": "error",
            "detail": str(e)
        }

def save_signal_to_supabase(signal):

    supabase_url = os.getenv("SUPABASE_URL")
    secret_key = os.getenv("SUPABASE_SECRET_KEY")

    if not supabase_url or not secret_key:
        return {
            "status": "error",
            "detail": "Supabase settings are missing"
        }

    try:
        response = requests.post(
            f"{supabase_url}/rest/v1/signals",
            headers={
                "apikey": secret_key,
                "Authorization": f"Bearer {secret_key}",
                "Content-Type": "application/json",
                "Prefer": "resolution=ignore-duplicates,return=representation"
            },
            json=signal,
            params={
                "on_conflict": "symbol,signal_date,signal_type"
            },
            timeout=20
        )

        if response.status_code not in (200, 201):
            return {
                "status": "error",
                "http_status": response.status_code,
                "detail": response.text
            }

        try:
            response_data = response.json()
        except ValueError:
            response_data = None

        if isinstance(response_data, list) and len(response_data) == 0:
            operation = "duplicate"
        else:
            operation = "saved"

        return {
            "status": "ok",
            "operation": operation,
            "http_status": response.status_code,
            "detail": response.text
        }

    except Exception as e:
        return {
            "status": "error",
            "detail": str(e)
        }

@app.get("/test-supabase-write")
def test_supabase_write():

    test_signal = {
        "symbol": "TEST",
        "signal_type": "test",
        "signal_date": "2099-01-01",
        "entry_price": 1,
        "score": 0,
        "reason": ["آزمایش اتصال"],
        "status": "test"
    }

    result = save_signal_to_supabase(test_signal)

    if result["status"] != "ok":
        return {
            "status": "error",
            "step": "insert",
            "detail": result
        }

    supabase_url = os.getenv("SUPABASE_URL")
    secret_key = os.getenv("SUPABASE_SECRET_KEY")

    try:
        delete_response = requests.delete(
            f"{supabase_url}/rest/v1/signals",
            headers={
                "apikey": secret_key,
                "Authorization": f"Bearer {secret_key}"
            },
            params={
                "symbol": "eq.TEST",
                "signal_date": "eq.2099-01-01",
                "signal_type": "eq.test"
            },
            timeout=20
        )

        return {
            "status": "ok" if delete_response.status_code in (200, 204) else "error",
            "insert": result["status"],
            "delete_http_status": delete_response.status_code,
            "detail": delete_response.text
        }

    except Exception as e:
        return {
            "status": "error",
            "step": "delete",
            "detail": str(e)
        }
@app.get("/evaluate-signals")
def evaluate_signals(token: str):
    expected_token = os.getenv("EVALUATION_SECRET", "").strip()
    token = token.strip()
    print("TOKEN CHECK:", {
        "received_length": len(token),
        "expected_length": len(expected_token),
        "match": hmac.compare_digest(
            token.encode("utf-8"),
            expected_token.encode("utf-8")
        )
    })
    if not expected_token or not hmac.compare_digest(
        token.encode("utf-8"),
        expected_token.encode("utf-8")
    ):
        raise HTTPException(status_code=403, detail="دسترسی غیرمجاز")

    try:
        supabase_url = os.getenv("SUPABASE_URL")
        secret_key = os.getenv("SUPABASE_SECRET_KEY")
        api_key = os.getenv("FUNDAI_API_KEY")

        supabase_headers = {
            "apikey": secret_key,
            "Authorization": f"Bearer {secret_key}",
            "Content-Type": "application/json"
        }

        response = requests.get(
            f"{supabase_url}/rest/v1/signals",
            headers=supabase_headers,
            params={
                "select": "id,symbol,signal_date,entry_price,status",
                "status": "eq.pending"
            },
            timeout=20
        )

        response.raise_for_status()
        signals = response.json()

        stock_slugs = {
            item.get("symbol"): item.get("slug")
            for item in get_fundai_company_catalog()
            if item.get("symbol") and item.get("slug") and not item.get("fund_type")
        }

        results = []
        errors = []

        for signal in signals:

            symbol = signal["symbol"]
            slug = stock_slugs.get(symbol)

            if not slug:
                errors.append({
                    "symbol": symbol,
                    "detail": "نماد در فهرست اسکنر پیدا نشد"
                })
                continue
            signal_date = datetime.strptime(
                signal["signal_date"],
                "%Y-%m-%d"
            ).date()

            if (datetime.now(ZoneInfo("Asia/Tehran")).date() - signal_date).days < 35:
                results.append({
                    "symbol": symbol,
                    "signal_id": signal["id"],
                    "status": "waiting_for_20_trading_days"
                })
                continue
            try:
                price_response = requests.get(
                    f"https://fundai.ir/api/data/v1/companies/{slug}/prices/",
                    headers={
                        "Authorization": f"Bearer {api_key}"
                    },
                    params={
                        "limit": 30,
                        "adjusted": "true"
                    },
                    timeout=20
                )

                price_response.raise_for_status()

                price_data = price_response.json().get("data") or []

                future_prices = [
                    item for item in price_data
                    if item.get("date")
                    and item["date"] > signal["signal_date"]
                ]

                future_prices.sort(
                    key=lambda item: item["date"]
                )

                entry_price = float(signal["entry_price"])

                updates = {}

                for days in (5, 10, 20):

                    if len(future_prices) >= days:

                        future_price = future_prices[days - 1].get(
                            "close_rial"
                        )

                        if future_price is not None:

                            future_price = float(future_price)

                            updates[f"price_after_{days}_days"] = future_price

                            updates[f"return_{days}_days"] = round(
                                (future_price / entry_price - 1) * 100,
                                2
                            )

                if (
                    "return_5_days" in updates
                    and "return_10_days" in updates
                    and "return_20_days" in updates
                ):
                    updates["status"] = "completed"

                if updates:

                    update_response = requests.patch(
                        f"{supabase_url}/rest/v1/signals",
                        headers={
                            **supabase_headers,
                            "Prefer": "return=representation"
                        },
                        params={
                            "id": f"eq.{signal['id']}"
                        },
                        json=updates,
                        timeout=20
                    )

                    update_response.raise_for_status()

                results.append({
                    "symbol": symbol,
                    "signal_id": signal["id"],
                    "updated_fields": list(updates.keys())
                })

            except Exception as e:
                errors.append({
                    "symbol": symbol,
                    "detail": str(e)
                })

        return {
            "status": "ok",
            "total_signals": len(signals),
            "updated": len(results),
            "errors": errors,
            "results": results
        }

    except Exception as e:
        return {
            "status": "error",
            "detail": str(e)
        }


def _portfolio_headers():
    supabase_url = os.getenv("SUPABASE_URL", "").strip()
    secret_key = os.getenv("SUPABASE_SECRET_KEY", "").strip()
    if not supabase_url or not secret_key:
        raise HTTPException(status_code=500, detail="تنظیمات پایگاه داده ناقص است")
    return supabase_url, {
        "apikey": secret_key,
        "Authorization": f"Bearer {secret_key}",
        "Content-Type": "application/json",
        "Accept": "application/json"
    }


def _portfolio_monitor_preflight(api_key, slugs, market_day):
    """Check the total uncached monitoring cost before issuing any paid symbol requests."""
    unique_slugs = sorted(set(slug for slug in slugs if slug))
    uncached_slugs = []
    for slug in unique_slugs:
        cache_key = f"boursyar_portfolio_monitor_{market_day}_{slug}"
        try:
            cached = get_supabase_cache(cache_key, ttl=3 * 86400) is not None
        except Exception:
            cached = False
        if not cached:
            uncached_slugs.append(slug)

    if not uncached_slugs:
        return {"status": "ok", "estimated_credits": 0, "credits_remaining": None, "uncached_symbols": []}

    dataset_catalog = _fundai_dataset_catalog(api_key)
    per_symbol_cost = 0
    for dataset in ("prices", "technical"):
        item = dataset_catalog.get(dataset)
        if not item or item.get("available") is False:
            return {"status": "unavailable", "detail": f"دسترسی داده {dataset} برای پایش سبد فعال نیست؛ هیچ درخواست پولی ارسال نشد."}
        unit_cost = number(item.get("cost"))
        per_rows = max(1, int(number(item.get("per_rows")) or 1))
        per_symbol_cost += int(math.ceil(1 / per_rows) * unit_cost)

    estimated = per_symbol_cost * len(uncached_slugs)
    account_response = requests.get(
        "https://fundai.ir/api/data/v1/me/",
        headers={"Authorization": f"Bearer {api_key}"},
        timeout=15
    )
    account_response.raise_for_status()
    balance = number(((account_response.json() or {}).get("data") or {}).get("credits"))
    if balance < estimated:
        return {
            "status": "insufficient_credits",
            "estimated_credits": estimated,
            "credits_remaining": int(balance),
            "uncached_symbols": uncached_slugs,
            "detail": f"اعتبار کافی برای پایش کامل سبد وجود ندارد؛ برآورد {estimated} و موجودی {int(balance)} اعتبار است. برای جلوگیری از پایش ناقص، هیچ درخواست پولی ارسال نشد."
        }
    return {
        "status": "ok",
        "estimated_credits": estimated,
        "credits_remaining": int(balance),
        "uncached_symbols": uncached_slugs
    }

def _monitor_open_portfolio_positions(positions):
    """Check only held symbols, at most once per Tehran trading day."""
    open_positions = [p for p in positions if p.get("status") == "open"]
    if not open_positions:
        return positions, {"status": "empty", "detail": "سبد خرید بازی برای پایش وجود ندارد."}

    now_tehran = datetime.now(ZoneInfo("Asia/Tehran"))
    # Tehran market trading days: Saturday through Wednesday.
    if now_tehran.weekday() not in (5, 6, 0, 1, 2):
        return positions, {
            "status": "waiting_for_market",
            "detail": "امروز بازار سهام تعطیل است؛ آخرین اطلاعات ذخیره‌شده حفظ شده است."
        }
    if now_tehran.hour < 13:
        return positions, {
            "status": "waiting_for_market_close",
            "detail": "پایش روزانه پس از پایان معاملات انجام می‌شود."
        }

    api_key = os.getenv("FUNDAI_API_KEY", "").strip()
    if not api_key:
        return positions, {"status": "error", "detail": "تنظیمات داده بازار در دسترس نیست."}

    try:
        catalog = get_fundai_company_catalog()
        slugs = {
            item.get("symbol"): item.get("slug")
            for item in catalog
            if item.get("symbol") and item.get("slug") and not item.get("fund_type")
        }
    except Exception:
        return positions, {"status": "error", "detail": "دریافت فهرست نمادها ناموفق بود."}

    market_day = now_tehran.date().isoformat()
    monitor_slugs = [
        slugs.get(str(position.get("symbol", "")).strip())
        for position in open_positions
    ]
    preflight = _portfolio_monitor_preflight(api_key, monitor_slugs, market_day)
    if preflight.get("status") != "ok":
        return positions, {
            "status": preflight.get("status", "error"),
            "checked_symbols": 0,
            "estimated_credits": preflight.get("estimated_credits"),
            "credits_remaining": preflight.get("credits_remaining"),
            "detail": preflight.get("detail", "پیش‌بررسی اعتبار پایش سبد ناموفق بود؛ هیچ درخواست پولی ارسال نشد.")
        }
    headers = {"Authorization": f"Bearer {api_key}"}
    symbol_data = {}
    errors = []

    for position in open_positions:
        symbol = str(position.get("symbol", "")).strip()
        slug = slugs.get(symbol)
        if not slug:
            symbol_data[symbol] = {"monitor_status": "symbol_not_found"}
            errors.append(symbol)
            continue
        if slug in symbol_data:
            continue

        def fetch_monitor_data():
            price_response = requests.get(
                f"https://fundai.ir/api/data/v1/companies/{slug}/prices/",
                headers=headers,
                params={"limit": 1, "adjusted": "true"},
                timeout=20
            )
            price_response.raise_for_status()
            price_rows = price_response.json().get("data") or []
            if not price_rows:
                raise Exception("داده قیمت موجود نیست")

            technical_response = requests.get(
                f"https://fundai.ir/api/data/v1/companies/{slug}/technical/",
                headers=headers,
                params={"limit": 1},
                timeout=20
            )
            technical_response.raise_for_status()
            technical_rows = technical_response.json().get("data") or []
            if not technical_rows:
                raise Exception("داده تحلیل تکنیکال موجود نیست")

            price = price_rows[0]
            technical = technical_rows[0]
            price_date = price.get("date")
            technical_date = technical.get("date")
            if price_date and technical_date and price_date != technical_date:
                raise Exception("تاریخ داده قیمت و تحلیل تکنیکال یکسان نیست")

            current_price = price.get("close_rial") or price.get("last_rial")
            if current_price is None or float(current_price) <= 0:
                raise Exception("قیمت معتبر دریافت نشد")

            sell_result = calculate_sell_score(price, technical)
            return {
                "current_price_rial": float(current_price),
                "market_date": price_date or market_day,
                "market_date_jalali": price.get("date_jalali"),
                "sell_score": int(sell_result.get("sell_score", 0)),
                "sell_reasons": sell_result.get("sell_reasons", []),
                "atr_14_rial": number(technical.get("atr_14_rial")) if technical.get("atr_14_rial") is not None else None,
                "ema_20_rial": number(technical.get("ema_20_rial")) if technical.get("ema_20_rial") is not None else None,
                "psar_rial": number(technical.get("psar_rial")) if technical.get("psar_rial") is not None else None,
                "checked_at": now_tehran.isoformat()
            }

        try:
            monitor_data, _ = get_cached_data(
                f"boursyar_portfolio_monitor_{market_day}_{slug}",
                fetch_monitor_data,
                ttl=3 * 86400
            )
            symbol_data[slug] = monitor_data
        except Exception:
            symbol_data[slug] = {"monitor_status": "data_unavailable"}
            errors.append(symbol)

    enriched = []
    for position in positions:
        row = dict(position)
        if row.get("status") != "open":
            enriched.append(row)
            continue

        symbol = str(row.get("symbol", "")).strip()
        slug = slugs.get(symbol)
        data = symbol_data.get(slug) if slug else symbol_data.get(symbol)
        if not data or data.get("monitor_status"):
            row["monitor_status"] = (data or {}).get("monitor_status", "data_unavailable")
            enriched.append(row)
            continue

        current = float(data["current_price_rial"])
        buy_price = float(row.get("buy_price") or 0)
        pnl_percent = round((current / buy_price - 1) * 100, 2) if buy_price > 0 else None
        stop = row.get("stop_loss_price")
        target = row.get("target_price")
        score = int(data.get("sell_score", 0))
        # Warn when the latest closing price is within 3% of a user-set
        # stop-loss or target. Distances are measured from current price.
        proximity_limit_percent = 3.0
        stop_distance_percent = (
            round((current - float(stop)) / current * 100, 2)
            if stop is not None and current > 0 else None
        )
        target_distance_percent = (
            round((float(target) - current) / current * 100, 2)
            if target is not None and current > 0 else None
        )

        if stop is not None and current <= float(stop):
            alert_code = "stop_loss"
            alert_text = "قیمت به حد ضرر ثبت‌شده رسیده یا از آن پایین‌تر است؛ بررسی فوری موقعیت لازم است."
        elif target is not None and current >= float(target):
            alert_code = "target_reached"
            alert_text = "قیمت به هدف ثبت‌شده رسیده یا از آن عبور کرده است؛ موقعیت را بررسی کن."
        elif stop_distance_percent is not None and 0 <= stop_distance_percent <= proximity_limit_percent:
            alert_code = "near_stop_loss"
            alert_text = f"هشدار نزدیک‌شدن به حد ضرر: فاصله قیمت فعلی تا حد ضرر حدود {stop_distance_percent}٪ است."
        elif target_distance_percent is not None and 0 <= target_distance_percent <= proximity_limit_percent:
            alert_code = "near_target"
            alert_text = f"قیمت به هدف ثبت‌شده نزدیک شده است؛ فاصله تا هدف حدود {target_distance_percent}٪ است."
        elif score >= 8:
            alert_code = "strong_sell_warning"
            alert_text = "هشدار تکنیکال فروش قوی؛ شرایط خروج را بررسی کن."
        elif score >= 6:
            alert_code = "sell_watch"
            alert_text = "نشانه‌های ضعف تکنیکال دیده شده؛ سهم نیازمند بازبینی است."
        else:
            alert_code = "hold_watch"
            alert_text = "فعلاً هشدار تکنیکال فروش قوی یا نزدیک‌شدن به حدود قیمت ثبت‌شده دیده نشده است."

        # Flag old market data explicitly; never present it as a fresh assessment.
        market_date_value = data.get("market_date")
        market_age_days = None
        if market_date_value:
            try:
                market_age_days = max(
                    0, (now_tehran.date() - datetime.strptime(market_date_value, "%Y-%m-%d").date()).days
                )
            except (TypeError, ValueError):
                market_age_days = None
        data_is_stale = market_age_days is not None and market_age_days > 4
        if data_is_stale:
            alert_code = "stale_data"
            alert_text = "داده بازار قدیمی است؛ تا دریافت داده تازه، به این ارزیابی برای تصمیم خروج تکیه نکن."

        exit_reference_price = None
        exit_reference_source = None
        if alert_code == "stop_loss":
            exit_reference_price = float(stop)
            exit_reference_source = "user_stop"
        elif alert_code == "target_reached":
            exit_reference_price = float(target)
            exit_reference_source = "user_target"
        elif alert_code in ("strong_sell_warning", "sell_watch") and not data_is_stale:
            atr = number(data.get("atr_14_rial"))
            if atr > 0:
                # A volatility-adjusted protective threshold, not a guaranteed execution price.
                exit_reference_price = round(max(0, current - 2.0 * atr), 2)
                exit_reference_source = "atr_2x"

        sell_reasons = data.get("sell_reasons", [])
        row.update({
            "monitor_status": "ok",
            "current_price_rial": current,
            "market_date": data.get("market_date"),
            "market_date_jalali": data.get("market_date_jalali"),
            "market_age_days": market_age_days,
            "data_is_stale": data_is_stale,
            "profit_loss_percent": pnl_percent,
            "sell_score": score,
            "sell_score_max": data.get("sell_score_max", 12),
            "sell_strength": "strong" if score >= 8 else ("watch" if score >= 6 else "low"),
            "sell_reasons": sell_reasons,
            "sell_reasons_text": "؛ ".join(sell_reasons) if sell_reasons else "معیارهای هشدار فروش فعال نشده‌اند.",
            "suggested_action": (
                "urgent_review" if alert_code in ("stop_loss", "strong_sell_warning")
                else "review" if alert_code in ("target_reached", "near_stop_loss", "near_target", "sell_watch")
                else "hold_watch" if alert_code == "hold_watch"
                else "wait_for_fresh_data"
            ),
            "exit_reference_price_rial": exit_reference_price,
            "exit_reference_source": exit_reference_source,
            "atr_14_rial": data.get("atr_14_rial"),
            "ema_20_rial": data.get("ema_20_rial"),
            "psar_rial": data.get("psar_rial"),
            "stop_distance_percent": stop_distance_percent,
            "target_distance_percent": target_distance_percent,
            "alert_code": alert_code,
            "alert_text": alert_text,
            "checked_at": data.get("checked_at")
        })
        enriched.append(row)

    status = "ok" if not errors else "partial"
    return enriched, {
        "status": status,
        "checked_symbols": len([x for x in symbol_data.values() if not x.get("monitor_status")]),
        "errors": errors,
        "detail": "پایش فقط برای نمادهای موجود در سبد انجام شد."
    }



def _fundai_dataset_catalog(api_key):
    response = requests.get(
        "https://fundai.ir/api/data/v1/datasets/",
        headers={"Authorization": f"Bearer {api_key}"},
        timeout=20
    )
    response.raise_for_status()
    rows = (response.json() or {}).get("data") or []
    return {row.get("key"): row for row in rows if isinstance(row, dict) and row.get("key")}


def _fundamental_cost_estimate(api_key):
    catalog = _fundai_dataset_catalog(api_key)
    def cost(key, rows, fallback):
        item = catalog.get(key)
        if not item or item.get("available") is False:
            return fallback
        unit_cost = number(item.get("cost"))
        per_rows = max(1, int(number(item.get("per_rows")) or 1))
        return int(math.ceil(rows / per_rows) * unit_cost)
    return {
        "ratios": cost("ratios", 1, 20),
        "statements_ttm": cost("statements_ttm", 1, 20),
        "sales_raw": cost("sales_raw", 3, 45),
        "prices": cost("prices", 20, 2),
        "technical": cost("technical", 1, 1)
    }


def _fundamental_cost_estimate_for_company(api_key, slug):
    """Estimate only uncached FundAI requests; cached datasets cost zero credits."""
    base_costs = _fundamental_cost_estimate(api_key)
    cache_specs = {
        "ratios": (f"fundamental_v1_{slug}_ratios", 20 * 86400),
        "statements_ttm": (f"fundamental_v1_{slug}_ttm", 90 * 86400),
        "sales_raw": (f"fundamental_v1_{slug}_sales3", 30 * 86400),
        "prices": (f"fundamental_v1_{slug}_prices20", 86400),
        "technical": (f"fundamental_v1_{slug}_technical", 86400),
    }
    cached_datasets = []
    adjusted_costs = {}
    for dataset, (cache_key, ttl) in cache_specs.items():
        try:
            is_cached = get_supabase_cache(cache_key, ttl=ttl) is not None
        except Exception:
            # Fail closed for budgeting: if cache state cannot be verified,
            # assume the request may cost the full uncached amount.
            is_cached = False
        if is_cached:
            cached_datasets.append(dataset)
        adjusted_costs[dataset] = 0 if is_cached else base_costs.get(dataset, 0)
    return adjusted_costs, cached_datasets


def _fundamental_missing_uncached_datasets(dataset_catalog, required_datasets, cached_datasets):
    """Return only required datasets that are unavailable and not already cached."""
    cached = set(cached_datasets or [])
    return [
        key for key in required_datasets
        if (key not in dataset_catalog or dataset_catalog[key].get("available") is False)
        and key not in cached
    ]


def _fundamental_fetch_cached(cache_key, url, api_key, params, ttl):
    def fetch():
        response = requests.get(
            url,
            headers={"Authorization": f"Bearer {api_key}"},
            params=params,
            timeout=30
        )
        response.raise_for_status()
        return {
            "payload": response.json(),
            "credits_charged": number(response.headers.get("X-Credits-Charged", 0)),
            "credits_remaining": response.headers.get("X-Credits-Remaining"),
            "updated_at": (response.json().get("meta") or {}).get("updated_at")
        }
    result, cached = get_cached_data(cache_key, fetch, ttl=ttl)
    return result, cached


def _fundamental_assessment(score, scored):
    """Avoid strong labels when the available fundamental evidence is sparse."""
    if scored < 4:
        return "داده بنیادی ناکافی برای نتیجه‌گیری"
    ratio = score / scored
    if ratio >= 0.7:
        return "قوی‌تر از نظر داده‌های موجود"
    if ratio >= 0.4:
        return "ترکیبی و نیازمند احتیاط"
    return "دارای ریسک بنیادی قابل توجه"


def _fundamental_industry_profile(industry_name):
    """Avoid applying industrial leverage thresholds to financial companies."""
    name = str(industry_name or "").strip().lower()
    financial_terms = (
        "بانک", "بانکی", "بیمه", "سرمایه گذاری", "سرمایه‌گذاری",
        "اعتباری", "لیزینگ", "کارگزاری", "مالی"
    )
    if any(term in name for term in financial_terms):
        return {
            "profile": "financial",
            "label": "مالی",
            "excluded_metrics": ["debt_to_equity"],
            "note": (
                "نسبت بدهی به حقوق صاحبان سهام در امتیاز این شرکت لحاظ نشده؛ "
                "برای ارزیابی تخصصی شرکت‌های مالی، شاخص‌هایی مانند کفایت سرمایه "
                "و مطالبات غیرجاری لازم است که در این گزارش دریافت نمی‌شوند."
            )
        }
    return {
        "profile": "general",
        "label": "عمومی",
        "excluded_metrics": [],
        "note": (
            "آستانه‌های امتیازدهی عمومی‌اند و جایگزین مقایسه تخصصی با شرکت‌های "
            "هم‌صنعت نیستند."
        )
    }


def _fundamental_technical_assessment(metrics):
    """Summarise indicators without producing a price forecast or trade signal."""
    signals = []
    rsi = metrics.get("rsi_14")
    macd = metrics.get("macd_histogram_rial")
    adx = metrics.get("adx_14")
    close = metrics.get("latest_close_price_rial")
    sma = metrics.get("sma_20_rial")
    ema = metrics.get("ema_20_rial")

    if rsi is not None:
        if rsi >= 70:
            signals.append("RSI بالاتر از ۷۰ است؛ احتمال داغ‌شدن کوتاه‌مدت سهم وجود دارد.")
        elif rsi <= 30:
            signals.append("RSI پایین‌تر از ۳۰ است؛ سهم ممکن است در وضعیت فروش افراطی باشد.")
        else:
            signals.append("RSI خارج از محدوده‌های متعارف اشباع خرید و فروش است.")
    if macd is not None:
        signals.append("هیستوگرام MACD مثبت است." if macd > 0 else
                       "هیستوگرام MACD منفی است." if macd < 0 else
                       "هیستوگرام MACD نزدیک صفر است.")
    if adx is not None:
        signals.append("ADX از قدرت روند قابل توجه حکایت دارد." if adx >= 25 else
                       "ADX هنوز قدرت روند بالایی را تأیید نمی‌کند.")
    if close is not None and sma is not None and ema is not None:
        if close > sma and close > ema:
            signals.append("قیمت پایانی بالاتر از SMA20 و EMA20 قرار دارد.")
        elif close < sma and close < ema:
            signals.append("قیمت پایانی پایین‌تر از SMA20 و EMA20 قرار دارد.")
        else:
            signals.append("جایگاه قیمت نسبت به میانگین‌های ۲۰روزه یکدست نیست.")

    return {
        "status": "indicative" if signals else "insufficient_data",
        "summary": (
            "این جمع‌بندی صرفاً توصیف شاخص‌های موجود است و سیگنال خرید یا فروش نیست."
            if signals else "داده تکنیکال کافی برای جمع‌بندی وجود ندارد."
        ),
        "signals": signals
    }


def _fundamental_number(row, key):
    value = row.get(key) if isinstance(row, dict) else None
    return None if value is None else number(value)


@app.get("/analysis/fundamental/estimate")
def estimate_fundamental_analysis(symbol: str, authorization: str = Header(default="")):
    if not _valid_app_token(authorization):
        raise HTTPException(status_code=401, detail="دسترسی غیرمجاز")
    symbol = str(symbol or "").strip()
    if not symbol or len(symbol) > 40:
        raise HTTPException(status_code=400, detail="نماد معتبر نیست")
    api_key = os.getenv("FUNDAI_API_KEY", "").strip()
    if not api_key:
        raise HTTPException(status_code=500, detail="کلید FundAI تنظیم نشده است")
    try:
        catalog = get_fundai_company_catalog()
        company = next((x for x in catalog if x.get("symbol") == symbol and not x.get("fund_type")), None)
        if not company:
            raise HTTPException(status_code=404, detail="نماد در فهرست شرکت‌های FundAI پیدا نشد")
        dataset_catalog = _fundai_dataset_catalog(api_key)
        required_datasets = ["ratios", "statements_ttm", "sales_raw", "prices", "technical"]
        estimate, cached_datasets = _fundamental_cost_estimate_for_company(api_key, company.get("slug"))
        unavailable_datasets = _fundamental_missing_uncached_datasets(
            dataset_catalog, required_datasets, cached_datasets
        )
        total = sum(estimate.values())
        account_response = requests.get(
            "https://fundai.ir/api/data/v1/me/",
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=15
        )
        account_response.raise_for_status()
        account = (account_response.json() or {}).get("data") or {}
        if scored < 4:
            warnings.append("تعداد شاخص‌های بنیادی معتبر برای نتیجه‌گیری کافی نیست؛ این گزارش را فقط غربال اولیه بدان.")

        industry = company.get("industry") or {}
        return {
            "status": "ok",
            "symbol": symbol,
            "company_name": company.get("name"),
            "industry": industry.get("name"),
            "industry_slug": industry.get("slug"),
            "estimated_credits": total,
            "cost_breakdown": estimate,
            "cached_datasets": cached_datasets,
            "credits_remaining": account.get("credits"),
            "unavailable_datasets": unavailable_datasets,
            "can_run": number(account.get("credits")) >= total and not unavailable_datasets,
            "cache_policy": "نسبت‌ها ۲۰ روز، صورت‌های مالی TTM سه ماه، فروش ماهانه ۳۰ روز، قیمت و تکنیکال یک روز کش می‌شوند؛ داده کش‌شده دوباره هزینه ندارد.",
            "warning": "تحلیل عمیق دستی است و فقط پس از تأیید شما درخواست‌های پولی اجرا می‌شوند."
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"برآورد هزینه تحلیل ناموفق بود: {str(e)}")


@app.post("/analysis/fundamental")
async def run_fundamental_analysis(request: Request, authorization: str = Header(default="")):
    if not _valid_app_token(authorization):
        raise HTTPException(status_code=401, detail="دسترسی غیرمجاز")
    try:
        body = await request.json()
        symbol = str(body.get("symbol") or "").strip()
        max_credits = int(body.get("max_credits") or 0)
        if not symbol or len(symbol) > 40 or max_credits < 0:
            raise ValueError("ورودی نامعتبر")
    except Exception:
        raise HTTPException(status_code=400, detail="نماد یا سقف اعتبار تأییدشده معتبر نیست")

    api_key = os.getenv("FUNDAI_API_KEY", "").strip()
    if not api_key:
        raise HTTPException(status_code=500, detail="کلید FundAI تنظیم نشده است")
    try:
        catalog = get_fundai_company_catalog()
        company = next((x for x in catalog if x.get("symbol") == symbol and not x.get("fund_type")), None)
        if not company:
            raise HTTPException(status_code=404, detail="نماد در فهرست شرکت‌های FundAI پیدا نشد")
        dataset_catalog = _fundai_dataset_catalog(api_key)
        required_datasets = ["ratios", "statements_ttm", "sales_raw", "prices", "technical"]
        # Cached data remains usable even if the current account catalogue does not
        # expose that dataset. Only unavailable, uncached data must block execution.
        estimate, cached_datasets = _fundamental_cost_estimate_for_company(api_key, company.get("slug"))
        unavailable_datasets = _fundamental_missing_uncached_datasets(
            dataset_catalog, required_datasets, cached_datasets
        )
        if unavailable_datasets:
            raise HTTPException(
                status_code=403,
                detail="دسترسی حساب به داده‌های ذخیره‌نشده کامل نیست: "
                + ", ".join(unavailable_datasets)
                + "؛ هیچ درخواست پولی اجرا نشد."
            )
        estimated_total = sum(estimate.values())
        if estimated_total > max_credits:
            raise HTTPException(status_code=409, detail=f"برآورد هزینه {estimated_total} اعتبار است و از سقف تأییدشده شما بیشتر است؛ هیچ داده پولی دریافت نشد.")

        account_response = requests.get(
            "https://fundai.ir/api/data/v1/me/",
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=15
        )
        account_response.raise_for_status()
        balance = number(((account_response.json() or {}).get("data") or {}).get("credits"))
        if balance < estimated_total:
            raise HTTPException(status_code=402, detail=f"اعتبار کافی نیست؛ موجودی {int(balance)} و برآورد هزینه {estimated_total} است.")

        slug = company.get("slug")
        base = f"https://fundai.ir/api/data/v1/companies/{slug}"
        ratios, ratios_cached = _fundamental_fetch_cached(
            f"fundamental_v1_{slug}_ratios", f"{base}/ratios/", api_key,
            {"limit": 1}, 20 * 86400
        )
        ttm, ttm_cached = _fundamental_fetch_cached(
            f"fundamental_v1_{slug}_ttm", f"{base}/statements/ttm/", api_key,
            {"limit": 1}, 90 * 86400
        )
        sales, sales_cached = _fundamental_fetch_cached(
            f"fundamental_v1_{slug}_sales3", f"{base}/sales/raw/", api_key,
            {"limit": 3, "period": 1, "totals": "true", "attr": "sale_price"}, 30 * 86400
        )
        prices, prices_cached = _fundamental_fetch_cached(
            f"fundamental_v1_{slug}_prices20", f"{base}/prices/", api_key,
            {"limit": 20}, 86400
        )
        technical, technical_cached = _fundamental_fetch_cached(
            f"fundamental_v1_{slug}_technical", f"{base}/technical/", api_key,
            {"limit": 1}, 86400
        )

        ratio_rows = (ratios.get("payload") or {}).get("data") or []
        ttm_rows = (ttm.get("payload") or {}).get("data") or []
        sales_rows = (sales.get("payload") or {}).get("data") or []
        price_rows = (prices.get("payload") or {}).get("data") or []
        technical_rows = (technical.get("payload") or {}).get("data") or []
        ratio = ratio_rows[0] if ratio_rows else {}
        latest_ttm = {}
        for row in ttm_rows:
            if row.get("duration") and row.get("line_slug"):
                latest_ttm[row.get("line_slug")] = row

        def find_ttm(*needles):
            for row in ttm_rows:
                label = str(row.get("line_slug") or "") + " " + str(row.get("line_title") or "")
                if any(n in label.lower() for n in needles):
                    return _fundamental_number(row, "value")
            return None

        sales_values = [
            number(row.get("value")) for row in sales_rows
            if row.get("value") is not None and row.get("is_total")
        ]
        sales_growth = None
        if len(sales_values) >= 2 and sales_values[-2] != 0:
            sales_growth = round((sales_values[0] / sales_values[-1] - 1) * 100, 2)

        avg_value = None
        daily_values = [number(row.get("value_rial")) for row in price_rows if row.get("value_rial") is not None]
        if daily_values:
            avg_value = round(sum(daily_values) / len(daily_values))
        closes = [number(row.get("close_price_rial") or row.get("close_rial")) for row in price_rows]
        closes = [x for x in closes if x > 0]
        volatility = None
        if len(closes) >= 5:
            returns = [(closes[i] / closes[i+1] - 1) * 100 for i in range(len(closes)-1) if closes[i+1] > 0]
            if returns:
                mean = sum(returns) / len(returns)
                volatility = round(math.sqrt(sum((x-mean)**2 for x in returns)/len(returns)), 2)

        metrics = {
            "pe_ttm": _fundamental_number(ratio, "pe_ttm"),
            "ps_ttm": _fundamental_number(ratio, "ps_ttm"),
            "pb": _fundamental_number(ratio, "pb"),
            "roe_ttm_pct": _fundamental_number(ratio, "roe_ttm_pct"),
            "roa_ttm_pct": _fundamental_number(ratio, "roa_ttm_pct"),
            "gross_margin_ttm_pct": _fundamental_number(ratio, "gross_margin_ttm_pct"),
            "net_margin_ttm_pct": _fundamental_number(ratio, "net_margin_ttm_pct"),
            "debt_to_equity": _fundamental_number(ratio, "debt_to_equity"),
            "ocf_to_net_profit_ttm": _fundamental_number(ratio, "ocf_to_net_profit_ttm"),
            "operating_cash_flow_ttm_million_rial": _fundamental_number(ratio, "operating_cash_flow_ttm_million_rial"),
            "eps_ttm_rial": _fundamental_number(ratio, "eps_ttm_rial"),
            "sales_growth_latest_vs_oldest_pct": sales_growth,
            "average_daily_traded_value_rial": avg_value,
            "daily_return_volatility_pct": volatility,
            "latest_close_price_rial": closes[0] if closes else None,
            "rsi_14": _fundamental_number(technical_rows[0], "rsi_14") if technical_rows else None,
            "adx_14": _fundamental_number(technical_rows[0], "adx_14") if technical_rows else None,
            "macd_histogram_rial": _fundamental_number(technical_rows[0], "macd_histogram_rial") if technical_rows else None,
            "atr_14_rial": _fundamental_number(technical_rows[0], "atr_14_rial") if technical_rows else None,
            "sma_20_rial": _fundamental_number(technical_rows[0], "sma_20_rial") if technical_rows else None,
            "ema_20_rial": _fundamental_number(technical_rows[0], "ema_20_rial") if technical_rows else None
        }
        financial_highlights = [
            {
                "title": row.get("line_title"),
                "line": row.get("line_slug"),
                "period": row.get("period_end_jalali") or row.get("period_end"),
                "value": row.get("value"),
                "unit": row.get("unit")
            }
            for row in ttm_rows[:24]
            if isinstance(row, dict) and row.get("value") is not None
        ]

        score = 0
        scored = 0
        reasons = []
        warnings = []
        def judge(key, label, good, bad):
            nonlocal score, scored
            value = metrics.get(key)
            if value is None:
                return
            scored += 1
            if good(value):
                score += 1
                reasons.append(label + ": مناسب")
            elif bad(value):
                reasons.append(label + ": نیازمند احتیاط")
                warnings.append(label + " وضعیت نامطلوب دارد")

        judge("roe_ttm_pct", "بازده حقوق صاحبان سهام", lambda v: v >= 15, lambda v: v < 5)
        judge("gross_margin_ttm_pct", "حاشیه سود ناخالص", lambda v: v >= 20, lambda v: v < 5)
        judge("net_margin_ttm_pct", "حاشیه سود خالص", lambda v: v >= 10, lambda v: v < 0)
        judge("ocf_to_net_profit_ttm", "پوشش سود با جریان نقد عملیاتی", lambda v: v >= 0.8, lambda v: v < 0)
        judge("sales_growth_latest_vs_oldest_pct", "روند فروش سه‌ماهه", lambda v: v > 0, lambda v: v < -10)
        if metrics["pe_ttm"] is not None and metrics["pe_ttm"] <= 0:
            warnings.append("P/E غیرمثبت است؛ سودآوری جاری ممکن است منفی یا نامتعارف باشد.")
        if metrics["average_daily_traded_value_rial"] is not None and metrics["average_daily_traded_value_rial"] < 5_000_000_000:
            warnings.append("میانگین ارزش معاملات روزانه پایین است؛ ریسک نقدشوندگی را جدی بگیر.")
        if metrics["daily_return_volatility_pct"] is not None and metrics["daily_return_volatility_pct"] > 4:
            warnings.append("نوسان روزانه اخیر بالاست؛ اندازه موقعیت و حد ضرر باید محافظه‌کارانه باشد.")

        industry = company.get("industry") or {}
        industry_profile = _fundamental_industry_profile(industry.get("name"))
        if industry_profile["profile"] == "financial":
            warnings.append(industry_profile["note"])
        else:
            judge("debt_to_equity", "اهرم مالی", lambda v: v < 1, lambda v: v > 2)

        technical_assessment = _fundamental_technical_assessment(metrics)
        peers = [
            {"symbol": x.get("symbol"), "name": x.get("name")}
            for x in catalog
            if (x.get("industry") or {}).get("slug") == industry.get("slug")
            and x.get("symbol") != symbol and not x.get("fund_type")
        ][:8]
        available_metric_count = sum(value is not None for value in metrics.values())
        data_quality = {
            "available_metrics": available_metric_count,
            "total_metrics": len(metrics),
            "coverage_pct": round(available_metric_count / max(1, len(metrics)) * 100, 1),
            "fundamental_scored_metrics": scored,
            "status": "adequate" if scored >= 4 else "limited",
            "note": (
                "پوشش داده‌ها فقط تعداد شاخص‌های دارای مقدار را نشان می‌دهد؛ "
                "کامل‌بودن یا صحت منبع را تضمین نمی‌کند."
            )
        }
        charged = sum(number(x.get("credits_charged")) for x in (ratios, ttm, sales, prices, technical))
        remaining_headers = [x.get("credits_remaining") for x in (ratios, ttm, sales, prices, technical) if x.get("credits_remaining") is not None]
        return {
            "status": "ok",
            "symbol": symbol,
            "company_name": company.get("name"),
            "industry": industry.get("name"),
            "industry_profile": industry_profile,
            "industry_peer_count": len([x for x in catalog if (x.get("industry") or {}).get("slug") == industry.get("slug") and x.get("symbol") != symbol]),
            "industry_peers": peers,
            "peer_comparison_performed": False,
            "metrics": metrics,
            "data_quality": data_quality,
            "technical_assessment": technical_assessment,
            "financial_statement_highlights": financial_highlights,
            "fundamental_score": score,
            "fundamental_score_max": scored,
            "assessment": _fundamental_assessment(score, scored),
            "positive_factors": reasons,
            "risk_flags": warnings,
            "data_dates": {
                "ratios": (ratios.get("payload") or {}).get("meta", {}).get("updated_at"),
                "ttm": (ttm.get("payload") or {}).get("meta", {}).get("updated_at"),
                "sales": (sales.get("payload") or {}).get("meta", {}).get("updated_at"),
                "prices": (prices.get("payload") or {}).get("meta", {}).get("updated_at")
            },
            "cache": {"ratios": ratios_cached, "ttm": ttm_cached, "sales": sales_cached, "prices": prices_cached, "technical": technical_cached},
            "credits_estimated": estimated_total,
            "cached_datasets": cached_datasets,
            "credits_charged": charged,
            "credits_remaining": remaining_headers[-1] if remaining_headers else None,
            "note": "این ارزیابی غربال اولیه است، نه پیش‌بینی قیمت یا سیگنال خرید و فروش. هم‌صنعتی‌ها فقط معرفی شده‌اند و مقایسه عددی آن‌ها انجام نشده است. شاخص‌های تکنیکال صرفاً توصیفی‌اند. برای شرکت‌های مالی، نسبت بدهی به حقوق صاحبان سهام از امتیاز حذف شده است."
        }
    except HTTPException:
        raise
    except requests.RequestException as e:
        raise HTTPException(status_code=502, detail=f"دریافت داده بنیادی از FundAI ناموفق بود: {str(e)}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"تحلیل بنیادی کامل نشد: {str(e)}")


@app.get("/portfolio")
def get_portfolio(authorization: str = Header(default="")):
    if not _valid_app_token(authorization):
        raise HTTPException(status_code=401, detail="دسترسی غیرمجاز")
    base, headers = _portfolio_headers()
    try:
        response = requests.get(
            f"{base}/rest/v1/portfolio_positions",
            headers=headers,
            params={"select": "*", "status": "eq.open", "order": "created_at.desc", "limit": 200},
            timeout=20
        )
        response.raise_for_status()
        positions, monitor = _monitor_open_portfolio_positions(response.json())
        return {"status": "ok", "positions": positions, "portfolio_monitor": monitor}
    except requests.RequestException:
        raise HTTPException(status_code=502, detail="دریافت سبد سهام ناموفق بود")


@app.post("/portfolio")
async def add_portfolio_position(request: Request, authorization: str = Header(default="")):
    if not _valid_app_token(authorization):
        raise HTTPException(status_code=401, detail="دسترسی غیرمجاز")
    try:
        body = await request.json()
        symbol = str(body.get("symbol", "")).strip()
        quantity = float(body.get("quantity", 0))
        buy_price = float(body.get("buy_price", 0))
        buy_date = str(body.get("buy_date", "")).strip() or datetime.now(ZoneInfo("Asia/Tehran")).date().isoformat()
        stop_loss = body.get("stop_loss_price")
        target = body.get("target_price")
        stop_loss = float(stop_loss) if stop_loss not in (None, "") else None
        target = float(target) if target not in (None, "") else None
        parsed_date = datetime.strptime(buy_date, "%Y-%m-%d").date()
        if not symbol or len(symbol) > 40 or quantity <= 0 or buy_price <= 0:
            raise ValueError("ورودی نامعتبر")
        if stop_loss is not None and (stop_loss <= 0 or stop_loss >= buy_price):
            raise ValueError("حد ضرر باید کمتر از قیمت خرید باشد")
        if target is not None and (target <= buy_price):
            raise ValueError("هدف قیمت باید بیشتر از قیمت خرید باشد")
    except Exception:
        raise HTTPException(status_code=400, detail="نماد، تعداد، قیمت خرید یا حدود قیمتی معتبر نیست")
    base, headers = _portfolio_headers()
    try:
        response = requests.post(
            f"{base}/rest/v1/portfolio_positions",
            headers={**headers, "Prefer": "return=representation"},
            json={
                "symbol": symbol, "quantity": quantity, "buy_price": buy_price,
                "buy_date": parsed_date.isoformat(), "stop_loss_price": stop_loss,
                "target_price": target
            },
            timeout=20
        )
        response.raise_for_status()
        rows = response.json()
        return {"status": "ok", "position": rows[0] if rows else None}
    except requests.RequestException:
        raise HTTPException(status_code=502, detail="ثبت خرید در سبد سهام ناموفق بود")


@app.post("/portfolio/remove")
@app.post("/portfolio/remove-position")
async def remove_portfolio_position(request: Request, authorization: str = Header(default="")):
    if not _valid_app_token(authorization):
        raise HTTPException(status_code=401, detail="دسترسی غیرمجاز")
    try:
        body = await request.json()
        position_id = int(body.get("id", 0))
        if position_id <= 0:
            raise ValueError("شناسه نامعتبر")
    except Exception:
        raise HTTPException(status_code=400, detail="شناسه موقعیت معتبر نیست")
    base, headers = _portfolio_headers()
    try:
        response = requests.delete(
            f"{base}/rest/v1/portfolio_positions",
            headers=headers,
            params={"id": f"eq.{position_id}", "status": "eq.open"},
            timeout=20
        )
        response.raise_for_status()
        return {"status": "ok", "detail": "نماد از سبد پایش حذف شد و دیگر پایش نمی‌شود."}
    except requests.RequestException:
        raise HTTPException(status_code=502, detail="حذف نماد از پایش ناموفق بود")


@app.post("/portfolio/close")
async def close_portfolio_position(request: Request, authorization: str = Header(default="")):
    if not _valid_app_token(authorization):
        raise HTTPException(status_code=401, detail="دسترسی غیرمجاز")
    try:
        body = await request.json()
        position_id = int(body.get("id", 0))
        sell_price = float(body.get("sell_price", 0))
        sell_date = str(body.get("sell_date", "")).strip() or datetime.now(ZoneInfo("Asia/Tehran")).date().isoformat()
        parsed_date = datetime.strptime(sell_date, "%Y-%m-%d").date()
        if position_id <= 0 or sell_price <= 0:
            raise ValueError("ورودی نامعتبر")
    except Exception:
        raise HTTPException(status_code=400, detail="شناسه یا قیمت فروش معتبر نیست")
    base, headers = _portfolio_headers()
    try:
        response = requests.patch(
            f"{base}/rest/v1/portfolio_positions",
            headers={**headers, "Prefer": "return=representation"},
            params={"id": f"eq.{position_id}", "status": "eq.open"},
            json={"status": "closed", "sell_price": sell_price, "sell_date": parsed_date.isoformat()},
            timeout=20
        )
        response.raise_for_status()
        rows = response.json()
        if not rows:
            raise HTTPException(status_code=404, detail="خرید باز پیدا نشد یا قبلاً بسته شده است")
        row = rows[0]
        row["realized_profit"] = (float(row["sell_price"]) - float(row["buy_price"])) * float(row["quantity"])
        return {"status": "ok", "position": row}
    except HTTPException:
        raise
    except requests.RequestException:
        raise HTTPException(status_code=502, detail="ثبت فروش ناموفق بود")
