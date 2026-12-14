#!/usr/bin/env python3
"""
外部钱币数据积木统一连接器（Vintage Gold Pricer — by Sawyer）
优先调度已安装的 Printing Press CLI（pcgs-pp-cli / numista-pp-cli / ebay-pp-cli）；
若未编译 CLI，对于 PCGS 与 Numista 自动降级为原生 Python REST API 调用（零 Go 依赖）。

密钥来源优先级：系统环境变量 > ~/.config/vintage-gold-pricer/credentials.env
"""

import argparse
import json
import os
import shutil
import subprocess
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional

USER_AGENT = "VintageGoldPricer/1.0"
CREDENTIALS_FILE = os.path.expanduser("~/.config/vintage-gold-pricer/credentials.env")


def load_credentials_file() -> None:
    if not os.path.exists(CREDENTIALS_FILE):
        return
    try:
        with open(CREDENTIALS_FILE, "r", encoding="utf-8") as f:
            for line in f:
                s = line.strip()
                if not s or s.startswith("#") or "=" not in s:
                    continue
                if s.startswith("export "):
                    s = s[len("export "):].strip()
                k, v = s.split("=", 1)
                k = k.strip()
                v = v.strip().strip('"').strip("'")
                if k and v and not os.environ.get(k):
                    os.environ[k] = v
    except Exception:
        pass


load_credentials_file()


def find_bin(name: str) -> Optional[str]:
    extra_paths = [
        os.path.expanduser("~/.local/bin"),
        os.path.expanduser("~/go/bin"),
        "/opt/homebrew/bin",
        "/usr/local/bin",
    ]
    path = os.environ.get("PATH", "")
    search_path = os.pathsep.join(extra_paths + [path])
    return shutil.which(name, path=search_path)


def run_cli(cmd: List[str], timeout: int = 25) -> Dict[str, Any]:
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if proc.returncode != 0:
        return {"ok": False, "error": proc.stderr.strip() or proc.stdout.strip(), "cmd": cmd}
    out = proc.stdout.strip()
    try:
        return {"ok": True, "source": cmd[0], "data": json.loads(out)}
    except json.JSONDecodeError:
        return {"ok": True, "source": cmd[0], "raw": out}


def http_json(url: str, headers: Dict[str, str], timeout: int = 12) -> Dict[str, Any]:
    h = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    h.update(headers)
    req = urllib.request.Request(url, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return {"ok": True, "source": "direct_rest_api", "data": json.loads(resp.read().decode("utf-8"))}
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="ignore")[:300]
        return {"ok": False, "status": e.code, "error": f"HTTP {e.code}: {body}"}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def check_status() -> Dict[str, Any]:
    pcgs_bin = find_bin("pcgs-pp-cli")
    numista_bin = find_bin("numista-pp-cli")
    ebay_bin = find_bin("ebay-pp-cli")
    go_bin = find_bin("go")

    pcgs_token = bool(os.environ.get("PCGS_API_TOKEN") or os.environ.get("PCGS_TOKEN"))
    numista_key = bool(os.environ.get("NUMISTA_API_KEY"))

    return {
        "go_installed": bool(go_bin),
        "credentials_file_exists": os.path.exists(CREDENTIALS_FILE),
        "connectors": {
            "pcgs": {
                "cli_binary": pcgs_bin,
                "api_token_env_set": pcgs_token,
                "ready": bool(pcgs_bin or pcgs_token),
                "how_to_enable": "在 https://www.pcgs.com/publicapi 申请免费 Token 并写入 ~/.config/vintage-gold-pricer/credentials.env (PCGS_API_TOKEN=...)",
            },
            "numista": {
                "cli_binary": numista_bin,
                "api_key_env_set": numista_key,
                "ready": bool(numista_bin or numista_key),
                "how_to_enable": "在 https://en.numista.com/api/index.php 申请免费 Key (2000次/月) 并写入 credentials.env (NUMISTA_API_KEY=...)",
            },
            "ebay": {
                "cli_binary": ebay_bin,
                "ready": bool(ebay_bin),
                "how_to_enable": "可选：安装 Go 后运行 npx -y @mvanhorn/printing-press-library install ebay --cli-only && ebay-pp-cli auth refresh",
            },
        },
    }


def pcgs_cert(cert: str) -> Dict[str, Any]:
    pcgs_bin = find_bin("pcgs-pp-cli")
    if pcgs_bin:
        return run_cli([pcgs_bin, "coin", "facts-cert", cert, "--json"])
    token = os.environ.get("PCGS_API_TOKEN") or os.environ.get("PCGS_TOKEN")
    if not token:
        return {
            "ok": False,
            "fallback": "web_search",
            "message": "未检测到 pcgs-pp-cli 或 PCGS_API_TOKEN，请回退到搜索 https://www.pcgs.com/cert/" + cert,
        }
    url = f"https://api.pcgs.com/publicapi/coindetail/GetCoinFactsByCertNo/{urllib.parse.quote(cert)}"
    return http_json(url, {"Authorization": f"bearer {token}"})


