# -*- coding: utf-8 -*-
"""บฑ.31: ผู้ลงนามหนังสือภาษาไทยเลือกได้ (signers.json th_choices / th_default) และอ่านบล็อกลายเซ็น
ได้ทั้งแบบ <div align="right"> เดิม และแบบตาราง 2 ช่อง (ไฟล์ Export ธ.ค. 2569) — ชื่อทั้งหมดเป็นชื่อสมมติ"""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.store import JsonFile  # noqa: E402
from doctypes.bt31 import DOCTYPE, SIGNER, eform, export, letter  # noqa: E402
from doctypes.bt31.letter import Letter  # noqa: E402

NEW = ["(ผู้ช่วยศาสตราจารย์ ดร.สมหญิง ตัวอย่าง)", "รองคณบดีฝ่ายสมมติ", "ปฏิบัติหน้าที่แทนคณบดีบัณฑิตวิทยาลัย มหาวิทยาลัยสมมติ"]
OLD = ["(รองศาสตราจารย์ ดร. สมชาย ใจดี)", "รองคณบดีฝ่ายตัวอย่าง", "ปฏิบัติหน้าที่แทนคณบดีบัณฑิตวิทยาลัย"]
SIGNERS = {"th_default": "b", "th_choices": [{"id": "a", "lines": OLD}, {"id": "b", "lines": NEW}], "en": ["(Dr. Sample Person)"]}

HEAD = ('<html><body><div align="center"><img src="logo.jpg"></div>'
        '<div align="right">บัณฑิตวิทยาลัย งานบริการการศึกษา<br>ถนนสมมติ</div><br><br>'
        'ที่ อว 78.02 /<br>วันที่ &nbsp;&nbsp; ธันวาคม 2569<br>เรื่อง ขอเรียนเชิญเป็นอาจารย์ผู้สอน<br><br>'
        'เรียน  รองศาสตราจารย์ ดร. สมปอง ทดสอบ</div><br>'  # allow-name
        '&nbsp;&nbsp;บัณฑิตวิทยาลัย มหาวิทยาลัยมหิดล ได้พิจารณาเห็นว่าท่านมีประสบการณ์ในการสอนวิชา<br>'
        '<table width="100%"><tr><td width="20%" align="right">TEST501 : </td><td>SAMPLE COURSE</td></tr>'
        '<tr><td width="20%" align="right">หัวข้อ : </td><td>หัวข้อทดสอบ</td></tr></table>'
        '<br>จึงขอเรียนเชิญท่านบรรยายวิชาดังกล่าว<br><br>&nbsp;&nbsp;บัณฑิตวิทยาลัย ขอขอบพระคุณอย่างยิ่งมา ณ โอกาสนี้<br><br>')
SIGN_LINES = "<br>".join(NEW)
TAIL = '<br><br>ติดต่ออาจารย์ผู้รับผิดชอบวิชา อาจารย์ ดร. สมศรี มีสุข<br>โทรศัพท์ 020000000<br></body></html>'  # allow-name
DIV_FORMAT = HEAD + f'<div align="right">ขอแสดงความนับถือ&nbsp;&nbsp;<br>&nbsp;<br><br><br>{SIGN_LINES}</div>' + TAIL
TABLE_FORMAT = HEAD + ('<table width="100%"><tr><td width="30%"></td><td width="70%" align="center">'
                       f'ขอแสดงความนับถือ<br><br><br>{SIGN_LINES}</td></tr></table>') + TAIL
