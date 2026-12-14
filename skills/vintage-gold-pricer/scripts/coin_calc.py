#!/usr/bin/env python3
"""
古董金币确定性估价与成本精算引擎（Vintage Gold Pricer — by Sawyer）
功能：
  1. melt        - 计算实时熔金底价 (AGW × 实时金价，支持多币种与CNY)
  2. landed      - 正向算账：海外拍行/一口价/国内报价 → 最终到手成本 (含BP + 购汇汇率 + 可选个人渠道费)
  3. max-bid     - 反向算账：给定目标到手上限(CNY) → 倒推海外拍行最高安全落槌出价(原币)
  4. adjust-comp - 业内三层分段混合模型 (T1近金价 / T2半收藏绝对溢价+压缩 / T3稀缺脱钩) 历史成交金价+汇率双修正

费用配置优先级：命令行参数 > 本地配置文件 (~/.config/vintage-gold-pricer/profile.json) > 公开中性默认值 (0% + ¥0, fx_spread=0.5%)。
"""

import argparse
import datetime
import json
import sys
from pathlib import Path
from typing import Any, Dict, Optional

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

from market_data import (  # noqa: E402
    TROY_OZ_TO_GRAMS,
    fetch_historical_gold_and_fx,
    get_live_market,
)

DEFAULT_PROFILE_PATH = Path.home() / ".config" / "vintage-gold-pricer" / "profile.json"
DEFAULT_PROFILE: Dict[str, Any] = {
    "fx_spread": 0.005,
    "channel_fee_rate": 0.0,
    "channel_fixed_cny": 0.0,
}

# 主流钱币拍行/平台默认费率预设（实际竞拍前仍需以当场条款为准）
HOUSE_PRESETS: Dict[str, Dict[str, Any]] = {
    "ha": {"name": "Heritage Auctions", "currency": "USD", "mode": "auction", "bp": 0.20, "min_bp": 29.0, "note": "20% BP, min $29"},
    "sbp": {"name": "Stack's Bowers", "currency": "USD", "mode": "auction", "bp": 0.20, "min_bp": 20.0, "note": "20% BP (部分世界币专场20%-22.5%)"},
    "kunker": {"name": "Fritz Rudolf Künker", "currency": "EUR", "mode": "auction", "bp": 0.23, "min_bp": 0.0, "note": "~20%-23% BP (出口免VAT口径常见)"},
    "sincona": {"name": "SINCONA AG", "currency": "CHF", "mode": "auction", "bp": 0.225, "min_bp": 0.0, "note": "~20%-22.5% BP (含在线附加费)"},
    "nac": {"name": "Numismatica Ars Classica", "currency": "CHF", "mode": "auction", "bp": 0.225, "min_bp": 0.0, "note": "~22.5% BP"},
    "leu": {"name": "Leu Numismatik", "currency": "CHF", "mode": "auction", "bp": 0.225, "min_bp": 0.0, "note": "~22.5% BP"},
    "spink": {"name": "Spink", "currency": "GBP", "mode": "auction", "bp": 0.20, "min_bp": 0.0, "note": "20% BP"},
    "noonans": {"name": "Noonans Mayfair", "currency": "GBP", "mode": "auction", "bp": 0.24, "min_bp": 0.0, "note": "24% BP"},
    "baldwins": {"name": "Baldwin's", "currency": "GBP", "mode": "auction", "bp": 0.20, "min_bp": 0.0, "note": "20% BP"},
    "biddr": {"name": "Biddr (欧洲中小拍行默认)", "currency": "EUR", "mode": "auction", "bp": 0.20, "min_bp": 0.0, "note": "通常18%-22% BP，具体按拍行公告"},
    "sixbid": {"name": "Sixbid (欧洲拍行聚合默认)", "currency": "EUR", "mode": "auction", "bp": 0.22, "min_bp": 0.0, "note": "通常20%-23% BP，具体按拍行公告"},
    "taisei": {"name": "Taisei Coins (日本泰星)", "currency": "JPY", "mode": "auction", "bp": 0.165, "min_bp": 0.0, "note": "通常15%-16.5% BP"},
    "mashops": {"name": "MA-Shops", "currency": "EUR", "mode": "retail", "bp": 0.0, "min_bp": 0.0, "note": "币商一口价，另计运费"},
    "vcoins": {"name": "VCoins", "currency": "USD", "mode": "retail", "bp": 0.0, "min_bp": 0.0, "note": "币商一口价，另计运费"},
    "ebay": {"name": "eBay", "currency": "USD", "mode": "retail", "bp": 0.0, "min_bp": 0.0, "note": "无拍行BP，注意运费与潜在税费"},
    "domestic": {"name": "国内现货/平台", "currency": "CNY", "mode": "domestic", "bp": 0.0, "min_bp": 0.0, "note": "人民币直购，无海外渠道费"},
}


