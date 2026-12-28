# -*- coding: utf-8 -*-
"""
หน้าจอ 2 แท็บ (รวบรวมไฟล์ / แบ่งไฟล์) และการตรวจค่า — ความหมายของแต่ละคีย์ดูที่ core/doctype.py

check() ถูกเรียกระหว่างพิมพ์: ใช้เฉพาะผลที่ inspect() อ่านไว้ตอนรับไฟล์ (pages, cover) ไม่เปิด PDF
"""
import re

from core.text import clean
from core.thaidate import parse_date

from . import pdfs, rounds
from .roster import ROWS, plain

COLS = ("sid", "prog", "name")
STEM = "เสนอลงนามหน้าปกรูปเล่มอิเล็กทรอนิกส์"
PASTE = "วางรายชื่อจาก Excel หรือ Word ได้ทั้งชุด (คลิกช่องแรกแล้ว Ctrl+V) — ระบบแยกรหัส หลักสูตร และชื่อให้เอง"
_COLUMNS = [
    {"key": "sid", "label": "รหัส", "width": "0.73fr", "placeholder": "6700001"},
    {"key": "prog", "label": "หลักสูตร", "width": "0.74fr", "placeholder": "AAAA/M"},
    {"key": "name", "label": "ชื่อ-สกุล", "width": "2.45fr", "placeholder": "SOMCHAI JAIDEE"},
]

MODES = [
    {"id": "combine", "label": "รวบรวมไฟล์", "icon": "file", "desc": "ใบนำ + หน้าลงนามของทุกคน เป็นไฟล์เดียวพร้อมเสนอ"},
    {"id": "split", "label": "แบ่งไฟล์", "icon": "users", "desc": "ไฟล์ที่ลงนามแล้ว แยกเป็นไฟล์ละ 1 คน ชื่อตามรหัส"},
]

FORMS = {
    "combine": {
        "title": "รวบรวมไฟล์เสนอลงนาม",
        "desc": "กรอกรายชื่อและวางไฟล์หน้าลงนามของแต่ละคน (คนละ 2 หน้า) — ได้ไฟล์ PDF รวมที่มีใบนำเป็นหน้าแรก และใบนำ Word ไว้แก้ต่อ",
        "submit_label": "รวบรวมไฟล์",
        "clear_label": "ล้างฟอร์ม",
        "idle_hint": "สร้างใบนำด้วย Microsoft Word แล้วรวมกับหน้าลงนามเป็นไฟล์เดียว",
        "busy_hint": "กำลังสร้างใบนำด้วย Microsoft Word แล้วรวมไฟล์ อาจใช้เวลาสักครู่…",
        "fixed_output": "ได้ PDF รวม 1 ไฟล์ และใบนำ Word 1 ไฟล์",
        "sections": [
            {"title": "ใบนำ", "fields": [
                {"key": "date", "label": "วันที่ในใบนำ", "type": "date", "default": "today", "required": True, "width": "half",
                 "hint": "ใช้ในใบนำและชื่อไฟล์"}]},
            {"title": "รายชื่อและไฟล์หน้าลงนาม", "fields": [
                {"key": "students", "label": f"นักศึกษา (ไม่เกิน {ROWS} คน)", "type": "table", "required": True, "rows": ROWS,
                 "columns": _COLUMNS, "paste_hint": PASTE,
                 "files": {"label": "วางไฟล์หน้าลงนามพร้อมกันได้ทุกไฟล์", "accept": [".pdf"],
                           "hint": f"ตั้งชื่อ 1.pdf … {ROWS}.pdf ตามลำดับรายชื่อ · ไฟล์ละ 2 หน้า"}}]},
        ],
    },
    "split": {
        "title": "แบ่งไฟล์ที่ลงนามแล้ว",
        "desc": "วางไฟล์รวมที่ลงนามแล้ว ระบบอ่านรายชื่อจากใบนำ แล้วแยกเป็นไฟล์ละ 1 คน ตั้งชื่อตามรหัสนักศึกษา (ไม่รวมใบนำ)",
        "submit_label": "แบ่งไฟล์",
        "clear_label": "ล้างฟอร์ม",
        "idle_hint": "ไม่ใช้ Microsoft Word — แยกหน้าจากไฟล์ PDF โดยตรง ใช้เวลาไม่กี่วินาที",
        "busy_hint": "กำลังแบ่งไฟล์…",
        "fixed_output": "ได้ PDF คนละ 1 ไฟล์ (2 หน้า) ในโฟลเดอร์ย่อย",
        "sections": [
            {"title": "ไฟล์ที่ลงนามแล้ว", "fields": [
                {"key": "signed", "label": "ไฟล์รวมที่ลงนามแล้ว", "type": "file", "accept": [".pdf"], "required": True, "fills": True,
                 "hint": "หน้า 1 = ใบนำ แล้วต่อด้วยคนละ 2 หน้าตามลำดับในใบนำ"},
                {"key": "round", "label": "หรือใช้รายชื่อจากรอบที่รวบรวมไว้ในเครื่องนี้", "type": "select", "required": False,
                 "fills": True, "options": [], "hint": "ใช้เมื่อใบนำเป็นภาพสแกน ระบบอ่านรายชื่อไม่ได้ — จำไว้ 20 รอบล่าสุด"}]},
            {"title": "ตรวจรายชื่อก่อนแบ่ง", "fields": [
                {"key": "students", "label": "นักศึกษาตามลำดับในใบนำ", "type": "table", "required": True, "rows": ROWS,
                 "columns": [*_COLUMNS, {"key": "pages", "label": "หน้า", "width": "0.6fr", "readonly": True}],
                 "paste_hint": PASTE}]},
        ],
    },
}
LABELS = {f["key"]: f["label"] for form in FORMS.values() for s in form["sections"] for f in s["fields"]}


