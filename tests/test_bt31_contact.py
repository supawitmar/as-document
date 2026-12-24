# -*- coding: utf-8 -*-
"""บฑ.31 หนังสือภาษาไทย: ข้อมูลติดต่ออาจารย์ผู้รับผิดชอบวิชาใต้ลายเซ็น (เจ้าของให้ใส่กลับ 23 ธ.ค. 2569)
และการลดย่อหน้าว่างท้ายเมื่อหนังสือล้น 1 หน้า — ชื่อทั้งหมดเป็นชื่อสมมติ"""
import re
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from doctypes.bt31 import layout  # noqa: E402
from doctypes.bt31.letter import Letter  # noqa: E402

CONTACT = ["ติดต่ออาจารย์ผู้รับผิดชอบวิชา อาจารย์ ดร. สมศรี มีสุข", "โทรศัพท์ 020000000"]  # allow-name
SIGN = ["ขอแสดงความนับถือ", "(รองศาสตราจารย์ ดร. สมชาย ใจดี)", "รองคณบดีฝ่ายตัวอย่าง"]  # allow-name


def letter(kind="approve", contact=CONTACT, lang="th"):
    return Letter(kind=kind, lang=lang, address=["บัณฑิตวิทยาลัย"],
                  header={"ref": "ที่ อว 78.02 /", "date": "วันที่ 1 มกราคม 2570", "subject": "เรื่อง ทดสอบ",
                          "to": "เรียน คณบดีคณะสมมติ"},
                  body=["เนื้อหาทดสอบ"], rows=[("วิชา", "TEST501 SAMPLE COURSE")], closing=["จึงเรียนมาเพื่อทราบ"],
                  signature=list(SIGN), contact=list(contact))


def paragraphs(html):
    return re.findall(r"(?s)<p class=MsoNormal[^>]*>.*?</p>", html)


def tail(html):
    """ย่อหน้าตั้งแต่บล็อกลายเซ็นถึงท้ายเอกสาร"""
    ps = paragraphs(html)
    i = next(k for k, p in enumerate(ps) if "ขอแสดงความนับถือ" in p)
    return ps[i:]


class ContactBlock(unittest.TestCase):
    def test_printed_below_signature_left_aligned(self):
        for kind in ("invite", "approve"):
            ps = tail(layout.build_html(letter(kind), "logo.jpg"))
            block = ps[1]
            self.assertNotIn("align=", block)
            self.assertIn(layout.LH, block)
            self.assertIn(layout.FONT, block)
            text = re.sub(r"<o:p></o:p>|</?span[^>]*>|</?p[^>]*>", "", block)
            self.assertEqual(text.split("<br>\n"), [""] + CONTACT)      # เว้น 1 บรรทัดจากลายเซ็น แล้วบรรทัดละรายการ
            self.assertEqual(len(ps), 3 if kind == "approve" else 2)    # ขออนุมัติมีย่อหน้าว่างท้ายเอกสารต่อ

    def test_no_contact_no_extra_paragraph(self):
        for kind in ("invite", "approve"):
            base = layout.build_html(letter(kind, contact=[]), "logo.jpg")
            only_labels = layout.build_html(letter(kind, contact=["โทรศัพท์", "ติดต่ออาจารย์ผู้รับผิดชอบวิชา :"]),
                                            "logo.jpg")
            self.assertEqual(only_labels, base)
            self.assertNotIn("ติดต่อ", base)

    def test_label_only_line_skipped(self):
        html = layout.build_html(letter(contact=[CONTACT[0], "โทรศัพท์ -"]), "logo.jpg")
        self.assertIn(CONTACT[0], html)
        self.assertNotIn("โทรศัพท์", html)

    def test_english_has_own_fit_steps(self):
        # อังกฤษ: ขั้น 1 ตัดย่อหน้าว่างท้าย, 2 ระยะก่อนคำลงท้ายเหลือ 12pt, 3 บรรทัดว่างก่อนปิดท้ายเหลือ 1,
        #   4 บรรทัดว่างช่วงหัวจดหมาย/เนื้อความเหลือ 6pt (รายละเอียดใน test_bt31_layout.SignOffGap / HeadGap)
        L = letter(lang="en")
        self.assertEqual(layout.fit_steps(L), 4)
        self.assertEqual(len({layout.build_html(L, "logo.jpg", fit) for fit in (0, 1, 2, 3, 4)}), 5)