# ไฟล์ที่ Word บันทึก: ย่อหน้าเป็น <p class=MsoNormal> ข้อความแตกเป็น <span> ตารางลายเซ็นมี <p> ในช่อง
WORD_TABLE_FORMAT = (
    "<html><head><meta name=ProgId content=Word.Document></head><body><div class=WordSection1>"
    "<p class=MsoNormal align=right style='text-align:right'><span lang=TH>บัณฑิตวิทยาลัย งานบริการการศึกษา<br>ถนนสมมติ</span></p>"
    "<p class=MsoNormal><span lang=TH>ที่ อว 78.02 /<br>วันที่ ธันวาคม 2569<br>เรื่อง ขอเรียนเชิญเป็นอาจารย์ผู้สอน<br><br>"
    "เรียน รองศาสตราจารย์ ดร. สมปอง ทดสอบ</span></p>"  # allow-name
    "<p class=MsoNormal><span lang=TH>บัณฑิตวิทยาลัย มหาวิทยาลัยมหิดล ได้พิจารณาเห็นว่าท่านมีประสบการณ์ในการสอนวิชา</span></p>"
    "<table class=MsoNormalTable><tr><td><p class=MsoNormal align=right><span>TEST501 : </span></p></td>"
    "<td><p class=MsoNormal><span>SAMPLE COURSE</span></p></td></tr></table>"
    "<p class=MsoNormal><span lang=TH><br>จึงขอเรียนเชิญท่านบรรยายวิชาดังกล่าว<br><br>"
    "บัณฑิตวิทยาลัย ขอขอบพระคุณอย่างยิ่งมา ณ โอกาสนี้</span></p>"
    "<table class=MsoNormalTable><tr><td width='30%'><p class=MsoNormal>&nbsp;</p></td>"
    "<td width='70%'><p class=MsoNormal align=center><span lang=TH>ขอแสดงความนับถือ<br><br></span></p>"
    f"<p class=MsoNormal align=center><span lang=TH><br>{SIGN_LINES}</span></p></td></tr></table>"
    "<p class=MsoNormal><span lang=TH><br>ติดต่ออาจารย์ผู้รับผิดชอบวิชา อาจารย์ ดร. สมศรี มีสุข<br>"  # allow-name
    "โทรศัพท์ 020000000</span></p></div></body></html>")
EN_TABLE_FORMAT = (
    '<html><body><div align="center">Mahidol University</div><div align="left">Ref.No.78.02 /<br>December , 2026</div>'
    '<br><br>Dear Associate Professor Dr. Somchai Jaidee</div><br>The Faculty of Graduate Studies would like to invite you '
    'to give lecture for our graduate students.<br><table width="100%"><tr><td align="right">COURSE : </td>'
    '<td>TEST501 SAMPLE COURSE</td></tr></table><br>Thank you for your kind consideration in this matter.<br><br>'
    '<table width="100%"><tr><td width="30%"></td><td width="70%" align="center">Sincerely yours<br><br><br>'
    '(Dr. Sample Signer)<br>Deputy Dean for Sample Affairs</td></tr></table><br><br></body></html>')


