#!/usr/bin/env python3
"""
实时金价、历史金价与多币种汇率抓取脚本（Vintage Gold Pricer — by Sawyer）。
零第三方依赖，支持本地缓存与双源兜底。

用法示例：
  python3 market_data.py                              # 获取实时金价与常见币种对CNY汇率（JSON）
  python3 market_data.py --pretty                     # 人类可读表格输出
  python3 market_data.py --fx-spread 0.005            # 指定购汇点差（默认0.5%）
  python3 market_data.py --historical-date 2024-06-15 # 查询历史某日国际金价(XAU/USD)与当日汇率
  python3 market_data.py --refresh                    # 忽略缓存强制刷新
"""

import argparse
import datetime
import json
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any, Dict, Optional

TROY_OZ_TO_GRAMS = 31.1034768
CACHE_DIR = Path.home() / ".cache" / "vintage-gold-pricer"
CACHE_FILE = CACHE_DIR / "market_cache.json"
HIST_CACHE_FILE = CACHE_DIR / "historical_cache.json"
DEFAULT_TTL_SECONDS = 900  # 15 minutes
TARGET_CURRENCIES = ["USD", "EUR", "GBP", "CHF", "JPY", "AUD", "CAD", "HKD", "SGD"]
USER_AGENT = "Mozilla/5.0 (compatible; VintageGoldPricer/1.0)"


def http_get_json(url: str, timeout: int = 10) -> Dict[str, Any]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_spot_gold_usd() -> Dict[str, Any]:
    """主源 gold-api.com，备用源 Yahoo Finance GC=F"""
    errors = []
    try:
        data = http_get_json("https://api.gold-api.com/price/XAU", timeout=8)
        price = float(data["price"])
        if price > 500:
            return {
                "xau_usd_oz": round(price, 2),
                "source": "gold-api.com",
                "updated_at": data.get("updatedAt") or datetime.datetime.utcnow().isoformat() + "Z",
            }
    except Exception as e:
        errors.append(f"gold-api.com: {e}")

    try:
        url = "https://query1.finance.yahoo.com/v8/finance/chart/GC=F?interval=1d&range=5d"
        data = http_get_json(url, timeout=10)
        meta = data["chart"]["result"][0]["meta"]
        price = float(meta["regularMarketPrice"])
        if price > 500:
            return {
                "xau_usd_oz": round(price, 2),
                "source": "yahoo-finance(GC=F)",
                "updated_at": datetime.datetime.utcnow().isoformat() + "Z",
            }
    except Exception as e:
        errors.append(f"yahoo(GC=F): {e}")

    raise RuntimeError("Failed to fetch spot gold price: " + "; ".join(errors))


def fetch_fx_rates_from_usd() -> Dict[str, Any]:
    """返回以 USD 为基准的汇率字典 rates[CCY] = 1 USD equals how many CCY"""
    errors = []
    try:
        data = http_get_json("https://open.er-api.com/v6/latest/USD", timeout=8)
        if data.get("result") == "success" and "rates" in data and "CNY" in data["rates"]:
            return {
                "rates_from_usd": data["rates"],
                "source": "open.er-api.com",
                "updated_at": data.get("time_last_update_utc", ""),
            }
    except Exception as e:
        errors.append(f"open.er-api.com: {e}")

    try:
        data = http_get_json("https://api.frankfurter.app/latest?from=USD", timeout=8)
        rates = data.get("rates", {})
        rates["USD"] = 1.0
        if "CNY" in rates:
            return {
                "rates_from_usd": rates,
                "source": "frankfurter.app(ECB)",
                "updated_at": data.get("date", ""),
            }
    except Exception as e:
        errors.append(f"frankfurter.app: {e}")

    raise RuntimeError("Failed to fetch FX rates: " + "; ".join(errors))


