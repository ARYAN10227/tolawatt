"""Fetch the ILO's ISCO-08 definitions and turn them into data/isco08.json.

The file belongs to the International Labour Organization, so it is downloaded, not committed.
"""
import json, pathlib, subprocess, sys, tempfile
import openpyxl
URL = ("https://www.ilo.org/ilostat-files/ISCO/newdocs-08-2021/ISCO-08/"
       "ISCO-08%20EN%20Structure%20and%20definitions.xlsx")
OUT = pathlib.Path(__file__).parent / "data" / "isco08.json"

def bullets(text):
    return [l.lstrip("-– ").strip() for l in (text or "").splitlines()[1:] if l.strip().startswith(("-", "–"))]

def main(path=None):
    if not path:
        path = tempfile.mkdtemp() + "/isco.xlsx"
        subprocess.run(["curl", "-fsSL", "-A", "Mozilla/5.0", URL, "-o", path], check=True)
    sheet = openpyxl.load_workbook(path, read_only=True).worksheets[0]
    rows = [r for r in sheet.iter_rows(values_only=True, min_row=2) if str(r[0]) == "4"]
    codes = [{"code": str(r[1]).zfill(4), "title": r[2].strip(), "definition": (r[3] or "").strip(),
              "tasks": (r[4] or "").strip(), "included": bullets(r[5]), "excluded": bullets(r[6]),
              "notes": (r[7] or "").strip()} for r in rows]
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(codes, indent=1, ensure_ascii=False))
    print(len(codes), "unit groups ->", OUT)

if __name__ == "__main__":
    main(*sys.argv[1:])