def clean_row(r) -> dict:
    """แถวจากหน้าจอ -> ค่าที่ใช้จริง (รหัสไม่มีเว้นวรรค, หลักสูตรตัวพิมพ์ใหญ่)"""
    r = r if isinstance(r, dict) else {}
    sid, prog, name = (re.sub(r"\s+", " ", plain(str(r.get(k) or ""))) for k in COLS)
    return {"sid": sid.replace(" ", ""), "prog": prog.replace(" ", "").upper(), "name": clean(name), "file": r.get("file") or None}


def has_text(r: dict) -> bool:
    return any(r[k] for k in COLS)


def rows_of(values: dict) -> list:
    """แถวถึงแถวสุดท้ายที่มีข้อมูล (แถวว่างตรงกลางยังอยู่)"""
    v = values.get("students")
    rows = [clean_row(r) for r in v] if isinstance(v, list) else []
    while rows and not has_text(rows[-1]) and not rows[-1]["file"]:
        rows.pop()
    return rows


def sid_error(sid: str) -> str:
    if re.fullmatch(r"[0-9]{7}", sid):
        return ""
    if not sid:
        return "กรอกรหัส 7 หลัก"
    return f"รหัสมี {len(sid)} หลัก ต้อง 7 หลัก" if re.fullmatch(r"[0-9]+", sid) else "รหัสต้องเป็นตัวเลข 7 หลัก"


def check_rows(rows: list) -> dict:
    errors, seen = {}, {}
    if not rows:
        return {"students": "กรอกหรือวางรายชื่ออย่างน้อย 1 คน"}
    if len(rows) > ROWS:
        errors["students"] = f"รับได้ครั้งละไม่เกิน {ROWS} คน — แบ่งทำเป็น 2 รอบ"
    for i, r in enumerate(rows):
        at = f"students.{i}."
        if not has_text(r):
            errors[at + "sid"] = "มีไฟล์แต่ไม่มีรายชื่อ — กรอกรายชื่อหรือเอาไฟล์ออก" if r["file"] else "แถวว่าง — กรอกหรือเลื่อนคนถัดไปขึ้นมา"
            continue
        bad = sid_error(r["sid"]) or (f"รหัสซ้ำกับแถว {seen[r['sid']] + 1}" if r["sid"] in seen else "")
        if bad:
            errors[at + "sid"] = bad
        seen.setdefault(r["sid"], i)
        if not re.fullmatch(r"[A-Z]{4}/[MD]", r["prog"]):
            errors[at + "prog"] = "หลักสูตรต้องเป็นรูปแบบ AAAA/M หรือ AAAA/D"
        if not r["name"]:
            errors[at + "name"] = "กรอกชื่อ-สกุล"
    return errors


