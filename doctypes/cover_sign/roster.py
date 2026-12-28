# -*- coding: utf-8 -*-
"""
รายชื่อนักศึกษา: อ่านจากข้อความที่วาง (Excel / Word) และจากใบนำ (หน้า 1 ของ PDF)

จับรหัส / หลักสูตร / ชื่อ จาก "รูปแบบ" ไม่ใช่ตำแหน่งคอลัมน์ — รหัสที่หลักไม่ครบเก็บไว้ตามที่อ่านได้ ให้ form.check ทักให้แก้
ข้อความไทยใน PDF ของใบนำเพี้ยนได้ 3 แบบ (พบในไฟล์จริง ธ.ค. 2569): สระ/วรรณยุกต์เป็นรหัสเก่า U+F700–F71A,
"ำ" แตกเป็น "ํ"+"า" หรือมีเว้นวรรคนำหน้า, วรรณยุกต์หาย — วันที่จึงเทียบแบบไม่นับสระบน/ล่างและวรรณยุกต์
"""
import re
from pathlib import Path

from core.text import clean
from core.thaidate import MONTHS, parse_date

ROWS = 15
# รหัสตัวอักษรไทยแบบเก่าของฟอนต์ Windows (ตำแหน่งเยื้องซ้าย/ต่ำ) -> Unicode ปกติ
OLD_GLYPHS = str.maketrans(dict(zip(
    map(chr, range(0xF700, 0xF71B)),
    "ฐ" "ิีึื" "่้๊๋์" "่้๊๋์" "ญ" "ัํ็" "่้๊๋์" "ฺุู")))
THAI_DIGITS = str.maketrans("๐๑๒๓๔๕๖๗๘๙", "0123456789")
INVISIBLE = re.compile("[\u200b-\u200f\u2060\ufeff]")
MARKS = re.compile("[ัิ-ฺ็-๎\ue000-\uf8ff]")

NO = re.compile(r"^\s*(\d{1,2})(?:\s*[.)]|(?=\s|$))\s*")
SID = re.compile(r"(?<!\d)\d{5,9}(?!\d)")
PROG = re.compile(r"(?<![A-Za-z])([A-Za-z]{2,8})\s*/\s*([A-Za-z])(?![A-Za-z])")


def plain(s: str) -> str:
    """ข้อความเป็น Unicode ปกติ: รหัสไทยแบบเก่า, ำ ที่แตก, เลขไทย, ตัวอักษรที่มองไม่เห็น"""
    s = INVISIBLE.sub("", s).translate(OLD_GLYPHS).translate(THAI_DIGITS)
    return re.sub(r"[ \xa0]*(?:ํา|ำ)", "ำ", s)


def person(line: str) -> "dict | None":
    """บรรทัดที่มีรหัสหรือหลักสูตร -> {'no': ลำดับ|None, 'sid', 'prog', 'name'} (ช่องที่ไม่พบ = "") — ไม่พบทั้งสองอย่าง = None"""
    s = plain(line)
    m = NO.match(s)
    no = int(m[1]) if m else None
    s = s[m.end():] if m else s
    prog, sid = PROG.search(s), SID.search(s)
    if not prog and not sid:
        return None
    for x in sorted((x for x in (prog, sid) if x), key=lambda x: -x.start()):
        s = s[:x.start()] + " " + s[x.end():]
    return {"no": no, "sid": sid[0] if sid else "", "prog": f"{prog[1]}/{prog[2]}".upper() if prog else "",
            "name": clean(re.sub(r"\s+", " ", s)).strip(" ,;|")}


