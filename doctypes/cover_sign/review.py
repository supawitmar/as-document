# -*- coding: utf-8 -*-
"""
จุดน่าสงสัยในไฟล์หน้าลงนามของแต่ละคน (คนละ 2 หน้า) — เตือนให้คนเปิดดูเท่านั้น ไม่ขวางการรวบรวม

อ่านหน้าด้วย core/ocr.py แล้วดู 4 เรื่อง: ชื่อเรื่องสองหน้าไม่ตรงกัน, สองหน้าสลับกัน, ชื่อในไฟล์ไม่ตรงกับแถว, วันที่สอบไม่ตรงกัน
หลัก: เตือนเมื่อมั่นใจ อ่านไม่ได้หรืออ่านได้ครึ่ง ๆ = เงียบ (เตือนพลาดบ่อย เจ้าหน้าที่จะเลิกอ่าน)

สิ่งที่พบในไฟล์จริง (43 คน ธ.ค. 2569) และเป็นที่มาของกฎ:
    หน้าแรก = กรรมการที่ปรึกษา เลข i / ก · หน้าสอง = กรรมการสอบ เลข ii / ข
    อังกฤษอ่านจากภาพได้ดี ผิดไม่เกิน 1-2 ตัวต่อคำ · "ii" อ่านเป็น "11" ได้
    ไทยที่เป็นภาพอ่านได้ละตินมั่ว ๆ ใช้ได้แค่ "ก" มุมขวาบนที่ถูกอ่านเป็น "n"
    ไทยที่เป็นข้อความ: PDF จาก Word บางไฟล์รหัสอักษรเลื่อนทั้งชุด (ก = U+00D6) ถอดกลับได้ · บางไฟล์เป็นข้อความขยะจากโปรแกรมสแกน
"""
import re
from difflib import SequenceMatcher

from core.text import clean
from core.thaidate import parse_date, thai_date

from .roster import find_date, plain

FIRST, SECOND = "ที่ปรึกษา", "สอบ"            # หน้าแรก / หน้าสอง ตามลำดับที่ถูกต้อง
# รหัสอักษรไทยที่เลื่อนทั้งชุด: ก-ฺ, ฿, เ-๛ เรียงต่อกันจาก U+00D6 แล้วตามด้วยวรรณยุกต์ตำแหน่งต่ำ
SHIFTED = {**{0xD6 + n: 0x0E01 + n for n in range(0x3A)}, **{0x110 + n: 0x0E3F + n for n in range(0x1D)},
           **dict(zip(range(0x160, 0x165), map(ord, "่้๊๋์"))), 0x166: ord("ั"), 0x168: ord("็"), 0x1F0: 0x20}
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"]
_M = "|".join(MONTHS)
EN_DATE = re.compile(rf"(?<!\d)(?:(\d{{1,2}})\s*({_M})|({_M})\s*(\d{{1,2}})(?!\d))\s*,?\s*(\d{{4}})(?!\d)", re.I)
NAME_TITLES = re.compile(r"\b(?:mr|mrs|ms|miss|dr|prof|asst|assoc|assistant|associate|professor|lecturer|pol|capt|col|maj|gen|lt|sub|flt|"
                         r"acting|sgt|ph\.?d)\b\.?", re.I)
THAI = re.compile(r"[ก-๎]")


# ---------- อ่านหน้า ----------
def page_lines(page: dict) -> list:
    """[(y, x, ข้อความ)] บนลงล่าง ไม่ซ้ำ — ข้อความไทยเป็น Unicode ปกติ"""
    texts = [ln["t"] for ln in page["lines"]]
    shifted = page["source"] == "text" and sum(ord(c) in SHIFTED for t in texts for c in t) >= 20
    out = []
    for ln in page["lines"]:
        t = clean(plain(ln["t"].translate(SHIFTED) if shifted else ln["t"]))
        if t and (ln["y"], ln["x"], t) not in out:
            out.append((ln["y"], ln["x"], t))
    return sorted(out)


def letters(s: str) -> str:
    return re.sub(r"[^a-z]", "", s.lower())


def fold(s: str) -> str:
    """ตัวอักษรและเลขอังกฤษ โดยถือว่าตัวที่ภาพเหมือนกันเป็นตัวเดียวกัน"""
    return re.sub(r"[^a-z0-9]", "", s.lower().replace("|", "l")).translate(str.maketrans("i10", "llo"))


def is_english(lines: list) -> bool:
    return any(k in letters(t) for _, _, t in lines for k in ("entitled", "submittedtothefaculty", "candidate"))


def squeeze(s: str) -> str:
    return re.sub(r"\s", "", s)


