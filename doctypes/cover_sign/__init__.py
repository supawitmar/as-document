# -*- coding: utf-8 -*-
"""
ประเภทเอกสาร: เสนอลงนามหน้าปกรูปเล่มอิเล็กทรอนิกส์ (เจ้าของสั่ง 28 ธ.ค. 2569) — 2 แท็บ

    รวบรวมไฟล์  รายชื่อ + หน้าลงนามคนละ 2 หน้า -> PDF รวม (ใบนำเป็นหน้าแรก) + ใบนำ Word
    แบ่งไฟล์    PDF รวมที่ลงนามแล้ว -> คนละ 1 ไฟล์ ชื่อตามรหัส (ไม่เปิด Word)

    form.py     หน้าจอ + ตรวจค่า           roster.py  อ่านรายชื่อจากข้อความที่วางและจากใบนำ
    layout.py   รูปแบบใบนำ                pdfs.py    รวม/แบ่ง PDF โดยคงหน้าเดิม
    review.py   เตือนจุดน่าสงสัยในหน้าลงนาม (อ่านด้วย core/ocr.py)
    rounds.py   รอบที่รวบรวมไว้ในเครื่องนี้   data/      office.json, signers.json (แก้ได้) · rounds.json (เฉพาะเครื่อง)
ทดสอบจากบรรทัดคำสั่ง: python -m doctypes.cover_sign combine|split ...
"""
import copy
import tempfile
from pathlib import Path

from core import render
from core.doctype import FIX_NOTE, DocType
from core.store import JsonFile
from core.text import safe_stem
from core.thaidate import parse_date, thai_date

from . import form, layout, pdfs, review, roster, rounds

DATA = Path(__file__).resolve().parent / "data"


def load_data() -> tuple:
    return JsonFile(DATA / "office.json").load({}), JsonFile(DATA / "signers.json").load({})


def fail(msg: str, notes=()) -> dict:
    return {"ok": False, "error": msg, "notes": list(notes), "outputs": []}


def output(kind: str, label: str, docx=None, pdf=None, **kw) -> dict:
    return {"kind": kind, "label": label, "docx": docx, "pdf": pdf, "doc": None, "fixed": True, **kw}


