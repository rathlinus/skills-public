"""Keyword search in JLCPCB's parts API (same endpoint as jlc_parts.py), for picking parts.

  python <skill>/scripts/jlc_search.py "HF32F-G" ["keyword" ...] [--n 20] [--basic]

--basic asks the API for Basic parts only ("componentLibraryType": "base").  Prints LCSC number, MPN, brand, package, Basic/Extended, stock and the first price break per hit.
"""
import argparse
import json
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
URL = "https://jlcpcb.com/api/overseas-pcb-order/v1/shoppingCart/smtGood/selectSmtComponentList"


def search(keyword, n=20, basic=False):
    q = {"keyword": keyword, "currentPage": 1, "pageSize": n}
    if basic:
        q["componentLibraryType"] = "base"
    body = json.dumps(q)
    r = subprocess.run(["curl", "-s", "--max-time", "60", "-X", "POST", URL, "-H", "Content-Type: application/json",
                        "-d", body], capture_output=True, check=True)
    d = json.loads(r.stdout.decode("utf-8"))
    return (d.get("data") or {}).get("componentPageInfo", {}).get("list") or []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("keywords", nargs="+")
    ap.add_argument("--n", type=int, default=20)
    ap.add_argument("--basic", action="store_true")
    a = ap.parse_args()
    for k in a.keywords:
        print("==", k)
        for it in search(k, a.n, a.basic):
            prices = it.get("componentPrices") or []
            p = prices[0]["productPrice"] if prices else None
            print("%-10s %-30s %-22s %-24s %-9s stock %-8s $%s  %s" % (
                it.get("componentCode"), (it.get("componentModelEn") or "")[:30], (it.get("componentBrandEn") or "")[:22],
                (it.get("componentSpecificationEn") or "")[:24], it.get("componentLibraryType"), it.get("stockCount"), p,
                (it.get("describe") or "")[:70]))


if __name__ == "__main__":
    main()
