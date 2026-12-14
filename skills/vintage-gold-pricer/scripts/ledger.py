#!/usr/bin/env python3
"""
个人古董金币估价与藏品台账管理脚本（Vintage Gold Pricer — by Sawyer）
默认存储位置：~/.local/share/vintage-gold-pricer/ledger.json
支持：add（记录一次估价/观察/已购）、list（列出记录）、search（关键词检索）
"""

import argparse
import datetime
import json
import uuid
from pathlib import Path
from typing import Any, Dict, List

LEDGER_PATH = Path.home() / ".local/share/vintage-gold-pricer/ledger.json"


def load_ledger() -> List[Dict[str, Any]]:
    if LEDGER_PATH.exists():
        try:
            return json.loads(LEDGER_PATH.read_text(encoding="utf-8"))
        except Exception:
            return []
    return []


def save_ledger(items: List[Dict[str, Any]]) -> None:
    LEDGER_PATH.parent.mkdir(parents=True, exist_ok=True)
    LEDGER_PATH.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="个人古董金币估价与观察台账")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_add = sub.add_parser("add", help="添加一条估价/观察/购入记录")
    p_add.add_argument("--coin", required=True, help="币名与年份，如 '1911 France 20 Francs Rooster'")
    p_add.add_argument("--grade", default="Raw", help="评级/品相，如 'PCGS MS64'")
    p_add.add_argument("--cert", default="", help="评级编号")
    p_add.add_argument("--agw-grams", type=float, default=0.0, help="纯金克重(g)")
    p_add.add_argument("--status", choices=["researched", "watchlist", "owned", "passed"], default="researched")
    p_add.add_argument("--fair-low-cny", type=float, help="公允到手区间下限(CNY)")
    p_add.add_argument("--fair-high-cny", type=float, help="公允到手区间上限(CNY)")
    p_add.add_argument("--quoted-landed-cny", type=float, help="实际报价/购入到手价(CNY)")
    p_add.add_argument("--xau-usd-oz", type=float, help="记录当日国际金价(USD/oz)")
    p_add.add_argument("--channel", default="", help="来源渠道/拍行")
    p_add.add_argument("--url", default="", help="参考链接")
    p_add.add_argument("--notes", default="", help="备注")

    p_list = sub.add_parser("list", help="列出台账记录")
    p_list.add_argument("--status", choices=["researched", "watchlist", "owned", "passed"], help="按状态筛选")
    p_list.add_argument("--limit", type=int, default=20)

    p_search = sub.add_parser("search", help="按关键词搜索历史记录")
    p_search.add_argument("query", help="搜索词（国家/年份/币名/证书号）")

    args = parser.parse_args()
    items = load_ledger()

    if args.cmd == "add":
        rec = {
            "id": uuid.uuid4().hex[:8],
            "date": datetime.date.today().isoformat(),
            "coin": args.coin,
            "grade": args.grade,
            "cert": args.cert,
            "agw_grams": args.agw_grams,
            "status": args.status,
            "fair_low_cny": args.fair_low_cny,
            "fair_high_cny": args.fair_high_cny,
            "quoted_landed_cny": args.quoted_landed_cny,
            "xau_usd_oz": args.xau_usd_oz,
            "channel": args.channel,
            "url": args.url,
            "notes": args.notes,
        }
        items.insert(0, rec)
        save_ledger(items)
        print(json.dumps({"saved": rec, "total_records": len(items), "ledger_path": str(LEDGER_PATH)}, ensure_ascii=False, indent=2))
    elif args.cmd == "list":
        filtered = [x for x in items if not args.status or x.get("status") == args.status]
        print(json.dumps({"total": len(filtered), "records": filtered[: args.limit]}, ensure_ascii=False, indent=2))
    elif args.cmd == "search":
        q = args.query.lower()
        hits = [x for x in items if q in json.dumps(x, ensure_ascii=False).lower()]
        print(json.dumps({"query": args.query, "hits": len(hits), "records": hits}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