def load_profile(profile_path: Optional[str] = None, disabled: bool = False) -> Dict[str, Any]:
    cfg = dict(DEFAULT_PROFILE)
    cfg["_loaded_from"] = "defaults"
    if disabled:
        return cfg
    path = Path(profile_path).expanduser() if profile_path else DEFAULT_PROFILE_PATH
    if path.exists():
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            for key in ("fx_spread", "channel_fee_rate", "channel_fixed_cny"):
                if key in raw and raw[key] is not None:
                    cfg[key] = float(raw[key])
            cfg["_loaded_from"] = str(path)
        except Exception:
            pass
    return cfg


def resolve_agw_grams(
    gross_weight: Optional[float] = None,
    fineness: Optional[float] = None,
    agw_grams: Optional[float] = None,
    agw_oz: Optional[float] = None,
) -> float:
    if agw_grams is not None:
        return float(agw_grams)
    if agw_oz is not None:
        return float(agw_oz) * TROY_OZ_TO_GRAMS
    if gross_weight is not None and fineness is not None:
        return float(gross_weight) * float(fineness)
    raise ValueError("必须提供 --agw-grams、--agw-oz，或同时提供 --gross-weight 与 --fineness")


def get_fx_pair(market: Dict[str, Any], currency: str) -> Dict[str, float]:
    ccy = currency.upper()
    fx = market["fx_to_cny"].get(ccy)
    if not fx:
        raise ValueError(f"不支持的币种: {ccy}，可用币种: {', '.join(market['fx_to_cny'].keys())}")
    return fx


def calc_melt(market: Dict[str, Any], agw_grams: float, gross_weight: Optional[float] = None, fineness: Optional[float] = None) -> Dict[str, Any]:
    g = market["gold"]
    agw_oz = agw_grams / TROY_OZ_TO_GRAMS
    melt_usd = agw_grams * g["xau_usd_g"]
    melt_cny_mid = agw_grams * g["xau_cny_g_mid"]
    melt_cny_eff = agw_grams * g["xau_cny_g_effective"]

    melt_by_ccy = {}
    for ccy in ["USD", "EUR", "GBP", "CHF", "JPY", "CNY"]:
        if ccy == "CNY":
            melt_by_ccy[ccy] = round(melt_cny_mid, 2)
        elif ccy in market["fx_to_cny"]:
            melt_by_ccy[ccy] = round(melt_usd * market["fx_to_cny"][ccy]["per_usd"], 2)

    return {
        "gross_weight_g": round(gross_weight, 4) if gross_weight else None,
        "fineness": round(fineness, 5) if fineness else None,
        "agw_grams": round(agw_grams, 4),
        "agw_oz": round(agw_oz, 5),
        "xau_usd_oz": g["xau_usd_oz"],
        "xau_cny_g_mid": g["xau_cny_g_mid"],
        "xau_cny_g_effective": g["xau_cny_g_effective"],
        "melt_cny_mid": round(melt_cny_mid, 2),
        "melt_cny_effective": round(melt_cny_eff, 2),
        "melt_by_currency": melt_by_ccy,
        "as_of_utc": market["as_of_utc"],
    }


