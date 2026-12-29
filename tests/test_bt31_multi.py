# -*- coding: utf-8 -*-
"""บฑ.31 แท็บทำหลายฉบับ: modes/slots ใหม่, คีย์ "pair" จับคู่หนังสือเชิญ-ขออนุมัติ, PDF หน้า บฑ.31 ถูกปฏิเสธ
ข้อความทั้งหมดเป็นข้อความสมมติ ไม่เปิด Word"""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))
sys.path.insert(0, str(ROOT))

from doctypes.bt31 import APPROVE_TOGGLE, ATTACHMENT, DOCTYPE, Bt31, eform  # noqa: E402
from test_bt31_thai_en import TH_EXPORT, en_export  # noqa: E402
from test_bt31_wordfile import docx, letter  # noqa: E402

NAME = "อาจารย์ สมปอง ทดสอบ"  # allow-name
TH_APPROVE = (TH_EXPORT.replace("เรื่อง ขอเรียนเชิญเป็นอาจารย์ผู้สอน", "เรื่อง ขออนุมัติเชิญอาจารย์พิเศษ")
              .replace(f"เรียน {NAME}", "เรียน คณบดีคณะสมมติ")
              .replace("บัณฑิตวิทยาลัย มหาวิทยาลัยมหิดล ได้พิจารณาเห็นว่าท่านมีประสบการณ์",
                       f"บัณฑิตวิทยาลัย ขอเรียนเชิญ {NAME} จากคณะสมมติ เป็นอาจารย์พิเศษ"))


class Manifest(unittest.TestCase):
    def test_modes(self):
        modes = DOCTYPE.ui["modes"]
        self.assertEqual([m["id"] for m in modes], ["export", "multi"])
        self.assertEqual(modes[0]["label"], "ทำทีละฉบับ")
        self.assertEqual([x.get("slot") for x in modes[0]["summary"]], ["invite", "approve", "schedule"])
        self.assertEqual(modes[1], {"id": "multi", "label": "ทำหลายฉบับ", "icon": "users"})

    def test_slots(self):
        slots = {s["id"]: s for s in DOCTYPE.ui["slots"]}
        self.assertEqual(list(slots), ["invite", "approve", "schedule", "multi"])
        self.assertEqual(slots["schedule"]["mode"], "export")
        self.assertEqual(slots["multi"]["mode"], "multi")
        self.assertEqual(slots["multi"]["accept"], slots["invite"]["accept"])
        b = slots["multi"]["batch"]
        self.assertEqual((b["main"], b["partner"], b["partner_option"], b["attach_option"], b["attach_pick"]),
                         ("invite", "approve", APPROVE_TOGGLE, ATTACHMENT, "schedule"))
        for s in slots.values():
            self.assertIn(s["pick"], DOCTYPE.pickers)
        self.assertIn(b["attach_pick"], DOCTYPE.pickers)
        self.assertEqual((b["max"], b["folder"]), (5, "บฑ.31"))
        self.assertIn("ไม่เกิน 5 รายการ", slots["multi"]["desc"])
        self.assertNotIn("max_files", slots["multi"])
        for sid in ("invite", "approve", "schedule"):        # แท็บทำทีละฉบับ: ช่องละ 1 ไฟล์
            self.assertEqual(slots[sid]["max_files"], 1, sid)
        self.assertTrue(slots["invite"]["zone_desc"].startswith("ครั้งละ 1 ฉบับ"))
        self.assertNotIn("ทุกฉบับ", slots["schedule"]["desc"])
        self.assertEqual(b["partner_effect"], {"lang": "th", "on": "มีประโยคแจ้งผู้บังคับบัญชา",
                                               "off": "ไม่มีประโยคแจ้งผู้บังคับบัญชา"})
        self.assertNotIn("pdf", DOCTYPE.pickers)
        self.assertNotIn("บฑ.31", DOCTYPE.drop_hint)


