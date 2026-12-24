# -*- coding: utf-8 -*-
"""บฑ.31: หมายเหตุที่ต้องแก้ก่อนส่งหนังสือขึ้นต้นด้วย FIX_NOTE ("ต้องแก้: ") — หน้าจอแสดงเด่นและนับให้
4 เรื่อง: ข้อความไทยในหนังสืออังกฤษ, ยาวเกิน 1 หน้า, ไม่มีชื่อผู้รับ, ยังไม่ได้แนบตารางสอน · หมายเหตุอื่นไม่มีคำนี้
ชื่อทั้งหมดเป็นชื่อสมมติ"""
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))
sys.path.insert(0, str(ROOT))

from core.doctype import FIX_NOTE, Job  # noqa: E402
from doctypes.bt31 import ATTACHMENT, DOCTYPE, eform, export, layout  # noqa: E402
from doctypes.bt31.letter import thai_left_note  # noqa: E402
import test_bt31_thai_en as base  # noqa: E402  (ไม่ import คลาสเทสต์ตรง ๆ เพื่อไม่ให้รันซ้ำ)
from test_bt31_thai_en import en_export, en_letter  # noqa: E402


def fixes(notes):
    return [n for n in notes if n.startswith(FIX_NOTE)]


class ThaiInEnglish(unittest.TestCase):
    def test_prefix(self):
        n = thai_left_note(en_letter(header={"to": "Dear สมปอง ทดสอบ"}))  # allow-name
        self.assertTrue(n[0].startswith(FIX_NOTE + "หนังสือภาษาอังกฤษยังมีข้อความภาษาไทย: "))
        self.assertEqual(n[0].count(FIX_NOTE), 1)

    def test_eform_kind_name_after_prefix(self):
        a = en_letter(kind="invite", header={"to": "Dear สมปอง ทดสอบ"})  # allow-name
        b = en_letter(kind="approve", header={"to": "Dear คณบดีคณะสมมติ"})
        notes = eform.thai_notes([("invite", a), ("approve", b)])
        self.assertEqual(len(notes), 2)
        self.assertTrue(notes[0].startswith(FIX_NOTE + "หนังสือเชิญ (EN): หนังสือภาษาอังกฤษยังมีข้อความภาษาไทย: "))
        self.assertTrue(notes[1].startswith(FIX_NOTE + "หนังสืออนุมัติ (EN): หนังสือภาษาอังกฤษยังมีข้อความภาษาไทย: "))
        self.assertTrue(all(n.count(FIX_NOTE) == 1 for n in notes))

    def test_eform_same_note_once(self):
        a = en_letter(kind="invite", header={"to": "Dear สมปอง ทดสอบ"})  # allow-name
        notes = eform.thai_notes([("invite", a), ("approve", en_letter(kind="approve", header=dict(a.header)))])
        self.assertEqual(len(notes), 1)
        self.assertTrue(notes[0].startswith(FIX_NOTE + "หนังสือภาษาอังกฤษยังมีข้อความภาษาไทย: "))


class Overflow(unittest.TestCase):
    def test_overflow_note_prefix_th_and_en(self):
        def fake_render(jobs, **kw):
            return [dict(src=j["src"], kind=j["kind"], docx=None, pdf=None, doc=None, notes=j["notes"], error="")
                    for j in jobs]
        entries = [dict(src=lang, letter=en_letter(lang=lang, kind="approve"), outdir=Path("."), stem=lang, notes=[])
                   for lang in ("th", "en")]
        with mock.patch.object(layout.render, "render", fake_render), \
                mock.patch.object(layout, "letter_pages", lambda res, attach=(): 2):
            res = layout.render_letters(entries, fmt="pdf", log=lambda *a: None)
        for r in res:
            self.assertEqual(len(fixes(r["notes"])), 1)
            self.assertTrue(r["notes"][-1].startswith(FIX_NOTE + "หนังสือยาวเกิน 1 หน้า (2 หน้า)"))


class ExportNotes(base.Sandbox):
    def run_export(self, src, **kw):
        f = self.tmp / "Export (1).doc"
        f.write_text(src, encoding="utf-8")
        return export.convert([f], outdir=self.tmp, log=lambda *a: None, **kw)[0]["notes"]

    def test_no_recipient(self):
        notes = self.run_export(en_export("", "Room 101"))
        self.assertIn(FIX_NOTE + "ไฟล์ต้นฉบับไม่มีชื่อผู้รับ (บรรทัด เรียน/Dear ว่าง) — กรอกในระบบแล้ว export ใหม่ "
                      "หรือแก้ในไฟล์ Word", notes)

    def test_info_notes_have_no_prefix(self):
        # ผู้ลงนามในไฟล์ต่างจากที่เลือก = แจ้งให้ทราบ ไม่ใช่ต้องแก้
        notes = self.run_export(en_export("Dr. Sompong Thodsob", "Room 101"))  # allow-name
        self.assertTrue(any(n.startswith("ไฟล์ระบุผู้ลงนาม") for n in notes))
        self.assertEqual(fixes(notes), [])

    def test_missing_schedule_file(self):
        f = self.tmp / "Export (2).doc"
        f.write_text(en_export("Dr. Sompong Thodsob", "Room 101"), encoding="utf-8")  # allow-name
        out = DOCTYPE.convert([Job("a", f, self.tmp)], {ATTACHMENT: True}, pdf=True, extra={}, log=lambda m: None)
        self.assertIn(FIX_NOTE + "ยังไม่ได้แนบไฟล์ตารางสอน — หนังสือระบุ “รายละเอียดตามเอกสารแนบ” แต่ไม่มีเอกสารแนบ",
                      out["a"]["notes"])
        out = DOCTYPE.convert([Job("b", f, self.tmp)], {ATTACHMENT: False}, pdf=True, extra={}, log=lambda m: None)
        self.assertEqual(fixes(out["b"]["notes"]), [])


class EformFilter(base.Sandbox):
    FORM, EN = base.EformPath.FORM, base.EformPath.EN

    def test_place_unit_note_still_filtered_with_attachment(self):
        form = {**self.FORM, "sessions": [{"topic": "Sample topic", "date": "2026/12/01", "time": "09.00 - 12.00",
                                           "place": "ห้อง 101"}]}
        with mock.patch.object(eform, "read_pdf", lambda p: dict(form)):
            plain = eform.convert(self.tmp / "form.pdf", outdir=self.tmp, want_approve=True, en=self.EN,
                                  log=lambda *a: None)
            attach = eform.convert(self.tmp / "form.pdf", outdir=self.tmp, want_approve=True, en=self.EN,
                                   log=lambda *a: None, attachment=True)
        self.assertTrue(any(n.startswith("PLACE เติมชื่อส่วนงาน") for n in plain["notes"]))
        self.assertTrue(any(n.startswith(FIX_NOTE + "หนังสือภาษาอังกฤษยังมีข้อความภาษาไทย") for n in plain["notes"]))
        self.assertFalse(any("PLACE" in n for n in attach["notes"]))


if __name__ == "__main__":
    unittest.main()