def calc_landed(
    market: Dict[str, Any],
    price: float,
    currency: str,
    mode: str = "auction",
    bp_rate: float = 0.20,
    min_bp: float = 0.0,
    shipping: float = 0.0,
    channel_fee_rate: float = 0.0,
    channel_fixed_cny: float = 0.0,
    agw_grams: Optional[float] = None,
    house_name: Optional[str] = None,
) -> Dict[str, Any]:
    ccy = currency.upper()
    fx = get_fx_pair(market, ccy)

    if mode == "domestic" or ccy == "CNY":
        bp_amount = round(price * bp_rate, 2) if mode == "auction" and bp_rate > 0 else 0.0
        subtotal_cny = round(price + bp_amount + shipping, 2)
        landed_cny = subtotal_cny
        breakdown = {
            "mode": mode,
            "house": house_name or "国内渠道",
            "currency": "CNY",
            "input_price": round(price, 2),
            "bp_rate_pct": round(bp_rate * 100, 2) if mode == "auction" else 0.0,
            "bp_amount": bp_amount,
            "shipping": round(shipping, 2),
            "foreign_bill_total": subtotal_cny,
            "fx_mid_to_cny": 1.0,
            "fx_effective_to_cny": 1.0,
            "fx_spread_pct": 0.0,
            "bill_cny_before_channel": subtotal_cny,
            "channel_fee_rate_pct": 0.0,
            "channel_pct_fee_cny": 0.0,
            "channel_fixed_fee_cny": 0.0,
            "landed_cny": landed_cny,
        }
    else:
        if mode == "auction":
            bp_amount = max(price * bp_rate, min_bp)
        else:
            bp_amount = 0.0
        foreign_bill_total = price + bp_amount + shipping
        bill_cny = foreign_bill_total * fx["effective_to_cny"]
        channel_pct_fee = bill_cny * channel_fee_rate
        landed_cny = bill_cny + channel_pct_fee + channel_fixed_cny

        breakdown = {
            "mode": mode,
            "house": house_name or ccy,
            "currency": ccy,
            "input_price": round(price, 2),
            "bp_rate_pct": round(bp_rate * 100, 2) if mode == "auction" else 0.0,
            "min_bp": round(min_bp, 2) if mode == "auction" else 0.0,
            "bp_amount": round(bp_amount, 2),
            "shipping": round(shipping, 2),
            "foreign_bill_total": round(foreign_bill_total, 2),
            "fx_mid_to_cny": fx["mid_to_cny"],
            "fx_effective_to_cny": fx["effective_to_cny"],
            "fx_spread_pct": market["fx_spread_pct"],
            "bill_cny_before_channel": round(bill_cny, 2),
            "channel_fee_rate_pct": round(channel_fee_rate * 100, 2),
            "channel_pct_fee_cny": round(channel_pct_fee, 2),
            "channel_fixed_fee_cny": round(channel_fixed_cny, 2),
            "landed_cny": round(landed_cny, 2),
        }

    if agw_grams and agw_grams > 0:
        melt_cny = agw_grams * market["gold"]["xau_cny_g_mid"]
        abs_premium = breakdown["landed_cny"] - melt_cny
        pct_premium = (abs_premium / melt_cny) * 100.0 if melt_cny > 0 else 0.0
        breakdown["gold_metrics"] = {
            "agw_grams": round(agw_grams, 4),
            "melt_cny_mid": round(melt_cny, 2),
            "cny_per_fine_gram": round(breakdown["landed_cny"] / agw_grams, 2),
            "abs_premium_cny": round(abs_premium, 2),
            "pct_premium": round(pct_premium, 2),
        }

    return breakdown