class CoverSign(DocType):
    id = "cover_sign"
    name = "เสนอลงนามหน้าปก"
    description = "รูปเล่มอิเล็กทรอนิกส์: รวบรวมหน้าลงนามพร้อมใบนำ และแบ่งไฟล์ที่ลงนามแล้วเป็นรายคน"
    icon = "book"
    color = "teal"
    order = 20
    max_mb = 100
    options = {}
    drop_hint = "วางไฟล์ PDF หน้าลงนาม หรือไฟล์รวมที่ลงนามแล้ว"
    ui = {"modes": form.MODES, "slots": [], "forms": form.FORMS}

    def manifest(self) -> dict:
        m = copy.deepcopy(super().manifest())
        for s in m["forms"]["split"]["sections"]:
            for f in s["fields"]:
                if f["key"] == "round":
                    f["options"] = rounds.options()
        return m

    # ---------- ไฟล์ ----------
    def inspect(self, path: Path) -> dict:
        """pages + (ไฟล์ที่เป็นไฟล์รวมได้) cover = รายชื่อในใบนำ — อ่านครั้งเดียวตอนรับไฟล์ ให้ check_form ใช้ต่อ"""
        r = pdfs.inspect(path)
        if r["ok"] and r["pages"] >= 3 and r["pages"] % 2:
            r["cover"] = roster.read_cover(path)
        return r

    def convert(self, jobs: list, options: dict, pdf, extra: dict, log=lambda m: None) -> dict:
        return {j.id: fail(self.drop_hint) for j in jobs}

    # ---------- ฟอร์ม ----------
    def check_form(self, values: dict) -> dict:
        values = values or {}
        errors, warnings = form.check(values)
        names = []
        if not errors and values.get("mode") == "split":
            names = [{"name": r["sid"], "kind": f"หน้า {pdfs.page_label(i)}", "ext": "pdf"} for i, r in enumerate(form.rows_of(values))]
        elif not errors:
            names = [{"name": form.combine_stem(values), "kind": k, "ext": e} for k, e in (("PDF รวม", "pdf"), ("ใบนำ (Word)", "docx"))]
        return {"ok": not errors, "errors": errors, "warnings": warnings, "outputs_preview": names}

    def parse_paste(self, key: str, text: str) -> dict:
        return roster.parse_paste(text)

    def fill_form(self, key: str, values: dict) -> dict:
        values = values or {}
        file = values.get("signed") or None
        current = [{k: r[k] for k in form.COLS} for r in form.rows_of(values)]
        if key == "round":
            r = rounds.find(values.get("round") or "")
            if not r:
                return {"values": {}, "notes": [], "error": ""}
            return self._filled(r["students"], file, [f"ใช้รายชื่อรอบ {rounds.short_date(r['date'])} จำนวน {len(r['students'])} คน"])
        if key != "signed" or not file:
            return {"values": {}, "notes": [], "error": ""}
        cover = file.get("cover") or roster.read_cover(file["path"])
        people = cover["students"]
        if not people:
            why = ("ใบนำ (หน้า 1) เป็นภาพสแกน ระบบอ่านรายชื่อไม่ได้" if not cover["text"]
                   else "ไม่พบรายชื่อในหน้า 1 — ไฟล์นี้อาจไม่มีใบนำเป็นหน้าแรก")
            return self._filled(current, file, [f"{FIX_NOTE}{why} — เลือกรอบที่รวบรวมไว้ หรือวางรายชื่อเองตามลำดับในใบนำ"
                                                + (" (ตารางยังเป็นรายชื่อเดิม ตรวจว่าตรงกับไฟล์นี้)" if current else "")])
        notes = [f"อ่านรายชื่อจากใบนำได้ {sum(1 for p in people if p['sid'])} คน"
                 + (f" · ใบนำลงวันที่ {thai_date(parse_date(cover['date']))}" if cover["date"] else "")]
        gaps = [str(n) for n, p in enumerate(people, 1) if not p["sid"]]
        if gaps:
            notes.append(f"{FIX_NOTE}อ่านลำดับ {', '.join(gaps)} ในใบนำไม่ได้ — กรอกเองในแถวนั้น")
        if len(people) > roster.ROWS:
            notes.append(f"{FIX_NOTE}ใบนำมี {len(people)} คน แต่ระบบรับได้ครั้งละ {roster.ROWS} คน")
        return self._filled(people, file, notes)

    @staticmethod
    def _filled(people: list, file, notes: list) -> dict:
        """แถวครบตาราง พร้อมเลขหน้าของแต่ละแถวตามจำนวนหน้าในไฟล์"""
        slots = (form.pages_of(file) - 1) // pdfs.PER_STUDENT if file else 0
        blank = dict.fromkeys(form.COLS, "")
        rows = [{**(people[i] if i < len(people) else blank), "pages": pdfs.page_label(i) if i < slots else ""} for i in range(roster.ROWS)]
        return {"values": {"students": rows}, "notes": notes, "error": ""}

    def convert_form(self, values: dict, options: dict, pdf, outdir: Path, log=lambda m: None) -> dict:
        values = values or {}
        errors, warnings = form.check(values)
        if errors:
            return fail(form.error_text(errors), warnings)
        try:
            return (self._split if values.get("mode") == "split" else self._combine)(values, Path(outdir), warnings, log)
        except pdfs.BadPdf as e:
            return fail(str(e), warnings)

    def review_form(self, values: dict) -> dict:
        """อ่านหน้าลงนามที่วางไว้ แล้วเตือนจุดที่ควรเปิดดู (เฉพาะแท็บรวบรวม)"""
        values = values or {}
        return {"warnings": {} if values.get("mode") == "split" else review.review(form.rows_of(values))}

    def form_saved(self, values: dict) -> None:
        """รวบรวมและบันทึกไฟล์แล้ว -> จำรายชื่อของรอบ ไว้ใช้ตอนแบ่งไฟล์ที่ใบนำเป็นภาพสแกน"""
        if values.get("mode") != "split":
            rounds.remember(parse_date(values["date"]).isoformat(), form.rows_of(values))

    def _combine(self, values: dict, outdir: Path, notes: list, log) -> dict:
        rows, stem = form.rows_of(values), form.combine_stem(values)
        office, signers = load_data()
        with tempfile.TemporaryDirectory(prefix="cover_sign_") as t:
            entry = dict(src=Path(stem), outdir=Path(t), stem="cover", kind="ใบนำ", notes=notes,
                         build=lambda logo: layout.build_cover(values["date"], rows, office, signers, logo))
            res = render.render([entry], log=log, fmt="both")[0]
            if not res["pdf"] or not res["docx"]:
                return fail(f"สร้างใบนำไม่สำเร็จ: {res['error'] or 'Microsoft Word ไม่ได้สร้างไฟล์'}", res["notes"])
            merged = pdfs.merge(res["pdf"], [(f"{n}. {r['sid']}", r["file"]["path"]) for n, r in enumerate(rows, 1)],
                                outdir / f"{stem}.pdf")
            docx = render.save_file(res["docx"], outdir / f"{stem}.docx", res["notes"])
        return {"ok": True, "error": "", "notes": res["notes"],
                "outputs": [output("PDF รวม", f"{len(rows)} คน", pdf=merged), output("ใบนำ (Word)", "ใบนำ", docx=docx)]}

    def _split(self, values: dict, outdir: Path, notes: list, log) -> dict:
        rows, path = form.rows_of(values), Path(values["signed"]["path"])
        files = pdfs.split(path, [r["sid"] for r in rows], outdir)
        day = (values["signed"].get("cover") or roster.read_cover(path))["date"]
        if not day:
            r = rounds.find(values.get("round") or "")
            day = r["date"] if r and [p["sid"] for p in r["students"]] == [p["sid"] for p in rows] else ""
        folder = safe_stem(f"หน้าลงนาม {rounds.short_date(day) or path.stem}")
        return {"ok": True, "error": "", "notes": notes,
                "outputs": [output("หน้าลงนาม", r["sid"], pdf=f, subdir=folder) for r, f in zip(rows, files)]}


DOCTYPE = CoverSign()
