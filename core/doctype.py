# -*- coding: utf-8 -*-
"""
DocType — สัญญาระหว่าง hub (app.py + web/index.html) กับประเภทเอกสารแต่ละตัวใน doctypes/

hub ไม่รู้จักรายละเอียดของเอกสารใดเลย: มันแสดงหน้าจอตาม manifest() อ่านไฟล์ด้วย inspect()
และสั่งสร้างไฟล์ด้วย convert() — การเพิ่มประเภทเอกสารใหม่จึงไม่ต้องแก้ hub (ดู doctypes/README.md)

หน้าจอของประเภทเอกสาร (ui):
    modes  แท็บวิธีนำเข้า เช่น "ไฟล์ Export" / "PDF e-Form" — แต่ละแท็บมีช่องวางไฟล์ (slots) และแถวสรุป (summary)
    checks ตัวเลือกติ๊กในแผง "ตัวเลือก" ด้านขวา [{'option', 'label', 'desc'}] (ค่าเก็บใน options)
    selects รายการให้เลือก 1 อย่างในแผง "ตัวเลือก" (เช่น ผู้ลงนาม) [{'option', 'label', 'desc', 'choices': [{'value','label','desc'}]}]
           ตัวแรก = ค่าเริ่มต้น; hub เก็บ "" เมื่อเลือกตัวแรก และจำค่าที่เลือกไว้ข้ามการเปิดโปรแกรม (ช่องติ๊กไม่จำ)
           ประเภทเอกสารต้องถือว่า "" หรือค่าที่ไม่มีในรายการ = ค่าเริ่มต้น · ถ้ารายการมาจากไฟล์ข้อมูล ให้เขียนทับ manifest()
    slots  ช่องวางไฟล์: นามสกุลที่รับ (accept), สี, ไอคอน, ตัวเลือกติ๊กที่หัวช่อง (toggle), companion (ไฟล์ประกอบ
           เช่นเอกสารแนบ: ไม่ได้ผลลัพธ์ของตัวเอง แต่ส่งไปใน jobs ทุกครั้งที่แปลง/ดูตัวอย่าง),
           max_mb (ขนาดไฟล์สูงสุดของช่องนี้ — ไม่ระบุ = ใช้ max_mb ของประเภทเอกสาร),
           max_files: 1 (ช่องนี้รับไฟล์เดียว — วางไฟล์ใหม่ = แทนไฟล์เดิม ถ้าไฟล์เดิมสร้างเสร็จแล้ว = เริ่มชุดใหม่ทั้งแท็บ),
           ตัวเลือกที่ต้องเปิดก่อนจึงใช้ช่องได้ (gate — ยังไม่เปิดจะยุบเหลือชื่อกับ gate_note สั้น ๆ 1 บรรทัด)
           ไฟล์ที่วางเข้าช่องตาม slot ที่ inspect บอก ไม่ว่าจะวางตรงไหน และเปิด gate ของช่องนั้นให้
           batch: ช่องที่แต่ละรายการมีตัวเลือกของตัวเอง — {'main','partner': slot ของหนังสือหลัก/หนังสือคู่ (จับคู่เมื่อ inspect คืน 'pair'
           ตรงกัน), 'main_label','partner_label', 'partner_option','partner_check': ตัวเลือก+ข้อความช่องติ๊กของหนังสือคู่,
           'partner_effect': {'lang','on','off'}, 'attach_option','attach_check','attach_label','attach_accept','attach_pick': ไฟล์แนบของรายการ}
           กดครั้งเดียว hub เรียก convert() กลุ่มละครั้งตามตัวเลือกที่เหมือนกัน
           'max': จำนวนรายการสูงสุดต่อรอบ · 'folder': คำนำหน้าชื่อโฟลเดอร์และ ZIP ของรอบ — ผลลัพธ์แยกโฟลเดอร์ละรายการ
           ชื่อโฟลเดอร์จาก inspect คืน 'folder' (สั้น ๆ) หรือ 'pair' (core/bundle.py)
    ไอคอนที่ใช้ได้: ดูชุด P ใน web/index.html · สีที่ใช้ได้: blue violet teal amber rose green

ผล inspect(path) ต่อไฟล์ (แสดงเป็นแถวในหน้าจอก่อนแปลง):
    ok, reason            อ่านได้/เหตุผลที่ใช้ไม่ได้
    slot                  ช่องที่ไฟล์นี้ควรอยู่ (ถ้าผู้ใช้วางผิดช่อง หน้าจอเสนอให้ย้าย)
    kind                  ชื่อเรียกเอกสาร
    subtitle, subtitle2   บรรทัดรายละเอียดใต้ชื่อไฟล์
    lang, lang_label, lang_source   ป้ายภาษา ('th' แดง / 'en' น้ำเงิน)
    outputs_preview       [{'name': ชื่อไฟล์ที่จะได้, 'requires': ชื่อตัวเลือกที่ต้องเปิด (ไม่บังคับ),
                            'ext': นามสกุลที่ได้เสมอไม่ขึ้นกับรูปแบบที่เลือก เช่น "pdf" (ไม่บังคับ)}]
    fields, fields_title, fields_status
                          ช่องให้ผู้ใช้กรอกก่อนแปลง [{'key','label','hint','value','check','placeholder','requires'}]
                          check: 'english' = ต้องเป็นภาษาอังกฤษ / 'required' = ห้ามว่าง

ผล convert(jobs, ...) -> {job.id: {'ok', 'error', 'notes', 'outputs': [{'kind','label','docx','pdf','doc'}]}}
    pdf=True  ผู้ใช้เลือกรูปแบบไฟล์ "PDF" -> ส่งออก .pdf อย่างเดียว; False = Word (.docx) อย่างเดียว
    pdf="both" ผู้ใช้เลือก "Word + PDF" และตอนดูตัวอย่าง (สร้างทั้งสองแบบในรอบเดียว — hub เก็บไว้แล้วคัดลอกออกตอนบันทึก)
              (ส่งต่อให้ core.render.render(..., fmt=...) ตามค่านี้)

preview(job, ...) -> ผลแบบเดียวกับ convert ของ job นั้น โดยต้องมีไฟล์ 'pdf' ให้หน้าจอแสดง
    ค่าเริ่มต้น: convert แบบ pdf="both" ลงโฟลเดอร์ชั่วคราวที่ hub เตรียมให้ (job.outdir)

ทางเข้าแบบ "ฟอร์มกรอกข้อมูล" (ไม่มีไฟล์ต้นฉบับ — เช่น ext_ebook): ใส่ ui["form"] แทน/คู่กับ slots
    ui["form"] = {
        'title', 'desc', 'submit_label' (ข้อความปุ่มสร้าง), 'clear_label',
        'prefill': {'label', 'accept': [".pdf"], 'hint'}      (ไม่บังคับ — วางไฟล์เพื่อเติมช่องให้อัตโนมัติ)
        'sections': [{'title', 'desc', 'fields': [{
            'key', 'label', 'type': text|textarea|date|select, 'required', 'options': [...] (select),
            'allow_other' (select: มีช่อง "อื่น ๆ" ให้พิมพ์เอง), 'pattern' + 'pattern_msg' (regex ฝั่งหน้าจอ),
            'default': ค่าเริ่มต้น หรือ "today" (วันที่วันนี้), 'remember' (จำค่าล่าสุดต่อเครื่อง — settings.json),
            'width': full|half|third, 'hint', 'placeholder', 'rows' (textarea),
            'show_if': {key: ค่า | [ค่า]} (แสดงเมื่อทุกช่องที่ระบุมีค่าตรง — ช่องที่ซ่อนอยู่ hub ไม่ตรวจและส่งเป็น ""),
            'style': "cards" + 'option_desc': {ตัวเลือก: คำอธิบาย} (select: เป็นปุ่มใหญ่ให้กดเลือก — ใช้เมื่อมี 2-3 ตัวเลือก)}]}]}
        section ใส่เพิ่มได้:
            'prefill': True (ช่องวางไฟล์ prefill อยู่ในหมวดนี้ — ยังไม่วางไฟล์และยังไม่กด "กรอกเอง" จะเห็นแค่ช่องวางไฟล์),
            'summary': [[key, ...], ...] (กรอกครบแล้วยุบเหลือค่าของช่องเหล่านี้ทีละบรรทัด มีปุ่มแก้ไข)
        แผงด้านขวาบอกทีละหมวด (title) ว่าครบหรือขาดกี่ช่อง · hint ลอยขึ้นเฉพาะช่องที่กำลังกรอก
    ค่าวันที่ที่ hub ส่งให้เป็น ISO "YYYY-MM-DD" หรือ "" เสมอ (ผู้ใช้พิมพ์ 8/12/69 หรือ 8 ธ.ค. 2569 ได้ หน้าจอแปลงให้)
    check_form(values)   -> {'ok', 'errors': {key: ข้อความ}, 'warnings': [...], 'outputs_preview': [{'name'}]}
                            hub เรียกระหว่างผู้ใช้กรอก (หน่วงสั้น ๆ) — ต้องเร็ว ไม่เปิด Word
    convert_form(values, options, pdf, outdir, log) -> ผลแบบ 1 รายการของ convert ({'ok','error','notes','outputs'})
    preview_form(values, options, outdir, log)      -> เหมือน convert_form แบบ pdf="both" (ค่าเริ่มต้น)
    prefill_form(path)   -> {'values': {key: ค่า}, 'notes': [...], 'error': ""} — เติมเฉพาะช่องที่อ่านได้

หลายฟอร์มในการ์ดเดียว (แท็บ) + ตาราง + ไฟล์ประกอบ (เช่น cover_sign: รวบรวมไฟล์ / แบ่งไฟล์):
    ui["modes"] = แท็บ, ui["forms"] = {mode id: ฟอร์มแบบเดียวกับ ui["form"]} — ใช้แทน ui["form"]
        hub ใส่ values["mode"] = แท็บที่เปิดให้เองทุกครั้งที่เรียก check_form / convert_form / preview_form / fill_form
        ฟอร์มใส่เพิ่มได้: 'busy_hint' (ข้อความระหว่างทำงาน — ค่าเริ่มต้นพูดถึง Word),
        'idle_hint' (ข้อความใต้ปุ่มหลักก่อนเริ่ม), 
        'fixed_output' (ข้อความบอกชนิดไฟล์ที่ได้เสมอ — ซ่อนตัวเลือก Word/PDF; outputs ต้องใส่ 'fixed': True)
    ช่อง type "table":
        {'key', 'label', 'type': "table", 'rows': จำนวนแถวสูงสุด, 'columns': [{'key', 'label', 'width': "1fr", 'placeholder',
         'readonly'}], 'files': {'label', 'accept': [".pdf"], 'hint'} (ไม่บังคับ — แต่ละแถวมีไฟล์ 1 ไฟล์
         วางหลายไฟล์พร้อมกันได้ เข้าแถวตามเลขต้นชื่อไฟล์ 1.pdf … 15.pdf), 'paste': {'label', 'hint'} (ไม่บังคับ — ปุ่มวางรายชื่อจากคลิปบอร์ด)}
        ค่า = list ของแถว ครบทุกแถวเสมอ (แถวว่างก็ส่ง): {คอลัมน์: ข้อความ, 'file': None | ข้อมูลไฟล์}
        วางข้อความหลายช่อง/หลายบรรทัด (จาก Excel, Word) -> parse_paste(key, text) -> {'rows': [{คอลัมน์: ข้อความ}], 'notes': []}
    ช่อง type "file": {'key', 'label', 'type': "file", 'accept', 'hint', 'zone_title', 'zone_hint'} ค่า = None | ข้อมูลไฟล์
    ช่องใดก็ได้ที่ใส่ 'needs': key = ซ่อนไว้จนกว่าช่องนั้นมีค่า (เช่น รายชื่อขึ้นหลังวางไฟล์) — ต่างจาก show_if ตรงที่ค่ายังส่งและตรวจตามปกติ
    ข้อมูลไฟล์ที่ประเภทเอกสารได้รับ = {'id', 'name', 'path': Path, **ผลของ inspect(path) ตอนรับไฟล์ เช่น 'pages'}
        inspect() คืน ok=False + reason = hub ไม่รับไฟล์และแจ้งเหตุผล · ขนาดสูงสุดใช้ max_mb ของประเภทเอกสาร
    ช่องใดก็ได้ที่ใส่ 'fills': True (file / select): เลือกแล้ว hub เรียก fill_form(key, values)
        -> {'values': {key: ค่า}, 'notes': [], 'error': ""} แล้วเติมลงฟอร์ม (ค่าของ table = list ของแถว ไม่ต้องครบทุกแถว)
        notes ที่ต้องให้ผู้ใช้ทำต่อ (เช่น อ่านใบนำสแกนไม่ได้) ขึ้นต้นด้วย FIX_NOTE
    check_form: ข้อผิดพลาดของตาราง ใช้ key "<ช่อง>" (ทั้งตาราง) หรือ "<ช่อง>.<แถวเริ่มที่ 0>.<คอลัมน์ หรือ file>"
    ฟอร์มที่ใส่ 'review': True: hub เรียก review_form(values) เบื้องหลังหลังวางไฟล์/แก้แถว (ช้าได้หลายวินาที เช่น อ่านหน้าสแกนด้วย core/ocr.py)
        -> {'warnings': {"<ช่อง>.<แถว>": [ข้อความ, ...]}} แสดงเป็นสีเหลืองใต้แถวและในหน้าต่างดูไฟล์ — เตือนอย่างเดียว ไม่ขวางการสร้าง
    outputs ใส่เพิ่มได้: 'fixed': True (ได้ไฟล์ตามที่สร้าง ไม่ขึ้นกับตัวเลือก Word/PDF — ใส่เฉพาะ docx, เฉพาะ pdf หรือทั้งคู่),
        'subdir': ชื่อโฟลเดอร์ย่อยในปลายทาง (ใช้เมื่อได้หลายไฟล์)
    hub อ่าน manifest() ใหม่หลังสร้างเอกสารสำเร็จ — ตัวเลือกของ select ที่มาจากข้อมูลที่จำไว้จึงเป็นปัจจุบัน
"""
import sys
from dataclasses import dataclass, field
from pathlib import Path