def calc_max_bid(
    market: Dict[str, Any],
    target_cny: float,
    currency: str,
    mode: str = "auction",
    bp_rate: float = 0.20,
    min_bp: float = 0.0,
    shipping: float = 0.0,
    channel_fee_rate: float = 0.0,
    channel_fixed_cny: float = 0.0,
    house_name: Optional[str] = None,
) -> Dict[str, Any]:
    ccy = currency.upper()
    fx = get_fx_pair(market, ccy)

    def solve_for_target(t_cny: float) -> Dict[str, float]:
        if t_cny <= channel_fixed_cny:
            return {"target_cny": round(t_cny, 2), "foreign_bill_budget": 0.0, "max_hammer": 0.0}
        bill_cny_budget = (t_cny - channel_fixed_cny) / (1.0 + channel_fee_rate)
        foreign_bill_budget = bill_cny_budget / fx["effective_to_cny"]
        net_for_coin = max(0.0, foreign_bill_budget - shipping)
        if mode == "auction":
            hammer_by_pct = net_for_coin / (1.0 + bp_rate)
            if hammer_by_pct * bp_rate < min_bp:
                max_hammer = max(0.0, net_for_coin - min_bp)
            else:
                max_hammer = hammer_by_pct
        else:
            max_hammer = net_for_coin
        return {
            "target_cny": round(t_cny, 2),
            "foreign_bill_budget": round(foreign_bill_budget, 2),
            "max_hammer": round(max_hammer, 2),
        }

    primary = solve_for_target(target_cny)
    verify = calc_landed(
        market=market,
        price=primary["max_hammer"],
        currency=ccy,
        mode=mode,
        bp_rate=bp_rate,
        min_bp=min_bp,
        shipping=shipping,
        channel_fee_rate=channel_fee_rate,
        channel_fixed_cny=channel_fixed_cny,
        house_name=house_name,
    )

    ladder = [solve_for_target(target_cny * factor) for factor in [0.90, 0.95, 1.00, 1.05, 1.10]]

    return {
        "house": house_name or ccy,
        "mode": mode,
        "currency": ccy,
        "bp_rate_pct": round(bp_rate * 100, 2) if mode == "auction" else 0.0,
        "min_bp": round(min_bp, 2) if mode == "auction" else 0.0,
        "shipping": round(shipping, 2),
        "fx_effective_to_cny": fx["effective_to_cny"],
        "channel_rule": f"{round(channel_fee_rate * 100, 2)}% + ¥{channel_fixed_cny:.0f}",
        "target_cny": round(target_cny, 2),
        "max_hammer_or_price": primary["max_hammer"],
        "foreign_bill_budget": primary["foreign_bill_budget"],
        "verified_landed_cny": verify["landed_cny"],
        "bid_ladder": ladder,
    }