class Pair(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def info(self, src, name="Export (1).doc"):
        f = self.tmp / name
        f.write_text(src, encoding="utf-8")
        return DOCTYPE.inspect(f)

    def test_invite_and_approve_same_key(self):
        inv, app = self.info(TH_EXPORT, "a.doc"), self.info(TH_APPROVE, "b.doc")
        self.assertEqual((inv["slot"], app["slot"]), ("invite", "approve"))
        self.assertEqual(inv["pair"], f"บฑ.31 TEST 501 {NAME}")
        self.assertEqual(inv["pair"], app["pair"])

    def test_different_course_or_language_differs(self):
        th = self.info(TH_EXPORT, "a.doc")["pair"]
        other = self.info(TH_EXPORT.replace("TEST501", "TEST502"), "b.doc")["pair"]
        en = self.info(en_export("Dr. Sample Person", "Room 101"), "c.doc")["pair"]
        self.assertEqual(en, "GR.31 TEST 501 Dr. Sample Person")
        self.assertEqual(len({th, other, en}), 3)

    def test_unknown_name_or_kind_no_key(self):
        no_name = self.info(TH_EXPORT.replace(f"เรียน {NAME}", "เรียน "), "a.doc")
        approve_no_name = self.info(TH_APPROVE.replace(f"ขอเรียนเชิญ {NAME} จาก", "ขอเรียนเชิญท่าน"), "c.doc")
        generic = self.info(TH_EXPORT.replace("ขอเรียนเชิญเป็นอาจารย์ผู้สอน", "แจ้งรายวิชาสมมติ"), "b.doc")
        for info, slot in ((no_name, "invite"), (approve_no_name, "approve"), (generic, "")):
            self.assertTrue(info["ok"])
            self.assertEqual((info["slot"], info["pair"]), (slot, ""))

    def test_formatted_docx_uses_file_name(self):
        good = docx(self.tmp / f"หนังสือขออนุมัติ บฑ.31 TEST 501 {NAME}.docx", letter("ขออนุมัติอาจารย์พิเศษ"))
        other = docx(self.tmp / "หนังสือแก้แล้ว.docx", letter("ขออนุมัติอาจารย์พิเศษ"))
        self.assertEqual(DOCTYPE.inspect(good)["pair"], f"บฑ.31 TEST 501 {NAME}")
        self.assertEqual(DOCTYPE.inspect(other)["pair"], "")
        self.assertEqual(DOCTYPE.inspect(good)["pair"], self.info(TH_EXPORT)["pair"])

    def test_pair_key(self):
        self.assertEqual(Bt31.pair_key("หนังสือเชิญ  GR.31 TEST 522   Dr. Sample  Person"), "GR.31 TEST 522 Dr. Sample Person")
        for stem in ("หนังสือ บฑ.31 TEST 501 ชื่อสมมติ", "หนังสือเชิญ บฑ.31  ชื่อสมมติ", "หนังสือเชิญ บฑ.31 TEST 501", ""):
            self.assertEqual(Bt31.pair_key(stem), "", stem)

    def test_refused_file_no_key(self):
        self.assertEqual(Bt31.pair_of({"ok": False, "outputs_preview": [f"หนังสือเชิญ บฑ.31 TEST 501 {NAME}"]}), "")


class PdfFiles(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.pdf = Path(self._tmp.name) / "x.pdf"
        import pymupdf
        with pymupdf.open() as doc:
            doc.new_page()
            doc.new_page()
            doc.save(str(self.pdf))

    def tearDown(self):
        self._tmp.cleanup()

    def test_eform_refused(self):
        with mock.patch.object(eform, "is_form", lambda p: True):
            info = DOCTYPE.inspect(self.pdf)
        self.assertFalse(info["ok"])
        self.assertEqual(info["slot"], "schedule")
        self.assertIn("ใช้ไฟล์ Export", info["reason"])

    def test_other_pdf_is_schedule(self):
        with mock.patch.object(eform, "is_form", lambda p: False):
            info = DOCTYPE.inspect(self.pdf)
        self.assertTrue(info["ok"])
        self.assertEqual((info["slot"], info["subtitle"]), ("schedule", "ตารางสอน 2 หน้า"))


if __name__ == "__main__":
    unittest.main()
