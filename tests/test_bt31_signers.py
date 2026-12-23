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
NEW_EN = ["(Assistant Professor Dr. Somying Sample)", "Deputy Dean for Sample Affairs and Very Long Sample Title Networking"]  # allow-name
OLD_EN = ["(Associate Professor Dr. Somchai Jaidee)", "Deputy Dean for Example"]  # allow-name
SIGNERS = {"th_default": "b", "th_choices": [{"id": "a", "lines": OLD, "en": OLD_EN}, {"id": "b", "lines": NEW, "en": NEW_EN}]}
EN_FORM = {"course_en": "SAMPLE COURSE", "course_th": "", "course_code": "TEST501", "sessions": [], "email": "",
           "faculty": "คณะสมมติ", "contact": "", "phone": "", "title": "อาจารย์", "name": "สมปอง ทดสอบ",  # allow-name
           "program": "หลักสูตรสมมติ", "options": {}, "students": "5 คน", "approver": "คณบดีคณะสมมติ",
           "workplace": "คณะสมมติ", "lang": "en"}
EN_VALUES = {"person": "Dr. Sompong Thodsob", "workplace": "Faculty of Sample", "program": "Sample Program",  # allow-name
             "faculty": "Faculty of Sample", "contact": "", "approver": "Dean of Sample"}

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
        self.assertEqual(choices[-1], {"id": "th-local", "lines": mine, "en": [], "layout": {}})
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


    def test_choices_without_en_filled_from_defaults_by_id(self):
        # เครื่องที่อัปเดต: th_choices รุ่น 1.6 ไม่มี "en" -> เติมจาก DEFAULT_SIGNERS ตาม id, id อื่นไม่มีชื่ออังกฤษ
        th1, th2 = (next(c for c in letter.DEFAULT_SIGNERS["th_choices"] if c["id"] == i) for i in ("th-1", "th-2"))
        self.write({"th_default": "th-2", "th_choices": [{"id": "th-2", "lines": NEW}, {"id": "th-1", "lines": OLD},
                                                        {"id": "x", "lines": ["(อาจารย์ สมมติ)"]}]})
        en = {c["id"]: c["en"] for c in letter.th_signers()}
        self.assertEqual(en, {"th-2": th2["en"], "th-1": th1["en"], "x": []})
        self.assertEqual(th1["en"], letter.LEGACY_EN)

    def test_edited_top_level_en_becomes_th1_english(self):
        base = {"th_default": "th-2", "th_choices": [{"id": "th-2", "lines": NEW}, {"id": "th-1", "lines": OLD}]}
        self.write({**base, "en": [x + "  " for x in letter.LEGACY_EN]})             # เท่าค่าเดิม (ต่างแค่ช่องว่าง)
        self.assertEqual(letter.signer_choice("th-1")[0]["en"], letter.LEGACY_EN)
        self.write({**base, "en": OLD_EN})                                            # เครื่องนั้นแก้เอง
        self.assertEqual(letter.signer_choice("th-1")[0]["en"], OLD_EN)
        self.assertNotEqual(letter.signer_choice("th-2")[0]["en"], OLD_EN)

    def test_export_english_uses_selected_signer_keeps_sign_off(self):
        L = Letter(lang="en", signature=["Sincerely yours\xa0\xa0", "(Associate Professor Dr.  Somchai Jaidee)\xa0", "x"])  # allow-name
        self.assertEqual(letter.use_signer(L, "a"), [])                             # ชื่อเดียวกัน ต่างแค่ช่องว่าง
        self.assertEqual(L.signature, ["Sincerely yours\xa0\xa0"] + OLD_EN)
        notes = letter.use_signer(L, "")
        self.assertEqual(len(notes), 1)
        self.assertIn("Somchai Jaidee", notes[0])
        self.assertIn("Somying Sample", notes[0])
        self.assertEqual(L.signature, ["Sincerely yours\xa0\xa0"] + NEW_EN)

    def test_selected_without_english(self):
        mine = ["(อาจารย์ ดร. สมใจ แก้ไขเอง)", "ตำแหน่งที่เครื่องนี้แก้"]  # allow-name
        self.write({**SIGNERS, "th": mine})
        file_sig = ["Sincerely yours", "(Dr. File Signer)", "Dean"]
        L = Letter(lang="en", signature=list(file_sig))
        notes = letter.use_signer(L, "th-local")                                     # Export: คงตามไฟล์
        self.assertEqual(L.signature, file_sig)
        self.assertEqual(len(notes), 1)
        self.assertIn("คงผู้ลงนามตามไฟล์", notes[0])
        lines, notes, _ = letter.en_signer("th-local")                                  # PDF บฑ.31: ค่าเริ่มต้น
        self.assertEqual(lines, NEW_EN)
        self.assertIn("ค่าเริ่มต้น", notes[0])
        L = Letter(lang="th", signature=["ขอแสดงความนับถือ"] + OLD)
        letter.use_signer(L, "th-local")                                             # ไทยใช้คนที่เลือก
        self.assertEqual(L.signature, ["ขอแสดงความนับถือ"] + mine)

    def test_eform_english_letters_use_selected_signer(self):
        for sid, lines in (("", NEW_EN), ("a", OLD_EN)):
            letters, notes = eform.build_letters_en(EN_FORM, ["invite", "approve"], EN_VALUES, signer=sid)
            self.assertEqual([L.signature for _, L in letters], [["Sincerely yours"] + lines] * 2)
            self.assertFalse(any("ผู้ลงนาม" in n for n in notes))

    def test_each_signer_has_own_layout(self):
        lay = {"a": {"th": {"center": 0.8}, "en": {"center": 0.6}}, "b": {"th": {"center": "x"}, "en": {"center": 1.5}}}
        self.write({**SIGNERS, "th_choices": [{**c, "layout": lay[c["id"]]} for c in SIGNERS["th_choices"]]})
        a, b = letter.signer_choice("a")[0], letter.signer_choice("b")[0]
        self.assertEqual((letter.sign_center(a, "th"), letter.sign_center(a, "en")), (0.8, 0.6))
        self.assertEqual((letter.sign_center(b, "th"), letter.sign_center(b, "en")), (None, None))   # ค่าไม่ถูกต้อง
        L = Letter(lang="th", signature=["ขอแสดงความนับถือ"] + OLD)
        letter.use_signer(L, "a")
        self.assertEqual(L.sign_center, 0.8)
        L = Letter(lang="en", signature=["Sincerely yours"] + OLD_EN)
        letter.use_signer(L, "a")
        self.assertEqual(L.sign_center, 0.6)
        letters, _ = eform.build_letters_th(EN_FORM, ["invite", "approve"], signer="a")
        self.assertEqual({L.sign_center for _, L in letters}, {0.8})
        letters, _ = eform.build_letters_en(EN_FORM, ["invite"], EN_VALUES, signer="a")
        self.assertEqual(letters[0][1].sign_center, 0.6)

    def test_layout_filled_from_defaults_by_id(self):
        self.write({"th_default": "th-2", "th_choices": [{"id": "th-2", "lines": NEW}, {"id": "th-1", "lines": OLD}]})
        c2, c1 = letter.signer_choice("th-2")[0], letter.signer_choice("th-1")[0]
        self.assertEqual((letter.sign_center(c2, "th"), letter.sign_center(c2, "en")), (0.65, 0.75))
        self.assertEqual((letter.sign_center(c1, "th"), letter.sign_center(c1, "en")), (0.75, 0.75))

    def test_keep_file_signer_keeps_default_axis(self):
        self.write({**SIGNERS, "th": ["(อาจารย์ ดร. สมใจ แก้ไขเอง)", "ตำแหน่ง"]})  # allow-name
        L = Letter(lang="en", signature=["Sincerely yours", "(Dr. File Signer)"])
        letter.use_signer(L, "th-local")
        self.assertIsNone(L.sign_center)

    def test_manifest_label_covers_both_languages(self):
        self.assertEqual(SIGNER, "signer_th")
        self.assertEqual(DOCTYPE.manifest()["selects"][0]["label"], "ผู้ลงนาม (หนังสือไทยและอังกฤษ)")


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