def build_cny_fx_table(rates_from_usd: Dict[str, float], fx_spread: float) -> Dict[str, Dict[str, float]]:
    """计算 1 单位外币 = 多少 CNY（中间价 & 购汇价）"""
    usd_to_cny = float(rates_from_usd["CNY"])
    table: Dict[str, Dict[str, float]] = {}
    for ccy in TARGET_CURRENCIES:
        if ccy == "USD":
            mid = usd_to_cny
        elif ccy in rates_from_usd and float(rates_from_usd[ccy]) > 0:
            mid = usd_to_cny / float(rates_from_usd[ccy])
        else:
            continue
        effective = mid * (1.0 + fx_spread)
        table[ccy] = {
            "mid_to_cny": round(mid, 6),
            "effective_to_cny": round(effective, 6),
            "per_usd": round(float(rates_from_usd.get(ccy, 1.0)), 6),
        }
    table["CNY"] = {"mid_to_cny": 1.0, "effective_to_cny": 1.0, "per_usd": round(usd_to_cny, 6)}
    return table


def load_cache(path: Path) -> Dict[str, Any]:
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def save_cache(path: Path, data: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def get_live_market(fx_spread: float = 0.005, refresh: bool = False) -> Dict[str, Any]:
    now_ts = time.time()
    cached = load_cache(CACHE_FILE)
    if (
        not refresh
        and cached
        and (now_ts - float(cached.get("fetched_at_ts", 0))) < DEFAULT_TTL_SECONDS
        and "gold" in cached
        and "fx_raw" in cached
    ):
        gold = cached["gold"]
        fx_raw = cached["fx_raw"]
        from_cache = True
    else:
        gold = fetch_spot_gold_usd()
        fx_raw = fetch_fx_rates_from_usd()
        save_cache(CACHE_FILE, {"fetched_at_ts": now_ts, "gold": gold, "fx_raw": fx_raw})
        from_cache = False

    fx_table = build_cny_fx_table(fx_raw["rates_from_usd"], fx_spread)
    xau_usd_oz = gold["xau_usd_oz"]
    xau_usd_g = xau_usd_oz / TROY_OZ_TO_GRAMS
    usd_mid = fx_table["USD"]["mid_to_cny"]
    usd_eff = fx_table["USD"]["effective_to_cny"]

    return {
        "as_of_utc": datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
        "from_cache": from_cache,
        "fx_spread_pct": round(fx_spread * 100, 3),
        "gold": {
            "xau_usd_oz": round(xau_usd_oz, 2),
            "xau_usd_g": round(xau_usd_g, 2),
            "xau_cny_g_mid": round(xau_usd_g * usd_mid, 2),
            "xau_cny_g_effective": round(xau_usd_g * usd_eff, 2),
            "source": gold["source"],
            "updated_at": gold["updated_at"],
        },
        "fx_to_cny": fx_table,
        "fx_source": fx_raw["source"],
        "fx_updated_at": fx_raw["updated_at"],
    }


def fetch_historical_gold_and_fx(date_str: str) -> Dict[str, Any]:
    """查询历史某日(YYYY-MM-DD)的国际金价(XAU/USD, Yahoo GC=F)与历史汇率(frankfurter.app)"""
    hist_cache = load_cache(HIST_CACHE_FILE)
    if date_str in hist_cache:
        res = dict(hist_cache[date_str])
        res["from_cache"] = True
        return res

    dt = datetime.datetime.strptime(date_str, "%Y-%m-%d")
    p1 = int((dt - datetime.timedelta(days=5)).timestamp())
    p2 = int((dt + datetime.timedelta(days=5)).timestamp())

    xau_usd_oz: Optional[float] = None
    gold_matched_date: Optional[str] = None
    gold_source = "yahoo-finance(GC=F)"
    try:
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/GC=F?period1={p1}&period2={p2}&interval=1d"
        data = http_get_json(url, timeout=10)
        result = data["chart"]["result"][0]
        timestamps = result.get("timestamp", [])
        closes = result["indicators"]["quote"][0].get("close", [])
        target_ts = dt.timestamp()
        best_diff = float("inf")
        for ts, cl in zip(timestamps, closes):
            if cl is None:
                continue
            diff = abs(ts - target_ts)
            if diff < best_diff:
                best_diff = diff
                xau_usd_oz = round(float(cl), 2)
                gold_matched_date = datetime.datetime.utcfromtimestamp(ts).strftime("%Y-%m-%d")
    except Exception as e:
        gold_source = f"error: {e}"

    fx_rates: Dict[str, float] = {}
    fx_source = "frankfurter.app(ECB)"
    fx_matched_date = date_str
    try:
        url = f"https://api.frankfurter.app/{date_str}?from=USD"
        data = http_get_json(url, timeout=10)
        fx_rates = data.get("rates", {})
        fx_rates["USD"] = 1.0
        fx_matched_date = data.get("date", date_str)
    except Exception as e:
        fx_source = f"error: {e}"

    res: Dict[str, Any] = {
        "requested_date": date_str,
        "gold_matched_date": gold_matched_date,
        "xau_usd_oz": xau_usd_oz,
        "xau_usd_g": round(xau_usd_oz / TROY_OZ_TO_GRAMS, 2) if xau_usd_oz else None,
        "gold_source": gold_source,
        "fx_matched_date": fx_matched_date,
        "fx_rates_from_usd": fx_rates,
        "fx_source": fx_source,
        "from_cache": False,
    }
    if xau_usd_oz and "CNY" in fx_rates:
        res["xau_cny_g_mid"] = round((xau_usd_oz / TROY_OZ_TO_GRAMS) * float(fx_rates["CNY"]), 2)
        hist_cache[date_str] = res
        save_cache(HIST_CACHE_FILE, hist_cache)
    return res


def print_pretty(data: Dict[str, Any]) -> None:
    g = data["gold"]
    print(f"=== 实时黄金与汇率快照 ({data['as_of_utc']}) ===")
    print(
        f"国际现货金价: ${g['xau_usd_oz']:,.2f}/oz | ${g['xau_usd_g']:.2f}/g | "
        f"折人民币 ¥{g['xau_cny_g_mid']:.2f}/g (中间价) / ¥{g['xau_cny_g_effective']:.2f}/g (含+{data['fx_spread_pct']}%购汇点差)"
    )
    print(f"数据源: 金价={g['source']} | 汇率={data['fx_source']} | 缓存={data['from_cache']}")
    print("\n币种    中间价(CNY)    购汇价(CNY)    每1 USD折算")
    print("-" * 52)
    for ccy in TARGET_CURRENCIES:
        row = data["fx_to_cny"].get(ccy)
        if row:
            print(f"{ccy:<7} {row['mid_to_cny']:<14.4f} {row['effective_to_cny']:<14.4f} {row['per_usd']:.4f}")


def main() -> None:
    parser = argparse.ArgumentParser(description="获取实时金价、历史金价与多币种汇率")
    parser.add_argument("--fx-spread", type=float, default=0.005, help="购汇点差比例，默认 0.005 (0.5%)")
    parser.add_argument("--refresh", action="store_true", help="忽略本地缓存强制刷新")
    parser.add_argument("--pretty", action="store_true", help="输出人类可读格式")
    parser.add_argument("--historical-date", type=str, help="查询指定历史日期(YYYY-MM-DD)的国际金价与汇率")
    args = parser.parse_args()

    try:
        if args.historical_date:
            out = fetch_historical_gold_and_fx(args.historical_date)
            print(json.dumps(out, ensure_ascii=False, indent=2))
            return

        data = get_live_market(fx_spread=args.fx_spread, refresh=args.refresh)
        if args.pretty:
            print_pretty(data)
        else:
            print(json.dumps(data, ensure_ascii=False, indent=2))
    except Exception as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False), file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