# ---------- ชื่อเรื่อง ----------
def title_of(lines: list, english: bool) -> str:
    """ข้อความระหว่าง "entitled" กับ "was submitted" (ไทย: "เรื่อง" กับ "ได้รับการพิจารณา") — หาไม่ครบทั้งสองจุด = "" """
    first = (lambda t: letters(t) == "entitled") if english else (lambda t: squeeze(t) == "เรื่อง")
    last = (lambda t: "submittedtothe" in letters(t)) if english else (lambda t: squeeze(t).startswith("ได้รับการพิจารณา"))
    a = next((i for i, ln in enumerate(lines) if first(ln[2])), None)
    b = next((i for i, ln in enumerate(lines) if a is not None and i > a and last(ln[2])), None)
    return " ".join(t for _, _, t in lines[a + 1:b]) if b else ""


def distance(a: str, b: str) -> int:
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        prev, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (x != y))
    return row[-1]


def word_differences(a: str, b: str) -> list:
    """[(คำในหน้า 1, คำในหน้า 2)] ที่ต่างกันจริง — ไม่นับเว้นวรรค วรรคตอน ตัวพิมพ์ และตัวอ่านเพี้ยน 1-2 ตัวอักษร"""
    wa, wb = ([(fold(w), w) for w in t.split() if fold(w)] for t in (a, b))
    out = []
    for op, i1, i2, j1, j2 in SequenceMatcher(None, [k for k, _ in wa], [k for k, _ in wb], autojunk=False).get_opcodes():
        ka, kb = "".join(k for k, _ in wa[i1:i2]), "".join(k for k, _ in wb[j1:j2])
        size, d = max(len(ka), len(kb)), distance(ka, kb)
        noise = size < 2 if not ka or not kb else d < 2 or d <= max(2, size * 0.12) and size > 3
        if op != "equal" and not noise:
            out.append(tuple(" ".join(w for _, w in ws).strip(" ,.;:") for ws in (wa[i1:i2], wb[j1:j2])))
    return out


def thai_differences(a: str, b: str) -> list:
    a, b = squeeze(a), squeeze(b)
    return [(a[i1:i2], b[j1:j2]) for op, i1, i2, j1, j2 in SequenceMatcher(None, a, b, autojunk=False).get_opcodes()
            if op != "equal" and max(i2 - i1, j2 - j1) >= 3]


def title_warning(a: str, b: str, english: bool) -> str:
    if not a or not b:
        return ""
    diffs = (word_differences if english else thai_differences)(a, b)
    if not diffs:
        return ""
    head = "ชื่อเรื่องสองหน้าไม่ตรงกัน"
    if len(diffs) > 2 or any(len(x) > 60 for d in diffs for x in d):
        return f"{head}: ต่างกันหลายคำ เปิดเทียบทั้งสองหน้า"
    word = "คำว่า " if english else ""
    return f"{head}: " + " และ ".join(
        f"หน้า 1 เป็น “{x}” หน้า 2 เป็น “{y}”" if x and y else f"หน้า {1 if x else 2} มี{word}“{x or y}” เกินมา" for x, y in diffs)


# ---------- ลำดับหน้า ----------
def heading_of(lines: list, english: bool) -> str:
    for _, _, t in lines:
        s = letters(t) if english else squeeze(t)
        if english and "examinationcommittee" in s or not english and s.startswith("คณะกรรมการสอบ"):
            return SECOND
        if english and "advisorycommittee" in s or not english and s.startswith("คณะกรรมการที่ปรึกษา"):
            return FIRST
    return ""


def corner(lines: list) -> set:
    """ข้อความมุมขวาบน (ที่พิมพ์เลขหน้า)"""
    return {t for y, x, t in lines if x > 0.8 and y < 0.16}


def number_of(lines: list) -> str:
    marks = corner(lines)
    if "ข" in marks or any(re.fullmatch(r"[iIl1|]{2}", t) for t in marks):
        return SECOND
    return FIRST if "ก" in marks or any(re.fullmatch(r"[iIl1|]", t) for t in marks) else ""


def order_warning(pages: list, english: list) -> str:
    heads = [heading_of(p, e) for p, e in zip(pages, english)]
    a, b = (h or number_of(p) for h, p in zip(heads, pages))
    if (a, b) == (SECOND, FIRST):
        return "หน้าอาจสลับกัน: " + ("กรรมการสอบมาก่อนกรรมการที่ปรึกษา" if all(heads) else "ดูเลขหน้ามุมขวาบนของทั้งสองหน้า")
    if not any(english) and not a and not b and "n" in corner(pages[1]) and "n" not in corner(pages[0]):
        return "หน้าอาจสลับกัน: เลขหน้า ก น่าจะอยู่ที่หน้า 2"
    return ""


