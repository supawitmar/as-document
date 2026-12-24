# -*- coding: utf-8 -*-
"""บฑ.31: หมายเหตุที่ต้องแก้ก่อนส่งหนังสือขึ้นต้นด้วย FIX_NOTE ("ต้องแก้: ") — หน้าจอแสดงเด่นและนับให้
4 เรื่อง: ข้อความไทยในหนังสืออังกฤษ, ยาวเกิน 1 หน้า (แนะนำแนบตารางสอนเมื่อช่วยได้), ไม่มีชื่อผู้รับ, ยังไม่ได้แนบตารางสอน · หมายเหตุอื่นไม่มีคำนี้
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
from doctypes.bt31.letter import ATTACHMENT_TEXT, attachment_helps, thai_left_note, use_attachment  # noqa: E402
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


ATTACH_HINT = "หนังสือยาวเกิน 1 หน้า (2 หน้า) — ถ้าสอนหลายครั้ง ให้ติ๊ก “สอนมากกว่า 1 รายการ” แล้วแนบตารางสอน"
EDIT_WORD = "หนังสือยาวเกิน 1 หน้า (2 หน้า) แม้ลดบรรทัดว่างท้ายแล้ว — แก้ข้อความในไฟล์ Word แล้วสร้าง PDF ใหม่"
TH_ROWS = [("วิชา", "TEST501 วิชาสมมติ"), ("หัวข้อ", "หัวข้อสมมติ"), ("วันที่", "1 ธันวาคม 2569"),
           ("หัวข้อ", "หัวข้อสมมติสอง"), ("วันที่", "2 ธันวาคม 2569"), ("สถานที่", "ห้อง 101")]


class OverflowAttachHint(unittest.TestCase):
    """ยังเกิน 1 หน้า: ยังไม่ได้ใช้ “รายละเอียดตามเอกสารแนบ” -> แนะนำติ๊กแล้วแนบตารางสอน · ใช้แล้ว/ไม่มีแถวให้ย่อ -> ข้อความเดิม"""
    def overflow(self, letters):
        def fake_render(jobs, **kw):
            return [dict(src=j["src"], kind=j["kind"], docx=None, pdf=None, doc=None, notes=j["notes"], error="")
                    for j in jobs]
        entries = [dict(src=str(i), letter=L, outdir=Path("."), stem=str(i), notes=[]) for i, L in enumerate(letters)]
        with mock.patch.object(layout.render, "render", fake_render), \
                mock.patch.object(layout, "letter_pages", lambda res, attach=(): 2):
            res = layout.render_letters(entries, fmt="pdf", log=lambda *a: None)
        for r in res:
            self.assertEqual(len(fixes(r["notes"])), 1)
        return [r["notes"][-1] for r in res]

    def letters(self, attached):
        out = [en_letter(), en_letter(kind="approve"), en_letter(lang="th", rows=list(TH_ROWS)),
               en_letter(lang="th", kind="approve", rows=list(TH_ROWS))]
        for L in out if attached else ():
            use_attachment(L)
        return out

    def test_not_attached_th_and_en_get_hint(self):
        for note in self.overflow(self.letters(attached=False)):
            self.assertEqual(note, FIX_NOTE + ATTACH_HINT)

    def test_already_attached_th_and_en_keep_old_text(self):
        letters = self.letters(attached=True)
        self.assertIn(ATTACHMENT_TEXT["en"], dict(letters[0].rows).values())
        self.assertIn(ATTACHMENT_TEXT["th"], dict(letters[2].rows).values())
        for note in self.overflow(letters):
            self.assertEqual(note, FIX_NOTE + EDIT_WORD)

    def test_no_rows_to_shorten_keeps_old_text(self):
        letters = [en_letter(rows=[("COURSE", "TEST501 SAMPLE COURSE")]), en_letter(rows=[]),
                   en_letter(lang="th", rows=[("วิชา", "TEST501 วิชาสมมติ")])]
        for note in self.overflow(letters):
            self.assertEqual(note, FIX_NOTE + EDIT_WORD)

    def test_attachment_helps_reads_letter_only(self):
        self.assertTrue(attachment_helps(en_letter()))
        L = en_letter(lang="th", rows=list(TH_ROWS))
        self.assertTrue(attachment_helps(L))
        self.assertEqual(L.rows, TH_ROWS)          # ตรวจแล้วไม่แก้หนังสือจริง
        use_attachment(L)
        self.assertFalse(attachment_helps(L))
        self.assertFalse(attachment_helps(en_letter(rows=[("COURSE", "TEST501 SAMPLE COURSE")])))

    def test_one_page_no_note(self):
        def fake_render(jobs, **kw):
            return [dict(src=j["src"], kind=j["kind"], docx=None, pdf=None, doc=None, notes=j["notes"], error="")
                    for j in jobs]
        with mock.patch.object(layout.render, "render", fake_render), \
                mock.patch.object(layout, "letter_pages", lambda res, attach=(): 1):
            res = layout.render_letters([dict(src="a", letter=en_letter(), outdir=Path("."), stem="a", notes=[])],
                                        fmt="pdf", log=lambda *a: None)
        self.assertEqual(res[0]["notes"], [])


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


class CourseAndSigner(base.Sandbox):
    """ชื่อวิชาภาษาอังกฤษไม่พบ (หนังสือไทยใช้ชื่อไทย) / ผู้ลงนามที่เลือกไม่มีชื่ออังกฤษ = ต้องแก้"""
    def test_thai_course_name_not_found(self):
        from doctypes.bt31.letter import Letter
        L = Letter(lang="th", rows=[("TEST599", "วิชาสมมติไม่มีชื่ออังกฤษ")])
        notes = export.normalize(L, {})
        self.assertEqual(notes, [FIX_NOTE + "ไม่พบชื่อวิชาภาษาอังกฤษของ TEST599 (ใช้ชื่อภาษาไทย) — "
                                 "แปลงหนังสือเชิญของวิชานี้ก่อน หรือเพิ่มใน courses.json"])
        self.assertEqual(export.normalize(Letter(lang="th", rows=[("TEST599", "วิชาสมมติ")]), {"TEST599": "SAMPLE"}), [])

    def test_signer_without_english(self):
        import json
        from doctypes.bt31 import letter
        from doctypes.bt31.letter import Letter
        data = {**base.SIGNERS, "th": ["(อาจารย์ สมมติ ไม่มีอังกฤษ)", "ตำแหน่งสมมติ"]}  # allow-name
        (self.tmp / "signers.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        notes = letter.use_signer(Letter(lang="en", signature=["Sincerely yours", "(Dr. File Signer)"]), "th-local")
        self.assertEqual(len(notes), 1)
        self.assertTrue(notes[0].startswith(FIX_NOTE + "ผู้ลงนามที่เลือก “"))
        self.assertTrue(notes[0].endswith("หนังสือภาษาอังกฤษคงผู้ลงนามตามไฟล์"))
        _, notes, _ = letter.en_signer("th-local")
        self.assertTrue(notes[0].startswith(FIX_NOTE + "ผู้ลงนามที่เลือก “"))
        self.assertEqual(notes[0].count(FIX_NOTE), 1)


if __name__ == "__main__":
    unittest.main()
