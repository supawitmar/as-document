# -*- coding: utf-8 -*-
"""บฑ.31: หมายเหตุเตือนเมื่อหนังสือภาษาอังกฤษยังมีข้อความภาษาไทย (เตือนเท่านั้น ไม่แก้ข้อความ)
ตรวจหลังปรับข้อความครบแล้ว ทั้งทางไฟล์ Export และ PDF บฑ.31 — ชื่อ/สถานที่ทั้งหมดเป็นข้อมูลสมมติ"""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.doctype import FIX_NOTE  # noqa: E402
from core.store import JsonFile  # noqa: E402
from doctypes.bt31 import eform, export, letter  # noqa: E402
from doctypes.bt31.letter import Letter, thai_left_note  # noqa: E402

SIGNERS = {"th_default": "b", "th_choices": [
    {"id": "a", "lines": ["(รองศาสตราจารย์ ดร. สมชาย ใจดี)", "รองคณบดีฝ่ายตัวอย่าง"],  # allow-name
     "en": ["(Associate Professor Dr. Somchai Jaidee)", "Deputy Dean for Example"]},  # allow-name
    {"id": "b", "lines": ["(ผู้ช่วยศาสตราจารย์ ดร.สมหญิง ตัวอย่าง)", "รองคณบดีฝ่ายสมมติ"],  # allow-name
     "en": ["(Assistant Professor Dr. Somying Sample)", "Deputy Dean for Sample Affairs"]}]}  # allow-name
SIGN_TABLE = ('<table width="100%"><tr><td width="30%"></td><td width="70%" align="center">Sincerely yours<br><br><br>'
              '(Dr. Sample Signer)<br>Deputy Dean for Sample Affairs</td></tr></table><br><br></body></html>')


def en_export(dear, place):
    return ('<html><body><div align="center">Mahidol University</div><div align="left">Ref.No.78.02 /<br>December , 2026'
            f'</div><br><br>Dear {dear}</div><br>The Faculty of Graduate Studies would like to invite you to give lecture '
            'for our graduate students.<br><table width="100%"><tr><td align="right">COURSE : </td>'
            '<td>TEST501 SAMPLE COURSE</td></tr><tr><td align="right">TOPIC : </td><td>Sample topic</td></tr>'
            f'<tr><td align="right">PLACE : </td><td>{place}</td></tr></table><br>'
            'Thank you for your kind consideration in this matter.<br><br>' + SIGN_TABLE)


TH_EXPORT = ('<html><body><div align="right">บัณฑิตวิทยาลัย งานบริการการศึกษา<br>ถนนสมมติ</div><br><br>'
             'ที่ อว 78.02 /<br>วันที่ ธันวาคม 2569<br>เรื่อง ขอเรียนเชิญเป็นอาจารย์ผู้สอน<br><br>'
             'เรียน อาจารย์ สมปอง ทดสอบ</div><br>บัณฑิตวิทยาลัย มหาวิทยาลัยมหิดล ได้พิจารณาเห็นว่าท่านมีประสบการณ์<br>'  # allow-name
             '<table width="100%"><tr><td>TEST501 : </td><td>SAMPLE COURSE</td></tr>'
             '<tr><td>สถานที่ : </td><td>ห้อง 101 คณะตัวอย่าง</td></tr></table>'
             '<br>จึงขอเรียนเชิญท่านบรรยายวิชาดังกล่าว<br><br><div align="right">ขอแสดงความนับถือ<br><br>'
             '(อาจารย์ สมมติ ลงนาม)</div></body></html>')  # allow-name


def en_letter(**kw):
    base = dict(lang="en", kind="invite", address=["Mahidol University"],
                header={"ref": "Ref.No.78.02 /", "date": "December 1, 2026", "to": "Dear Dr. Sompong Thodsob"},  # allow-name
                body=["The Faculty of Graduate Studies would like to invite you."],
                rows=[("COURSE", "TEST501 SAMPLE COURSE"), ("TOPIC", "Sample topic"), ("PLACE", "Room 101")],
                closing=["Thank you."], signature=["Sincerely yours", "(Dr. Sample Signer)"])
    return Letter(**{**base, **kw})


def fake_render(entries, **kw):
    return [dict(src=e["src"], kind="", docx=Path("fake.docx"), pdf=None, doc=None, notes=list(e["notes"]), error="")
            for e in entries]