def parse_paste(text: str) -> dict:
    """ข้อความที่วางลงตาราง -> {'rows', 'notes'} — บรรทัดที่อ่านไม่ออกบอกใน notes เสมอ"""
    lines = [ln for ln in (re.sub(r"\s+", " ", plain(x)).strip() for x in re.split(r"[\r\n\v]+", text)) if ln]
    rows, bad = [], []
    found = any(person(ln) for ln in lines)
    for ln in lines:
        p = person(ln)
        last = rows[-1] if rows else None
        if p and last and p["prog"] and not p["sid"] and last["sid"] and not last["prog"]:      # หลักสูตรอยู่คนละบรรทัดกับรหัส
            last.update(prog=p["prog"], name=last["name"] or p["name"])
        elif p:
            rows.append({k: p[k] for k in ("sid", "prog", "name")})
        elif re.fullmatch(r"\d{1,2}\s*[.)]?", ln):                                              # เลขลำดับอยู่บรรทัดของตัวเอง
            continue
        elif not found:                                                                         # วางมาเฉพาะคอลัมน์ชื่อ
            rows.append({"name": clean(NO.sub("", ln))})
        elif last and last["sid"] and last["prog"] and not last["name"]:                        # ชื่ออยู่คนละบรรทัด
            last["name"] = ln
        else:
            bad.append(ln)
    if found and not any(r["prog"] or r["name"] for r in rows):                                 # วางมาเฉพาะคอลัมน์เดียว:
        rows = [{"sid": r["sid"]} for r in rows]                                                # ไม่ล้างช่องอื่นที่มีอยู่
    elif found and not any(r["sid"] or r["name"] for r in rows):
        rows = [{"prog": r["prog"]} for r in rows]
    notes = []
    if len(rows) > ROWS:
        notes.append(f"วางมา {len(rows)} คน แต่รับได้ครั้งละ {ROWS} คน — ไม่ได้ใส่ตั้งแต่คนที่ {ROWS + 1}")
    if bad:
        notes.append(f"อ่านไม่ออก {len(bad)} บรรทัด (ไม่ได้ใส่ในตาราง): "
                     + " · ".join(f"“{x[:50]}”" for x in bad[:3]) + (" …" if len(bad) > 3 else ""))
    return {"rows": rows[:ROWS], "notes": notes}


def _fold(s: str) -> str:
    return re.sub(r"\s", "", MARKS.sub("", plain(s).replace("ำ", "า")))


_MONTHS = {_fold(m): n for n, m in enumerate(MONTHS, 1)}
_DATE = re.compile(r"(?<!\d)(\d{1,2})(" + "|".join(_MONTHS) + r")(?:พ\.?ศ\.?)?(\d{4})(?!\d)")


def find_date(text: str):
    """วันที่แรกในข้อความ (วัน เดือน ปี พ.ศ.) — ไม่พบ = None"""
    m = _DATE.search(_fold(text))
    return parse_date(f"{m[3]}-{_MONTHS[m[2]]}-{m[1]}") if m else None


def page_lines(page) -> list:
    """ข้อความทีละบรรทัดที่เห็น (ลำดับ รหัส และชื่ออยู่คนละช่องแต่แนวเดียวกัน = บรรทัดเดียว)"""
    rows = []
    for x0, y0, x1, y1, word, *_ in sorted(page.get_text("words"), key=lambda w: (w[1] + w[3]) / 2):
        mid = (y0 + y1) / 2
        if rows and abs(rows[-1][0] - mid) < 4:
            rows[-1][1].append((x0, word))
        else:
            rows.append((mid, [(x0, word)]))
    return [" ".join(w for _, w in sorted(ws)) for _, ws in rows]


def read_cover(path: Path) -> dict:
    """ใบนำ (หน้า 1) -> {'text': มีข้อความไหม, 'date': ISO|"", 'students': [{'sid','prog','name'}]}
    วางแต่ละคนตามเลขลำดับที่พิมพ์ไว้: ลำดับที่อ่านไม่ได้ = แถวว่าง ไม่เลื่อนคนถัดไปขึ้นมาแทน"""
    import pymupdf
    with pymupdf.open(str(path), filetype="pdf") as d:
        lines = page_lines(d[0])
    date = next((x for x in map(find_date, lines) if x), None)
    people = [p for p in map(person, lines) if p and p["no"] and p["sid"] and (p["prog"] or len(p["sid"]) >= 6)]
    slots = {}
    for p in people:
        slots.setdefault(p["no"], {k: p[k] for k in ("sid", "prog", "name")})
    blank = {"sid": "", "prog": "", "name": ""}
    students = [slots.get(n, blank) for n in range(1, max(slots) + 1)] if slots and max(slots) <= 2 * ROWS else []
    return {"text": any(re.search(r"\w", x) for x in lines), "date": date.isoformat() if date else "", "students": students}