def pcgs_apr(cert: str) -> Dict[str, Any]:
    pcgs_bin = find_bin("pcgs-pp-cli")
    if pcgs_bin:
        return run_cli([pcgs_bin, "coin", "apr-cert", cert, "--json"])
    token = os.environ.get("PCGS_API_TOKEN") or os.environ.get("PCGS_TOKEN")
    if not token:
        return {
            "ok": False,
            "fallback": "web_search",
            "message": "未检测到 pcgs-pp-cli 或 PCGS_API_TOKEN，请回退到网页搜索 PCGS APR / Heritage / Stack's Bowers。",
        }
    url = f"https://api.pcgs.com/publicapi/coindetail/GetAuctionPricesRealizedByCertNo/{urllib.parse.quote(cert)}"
    return http_json(url, {"Authorization": f"bearer {token}"})


def numista_search(query: str, count: int = 8) -> Dict[str, Any]:
    numista_bin = find_bin("numista-pp-cli")
    if numista_bin:
        return run_cli([numista_bin, "types", "search", "--q", query, "--count", str(count), "--json"])
    api_key = os.environ.get("NUMISTA_API_KEY")
    if not api_key:
        return {
            "ok": False,
            "fallback": "local_specs_and_web",
            "message": "未检测到 numista-pp-cli 或 NUMISTA_API_KEY，请优先查 references/coin_specs.md 或搜索 site:en.numista.com。",
        }
    params = urllib.parse.urlencode({"q": query, "category": "coin", "count": count})
    url = f"https://api.numista.com/v3/types?{params}"
    return http_json(url, {"Numista-API-Key": api_key})


def numista_type(type_id: str) -> Dict[str, Any]:
    numista_bin = find_bin("numista-pp-cli")
    if numista_bin:
        return run_cli([numista_bin, "types", "get", type_id, "--json"])
    api_key = os.environ.get("NUMISTA_API_KEY")
    if not api_key:
        return {
            "ok": False,
            "fallback": "local_specs_and_web",
            "message": f"未检测到 numista-pp-cli 或 NUMISTA_API_KEY，请查 https://en.numista.com/catalogue/pieces{type_id}.html",
        }
    url = f"https://api.numista.com/v3/types/{urllib.parse.quote(type_id)}"
    res = http_json(url, {"Numista-API-Key": api_key})
    if res.get("ok"):
        issues_url = f"https://api.numista.com/v3/types/{urllib.parse.quote(type_id)}/issues"
        issues_res = http_json(issues_url, {"Numista-API-Key": api_key})
        if issues_res.get("ok"):
            res["issues"] = issues_res.get("data")
    return res


def ebay_comp(query: str) -> Dict[str, Any]:
    ebay_bin = find_bin("ebay-pp-cli")
    if not ebay_bin:
        return {
            "ok": False,
            "fallback": "web_search",
            "message": "未检测到 ebay-pp-cli。请回退到搜索 eBay sold listings / MA-Shops / HA / SBP。",
        }
    return run_cli([ebay_bin, "comp", query, "--trim", "--dedupe-variants", "--json"])


def main() -> None:
    parser = argparse.ArgumentParser(description="外部钱币数据积木统一连接器")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status", help="检查连接器状态")
    p1 = sub.add_parser("pcgs-cert")
    p1.add_argument("cert")
    p2 = sub.add_parser("pcgs-apr")
    p2.add_argument("cert")
    p3 = sub.add_parser("numista-search")
    p3.add_argument("query")
    p3.add_argument("--count", type=int, default=8)
    p4 = sub.add_parser("numista-type")
    p4.add_argument("type_id")
    p5 = sub.add_parser("ebay-comp")
    p5.add_argument("query")

    args = parser.parse_args()
    if args.cmd == "status":
        out = check_status()
    elif args.cmd == "pcgs-cert":
        out = pcgs_cert(args.cert)
    elif args.cmd == "pcgs-apr":
        out = pcgs_apr(args.cert)
    elif args.cmd == "numista-search":
        out = numista_search(args.query, args.count)
    elif args.cmd == "numista-type":
        out = numista_type(args.type_id)
    elif args.cmd == "ebay-comp":
        out = ebay_comp(args.query)
    else:
        out = {"ok": False, "error": "unknown cmd"}
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
