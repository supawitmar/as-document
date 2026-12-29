# -*- coding: utf-8 -*-
"""
ประเภทเอกสาร: บฑ.31 / GR.31 — หนังสือเชิญเป็นอาจารย์พิเศษ และหนังสือขออนุมัติต่อผู้บังคับบัญชา (ไทย/อังกฤษ)

    letter.py   แบบจำลองหนังสือ + กฎข้อความ + ชื่อไฟล์
    layout.py   รูปแบบหน้ากระดาษ (Word HTML) ตามไฟล์ตัวอย่าง
    export.py   ทางเข้า 1: ไฟล์ Export (xx).doc จากระบบ
    eform.py    PDF หน้า บฑ.31 (e-Form) — ไม่ใช้สร้างหนังสือแล้ว (inspect ปฏิเสธ ให้ใช้ไฟล์ Export) · ใช้แยกตารางสอนออกจากหน้า บฑ.31
    wordfile.py ทางเข้า 3: ไฟล์ Word (.docx) ที่จัดรูปแบบแล้วนำไปแก้ — แปลงเป็น PDF ตามต้นฉบับ
    data/       courses.json (ชื่อวิชาภาษาอังกฤษ), signers.json (ผู้ลงนาม), translations.json (เฉพาะเครื่อง)
"""
import re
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


# ชื่อไฟล์ผลลัพธ์: "หนังสือเชิญ บฑ.31 TEST 501 <ชื่อ>" / "หนังสือขออนุมัติ GR.31 TEST 501 <ชื่อ>" (letter.output_stem)
PAIR_STEM = re.compile(r"(?:หนังสือเชิญ|หนังสือขออนุมัติ) (บฑ\.31|GR\.31) ([A-Za-z]+ \d+\w*) (\S.*)")

# คำนำหน้าชื่อที่ตัดออกจากชื่อโฟลเดอร์ (ตัดซ้ำจากหน้าชื่อจนไม่เหลือ): ตำแหน่งทางวิชาการ วิชาชีพ ยศ ฐานันดร คำนำหน้าบุคคล
_TH_RANK = r"(?:ว่าที่\s*)?(?:พล|พัน|ร้อย|นาวา|เรือ|สิบ|จ่า|นาวาอากาศ|เรืออากาศ|พันจ่า)(?:ตำรวจ|อากาศ)?(?:เอก|โท|ตรี|จัตวา)(?:หญิง)?"
_EN_ABBR = {"dr", "prof", "assoc", "asst", "pol", "lt", "col", "gen", "maj", "capt", "cdr", "sqn", "ldr", "wg", "gp",
            "flt", "sub", "adm", "sgt", "cpl", "m.l", "m.r", "mr", "mrs", "ms"}
NAME_PREFIX = re.compile(
    r"(?:(?:ผู้ช่วย|รอง)?ศาสตราจารย์(?:\s*(?:พิเศษ|เกียรติคุณ|คลินิก))*|อาจารย์(?:\s*(?:พิเศษ|แพทย์))?"
    r"|นายแพทย์|แพทย์หญิง|ทันตแพทย์(?:หญิง)?|เภสัชกร(?:หญิง)?|นักกายภาพบำบัด|พยาบาล(?:วิชาชีพ)?"
    r"|หม่อมราชวงศ์|หม่อมหลวง|คุณหญิง|ท่านผู้หญิง|นางสาว|นาย|นาง(?=\s)|" + _TH_RANK +
    r"|(?:[ก-๙]{1,4}\.)+(?:หญิง)?"                                   # ดร. นพ. พญ. ทพ. ภก. กภ. พว. ผศ. ม.ล. พ.ต.อ.
    r"|(?:(?:Associate|Assistant|Adjunct|Clinical|Visiting|Special)\s+)*Professor(?:\s+Emeritus)?\b"
    r"|(?:Emeritus\s+Professor|Lecturer|Instructor|Miss|Khunying)\b"
    r"|(?:[A-Za-z]{1,5}\.)+)\s*")                                  # Dr. Pol.Lt.Col. M.L. (ตรวจกับ _EN_ABBR)


