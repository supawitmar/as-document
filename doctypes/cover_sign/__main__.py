# -*- coding: utf-8 -*-
"""รวบรวม/แบ่งไฟล์จากบรรทัดคำสั่ง — ใช้ทดสอบ/เทียบกับตัวอย่าง (ไม่จำรอบลง rounds.json)

    python -m doctypes.cover_sign combine <รายชื่อ.txt> <โฟลเดอร์ที่มี 1.pdf 2.pdf …> --date 2026-12-18 [-o โฟลเดอร์]
    python -m doctypes.cover_sign split <ไฟล์ที่ลงนามแล้ว.pdf> [-o โฟลเดอร์]

<รายชื่อ.txt> = บรรทัดละคน เหมือนที่วางในตาราง เช่น "6700001 AAAA/M  SOMCHAI JAIDEE"
"""
import argparse
import datetime as dt
import sys
from pathlib import Path

from . import DOCTYPE


def file_info(path: Path):
    return {"id": str(path), "name": path.name, "path": path, **DOCTYPE.inspect(path)} if path.exists() else None


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(description="เสนอลงนามหน้าปก: รวบรวมไฟล์ / แบ่งไฟล์")
    sub = ap.add_subparsers(dest="mode", required=True)
    p = sub.add_parser("combine")
    p.add_argument("names")
    p.add_argument("folder")
    p.add_argument("--date", default=dt.date.today().isoformat())
    p.add_argument("-o", "--outdir", default=".")
    p = sub.add_parser("split")
    p.add_argument("signed")
    p.add_argument("-o", "--outdir", default=".")
    a = ap.parse_args(argv)
    if a.mode == "combine":
        r = DOCTYPE.parse_paste("students", Path(a.names).read_text(encoding="utf-8-sig"))
        values = {"mode": "combine", "date": a.date,
                  "students": [{**x, "file": file_info(Path(a.folder) / f"{n}.pdf")} for n, x in enumerate(r["rows"], 1)]}
    else:
        values = {"mode": "split", "signed": file_info(Path(a.signed)), "round": ""}
        r = DOCTYPE.fill_form("signed", values)
        values["students"] = r["values"].get("students", [])
    res = DOCTYPE.convert_form(values, {}, "both", Path(a.outdir), log=print)
    for n in [*r["notes"], *res["notes"]]:
        print("หมายเหตุ:", n)
    print("!! " + res["error"] if res["error"] else f"ได้ {len(res['outputs'])} ไฟล์ -> {Path(a.outdir).resolve()}")
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