class SignerData(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.saved = letter.SIGNERS
        letter.SIGNERS = JsonFile(self.tmp / "signers.json")
        self.write(SIGNERS)

    def tearDown(self):
        letter.SIGNERS = self.saved
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write(self, data):
        (self.tmp / "signers.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    def test_default_first_and_unknown_id(self):
        self.assertEqual([c["id"] for c in letter.th_signers()], ["b", "a"])
        self.assertEqual(letter.th_signer(""), NEW)
        self.assertEqual(letter.th_signer("a"), OLD)
        self.assertEqual(letter.th_signer("ไม่มี"), NEW)

    def test_legacy_th_key(self):
        self.write({**SIGNERS, "th": list(OLD)})                    # ซ้ำกับตัวเลือกเดิม -> ข้าม
        self.assertEqual([c["id"] for c in letter.th_signers()], ["b", "a"])
        mine = ["(อาจารย์ ดร. สมใจ แก้ไขเอง)", "ตำแหน่งที่เครื่องนี้แก้"]  # allow-name
        self.write({**SIGNERS, "th": mine})                         # เครื่องนั้นแก้เอง -> ต่อเป็นตัวเลือก
        choices = letter.th_signers()
        self.assertEqual(choices[-1], {"id": "th-local", "lines": mine})
        self.assertEqual(choices[0]["id"], "b")

    def test_use_signer_notes_only_when_name_differs(self):
        L = Letter(lang="th", signature=["ขอแสดงความนับถือ", "(รองศาสตราจารย์ ดร.สมชาย  ใจดี)", "x"])
        self.assertEqual(letter.use_signer(L, "a"), [])             # ช่องว่างต่างกันไม่นับ
        self.assertEqual(L.signature, ["ขอแสดงความนับถือ"] + OLD)
        notes = letter.use_signer(L, "")
        self.assertEqual(len(notes), 1)
        self.assertIn("สมชาย ใจดี", notes[0])
        self.assertIn("สมหญิง ตัวอย่าง", notes[0])
        self.assertEqual(L.signature, ["ขอแสดงความนับถือ"] + NEW)

    def test_manifest_select_reads_file_each_time(self):
        ui_before = json.dumps(DOCTYPE.ui, ensure_ascii=False)
        sel = DOCTYPE.manifest()["selects"]
        self.assertEqual(len(sel), 1)
        self.assertEqual(sel[0]["option"], SIGNER)
        self.assertEqual([c["value"] for c in sel[0]["choices"]], ["b", "a"])
        self.assertEqual(sel[0]["choices"][0]["label"], "ผู้ช่วยศาสตราจารย์ ดร.สมหญิง ตัวอย่าง")
        self.assertEqual(sel[0]["choices"][0]["desc"], " ".join(NEW[1:]))
        self.write({**SIGNERS, "th_default": "a"})
        self.assertEqual(DOCTYPE.manifest()["selects"][0]["choices"][0]["value"], "a")
        self.assertEqual(json.dumps(DOCTYPE.ui, ensure_ascii=False), ui_before)
        self.assertEqual(DOCTYPE.manifest()["options"][SIGNER], "")

    def test_eform_thai_letters_use_selected_signer(self):
        d = {"course_en": "SAMPLE COURSE", "course_th": "", "course_code": "TEST501", "sessions": [],
             "faculty": "คณะสมมติ", "contact": "", "phone": "", "title": "อาจารย์", "name": "สมปอง ทดสอบ",
             "program": "หลักสูตรสมมติ", "options": {}, "students": "5 คน", "approver": "คณบดีคณะสมมติ",
             "workplace": "คณะสมมติ"}
        for sid, lines in (("", NEW), ("a", OLD)):
            letters, _ = eform.build_letters_th(d, ["invite", "approve"], signer=sid)
            self.assertEqual([L.signature for _, L in letters], [["ขอแสดงความนับถือ"] + lines] * 2)


class SignOffParsing(unittest.TestCase):
    def check(self, src):
        L = export.parse(src)
        self.assertEqual(L.lang, "th")
        self.assertEqual(L.rows[0], ("TEST501", "SAMPLE COURSE"))
        self.assertEqual(L.closing[-1], "บัณฑิตวิทยาลัย ขอขอบพระคุณอย่างยิ่งมา ณ โอกาสนี้")
        self.assertEqual([x.strip("\xa0 ") for x in L.signature], ["ขอแสดงความนับถือ"] + NEW)
        self.assertEqual(L.contact, ["ติดต่ออาจารย์ผู้รับผิดชอบวิชา อาจารย์ ดร. สมศรี มีสุข", "โทรศัพท์ 020000000"])  # allow-name
        self.assertFalse(any("ขอแสดงความนับถือ" in p or "ติดต่อ" in p for p in L.closing))
        return L

    def test_div_format(self):
        self.check(DIV_FORMAT)

    def test_table_format_raw(self):
        L = self.check(TABLE_FORMAT)
        self.assertEqual(len(L.rows), 2)                           # ตารางลายเซ็นไม่ใช่ตารางวิชา

    def test_table_format_word_saved(self):
        self.check(WORD_TABLE_FORMAT)

    def test_sign_table_before_course_table_is_skipped(self):
        src = TABLE_FORMAT.replace('<table width="100%"><tr><td width="20%"', '<table><tr><td>ขอแสดงความนับถือ</td></tr></table>'
                                   '<table width="100%"><tr><td width="20%"', 1)
        self.assertEqual(export.parse(src).rows[0], ("TEST501", "SAMPLE COURSE"))

    def test_english_table_format(self):
        L = export.parse(EN_TABLE_FORMAT)
        self.assertEqual(L.lang, "en")
        self.assertEqual(L.rows, [("COURSE", "TEST501 SAMPLE COURSE")])
        self.assertEqual(L.closing, ["Thank you for your kind consideration in this matter."])
        self.assertEqual([x.strip() for x in L.signature], ["Sincerely yours", "(Dr. Sample Signer)",
                                                            "Deputy Dean for Sample Affairs"])


class ShippedData(unittest.TestCase):
    def test_signers_json_matches_defaults(self):
        data = json.loads((ROOT / "doctypes/bt31/data/signers.json").read_text(encoding="utf-8"))
        self.assertNotIn("th", data)
        for key in ("th_default", "th_choices"):
            self.assertEqual(data[key], letter.DEFAULT_SIGNERS[key])
        self.assertEqual(data["th_choices"][0]["id"], data["th_default"])     # คนใหม่ลำดับแรก คนเดิมลำดับสอง
        self.assertEqual(len(data["th_choices"]), 2)


if __name__ == "__main__":
    unittest.main()