class Sandbox(unittest.TestCase):
    """signers/courses/translations ใช้ไฟล์ชั่วคราว (ไม่แตะ data/courses.json จริง) และไม่เปิด Word"""
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        (self.tmp / "signers.json").write_text(json.dumps(SIGNERS, ensure_ascii=False), encoding="utf-8")
        for p in (mock.patch.object(letter, "SIGNERS", JsonFile(self.tmp / "signers.json")),
                  mock.patch.object(letter, "COURSES", JsonFile(self.tmp / "courses.json")),
                  mock.patch.object(eform, "TRANSLATIONS", JsonFile(self.tmp / "translations.json")),
                  mock.patch.object(export, "render_letters", fake_render),
                  mock.patch.object(eform, "render_letters", fake_render)):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(shutil.rmtree, self.tmp, True)


class Checker(unittest.TestCase):
    def test_dear(self):
        n = thai_left_note(en_letter(header={"ref": "Ref.No.78.02 /", "to": "Dear สมปอง ทดสอบ"}))  # allow-name
        self.assertEqual(len(n), 1)
        self.assertIn("ชื่อผู้รับ (Dear) “สมปอง ทดสอบ”", n[0])  # allow-name
        self.assertTrue(n[0].startswith(FIX_NOTE + "หนังสือภาษาอังกฤษยังมีข้อความภาษาไทย: "))
        self.assertTrue(n[0].endswith("— แก้ในระบบแล้ว export ใหม่ หรือแก้ในไฟล์ Word"))

    def test_place_keeps_numbers_between_thai_words(self):
        n = thai_left_note(en_letter(rows=[("COURSE", "TEST501 SAMPLE"), ("PLACE", "ห้อง 101 คณะตัวอย่าง, Mahidol University")]))
        self.assertIn("PLACE “ห้อง 101 คณะตัวอย่าง”", n[0])
        self.assertNotIn("COURSE", n[0])

    def test_body_and_closing(self):
        n = thai_left_note(en_letter(body=["We invite you to teach at คณะสมมติ.", "Second ย่อหน้าที่สอง."],
                                     closing=["Please contact อาจารย์ทดสอบ for details."]))
        self.assertEqual(n[0].count("เนื้อความ"), 1)          # ช่องซ้ำแสดงครั้งเดียว (ข้อความแรก)
        self.assertIn("เนื้อความ “คณะสมมติ”", n[0])
        self.assertIn("ย่อหน้าท้าย “อาจารย์ทดสอบ”", n[0])

    def test_signature_contact_address_header(self):
        n = thai_left_note(en_letter(address=["มหาวิทยาลัยสมมติ"], signature=["Sincerely yours", "(ผู้ลงนามสมมติ)"],
                                     contact=["ติดต่อ 020000000"], header={"subject": "Subject ทดสอบ"}))
        for part in ("ชื่อสถาบัน “มหาวิทยาลัยสมมติ”", "ผู้ลงนาม “ผู้ลงนามสมมติ”", "ข้อมูลติดต่อ “ติดต่อ”",
                     "เรื่อง (Subject) “ทดสอบ”"):
            self.assertIn(part, n[0])

    def test_long_text_is_shortened(self):
        n = thai_left_note(en_letter(body=["ข้อความภาษาไทยยาวมากเกินกว่าที่จะแสดงทั้งหมดในหมายเหตุเดียว จึงต้องตัดให้สั้นลง"]))
        snippet = n[0].split("“")[1].split("”")[0]
        self.assertTrue(snippet.endswith("…"))
        self.assertLessEqual(len(snippet), letter.SNIPPET_MAX + 1)

    def test_no_thai(self):
        self.assertEqual(thai_left_note(en_letter()), [])

    def test_thai_letter_never_warns(self):
        self.assertEqual(thai_left_note(en_letter(lang="th", header={"to": "เรียน อาจารย์ ทดสอบ"})), [])

    def test_does_not_change_letter(self):
        L = en_letter(header={"to": "Dear สมปอง ทดสอบ"})  # allow-name
        before = repr(L)
        thai_left_note(L)
        self.assertEqual(repr(L), before)