def short_name(name: str) -> str:
    """ชื่อ-สกุลไม่มีตำแหน่ง/คำนำหน้า · ตัดแล้วเหลือไม่ถึง 2 คำ (ไม่แน่ใจ) = คงข้อความเดิม"""
    name = re.sub(r"\s+", " ", name or "").strip()
    rest = name
    while True:
        m = NAME_PREFIX.match(rest)
        if not m or not m.group(0).strip():
            break
        tok = m.group(0).strip()
        if re.fullmatch(r"(?:[A-Za-z]{1,5}\.)+", tok) and \
                not all(x.lower() in _EN_ABBR for x in re.findall(r"[A-Za-z]+(?:\.[A-Za-z](?=\.))?", tok)):
            break                                                       # อักษรย่อที่ไม่รู้จัก (อาจเป็นชื่อย่อ) — หยุด
        rest = rest[m.end():]
    return rest if len(rest.split()) >= 2 else name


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
        "schedule": {"title": "เลือกไฟล์ตารางสอน (PDF)", "filters": [("ตารางสอน PDF", "*.pdf"), ("ทุกไฟล์", "*.*")]},
    }
    drop_hint = "รองรับไฟล์ .doc จากระบบ, ไฟล์ Word (.docx) ที่จัดแล้ว และตารางสอน (PDF)"
    ui = {
        "modes": [
            {"id": "export", "label": "ทำทีละฉบับ", "icon": "upload",
             "summary": [{"slot": "invite"}, {"slot": "approve", "off": "ไม่ต้องการ"},
                         {"slot": "schedule", "label": "ตารางสอนแนบ", "off": "ไม่ใช้"}]},
            {"id": "multi", "label": "ทำหลายฉบับ", "icon": "users"},
        ],
        "slots": [
            {"id": "invite", "mode": "export", "num": 1, "title": "หนังสือเชิญ",
             "desc": "ไฟล์ Export หนังสือเชิญเป็นอาจารย์พิเศษ — ภาษาไทยหรืออังกฤษ", "icon": "invite", "color": "blue",
             "accept": EXPORT_EXTS, "pick": "export", "pick_label": "เลือกไฟล์",
             "zone_title": "ลากไฟล์ Export มาวางที่นี่",
             "zone_desc": "ครั้งละ 1 ฉบับ · วางคู่กับหนังสือขออนุมัติได้ ระบบแยกให้ · "
                          "ไฟล์ .doc จากระบบ หรือไฟล์ Word ที่จัดแล้วนำไปแก้ (.docx → PDF)", "max_files": 1},
            {"id": "approve", "mode": "export", "num": 2, "title": "หนังสือขออนุมัติ",
             "desc": "ไฟล์ Export หนังสือขออนุมัติอาจารย์พิเศษ — ภาษาไทยหรืออังกฤษ · หนังสือเชิญภาษาไทยคงประโยค "
                     "“ทั้งนี้ได้แจ้งให้ผู้บังคับบัญชาของท่านทราบแล้ว” (ไม่ติ๊ก = ตัดออก)",
             "icon": "approve", "color": "violet",
             "accept": EXPORT_EXTS, "pick": "export", "pick_label": "เลือกไฟล์",
             "zone_title": "ลากไฟล์หนังสือขออนุมัติมาวางที่นี่",
             "zone_desc": "ไฟล์ .doc จากระบบ หรือไฟล์ Word ที่จัดแล้วนำไปแก้ (.docx → PDF)", "max_files": 1,
             "toggle": {"option": APPROVE_TOGGLE, "label": "ต้องการหนังสือขออนุมัติ"}, "gate": APPROVE_TOGGLE,
             "gate_note": "ไม่ติ๊ก = หนังสือเชิญภาษาไทยตัดประโยคแจ้งผู้บังคับบัญชาออก"},
            # ไม่มี mode = แสดงทุกแท็บ · companion = ไม่แปลงเอง แต่ส่งไปพร้อมหนังสือทุกฉบับ (แปลง/ดูตัวอย่าง)
            {"id": "schedule", "mode": "export", "title": "ตารางสอน (สอนมากกว่า 1 รายการ)",
             "desc": "หัวข้อ/วันที่/เวลา/สถานที่ เป็น “รายละเอียดตามเอกสารแนบ” (See attachment) "
                     "และต่อตารางสอนท้าย PDF ของหนังสือเชิญ (และหนังสือขออนุมัติ)", "icon": "calendar", "color": "amber",
             "accept": [".pdf"], "pick": "schedule", "pick_label": "เลือกไฟล์ PDF", "companion": True, "max_files": 1,
             "zone_title": "ลากไฟล์ตารางสอน (PDF) มาวางที่นี่",
             "zone_desc": "ต่อท้ายเฉพาะเมื่อเลือกรูปแบบ PDF · ไฟล์ Word เป็นหนังสืออย่างเดียว",
             "toggle": {"option": ATTACHMENT, "label": "สอนมากกว่า 1 รายการ"}, "gate": ATTACHMENT,
             "gate_note": "สอนหลายครั้ง: ติ๊กแล้วแนบไฟล์ตารางสอน (PDF)"},
            # แท็บทำหลายฉบับ: ไฟล์ทั้งหมดในช่องเดียว หน้าจอแยกเป็นรายการตาม slot และจับคู่เชิญ-ขออนุมัติตาม "pair" จาก inspect()
            {"id": "multi", "mode": "multi", "title": "หนังสือหลายฉบับ",
             "desc": "ไม่เกิน 5 รายการต่อรอบ แต่ละรายการเลือกตัวเลือกของตัวเอง ได้โฟลเดอร์แยกรายการและไฟล์ ZIP",
             "icon": "users", "color": "blue", "accept": EXPORT_EXTS, "pick": "export", "pick_label": "เลือกไฟล์",
             "zone_title": "ลากไฟล์ Export ทุกฉบับมาวางที่นี่",
             "zone_desc": "วางหนังสือเชิญและหนังสือขออนุมัติพร้อมกันได้ ระบบแยกเป็นรายการและจับคู่ให้ · "
                          "ไฟล์ .doc จากระบบ หรือไฟล์ Word ที่จัดแล้ว (.docx → PDF)",
             "batch": {"main": "invite", "partner": "approve", "main_label": "หนังสือเชิญ", "max": 5, "folder": "บฑ.31",
                       "partner_label": "หนังสือขออนุมัติ", "partner_option": APPROVE_TOGGLE,
                       "partner_check": "ขออนุมัติผู้บังคับบัญชา", "attach_option": ATTACHMENT,
                       "attach_check": "ใช้เอกสารแนบ (ตารางสอน)", "attach_label": "ตารางสอน", "attach_accept": [".pdf"],
                       "attach_pick": "schedule",
                       # ผลของช่องติ๊กขออนุมัติต่อรายการ — เฉพาะหนังสือเชิญภาษาไทย (ไม่ติ๊ก = ตัดประโยคแจ้งผู้บังคับบัญชา)
                       "partner_effect": {"lang": "th", "on": "มีประโยคแจ้งผู้บังคับบัญชา",
                                          "off": "ไม่มีประโยคแจ้งผู้บังคับบัญชา"}}},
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

    @classmethod
    def pair_fields(cls, info: dict) -> dict:
        pair = cls.pair_of(info)
        return {"pair": pair, "folder": cls.folder_of(pair)}

    @classmethod
    def pair_of(cls, info: dict) -> str:
        """คีย์จับคู่ของไฟล์หนังสือ: Export จากชื่อไฟล์ผลลัพธ์ · .docx ที่จัดแล้วจากชื่อไฟล์ (outputs_preview) · ok=False = """""
        stems = info.get("outputs_preview") or [""]
        return cls.pair_key(stems[0]) if info.get("ok") else ""

    @classmethod
    def folder_of(cls, pair: str) -> str:
        """ชื่อโฟลเดอร์สั้นของรายการ (แท็บทำหลายฉบับ): "<รหัส เลข> <ชื่อ-สกุล>" จาก pair · pair ว่าง = "" (hub ใช้ชื่อไฟล์)
        กันชื่อใน ZIP ยาวเกินที่ Explorer อ่านได้"""
        m = re.fullmatch(r"(?:บฑ\.31|GR\.31) ([A-Za-z]+ \d+\w*) (\S.*)", pair or "")
        return f"{m.group(1)} {short_name(m.group(2))}" if m else ""

    @staticmethod
    def pair_key(stem: str) -> str:
        """คีย์จับคู่หนังสือเชิญกับหนังสือขออนุมัติ (แท็บทำหลายฉบับ) จากชื่อไฟล์ผลลัพธ์ (letter.output_stem)
        ตัดคำนำหน้าชนิดหนังสือออก -> แบบฟอร์ม + รหัสวิชา + ชื่ออาจารย์ (ภาษาเดียวกันได้ค่าเท่ากัน)
        ไม่ครบ (ไม่รู้ชนิด / อ่านรหัสวิชาหรือชื่อไม่ได้) = "" — หน้าจอไม่จับคู่ ไม่เดา"""
        m = PAIR_STEM.match(re.sub(r"\s+", " ", stem or "").strip())
        return " ".join(m.groups()) if m else ""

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
                "subtitle": f"ตารางสอน {pages} หน้า", "outputs_preview": []}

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
        if self.is_pdf(path):      # หน้า บฑ.31 (e-Form): ไม่สร้างหนังสือจาก e-Form แล้ว
            return {"ok": False, "slot": "schedule", "kind": "PDF หน้า บฑ.31", "kind_code": "bt31",
                    "reason": "เป็น PDF หน้า บฑ.31 — โปรแกรมไม่สร้างหนังสือจาก e-Form แล้ว ใช้ไฟล์ Export จากระบบแทน"}
        if wordfile.is_word_file(path) and self.word_kind(path) == "export":    # ไฟล์ Export ที่ Save As เป็น .docx
            info = export.inspect(wordfile.as_export(path))
            return {**info, "slot": self.letter_slot(info), **self.pair_fields(info),
                    "subtitle": (("Dear " if info.get("lang") == "en" else "เรียน ") + info["to"]) if info.get("to") else "",
                    "subtitle2": wordfile.EXPORT_NOTE,
                    "outputs_preview": [{"name": n} for n in info.get("outputs_preview", [])]}
        if wordfile.is_word_file(path):
            info = wordfile.inspect(path)
            return {**info, "slot": self.letter_slot(info), **self.pair_fields(info),
                    "subtitle": (("Dear " if info.get("lang") == "en" else "เรียน ") + info["to"]) if info.get("to") else "",
                    "outputs_preview": [{"name": n, "ext": "pdf"} for n in info.get("outputs_preview", [])]}
        info = export.inspect(path)
        to = info.get("to")
        return {**info, "slot": self.letter_slot(info), **self.pair_fields(info),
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