# หมายเหตุ (notes) ที่ขึ้นต้นด้วยคำนี้ = ต้องแก้ก่อนส่งหนังสือ — หน้าจอแสดงเด่นและนับให้ · ไม่มีคำนี้ = แจ้งให้ทราบ/ควรตรวจ
FIX_NOTE = "ต้องแก้: "


@dataclass
class Job:
    id: str           # รหัสรายการในหน้าจอ
    path: Path        # ไฟล์ต้นฉบับ
    outdir: Path      # โฟลเดอร์พัก — hub ย้ายไฟล์ไปปลายทางตามตัวเลือก "บันทึกไฟล์ที่" ให้เอง (core/outputs.py)


def field_shown(field: dict, values: dict) -> bool:
    """ช่องฟอร์มแสดงอยู่ไหม ตาม show_if {key: ค่า | [ค่า]} (ทุกช่องที่ระบุต้องตรง) — ตรงกับ fieldShown ใน web/index.html"""
    cond = field.get("show_if") or {}
    return all(str(values.get(k) or "") in [str(x) for x in (w if isinstance(w, (list, tuple)) else [w])]
               for k, w in cond.items())


class DocType:
    id = ""                  # ชื่อโฟลเดอร์/รหัส (ตัวอักษรอังกฤษ) เช่น "bt31"
    name = ""                # ชื่อที่แสดง เช่น "บฑ.31 อาจารย์พิเศษ"
    description = ""         # คำอธิบายสั้นใต้ชื่อ
    icon = "file"
    color = "blue"
    order = 100              # ลำดับในหน้าเลือกประเภทเอกสาร (น้อยมาก่อน)
    options = {}             # ตัวเลือกของประเภทนี้และค่าเริ่มต้น (hub จำค่าที่ผู้ใช้เลือกไว้ใน settings.json)
    pickers = {}             # หน้าต่างเลือกไฟล์: {pick: {'title': ..., 'filters': [(ชื่อ, "*.doc *.htm"), ...]}}
    downloads = None         # ปุ่ม "ไฟล์ใหม่ใน Downloads": {'glob': "Export*.doc", 'label': ..., 'title': ...}
    drop_hint = ""           # ข้อความเมื่อวางไฟล์ที่ไม่รองรับ
    max_mb = 10              # ขนาดไฟล์สูงสุดที่รับ (MB) ทุกช่อง — ช่องใดต้องการต่างไปให้ใส่ max_mb ในช่องนั้น (ระบบรับได้ถึง ~570 MB)
    ui = {"modes": [], "slots": []}

    # ---------- hub เรียกใช้ ----------
    def accept_exts(self) -> set:
        return {e.lower() for s in self.ui.get("slots", []) for e in s.get("accept", [])}

    def accepts(self, path: Path) -> bool:
        return Path(path).suffix.lower() in self.accept_exts()

    def collect_dir(self, folder: Path) -> list:
        """ไฟล์ในโฟลเดอร์ที่ลากมาวาง/ส่งทางบรรทัดคำสั่ง"""
        pattern = (self.downloads or {}).get("glob")
        if pattern:
            return sorted(Path(folder).glob(pattern))
        return sorted(p for p in Path(folder).iterdir() if p.is_file() and self.accepts(p))

    def manifest(self) -> dict:
        return {"id": self.id, "name": self.name, "description": self.description, "icon": self.icon,
                "color": self.color, "options": dict(self.options), "downloads": self.downloads,
                "drop_hint": self.drop_hint, "max_mb": self.max_mb, "accept": sorted(self.accept_exts()), "pickers": sorted(self.pickers),
                "modes": [], "slots": [], **self.ui, "guide": self.guide_file() is not None}

    def guide_file(self):
        """คู่มือการทำเอกสารประเภทนี้ (guide.pdf ในโฟลเดอร์ของประเภทเอกสาร) — มีไฟล์ = หน้าจอแสดงเมนู "คู่มือการทำ …" · ไม่มี = None"""
        f = Path(sys.modules[type(self).__module__].__file__).resolve().parent / "guide.pdf"
        return f if f.exists() else None

    # ---------- ประเภทเอกสารต้องเขียน ----------
    def inspect(self, path: Path) -> dict:
        raise NotImplementedError

    def convert(self, jobs: list, options: dict, pdf: bool, extra: dict, log=print) -> dict:
        """jobs: [Job], options: ค่าตัวเลือกของประเภทนี้, extra: {job.id: {field key: ค่าที่ผู้ใช้กรอก}}
        pdf: True = ส่งออกเป็น PDF อย่างเดียว / False = Word (.docx) อย่างเดียว"""
        raise NotImplementedError

    # ---------- ทางเข้าแบบฟอร์ม (เฉพาะประเภทที่มี ui["form"]) ----------
    def check_form(self, values: dict) -> dict:
        """ค่าเริ่มต้น: ตรวจช่องบังคับว่าง (ข้ามช่องที่ show_if ซ่อนอยู่) — ประเภทเอกสารเขียนทับเพื่อตรวจละเอียดและบอกชื่อไฟล์ที่จะได้"""
        form = self.ui.get("form") or {}
        errors = {f["key"]: "กรุณากรอก" for sec in form.get("sections", []) for f in sec.get("fields", [])
                  if f.get("required") and field_shown(f, values) and not str(values.get(f["key"], "")).strip()}
        return {"ok": not errors, "errors": errors, "warnings": [], "outputs_preview": []}

    def convert_form(self, values: dict, options: dict, pdf, outdir: Path, log=print) -> dict:
        raise NotImplementedError

    def preview_form(self, values: dict, options: dict, outdir: Path, log=print) -> dict:
        return self.convert_form(values, options, "both", outdir, log=log)

    def form_saved(self, values: dict) -> None:
        """hub เรียกหลังบันทึกไฟล์จากฟอร์มสำเร็จทุกครั้ง (รวมเมื่อใช้ไฟล์จากตอนดูตัวอย่างโดยไม่เรียก convert_form)
        — ที่เดียวสำหรับจำข้อมูลของรอบนี้ อย่าจำใน convert_form / preview_form"""

    def fill_form(self, key: str, values: dict) -> dict:
        """ช่องที่ใส่ fills ถูกเลือก/วางไฟล์: คืนค่าที่จะเติมลงฟอร์ม (ดูหัวไฟล์)"""
        return {"values": {}, "notes": [], "error": ""}

    def review_form(self, values: dict) -> dict:
        """จุดที่ควรให้คนดูในไฟล์ที่วาง (ฟอร์มที่ใส่ review) — เตือนอย่างเดียว (ดูหัวไฟล์)"""
        return {"warnings": {}}

    def parse_paste(self, key: str, text: str) -> dict:
        """ข้อความหลายช่องที่วางลงตาราง key: ค่าเริ่มต้น = แยกด้วยแท็บตามลำดับคอลัมน์"""
        field = next((f for form in (self.ui.get("forms") or {"": self.ui.get("form") or {}}).values()
                      for sec in form.get("sections", []) for f in sec.get("fields", []) if f["key"] == key), {})
        cols = [c["key"] for c in field.get("columns", []) if not c.get("readonly")]
        return {"rows": [dict(zip(cols, (c.strip() for c in line.split("\t")))) for line in text.splitlines() if line.strip()],
                "notes": []}

    def prefill_form(self, path: Path) -> dict:
        return {"values": {}, "notes": [], "error": "ประเภทเอกสารนี้ไม่รองรับการเติมข้อมูลจากไฟล์"}

    def preview(self, job: Job, options: dict, extra: dict, log=print, companions=()) -> dict:
        """ตัวอย่างเอกสาร (ปุ่ม "ดูตัวอย่าง"): สร้าง PDF ลง job.outdir ซึ่งเป็นโฟลเดอร์ชั่วคราว
        companions: ไฟล์ในช่อง companion (เช่นเอกสารแนบ) ที่ต้องใช้ประกอบ"""
        r = self.convert([job, *companions], options, "both", {job.id: extra} if extra else {}, log=log)
        return r.get(job.id) or {"ok": False, "error": "สร้างตัวอย่างไม่สำเร็จ", "notes": [], "outputs": []}