def pages_of(f: dict) -> int:
    return f["pages"] if isinstance(f.get("pages"), int) else pdfs.inspect(f["path"])["pages"]


def check_combine(values: dict) -> tuple:
    rows = rows_of(values)
    errors, warnings, used = check_rows(rows), [], {}
    if not parse_date(values.get("date")):
        errors["date"] = "เลือกวันที่"
    for i, r in enumerate(rows):
        f, at = r["file"], f"students.{i}.file"
        if not f:
            if has_text(r):
                errors[at] = "ยังไม่มีไฟล์หน้าลงนาม"
            continue
        n = pages_of(f)
        if str(f["path"]) in used:
            errors[at] = f"ไฟล์เดียวกับแถว {used[str(f['path'])] + 1}"
        elif n != pdfs.PER_STUDENT:
            errors[at] = f"ไฟล์มี {n} หน้า ต้อง {pdfs.PER_STUDENT} หน้า"
        used.setdefault(str(f["path"]), i)
        m = re.match(r"\s*0*(\d{1,2})(?!\d)", f.get("name") or "")
        if m and int(m[1]) != i + 1:
            warnings.append(f"แถว {i + 1} ({r['name'] or r['sid']}) ใช้ไฟล์ “{f['name']}” — เลขไฟล์ไม่ตรงกับแถว ตรวจว่าเป็นของคนนี้")
    return errors, warnings


def cover_differences(rows: list, file: dict) -> tuple:
    """เทียบตารางกับใบนำที่อ่านได้ครบ: คนละคน/สลับลำดับ = ห้ามแบ่ง (ไฟล์จะได้ชื่อผิดคน), แก้เฉพาะรหัสหรือชื่อ = เตือน"""
    cover = (file.get("cover") or {}).get("students") or []
    if not cover or not all(c["sid"] for c in cover) or len(cover) != len(rows) or pdfs.count_error(pages_of(file), len(cover)):
        return {}, []
    errors, warnings = {}, []
    sids = {c["sid"] for c in cover}
    for i, (r, c) in enumerate(zip(rows, cover)):
        same_name = r["name"].upper().replace(" ", "") == c["name"].upper().replace(" ", "")
        if r["sid"] == c["sid"]:
            if not same_name:
                warnings.append(f"แถว {i + 1}: ชื่อไม่ตรงกับใบนำ ({c['name']})")
        elif same_name and r["sid"] not in sids:
            warnings.append(f"แถว {i + 1}: รหัสในใบนำคือ {c['sid']} ไม่ตรงกับในตาราง — ไฟล์จะใช้ชื่อ {r['sid']}.pdf")
        else:
            errors[f"students.{i}.sid"] = f"ใบนำลำดับ {i + 1} คือ {c['sid']} {c['name']}"
    return errors, warnings


def check_split(values: dict) -> tuple:
    rows, file = [{**r, "file": None} for r in rows_of(values)], values.get("signed")
    errors, warnings = check_rows(rows), []
    if not file:
        errors["signed"] = "วางไฟล์รวมที่ลงนามแล้ว"
        return errors, warnings
    if rows:
        bad = pdfs.count_error(pages_of(file), len(rows))
        if bad:
            errors["signed"] = bad
        differ, warnings = cover_differences(rows, file)
        errors = {**differ, **errors}
        if not (file.get("cover") or {}).get("students"):
            warnings.append("ระบบอ่านใบนำในไฟล์นี้ไม่ได้ จึงตรวจรายชื่อกับใบนำให้ไม่ได้ — เทียบลำดับรายชื่อกับใบนำก่อนแบ่ง")
    return errors, warnings


def check(values: dict) -> tuple:
    return (check_split if values.get("mode") == "split" else check_combine)(values)


def error_text(errors: dict) -> str:
    """ข้อผิดพลาดเป็นบรรทัดเดียว บอกแถว (นับจาก 1)"""
    out = []
    for k, msg in errors.items():
        name, _, cell = k.partition(".")
        out.append(f"แถว {int(cell.split('.')[0]) + 1}: {msg}" if cell else msg if name == "signed" else f"{LABELS[name]}: {msg}")
    return " · ".join(out)


def combine_stem(values: dict) -> str:
    return f"{STEM} {rounds.short_date(values['date'])}"