WORD_SHIFT = 1.7


class SignatureAxis(unittest.TestCase):
    """แกนลายเซ็นในหน้ากระดาษ (pt จากขอบซ้ายกระดาษ) ของผู้ลงนามที่ส่งมากับโปรแกรม"""
    def axis(self, lines, lang):
        from core.wordhtml import TEXT_WIDTH
        from doctypes.bt31 import layout
        c = next(c for c in letter.DEFAULT_SIGNERS["th_choices"] if c["lines"] == lines or c["en"] == lines)
        L = Letter(kind="invite", lang=lang, signature=["Sincerely yours" if lang == "en" else "ขอแสดงความนับถือ"] + lines,
                   sign_center=letter.sign_center(c, lang), header={"to": "x"})
        html = layout.build_html(L, "logo.jpg")
        sig = next(p for p in html.split("<p ") if "Sincerely yours" in p or "ขอแสดงความนับถือ" in p)
        indent = float(sig.split("margin-left:")[1].split("pt")[0])
        # กึ่งกลางของย่อหน้าที่เยื้องซ้าย indent + ระยะที่ Word วางข้อความขวากว่ากึ่งกลาง (วัดจาก PDF: 1.7pt)
        return 72 + (indent + TEXT_WIDTH) / 2 + WORD_SHIFT

    def test_shipped_axes(self):
        th2, th1 = letter.DEFAULT_SIGNERS["th_choices"]
        # ค่าที่หัวหน้าทีมวัดจาก PDF ที่ Word แปลง 23 ธ.ค. 2569
        self.assertAlmostEqual(self.axis(th2["lines"], "th"), 367, delta=1)   # ตามไฟล์ต้นฉบับ (27)/(28)
        self.assertAlmostEqual(self.axis(th1["lines"], "th"), 412, delta=1)
        self.assertAlmostEqual(self.axis(th1["en"], "en"), 354, delta=1)      # บรรทัดยาว: signature_block เลื่อนแกนซ้ายเอง
        self.assertAlmostEqual(self.axis(th2["en"], "en"), 314, delta=1)


class ShippedData(unittest.TestCase):
    def test_signers_json_matches_defaults(self):
        data = json.loads((ROOT / "doctypes/bt31/data/signers.json").read_text(encoding="utf-8"))
        self.assertNotIn("th", data)
        for key in ("th_default", "th_choices"):
            self.assertEqual(data[key], letter.DEFAULT_SIGNERS[key])
        self.assertEqual(data["th_choices"][0]["id"], data["th_default"])     # คนใหม่ลำดับแรก คนเดิมลำดับสอง
        self.assertEqual(len(data["th_choices"]), 2)
        self.assertEqual(data["th_choices"][1]["en"], letter.LEGACY_EN)                  # คนเดิม: ข้อความอังกฤษเดิม
        self.assertTrue(all(c["en"][0].startswith("(") for c in data["th_choices"]))


if __name__ == "__main__":
    unittest.main()
