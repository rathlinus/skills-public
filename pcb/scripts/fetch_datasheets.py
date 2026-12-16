"""Download the LCSC datasheet of each given LCSC number into datasheets/ (via JLCPCB's dataManualUrl).

  python <skill>/scripts/fetch_datasheets.py C34758 C475222 ...

The www.lcsc.com/datasheet/... URL serves an HTML page that links the file on datasheet.lcsc.com.  The record comes from fab/jlc_parts/<LCSC>.json
(jlc_parts.py) or a fresh query.  Files that do not start with %PDF- are deleted and reported.
"""
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
HW = os.environ.get("PCB_PROJECT") or os.getcwd()      # the project folder: run from it, or set PCB_PROJECT
sys.path.insert(0, HERE)
import jlc_parts  # noqa: E402

DS = os.path.join(HW, "datasheets")


def main():
    os.makedirs(DS, exist_ok=True)
    for code in sys.argv[1:]:
        p = os.path.join(HW, "fab", "jlc_parts", code + ".json")
        it = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else jlc_parts.query(code)
        url = (it or {}).get("dataManualUrl") or ""
        m = re.search(r"lcsc_datasheet_(.+\.pdf)", url) or re.search(r"/v2/lcsc/(.+\.pdf)", url)
        if not m:
            print(code, "no datasheet URL:", url)
            continue
        name = m.group(1)
        out = os.path.join(DS, "lcsc_%s_%s" % (code, re.sub(r"^\d+_", "", name)))
        url = "https://www.lcsc.com/datasheet/lcsc_datasheet_" + name
        page = subprocess.run(["curl", "-sSL", "--max-time", "120", "-A", "Mozilla/5.0", url],
                              capture_output=True).stdout.decode("utf-8", "ignore")
        hit = re.search(r"https://datasheet\.lcsc\.com/datasheet/pdf/[0-9a-f]+\.pdf", page)
        if not hit:
            print(code, "no PDF link on", url)
            continue
        src = hit.group(0)
        subprocess.run(["curl", "-sSL", "--max-time", "120", "-A", "Mozilla/5.0", "-o", out, src])
        ok = os.path.exists(out) and open(out, "rb").read(5) == b"%PDF-"
        if not ok:
            if os.path.exists(out):
                os.remove(out)
            print(code, "FAILED", src)
        else:
            print(code, os.path.basename(out), os.path.getsize(out))


if __name__ == "__main__":
    main()