def calc_adjust_comp(
    market: Dict[str, Any],
    comp_price: float,
    comp_currency: str,
    comp_date: str,
    agw_grams: float,
    comp_is_hammer: bool = False,
    bp_rate: float = 0.0,
    min_bp: float = 0.0,
    shipping: float = 0.0,
    channel_origin: str = "overseas",
    channel_fee_rate: float = 0.0,
    channel_fixed_cny: float = 0.0,
    override_tier: Optional[str] = None,
) -> Dict[str, Any]:
    """
    业内三层分段混合模型（在历史成交原币下解耦金价与历史溢价，再映射至今日熔值+今日汇率+渠道成本）：
      - T1 (r0 <= 15%): 近金价流通档 -> 比率法 + 金价变动弹性修正
      - T2 (15% < r0 <= 100%): 半收藏/评级主力档 -> 今日熔值 + 衰减型绝对溢价
      - T3 (r0 > 100%): 纯收藏/稀缺档 -> 脱钩金价，近端实拍主导，熔值×1.15作安全垫下限
    """
    ccy = comp_currency.upper()
    hist = fetch_historical_gold_and_fx(comp_date)
    if not hist.get("xau_usd_oz"):
        raise RuntimeError(f"无法获取 {comp_date} 的历史金价")

    if comp_is_hammer and bp_rate > 0:
        p0_foreign = comp_price + max(comp_price * bp_rate, min_bp)
    else:
        p0_foreign = comp_price

    hist_xau_usd_g = float(hist["xau_usd_oz"]) / TROY_OZ_TO_GRAMS
    hist_rates = hist.get("fx_rates_from_usd", {})
    if ccy == "USD":
        hist_per_usd = 1.0
    elif ccy in hist_rates:
        hist_per_usd = float(hist_rates[ccy])
    else:
        hist_per_usd = float(market["fx_to_cny"][ccy]["per_usd"])

    m0_foreign = agw_grams * hist_xau_usd_g * hist_per_usd
    delta0_foreign = p0_foreign - m0_foreign
    r0 = delta0_foreign / m0_foreign if m0_foreign > 0 else 0.0

    now_xau_usd_g = market["gold"]["xau_usd_g"]
    now_fx = get_fx_pair(market, ccy)
    now_per_usd = now_fx["per_usd"]
    m_now_foreign = agw_grams * now_xau_usd_g * now_per_usd

    gold_change_pct = (m_now_foreign - m0_foreign) / m0_foreign if m0_foreign > 0 else 0.0

    today = datetime.date.today()
    comp_dt = datetime.datetime.strptime(comp_date, "%Y-%m-%d").date()
    age_days = max(0, (today - comp_dt).days)

    if override_tier:
        tier = override_tier.upper()
    elif r0 <= 0.15:
        tier = "T1"
    elif r0 <= 1.00:
        tier = "T2"
    else:
        tier = "T3"

    is_recent_anchor = (age_days <= 90) and (abs(gold_change_pct) < 0.05)

    pure_ratio_foreign = m_now_foreign * (1.0 + max(0.0, r0))
    pure_abs_foreign = max(m_now_foreign, m_now_foreign + delta0_foreign)

    if is_recent_anchor:
        method = "recent_direct_anchor (近90天且金价波动<5%，直接锚定原成交价)"
        est_conservative_foreign = p0_foreign
        est_neutral_foreign = p0_foreign
        compression_lambda = 1.0
    elif tier == "T1":
        method = "T1_bullion_ratio_with_compression (近金价流通档：比率法+金价变动弹性修正)"
        if gold_change_pct > 0:
            r_adj_cons = max(0.03, r0 / (1.0 + 0.6 * gold_change_pct))
            r_adj_neut = max(0.03, r0 / (1.0 + 0.3 * gold_change_pct))
        else:
            r_adj_cons = max(0.03, r0)
            r_adj_neut = min(0.20, max(0.03, r0 * (1.0 + 0.3 * abs(gold_change_pct))))
        est_conservative_foreign = m_now_foreign * (1.0 + r_adj_cons)
        est_neutral_foreign = m_now_foreign * (1.0 + r_adj_neut)
        compression_lambda = round(r_adj_cons / r0, 3) if r0 > 0 else 1.0
    elif tier == "T2":
        method = "T2_semi_numismatic_abs_premium (半收藏评级主力档：今日熔值 + 衰减型绝对溢价)"
        if gold_change_pct > 0:
            compression_lambda = max(0.70, 1.0 - 0.25 * gold_change_pct)
        else:
            compression_lambda = 1.0
        est_conservative_foreign = m_now_foreign + max(0.0, delta0_foreign) * compression_lambda
        est_neutral_foreign = m_now_foreign + max(0.0, delta0_foreign)
    else:
        method = "T3_numismatic_inelastic (纯收藏稀缺档：近端实拍主导，熔值仅作安全垫下限)"
        compression_lambda = 1.0
        floor_foreign = m_now_foreign * 1.15
        est_conservative_foreign = max(floor_foreign, p0_foreign)
        gold_lift = max(0.0, m_now_foreign - m0_foreign) * 0.20
        est_neutral_foreign = max(floor_foreign, p0_foreign + gold_lift)

    def to_landed_cny(val_foreign: float) -> float:
        if channel_origin == "domestic" or ccy == "CNY":
            return round(val_foreign * now_fx["mid_to_cny"], 2)
        bill_cny = (val_foreign + shipping) * now_fx["effective_to_cny"]
        return round(bill_cny * (1.0 + channel_fee_rate) + channel_fixed_cny, 2)

    cons_cny = to_landed_cny(est_conservative_foreign)
    neut_cny = to_landed_cny(est_neutral_foreign)
    melt_now_cny = agw_grams * market["gold"]["xau_cny_g_mid"]

    return {
        "comp_input": {
            "comp_date": comp_date,
            "age_days": age_days,
            "currency": ccy,
            "channel_origin": channel_origin,
            "original_realized_foreign": round(p0_foreign, 2),
        },
        "historical_snapshot": {
            "gold_matched_date": hist.get("gold_matched_date"),
            "hist_xau_usd_oz": hist["xau_usd_oz"],
            "hist_melt_foreign": round(m0_foreign, 2),
            "hist_abs_premium_foreign": round(delta0_foreign, 2),
            "hist_premium_pct": round(r0 * 100, 2),
        },
        "current_snapshot": {
            "now_xau_usd_oz": market["gold"]["xau_usd_oz"],
            "now_melt_foreign": round(m_now_foreign, 2),
            "now_melt_cny_mid": round(melt_now_cny, 2),
            "gold_change_in_ccy_pct": round(gold_change_pct * 100, 2),
            "fx_effective_to_cny": now_fx["effective_to_cny"],
            "channel_rule": f"{round(channel_fee_rate * 100, 2)}% + ¥{channel_fixed_cny:.0f}",
        },
        "model": {
            "tier": tier,
            "is_recent_anchor": is_recent_anchor,
            "method": method,
            "compression_lambda": round(compression_lambda, 3),
        },
        "adjusted_reference": {
            "conservative_foreign": round(est_conservative_foreign, 2),
            "neutral_foreign": round(est_neutral_foreign, 2),
            "conservative_landed_cny": cons_cny,
            "neutral_landed_cny": neut_cny,
            "conservative_cny_per_fine_g": round(cons_cny / agw_grams, 2),
            "neutral_cny_per_fine_g": round(neut_cny / agw_grams, 2),
            "conservative_premium_vs_melt_pct": round(((cons_cny - melt_now_cny) / melt_now_cny) * 100, 2),
            "neutral_premium_vs_melt_pct": round(((neut_cny - melt_now_cny) / melt_now_cny) * 100, 2),
        },
        "diagnostic_comparison": {
            "if_pure_abs_landed_cny": to_landed_cny(pure_abs_foreign),
            "if_pure_ratio_landed_cny": to_landed_cny(pure_ratio_foreign),
            "note": "纯比率法在金价大涨期通常会显著高估T2/T3币种，仅作对照参考",
        },
    }