class ExportPath(Sandbox):
    def run_export(self, src, **kw):
        f = self.tmp / "Export (1).doc"
        f.write_text(src, encoding="utf-8")
        return export.convert([f], outdir=self.tmp, log=lambda *a: None, **kw)[0]["notes"]

    def thai_notes(self, notes):
        return [n for n in notes if n.startswith(FIX_NOTE + "หนังสือภาษาอังกฤษยังมีข้อความภาษาไทย")]

    def test_dear_and_place(self):
        notes = self.thai_notes(self.run_export(en_export("สมปอง ทดสอบ", "ห้อง 101 คณะตัวอย่าง")))  # allow-name
        self.assertEqual(len(notes), 1)
        self.assertIn("ชื่อผู้รับ (Dear) “สมปอง ทดสอบ”", notes[0])  # allow-name
        self.assertIn("PLACE “ห้อง 101 คณะตัวอย่าง”", notes[0])
        self.assertIn("export ใหม่", notes[0])

    def test_attachment_hides_place_not_printed(self):
        notes = self.thai_notes(self.run_export(en_export("สมปอง ทดสอบ", "ห้อง 101 คณะตัวอย่าง"), attachment=True))  # allow-name
        self.assertEqual(len(notes), 1)
        self.assertIn("ชื่อผู้รับ (Dear)", notes[0])
        self.assertNotIn("PLACE", notes[0])
        only_place = self.run_export(en_export("Dr. Sompong Thodsob", "ห้อง 101 คณะตัวอย่าง"), attachment=True)  # allow-name
        self.assertEqual(self.thai_notes(only_place), [])

    def test_english_without_thai(self):
        self.assertEqual(self.thai_notes(self.run_export(en_export("Dr. Sompong Thodsob", "Room 101"))), [])  # allow-name

    def test_thai_letter(self):
        self.assertEqual(self.thai_notes(self.run_export(TH_EXPORT)), [])


class EformPath(Sandbox):
    FORM = {"course_en": "SAMPLE COURSE", "course_th": "วิชาสมมติ", "course_code": "TEST501", "email": "",
            "sessions": [{"topic": "หัวข้อทดสอบ", "date": "2026/12/01", "time": "09.00 - 12.00", "place": "ศูนย์ประชุมสมมติ"}],
            "faculty": "คณะสมมติ", "contact": "", "phone": "", "title": "อาจารย์", "name": "สมปอง ทดสอบ",  # allow-name
            "program": "หลักสูตรสมมติ", "options": {}, "students": "5 คน", "approver": "คณบดีคณะสมมติ",
            "workplace": "คณะสมมติ", "lang": "en"}
    EN = {"person": "Dr. Sompong Thodsob", "workplace": "Faculty of Sample", "program": "Sample Program",  # allow-name
          "faculty": "Faculty of Sample", "approver": "Dean of Sample"}

    def run_eform(self, form=None, **kw):
        with mock.patch.object(eform, "read_pdf", lambda p: dict(form or self.FORM)):
            r = eform.convert(self.tmp / "form.pdf", outdir=self.tmp, want_approve=True, en=self.EN,
                              log=lambda *a: None, **kw)
        self.assertEqual(r["error"], "")
        return [n for n in r["notes"] if "ข้อความภาษาไทย" in n]

    def test_topic_and_place_one_note_for_both_letters(self):
        notes = self.run_eform()
        self.assertEqual(len(notes), 1)                      # หนังสือเชิญ + ขออนุมัติ ตารางเดียวกัน -> ครั้งเดียว
        self.assertIn("TOPIC “หัวข้อทดสอบ”", notes[0])
        self.assertIn("PLACE “ศูนย์ประชุมสมมติ”", notes[0])
        self.assertNotIn("export", notes[0])
        self.assertIn("พิมพ์ PDF บฑ.31 ใหม่", notes[0])

    def test_attachment(self):
        self.assertEqual(self.run_eform(attachment=True), [])

    def test_english_form_without_thai(self):
        form = {**self.FORM, "sessions": [{"topic": "Sample topic", "date": "2026/12/01", "time": "09.00 - 12.00",
                                           "place": "Sample Hall, Mahidol University"}]}
        self.assertEqual(self.run_eform(form), [])

    def test_thai_course_name_when_no_english(self):
        notes = self.run_eform({**self.FORM, "course_en": ""}, attachment=True)
        self.assertEqual(len(notes), 1)
        self.assertIn("COURSE “วิชาสมมติ”", notes[0])

    def test_thai_form(self):
        self.assertEqual(self.run_eform({**self.FORM, "lang": "th"}), [])


if __name__ == "__main__":
    unittest.main()
