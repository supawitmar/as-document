# -*- coding: utf-8 -*-
"""
ประเภทเอกสาร: บฑ.31 / GR.31 — หนังสือเชิญเป็นอาจารย์พิเศษ และหนังสือขออนุมัติต่อผู้บังคับบัญชา (ไทย/อังกฤษ)

    letter.py   แบบจำลองหนังสือ + กฎข้อความ + ชื่อไฟล์
    layout.py   รูปแบบหน้ากระดาษ (Word HTML) ตามไฟล์ตัวอย่าง
    export.py   ทางเข้า 1: ไฟล์ Export (xx).doc จากระบบ
    eform.py    ทางเข้า 2: PDF หน้า บฑ.31 (e-Form)
    wordfile.py ทางเข้า 3: ไฟล์ Word (.docx) ที่จัดรูปแบบแล้วนำไปแก้ — แปลงเป็น PDF ตามต้นฉบับ
    data/       courses.json (ชื่อวิชาภาษาอังกฤษ), signers.json (ผู้ลงนาม), translations.json (เฉพาะเครื่อง)
"""
import zipfile
from pathlib import Path

from core.doctype import FIX_NOTE, DocType

from . import eform, export, wordfile
from .letter import load_courses, save_courses, learn_course, short_label, signer_name, th_signers

EXPORT_EXTS = [".doc", ".htm", ".html", *wordfile.EXTS]
APPROVE_TOGGLE = "want_approve"
ATTACHMENT = "see_attachment"     # สอนมากกว่า 1 รายการ -> รายละเอียดตามเอกสารแนบ
SIGNER = "signer_th"              # ผู้ลงนามหนังสือไทยและอังกฤษ ("" หรือ id ที่ไม่รู้จัก = ค่าเริ่มต้นใน signers.json)
                                  # ชื่อคีย์คงเดิม เพื่อให้ค่าที่เครื่องจำไว้ไม่หาย