def apply_house_preset(args: argparse.Namespace) -> Dict[str, Any]:
    preset = HOUSE_PRESETS.get(args.house.lower()) if getattr(args, "house", None) else None
    currency = args.currency or (preset["currency"] if preset else "USD")
    mode = args.mode or (preset["mode"] if preset else "auction")
    bp = args.bp if args.bp is not None else (preset["bp"] if preset else (0.20 if mode == "auction" else 0.0))
    min_bp = args.min_bp if args.min_bp is not None else (preset["min_bp"] if preset else 0.0)
    house_name = preset["name"] if preset else (args.house or currency)
    return {"currency": currency, "mode": mode, "bp": bp, "min_bp": min_bp, "house_name": house_name}


def main() -> None:
    parser = argparse.ArgumentParser(description="古董金币估价与成本精算引擎 (Vintage Gold Pricer)")
    parser.add_argument("--profile", type=str, help="自定义费率配置文件路径 (默认读取 ~/.config/vintage-gold-pricer/profile.json)")
    parser.add_argument("--no-profile", action="store_true", help="忽略本地 profile.json，使用中性默认值 (0% + ¥0)")
    parser.add_argument("--fx-spread", type=float, help="购汇点差比例，覆盖 profile.json (默认 0.005)")
    parser.add_argument("--refresh", action="store_true", help="强制刷新金价与汇率缓存")

    sub = parser.add_subparsers(dest="cmd", required=True)

    p_melt = sub.add_parser("melt", help="计算实时熔金底价")
    p_melt.add_argument("--gross-weight", type=float, help="总重(克)")
    p_melt.add_argument("--fineness", type=float, help="成色(如 0.900, 0.9167, 0.986)")
    p_melt.add_argument("--agw-grams", type=float, help="纯金克重(克)")
    p_melt.add_argument("--agw-oz", type=float, help="纯金盎司数(troy oz)")

    p_land = sub.add_parser("landed", help="正向算账：报价/落槌价 → 最终到手成本")
    p_land.add_argument("--price", type=float, required=True, help="落槌价(auction)或标价(retail/domestic)")
    p_land.add_argument("--currency", type=str, help="币种(USD/EUR/GBP/CHF/JPY/CNY等)")
    p_land.add_argument("--house", type=str, help=f"拍行预设({', '.join(HOUSE_PRESETS.keys())})")
    p_land.add_argument("--mode", choices=["auction", "retail", "domestic"], help="交易模式")
    p_land.add_argument("--bp", type=float, help="拍行买家佣金率(如 0.20)")
    p_land.add_argument("--min-bp", type=float, help="拍行最低佣金(原币)")
    p_land.add_argument("--shipping", type=float, default=0.0, help="海外运费/保险/税(原币)")
    p_land.add_argument("--channel-fee-rate", type=float, help="海外代拍/清关比例费率(覆盖profile.json)")
    p_land.add_argument("--channel-fixed-cny", type=float, help="海外渠道固定费/枚 CNY(覆盖profile.json)")
    p_land.add_argument("--gross-weight", type=float)
    p_land.add_argument("--fineness", type=float)
    p_land.add_argument("--agw-grams", type=float)
    p_land.add_argument("--agw-oz", type=float)

    p_bid = sub.add_parser("max-bid", help="反向算账：目标到手上限(CNY) → 海外拍行最高安全落槌出价")
    p_bid.add_argument("--target-cny", type=float, required=True, help="目标到手总价上限(CNY)")
    p_bid.add_argument("--currency", type=str, help="拍行币种")
    p_bid.add_argument("--house", type=str, help=f"拍行预设({', '.join(HOUSE_PRESETS.keys())})")
    p_bid.add_argument("--mode", choices=["auction", "retail"], help="模式，默认 auction")
    p_bid.add_argument("--bp", type=float, help="拍行买家佣金率")
    p_bid.add_argument("--min-bp", type=float, help="拍行最低佣金(原币)")
    p_bid.add_argument("--shipping", type=float, default=0.0, help="海外运费/税(原币)")
    p_bid.add_argument("--channel-fee-rate", type=float)
    p_bid.add_argument("--channel-fixed-cny", type=float)

    p_adj = sub.add_parser("adjust-comp", help="三层分段混合模型：历史成交金价+汇率双修正")
    p_adj.add_argument("--comp-price", type=float, required=True, help="历史成交价(默认含BP总价；若为落槌价加 --comp-is-hammer 与 --bp)")
    p_adj.add_argument("--comp-currency", type=str, required=True, help="历史成交币种")
    p_adj.add_argument("--comp-date", type=str, required=True, help="历史成交日期 YYYY-MM-DD")
    p_adj.add_argument("--comp-is-hammer", action="store_true", help="标记 --comp-price 为未含BP的落槌价")
    p_adj.add_argument("--bp", type=float, default=0.0, help="当 --comp-is-hammer 时适用的BP率")
    p_adj.add_argument("--min-bp", type=float, default=0.0)
    p_adj.add_argument("--shipping", type=float, default=0.0, help="折算今日落地价时估算的海外运费(原币)")
    p_adj.add_argument("--channel-origin", choices=["overseas", "domestic"], default="overseas")
    p_adj.add_argument("--channel-fee-rate", type=float)
    p_adj.add_argument("--channel-fixed-cny", type=float)
    p_adj.add_argument("--override-tier", choices=["T1", "T2", "T3"], help="可选强制指定层级")
    p_adj.add_argument("--gross-weight", type=float)
    p_adj.add_argument("--fineness", type=float)
    p_adj.add_argument("--agw-grams", type=float)
    p_adj.add_argument("--agw-oz", type=float)

    sub.add_parser("houses", help="列出内置拍行默认佣金预设")
    sub.add_parser("show-profile", help="查看当前生效的本地渠道费率配置")

    args = parser.parse_args()
    profile = load_profile(args.profile, disabled=args.no_profile)

    try:
        if args.cmd == "houses":
            print(json.dumps(HOUSE_PRESETS, ensure_ascii=False, indent=2))
            return
        if args.cmd == "show-profile":
            print(json.dumps(profile, ensure_ascii=False, indent=2))
            return

        fx_spread = args.fx_spread if args.fx_spread is not None else profile["fx_spread"]
        fee_rate = getattr(args, "channel_fee_rate", None)
        if fee_rate is None:
            fee_rate = profile["channel_fee_rate"]
        fixed_cny = getattr(args, "channel_fixed_cny", None)
        if fixed_cny is None:
            fixed_cny = profile["channel_fixed_cny"]

        market = get_live_market(fx_spread=fx_spread, refresh=args.refresh)

        if args.cmd == "melt":
            agw = resolve_agw_grams(args.gross_weight, args.fineness, args.agw_grams, args.agw_oz)
            out = calc_melt(market, agw, args.gross_weight, args.fineness)
        elif args.cmd == "landed":
            cfg = apply_house_preset(args)
            agw = None
            if any(x is not None for x in [args.gross_weight, args.agw_grams, args.agw_oz]):
                agw = resolve_agw_grams(args.gross_weight, args.fineness, args.agw_grams, args.agw_oz)
            out = calc_landed(
                market=market,
                price=args.price,
                currency=cfg["currency"],
                mode=cfg["mode"],
                bp_rate=cfg["bp"],
                min_bp=cfg["min_bp"],
                shipping=args.shipping,
                channel_fee_rate=fee_rate,
                channel_fixed_cny=fixed_cny,
                agw_grams=agw,
                house_name=cfg["house_name"],
            )
            out["profile_source"] = profile["_loaded_from"]
        elif args.cmd == "max-bid":
            cfg = apply_house_preset(args)
            out = calc_max_bid(
                market=market,
                target_cny=args.target_cny,
                currency=cfg["currency"],
                mode=cfg["mode"],
                bp_rate=cfg["bp"],
                min_bp=cfg["min_bp"],
                shipping=args.shipping,
                channel_fee_rate=fee_rate,
                channel_fixed_cny=fixed_cny,
                house_name=cfg["house_name"],
            )
            out["profile_source"] = profile["_loaded_from"]
        elif args.cmd == "adjust-comp":
            agw = resolve_agw_grams(args.gross_weight, args.fineness, args.agw_grams, args.agw_oz)
            out = calc_adjust_comp(
                market=market,
                comp_price=args.comp_price,
                comp_currency=args.comp_currency,
                comp_date=args.comp_date,
                agw_grams=agw,
                comp_is_hammer=args.comp_is_hammer,
                bp_rate=args.bp,
                min_bp=args.min_bp,
                shipping=args.shipping,
                channel_origin=args.channel_origin,
                channel_fee_rate=fee_rate,
                channel_fixed_cny=fixed_cny,
                override_tier=args.override_tier,
            )
            out["profile_source"] = profile["_loaded_from"]
        else:
            raise ValueError(f"Unknown command: {args.cmd}")

        print(json.dumps(out, ensure_ascii=False, indent=2))
    except Exception as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False), file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