# ---------- ชื่อ ----------
def words_of(name: str) -> list:
    return [w for w in re.split(r"[^A-Za-z'’-]+", NAME_TITLES.sub(" ", name)) if w]


def candidate_name(lines: list) -> str:
    """ชื่อที่พิมพ์เหนือคำว่า Candidate — ต้องเป็นชื่อ-สกุลเต็ม (ลายเซ็นที่อ่านได้เป็นคำเดียวหรือตัวย่อไม่นับ)"""
    for y, x, t in lines:
        if letters(t) != "candidate":
            continue
        above = [ln for ln in lines if 0 < y - ln[0] < 0.035 and abs(ln[1] - x) < 0.06]
        text = above[-1][2] if above else ""
        full = [w for w in NAME_TITLES.sub(" ", text).split() if re.fullmatch(r"[A-Za-z'’-]{3,}[.,]?", w)]
        return " ".join(words_of(text)) if len(full) >= 2 else ""
    return ""


def likeness(row: str, seen: str) -> float:
    a, b = words_of(row), words_of(seen)
    if not a or not b:
        return 0.0
    options = ["".join(b[-n:]) for n in range(1, len(b) + 1)] + ["".join(b[:len(a)])]
    pairs = [("".join(a), o) for o in options] + [("".join(sorted(map(fold, a))), "".join(sorted(map(fold, b))))]
    return max(SequenceMatcher(None, fold(x), fold(y), autojunk=False).ratio() for x, y in pairs)


def name_warning(i: int, names: list, seen: list) -> str:
    """seen: ชื่อที่อ่านได้ในหน้า 1 และ 2 ("" = อ่านไม่ได้)"""
    if not words_of(names[i]) or THAI.search(names[i]):
        return ""
    score = [likeness(names[i], s) if s else None for s in seen]
    wrong = [s for s, v in zip(seen, score) if v is not None and v < 0.6]
    if not wrong or any(v is not None and 0.6 <= v < 0.8 for v in score):
        return ""
    others = {j: max(likeness(n, s) for s in wrong) for j, n in enumerate(names) if j != i and words_of(n) and not THAI.search(n)}
    j = max(others, key=others.get, default=None)
    matched = any(v is not None and v >= 0.8 for v in score)
    if j is not None and others[j] >= 0.85:
        where = f"หน้า {seen.index(max(wrong, key=lambda s: likeness(names[j], s))) + 1} ของไฟล์" if matched else "ไฟล์นี้"
        return f"{where}เป็นชื่อ {names[j]} (แถว {j + 1})"
    return "" if matched else f"ชื่อในไฟล์คือ “{wrong[0]}” ไม่ตรงกับแถวนี้"


# ---------- วันที่สอบ ----------
def date_of(lines: list, english: bool):
    for y, _, t in lines:
        if not 0.12 < y < 0.36:
            continue
        if english:
            m = EN_DATE.search(t)
            if m:
                return parse_date(f"{m[5]}-{MONTHS.index((m[2] or m[3]).lower()) + 1}-{m[1] or m[4]}")
        elif d := find_date(t):
            return d
    return None


# ---------- รวม ----------
def check_file(i: int, names: list, pages: list) -> list:
    lines = [page_lines(p) for p in pages]
    english = [is_english(x) for x in lines]
    out = [order_warning(lines, english)]
    if english[0] == english[1]:
        out.append(title_warning(*(title_of(x, english[0]) for x in lines), english[0]))
    out.append(name_warning(i, names, [candidate_name(x) if e else "" for x, e in zip(lines, english)]))
    a, b = (date_of(x, e) for x, e in zip(lines, english))
    if a and b and a != b:
        out.append(f"วันที่สอบสองหน้าไม่ตรงกัน: หน้า 1 {thai_date(a)} หน้า 2 {thai_date(b)}")
    return [x for x in out if x]


def review(rows: list) -> dict:
    """rows: แถวของตาราง (form.rows_of) -> {"students.<แถว>": [ข้อความ]}"""
    from core import ocr
    files = {i: r["file"]["path"] for i, r in enumerate(rows) if r["file"] and r["file"].get("pages") == 2}
    if not files:
        return {}
    try:
        read = ocr.read_pdfs(list(files.values()))
    except Exception:                                # ตัวอ่านใช้ไม่ได้ = ไม่มีคำเตือน งานรวบรวมทำต่อได้ตามปกติ
        return {}
    names, out = [r["name"] for r in rows], {}
    for i, path in files.items():
        pages = read.get(path) or []
        warnings = check_file(i, names, pages) if len(pages) == 2 else []
        if warnings:
            out[f"students.{i}"] = warnings
    return out