class Bt31(DocType):
    id = "bt31"
    name = "บฑ.31 อาจารย์พิเศษ"
    description = "หนังสือเชิญ / หนังสือขออนุมัติอาจารย์พิเศษ (ไทย · English) → ไฟล์ Word หรือ PDF รูปแบบมาตรฐาน"
    icon = "invite"
    color = "blue"
    order = 10
    options = {APPROVE_TOGGLE: False, ATTACHMENT: False, SIGNER: "", "mode": "export"}
    pickers = {
        "export": {"title": "เลือกไฟล์ Export หรือไฟล์ Word ที่จัดแล้ว",
                   "filters": [("ไฟล์ Export / Word", "*.doc *.htm *.html *.docx"), ("ทุกไฟล์", "*.*")]},
        "pdf": {"title": "เลือกไฟล์ PDF หน้า บฑ.31", "filters": [("PDF หน้า บฑ.31", "*.pdf"), ("ทุกไฟล์", "*.*")]},
        "schedule": {"title": "เลือกไฟล์ตารางสอน (PDF)", "filters": [("ตารางสอน PDF", "*.pdf"), ("ทุกไฟล์", "*.*")]},
    }
    drop_hint = "รองรับไฟล์ .doc จากระบบ, ไฟล์ Word (.docx) ที่จัดแล้ว หรือ PDF หน้า บฑ.31"
    ui = {
        "modes": [
            {"id": "export", "label": "ไฟล์ Export จากระบบ (.doc)", "icon": "upload",
             "summary": [{"slot": "invite"}, {"slot": "approve", "off": "ไม่ต้องการ"},
                         {"slot": "schedule", "label": "ตารางสอนแนบ", "off": "ไม่ใช้"}]},
            {"id": "eform", "label": "สร้างจาก PDF ระบบ บฑ.31 (e-Form)", "icon": "form", "color": "teal",
             "summary": [{"slot": "eform", "label": "PDF บฑ.31"},
                         {"option": APPROVE_TOGGLE, "label": "หนังสือขออนุมัติ", "icon": "approve", "color": "violet",
                          "on": "สร้างด้วย", "off": "ไม่สร้าง"},
                         {"slot": "schedule", "label": "ตารางสอนแนบ", "off": "ไม่ใช้"}]},
        ],
        "slots": [
            {"id": "eform", "mode": "eform", "title": "PDF หน้า บฑ.31 คำร้องขอเชิญอาจารย์พิเศษ",
             "desc": "ระบบอ่านข้อมูลจากแบบฟอร์ม แล้วสร้างหนังสือเชิญให้ทันที", "icon": "form", "color": "teal",
             "accept": [".pdf"], "pick": "pdf", "pick_label": "เลือกไฟล์ PDF",
             "zone_title": "ลากไฟล์ PDF บฑ.31 มาวางที่นี่", "zone_desc": "ได้หนังสือเชิญ และหนังสือขออนุมัติ (ถ้าติ๊ก)",
             "toggle": {"option": APPROVE_TOGGLE, "label": "สร้างหนังสือขออนุมัติด้วย"},
             "steps": ["เปิดหน้า บฑ.31 ในระบบ", "กด Ctrl+P แล้วบันทึกเป็น PDF", "ลากไฟล์ PDF มาวางด้านล่าง"]},
            {"id": "invite", "mode": "export", "num": 1, "title": "หนังสือเชิญ",
             "desc": "ไฟล์ Export หนังสือเชิญเป็นอาจารย์พิเศษ — ภาษาไทยหรืออังกฤษ", "icon": "invite", "color": "blue",
             "accept": EXPORT_EXTS, "pick": "export", "pick_label": "เลือกไฟล์",
             "zone_title": "ลากไฟล์ Export มาวางที่นี่",
             "zone_desc": "วางหนังสือเชิญและหนังสือขออนุมัติพร้อมกันได้ ระบบแยกให้ · "
                          "ไฟล์ .doc จากระบบ หรือไฟล์ Word ที่จัดแล้วนำไปแก้ (.docx → PDF)"},
            {"id": "approve", "mode": "export", "num": 2, "title": "หนังสือขออนุมัติ",
             "desc": "ไฟล์ Export หนังสือขออนุมัติอาจารย์พิเศษ — ภาษาไทยหรืออังกฤษ · หนังสือเชิญภาษาไทยคงประโยค "
                     "“ทั้งนี้ได้แจ้งให้ผู้บังคับบัญชาของท่านทราบแล้ว” (ไม่ติ๊ก = ตัดออก)",
             "icon": "approve", "color": "violet",
             "accept": EXPORT_EXTS, "pick": "export", "pick_label": "เลือกไฟล์",
             "zone_title": "ลากไฟล์หนังสือขออนุมัติมาวางที่นี่",
             "zone_desc": "ไฟล์ .doc จากระบบ หรือไฟล์ Word ที่จัดแล้วนำไปแก้ (.docx → PDF)",
             "toggle": {"option": APPROVE_TOGGLE, "label": "ต้องการหนังสือขออนุมัติ"}, "gate": APPROVE_TOGGLE,
             "gate_note": "ไม่ติ๊ก = หนังสือเชิญภาษาไทยตัดประโยคแจ้งผู้บังคับบัญชาออก"},
            # ไม่มี mode = แสดงทุกแท็บ · companion = ไม่แปลงเอง แต่ส่งไปพร้อมหนังสือทุกฉบับ (แปลง/ดูตัวอย่าง)
            {"id": "schedule", "title": "ตารางสอน (สอนมากกว่า 1 รายการ)",
             "desc": "หัวข้อ/วันที่/เวลา/สถานที่ เป็น “รายละเอียดตามเอกสารแนบ” (See attachment) "
                     "และต่อตารางสอนท้าย PDF ทุกฉบับ", "icon": "calendar", "color": "amber",
             "accept": [".pdf"], "pick": "schedule", "pick_label": "เลือกไฟล์ PDF", "companion": True,
             "zone_title": "ลากไฟล์ตารางสอน (PDF) มาวางที่นี่",
             "zone_desc": "ต่อท้ายเฉพาะเมื่อเลือกรูปแบบ PDF · ไฟล์ Word เป็นหนังสืออย่างเดียว",
             "toggle": {"option": ATTACHMENT, "label": "สอนมากกว่า 1 รายการ"}, "gate": ATTACHMENT,
             "gate_note": "สอนหลายครั้ง: ติ๊กแล้วแนบไฟล์ตารางสอน (PDF)"},
        ],
    }

    def manifest(self) -> dict:
        """รายชื่อผู้ลงนามอ่านจาก signers.json ทุกครั้ง (แก้ไฟล์แล้วเห็นทันที) — ไม่แตะ self.ui ที่ใช้ร่วมกัน"""
        m = super().manifest()
        m["selects"] = [{"option": SIGNER, "label": "ผู้ลงนาม (หนังสือไทยและอังกฤษ)",
                         "choices": [{"value": c["id"], "label": signer_name(c["lines"]) or c["lines"][0],
                                      "desc": " ".join(c["lines"][1:])} for c in th_signers()]}]
        return m

    @staticmethod
    def letter_slot(info: dict) -> str:
        """ช่องของไฟล์หนังสือตามชนิดที่อ่านได้ · ไม่รู้ชนิด (generic) = "" (หน้าจอให้ไฟล์อยู่ช่องที่ผู้ใช้วาง ไม่ย้ายให้)
        ไฟล์ที่ ok=False คงช่องหนังสือเชิญเหมือนเดิม (หน้าจอไม่ย้ายไฟล์ที่ถูกปฏิเสธอยู่แล้ว)"""
        kind = info.get("kind_code")
        if kind in ("approve", "invite"):
            return kind
        return "" if info.get("ok") else "invite"

    @staticmethod
    def is_pdf(path: Path) -> bool:
        return Path(path).suffix.lower() == ".pdf"

    @staticmethod
    def schedule_info(path: Path) -> dict:
        try:
            import pymupdf
            with pymupdf.open(str(path)) as doc:
                pages = doc.page_count
        except Exception as e:
            return {"ok": False, "slot": "schedule", "kind": "ตารางสอน", "reason": f"เปิดไฟล์ PDF ไม่ได้: {e}"}
        return {"ok": True, "slot": "schedule", "kind": "ตารางสอน", "kind_code": "schedule",
                "subtitle": f"ตารางสอน {pages} หน้า — ต่อท้ายหนังสือทุกฉบับในรอบนี้", "outputs_preview": []}

    @staticmethod
    def word_kind(path: Path) -> str:
        try:
            return wordfile.classify(path)
        except (OSError, KeyError, ValueError, zipfile.BadZipFile):
            return "other"           # เปิดไม่ได้ — ให้ wordfile.inspect แจ้งเหตุผล

    def is_schedule(self, path: Path) -> bool:
        return self.is_pdf(path) and not eform.is_form(path)

    def inspect(self, path: Path) -> dict:
        if self.is_schedule(path):
            return self.schedule_info(path)
        if self.is_pdf(path):
            info = eform.inspect(path)
            out = {**info, "slot": "eform",
                   "subtitle": " · ".join(x for x in (info.get("to"), info.get("summary")) if x),
                   "subtitle2": ("ต้องขออนุมัติจาก " + info["approver"] if info.get("approver")
                                 else "ไม่ต้องขออนุมัติผู้บังคับบัญชา") if info["ok"] else "",
                   "outputs_preview": [{"name": n, **({"requires": APPROVE_TOGGLE} if n.startswith("หนังสือขออนุมัติ") else {})}
                                       for n in info.get("outputs_preview", [])]}
            if info.get("en_fields"):
                out["fields_title"] = "ข้อมูลภาษาอังกฤษสำหรับหนังสือ — ตรวจ/กรอกช่องที่มี * (โปรแกรมจำไว้ใช้ครั้งต่อไป)"
                out["fields_status"] = "กรอกข้อมูล EN"
                out["fields"] = [{"key": f["key"], "label": f["label"], "hint": f["th"], "value": f["value"],
                                  "check": "english", "placeholder": "กรอกเป็นภาษาอังกฤษ",
                                  **({"requires": APPROVE_TOGGLE} if f["key"] == "approver" else {})}
                                 for f in info["en_fields"]]
            return out
        if wordfile.is_word_file(path) and self.word_kind(path) == "export":    # ไฟล์ Export ที่ Save As เป็น .docx
            info = export.inspect(wordfile.as_export(path))
            return {**info, "slot": self.letter_slot(info),
                    "subtitle": (("Dear " if info.get("lang") == "en" else "เรียน ") + info["to"]) if info.get("to") else "",
                    "subtitle2": wordfile.EXPORT_NOTE,
                    "outputs_preview": [{"name": n} for n in info.get("outputs_preview", [])]}
        if wordfile.is_word_file(path):
            info = wordfile.inspect(path)
            return {**info, "slot": self.letter_slot(info),
                    "subtitle": (("Dear " if info.get("lang") == "en" else "เรียน ") + info["to"]) if info.get("to") else "",
                    "outputs_preview": [{"name": n, "ext": "pdf"} for n in info.get("outputs_preview", [])]}
        info = export.inspect(path)
        to = info.get("to")
        return {**info, "slot": self.letter_slot(info),
                "subtitle": (("Dear " if info.get("lang") == "en" else "เรียน ") + to) if to else "",
                "outputs_preview": [{"name": n} for n in info.get("outputs_preview", [])]}

    def convert(self, jobs: list, options: dict, pdf: bool, extra: dict, log=lambda m: None) -> dict:
        want = bool(options.get(APPROVE_TOGGLE))
        signer = str(options.get(SIGNER) or "")
        attach = bool(options.get(ATTACHMENT))
        schedule = [j for j in jobs if self.is_schedule(j.path)] if attach else []
        files = [j.path for j in schedule]
        jobs = [j for j in jobs if not self.is_schedule(j.path)]
        no_file = [FIX_NOTE + "ยังไม่ได้แนบไฟล์ตารางสอน — หนังสือระบุ “รายละเอียดตามเอกสารแนบ” แต่ไม่มีเอกสารแนบ"] \
            if attach and not files else []
        # เลือก PDF = ได้ไฟล์ PDF อย่างเดียว / Word = .docx อย่างเดียว / "both" = Word + PDF (และตอนดูตัวอย่าง)
        fmt = "both" if pdf == "both" else "pdf" if pdf else "docx"
        out = {}
        # PDF หน้า บฑ.31: สร้างหนังสือจากข้อมูลในแบบฟอร์ม
        for j in (j for j in jobs if self.is_pdf(j.path)):
            r = eform.convert(j.path, outdir=j.outdir, want_approve=want, en=extra.get(j.id), log=log, fmt=fmt,
                              attachment=attach, attach_files=files, signer=signer)
            out[j.id] = {"ok": r["ok"], "error": r["error"], "notes": r["notes"] + no_file,
                         "outputs": [{"kind": o["kind"], "label": short_label(o["kind"]), "docx": o["docx"],
                                      "pdf": o["pdf"], "doc": o["doc"]} for o in r["outputs"]]}

        # ไฟล์ Word: ไฟล์ Export ที่ Save As เป็น .docx → จัดรูปแบบเหมือนไฟล์ Export / แบบอื่น → PDF ตามต้นฉบับ (ได้ PDF เสมอ)
        sources = {j.id: Path(j.path) for j in jobs if not self.is_pdf(j.path)}
        for j in jobs:
            if wordfile.is_word_file(j.path) and self.word_kind(j.path) == "export":
                sources[j.id] = wordfile.as_export(j.path)
        for j in (j for j in jobs if wordfile.is_word_file(j.path) and sources[j.id].suffix.lower() != ".doc"):
            r = wordfile.convert(j.path, outdir=j.outdir, attach_files=files, log=log)
            out[j.id] = {"ok": bool(r["pdf"]), "error": r["error"], "notes": r["notes"] + (no_file if r["pdf"] else []),
                         "outputs": [{"kind": r["kind"], "label": "", "docx": None, "pdf": r["pdf"], "doc": None}]
                         if r["pdf"] else []}

        exports = [j for j in jobs if not self.is_pdf(j.path) and not wordfile.is_word_file(sources[j.id])]
        # เรียนรู้ชื่อวิชาภาษาอังกฤษจากทุกไฟล์ก่อน เผื่อแยกแปลงหลายกลุ่ม (ปลายทางต่างกัน)
        courses = load_courses()
        for j in exports:
            try:
                learn_course(export.parse(export.read_source(sources[j.id])), courses)
            except OSError:
                pass
        save_courses(courses)
        groups = {}
        for j in exports:
            groups.setdefault(j.outdir, []).append(j)
        for dest, group in groups.items():
            by_path = {sources[j.id].resolve(): j.id for j in group}
            # ไม่ติ๊ก "ต้องการหนังสือขออนุมัติ" = ไม่ต้องขออนุมัติผู้บังคับบัญชา -> ตัดประโยคแจ้งผู้บังคับบัญชาในหนังสือเชิญ
            for r in export.convert(list(by_path), outdir=dest, log=log, inform_supervisor=want, fmt=fmt,
                                     attachment=attach, attach_files=files, signer=signer):
                jid = by_path.get(Path(r["src"]).resolve())
                done = bool(r["docx"] or r["pdf"])
                if jid:
                    out[jid] = {"ok": done, "error": r["error"], "notes": r["notes"] + (no_file if done else []),
                                "outputs": [{"kind": r["kind"], "label": "", "docx": r["docx"], "pdf": r["pdf"],
                                             "doc": r["doc"]}] if done else []}
        letters = sum(len(r["outputs"]) for r in out.values())
        for j in schedule:
            out[j.id] = {"ok": True, "error": "", "notes": [f"แนบท้ายหนังสือ {letters} ฉบับ"], "outputs": []}
        return out


DOCTYPE = Bt31()