class FitOnePage(unittest.TestCase):
    def test_fit_drops_tail_blank_then_blank_after_closing(self):
        L = letter("approve")
        n = [len(paragraphs(layout.build_html(L, "logo.jpg", fit))) for fit in (0, 1, 2)]
        self.assertEqual(n, [n[0], n[0] - 1, n[0] - 2])
        self.assertEqual(tail(layout.build_html(L, "logo.jpg", 1))[-1], tail(layout.build_html(L, "logo.jpg"))[1])
        self.assertEqual((layout.fit_steps(L), layout.fit_steps(letter("invite"))), (2, 0))

    def test_render_letters_retries_only_overflowing_letters(self):
        calls, sizes = [], {}

        def fake_render(jobs, **kw):
            calls.append([j["stem"] for j in jobs])
            out = []
            for j in jobs:
                html = j["build"]("logo.jpg")
                out.append(dict(src=j["src"], kind=j["kind"], docx=None, pdf=None, doc=None, notes=j["notes"],
                                error="", html=html))
            return out

        # จำลองจำนวนหน้า: แต่ละฉบับล้นจนกว่าย่อหน้าจะเหลือไม่เกินค่าที่กำหนด
        def fake_pages(res, attach=()):
            return 1 if len(paragraphs(res["html"])) <= sizes[res["src"]] else 2

        full = len(paragraphs(layout.build_html(letter("approve"), "logo.jpg")))
        en_one = len(paragraphs(layout.build_html(letter("approve", lang="en"), "logo.jpg", 1)))
        en_four = len(paragraphs(layout.build_html(letter("approve", lang="en"), "logo.jpg", 4)))
        sizes.update({"fits": full, "one_step": full - 1, "never": 0, "invite": 0, "en": 0, "en_one": en_one,
                      "en_four": en_four})
        entries = [dict(src=k, letter=letter("invite" if k == "invite" else "approve", lang="en" if k.startswith("en") else "th"),
                        outdir=Path("."), stem=k, notes=[]) for k in sizes]
        saved = layout.render.render, layout.letter_pages
        layout.render.render, layout.letter_pages = fake_render, fake_pages
        try:
            res = layout.render_letters(entries, fmt="pdf", log=lambda *a: None)
        finally:
            layout.render.render, layout.letter_pages = saved
        # อังกฤษที่ยังล้นหลังขั้น 4 (en) กลับไปสร้างที่ขั้น 2 · en_four พอดีที่ขั้น 4 ใช้ผลขั้น 4
        self.assertEqual(calls, [list(sizes), ["one_step", "never", "en", "en_one", "en_four"],
                                 ["never", "en", "en_four"], ["en", "en_four"], ["en", "en_four"], ["en"]])
        en = letter("approve", lang="en")
        by_src = {r["src"]: r["html"] for r in res}
        self.assertEqual(by_src["en"], layout.build_html(en, "logo.jpg", 2))
        self.assertIn("margin:72.0pt 72.0pt 0cm 72.0pt;", by_src["en"])              # ย้อนกลับขั้น 2 = ขอบล่าง 0 ตามเดิม
        self.assertIn("margin:72.0pt 72.0pt 20.0pt 72.0pt;", by_src["en_four"])
        self.assertEqual(by_src["en_four"], layout.build_html(en, "logo.jpg", 4))
        self.assertEqual([len(paragraphs(r["html"])) for r in res[:3]], [full, full - 1, full - 2])
        overflow = {r["src"] for r in res if any("ยาวเกิน 1 หน้า" in n for n in r["notes"])}
        self.assertEqual(overflow, {"never", "invite", "en"})      # อังกฤษตรวจ 1 หน้าเหมือนไทย


class LetterPages(unittest.TestCase):
    def test_docx_pages_from_app_xml(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            p = tmp / "a.docx"
            with zipfile.ZipFile(p, "w") as z:
                z.writestr("docProps/app.xml", "<Properties><Pages>2</Pages></Properties>")
            self.assertEqual(layout.letter_pages({"docx": p}), 2)
            self.assertEqual(layout.letter_pages({"docx": tmp / "missing.docx"}), 0)
            self.assertEqual(layout.letter_pages({}), 0)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
