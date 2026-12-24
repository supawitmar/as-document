# -*- coding: utf-8 -*-
"""บฑ.31: ระยะเยื้องบรรทัดต่อของ เรียน/Dear (ไทย 24.6pt / อังกฤษ 27.7pt) — ชื่อทั้งหมดเป็นชื่อสมมติ"""
import re
import sys
import unittest
from unittest import mock
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.wordhtml import text_width_pt  # noqa: E402
from doctypes.bt31 import layout  # noqa: E402
from doctypes.bt31.layout import build_html, sign_gap_en  # noqa: E402
from doctypes.bt31.letter import Letter  # noqa: E402

TH_TO = "เรียน  ผู้อำนวยการโรงเรียนแพทย์ตัวอย่าง สถาบันการแพทย์สมมติ คณะแพทยศาสตร์โรงพยาบาลตัวอย่าง มหาวิทยาลัยสมมติ"
EN_TO = "Dear Director of Example School of Medicine, Sample Medical Institute, Faculty of Medicine Example Hospital"


def to_paragraph(html: str, word: str) -> str:
    return next(p for p in re.findall(r"(?s)<p class=MsoNormal[^>]*>.*?</p>", html) if f">{word}" in p)


def hang(p: str) -> tuple:
    m = re.search(r"margin-left:([\d.]+)pt;text-indent:-([\d.]+)pt", p)
    return (float(m[1]), float(m[2])) if m else None


class ToLineIndent(unittest.TestCase):
    def test_thai_hangs_under_text_after_rian(self):
        p = to_paragraph(build_html(Letter(kind="approve", lang="th", header={"to": TH_TO}), "logo.jpg"), "เรียน")
        self.assertEqual(hang(p), (24.6, 24.6))
        self.assertIn(">เรียน ผู้อำนวยการ", p)            # ช่องว่างซ้ำถูกยุบ: ระยะคงที่ใช้ได้
        self.assertAlmostEqual(text_width_pt("เรียน ", "TH Sarabun New"), 24.6, delta=0.5)

    def test_english_keeps_sample_indent(self):
        p = to_paragraph(build_html(Letter(kind="approve", lang="en", header={"to": EN_TO}), "logo.jpg"), "Dear")
        self.assertEqual(hang(p), (27.7, 27.7))


EN_ROWS = [("COURSE", "TEST501 SAMPLE COURSE"), ("TOPIC", "Sample topic"), ("PLACE", "Sample Hall, Mahidol University")]
EN_SIGN = ["Sincerely yours", "(Dr. Sample Signer)", "Deputy Dean for Sample Affairs"]
BLANK_EN = sign_gap_en()


def between_table_and(html: str, word: str) -> str:
    """ข้อความ HTML ระหว่างท้ายตารางวิชากับย่อหน้าที่เริ่มคำลงท้าย"""
    end = html.index(word)
    start = html.rindex("</table>", 0, end)
    return html[start:html.rindex("<p", 0, end)]


class SignOffGap(unittest.TestCase):
    """หนังสืออังกฤษ: ระยะก่อน "Sincerely yours" = ย่อหน้าว่าง 16pt 1 ย่อหน้า ทุกฉบับ (แทน margin-bottom 12pt เดิม)
    ล้นหน้า: ขั้น 1 ตัดย่อหน้าว่างท้าย / ขั้น 2 ระยะกลับเป็น 12pt (ไม่มีย่อหน้าปิดท้าย = margin-top 12pt เหนือลายเซ็น)"""
    CLOSING = ["We would appreciate your approval."]

    def en(self, closing, fit=0, contact=()):
        return build_html(Letter(kind="approve", lang="en", header={"to": "Dear Dean of Sample"}, body=["We request."],
                                 rows=EN_ROWS, closing=closing, signature=EN_SIGN, contact=list(contact)), "logo.jpg", fit)

    def sign_para(self, html):
        return next(p for p in re.findall(r"(?s)<p class=MsoNormal[^>]*>.*?</p>", html) if "Sincerely yours" in p)

    def test_no_closing_one_blank_line(self):
        gap = between_table_and(self.en([]), "Sincerely yours")
        self.assertEqual(gap.count("<p"), 1)
        self.assertIn(BLANK_EN, gap)

    def test_blank_line_font_matches_signature(self):
        self.assertIn('font-size:16.0pt;font-family:"TH SarabunPSK"', BLANK_EN)   # ตามไฟล์ของเจ้าของ
        self.assertNotIn("margin", BLANK_EN)
        self.assertNotIn("align", BLANK_EN)

    def test_with_closing_blank_line_replaces_margin(self):
        gap = between_table_and(self.en(self.CLOSING), "Sincerely yours")
        self.assertEqual(gap.count("<p"), 2)                     # ย่อหน้าปิดท้าย + ย่อหน้าว่าง
        self.assertTrue(gap.endswith(BLANK_EN))
        self.assertNotIn("margin-bottom:12.0pt", gap)            # ไม่บวกกับ 12pt เดิม
        self.assertIn("margin-bottom:2.3pt;text-align:justify", gap)   # ระยะเท่าฉบับที่ลายเซ็นต่อจากตาราง
        self.assertIn("We would appreciate your approval.", gap)

    def test_same_gap_with_and_without_closing(self):
        for closing in ([], self.CLOSING):
            self.assertNotIn("margin-top", self.sign_para(self.en(closing)))

    def test_fit1_drops_tail_keeps_gap(self):
        for closing in ([], self.CLOSING):
            full, fit1 = self.en(closing), self.en(closing, 1)
            self.assertEqual(between_table_and(fit1, "Sincerely yours"), between_table_and(full, "Sincerely yours"))
            self.assertEqual(fit1.split("Sincerely yours")[1].count("<p"), 0)    # ไม่มีย่อหน้าหลังลายเซ็น
            self.assertEqual(full.split("Sincerely yours")[1].count("<p"), 2)    # ย่อหน้าว่างท้าย approve (12, 14)

    def test_fit2_with_closing_back_to_12pt(self):
        gap = between_table_and(self.en(self.CLOSING, 2), "Sincerely yours")
        self.assertEqual(gap.count("<p"), 1)
        self.assertIn("margin-bottom:12.0pt", gap)
        self.assertNotIn(BLANK_EN, gap)
        self.assertNotIn("margin-top", self.sign_para(self.en(self.CLOSING, 2)))

    def test_fit2_without_closing_keeps_12pt_above_signature(self):
        html = self.en([], 2)
        self.assertEqual(between_table_and(html, "Sincerely yours").count("<p"), 0)
        self.assertIn("margin-top:12.0pt", self.sign_para(html))

    def test_signing_space_and_font_never_change(self):
        body = {re.sub(r"style='[^']*'", "", self.sign_para(self.en(c, fit), ), count=1)
                for c in ([], self.CLOSING) for fit in (0, 1, 2)}
        self.assertEqual(len(body), 1)                           # ที่ว่างลงนาม 3 บรรทัด/ฟอนต์เหมือนกันทุกขั้น
        self.assertEqual(body.pop().count("&nbsp;"), 3)

    def test_contact_kept_at_every_step(self):
        for fit in (0, 1, 2):
            self.assertIn("Contact Sample Office", self.en([], fit, contact=["Contact Sample Office"]))

    def test_no_closing_text_added(self):
        html = self.en([])
        self.assertNotIn("appreciate", html)
        self.assertNotIn("Thank you", html)

    def test_thai_unchanged(self):
        def th(closing, fit):
            return build_html(Letter(kind="approve", lang="th", header={"to": "เรียน อาจารย์ ทดสอบ"},
                                     rows=[("วิชา", "TEST501 SAMPLE COURSE")], closing=closing,
                                     signature=["ขอแสดงความนับถือ", "(อาจารย์ สมมติ ลงนาม)"]), "logo.jpg", fit)  # allow-name
        for closing in ([], ["จึงเรียนมาเพื่อโปรดทราบ"]):
            for fit in (0, 1, 2):
                html = th(closing, fit)
                self.assertNotIn(BLANK_EN, between_table_and(html, "ขอแสดงความนับถือ"))
                self.assertNotIn("margin-top", html.split("ขอแสดงความนับถือ")[0].rsplit("<p", 1)[1])



class HeadGap(unittest.TestCase):
    """อังกฤษที่ยังล้นหลังขั้น 2: ขั้น 3 บรรทัดว่างก่อนปิดท้ายเหลือ 1 / ขั้น 4 บรรทัดว่างช่วงหัวจดหมาย/เนื้อความเหลือ 6pt
    ข้อความ ฟอนต์ ระยะบรรทัดข้อความ โลโก้ หัวจดหมาย ตาราง ลายเซ็น (ที่ว่างลงนาม 3 บรรทัด) ไม่เปลี่ยน"""
    CLOSING = ["We would appreciate your approval.", "Thank you for your assistance."]

    def en(self, fit, kind="approve", closing=None):
        return build_html(Letter(kind=kind, lang="en", address=["Mahidol University"],
                                 header={"ref": "Ref.No.78.02 /", "date": "December 1, 2026", "subject": "Subject Test",
                                         "to": "Dear Dean of Sample"},
                                 body=["First body paragraph.", "Second body paragraph."], rows=EN_ROWS,
                                 closing=self.CLOSING if closing is None else closing, signature=EN_SIGN), "logo.jpg", fit)

    @staticmethod
    def paras(html):
        return re.findall(r"(?s)<p class=MsoNormal[^>]*>.*?</p>", html)

    @staticmethod
    def text(html):
        return re.sub(r"\s+", " ", re.sub(r"<[^>]+>|&nbsp;", " ", html.split("<body", 1)[1])).strip()

    def closing_paras(self, html):
        return [p for p in self.paras(html) if "appreciate" in p or "Thank you for your" in p]

    def test_fit3_one_blank_before_closing(self):
        self.assertEqual(self.closing_paras(self.en(2))[0].count("<br>"), 4)     # approve: 2 บรรทัดว่าง + ระหว่างย่อหน้า 2
        p3 = self.closing_paras(self.en(3))[0]
        self.assertEqual(p3.count("<br>"), 3)
        self.assertRegex(p3, r"'><br>\n&nbsp;")                                 # เหลือบรรทัดว่างเดียวก่อนปิดท้าย
        self.assertNotRegex(p3, r"<br>\n<br>\n&nbsp;{13}We would")
        self.assertEqual(layout.tight_margin(self.en(2, kind="invite")), self.en(3, kind="invite"))  # invite มี 1 บรรทัดอยู่แล้ว ต่างแค่ขอบล่าง

    def test_fit4_blank_lines_become_6pt(self):
        html = self.en(4)
        dear = next(p for p in self.paras(html) if ">Dear " in p)
        self.assertIn("margin-top:6.0pt;margin-left:27.7pt;text-indent:-27.7pt", dear)
        self.assertNotIn("&nbsp;<o:p>", html.split(">Dear ")[0].rsplit("Subject Test", 1)[1])  # ไม่มีย่อหน้าว่างก่อน Dear
        body = [p for p in self.paras(html) if "body paragraph" in p]
        closing = self.closing_paras(html)
        self.assertEqual((len(body), len(closing)), (2, 2))
        for p in body + closing:
            self.assertIn("margin-top:6.0pt", p)
            self.assertNotIn("<br>", p)
        self.assertIn("margin-bottom:12.0pt", closing[-1])                       # ระยะก่อนลายเซ็นเท่าขั้น 2
        self.assertNotIn("margin-bottom", closing[0])
        self.assertGreaterEqual(layout.EN_SECTION_GAP, 6)

    def test_fit4_keeps_text_fonts_and_fixed_parts(self):
        two, four = self.en(2), self.en(4)
        self.assertEqual(self.text(two), self.text(four))
        fonts = lambda h: sorted(set(re.findall(r"font-size:[\d.]+pt;font-family:[^;']+", h)))  # noqa: E731
        self.assertEqual(fonts(two), fonts(four))
        self.assertNotIn("line-height", four.split("<body", 1)[1])
        for key in ("<img", "Ref.No.78.02", "Sincerely yours"):
            self.assertEqual(next(p for p in self.paras(two) if key in p), next(p for p in self.paras(four) if key in p))
        self.assertEqual(two[two.index("<table"):two.rindex("</table>")], four[four.index("<table"):four.rindex("</table>")])

    def test_fit4_without_closing(self):
        html = self.en(4, closing=[])
        self.assertIn("margin-top:12.0pt", next(p for p in self.paras(html) if "Sincerely yours" in p))
        self.assertEqual(self.closing_paras(html), [])


class TightBottomMargin(unittest.TestCase):
    """ขั้น 3–4 ของหนังสืออังกฤษ: ขอบล่างของหน้า 20pt เฉพาะฉบับนั้น (word_head ตั้ง 0) — ขั้น 0–2 และหนังสือไทยคง 0"""
    MARGIN = re.compile(r"@page WordSection1\s*\{[^}]*?margin:72\.0pt 72\.0pt (\S+) 72\.0pt;")

    def bottom(self, html):
        found = self.MARGIN.findall(html)
        self.assertEqual(len(found), 1)
        return found[0]

    def en(self, fit):
        return build_html(Letter(kind="approve", lang="en", header={"to": "Dear Dean of Sample"}, body=["We request."],
                                 rows=EN_ROWS, closing=["We would appreciate your approval."], signature=EN_SIGN),
                          "logo.jpg", fit)

    def test_word_head_margin_found(self):
        # ถ้า assets/word_head.html เปลี่ยนจนหาข้อความขอบไม่พบ เทสต์นี้ต้องล้ม (โปรแกรมจะปิดขั้น 3–4 แทนการบีบโดยไม่มีขอบกัน)
        self.assertTrue(layout.tight_margin_ok(), "หาขอบ @page WordSection1 'margin:72.0pt 72.0pt 0cm 72.0pt;' ใน word_head ไม่พบ")
        self.assertEqual(layout.EN_TIGHT_BOTTOM, 20)

    def test_only_steps_3_and_4(self):
        self.assertEqual([self.bottom(self.en(f)) for f in range(5)], ["0cm", "0cm", "0cm", "20.0pt", "20.0pt"])
        th = Letter(kind="approve", lang="th", header={"to": "เรียน อาจารย์ ทดสอบ"}, rows=[("วิชา", "TEST501 SAMPLE")],
                    closing=["จึงเรียนมาเพื่อโปรดทราบ"], signature=["ขอแสดงความนับถือ", "(อาจารย์ สมมติ ลงนาม)"])  # allow-name
        self.assertEqual({self.bottom(build_html(th, "logo.jpg", f)) for f in range(5)}, {"0cm"})

    def test_margin_change_touches_nothing_else(self):
        three = self.en(3)
        self.assertEqual(layout.tight_margin(three), three)                           # แทนครั้งเดียว ไม่ซ้อน
        self.assertEqual(three.replace("20.0pt 72.0pt;", "0cm 72.0pt;", 1),
                         re.sub(r"(@page WordSection1\s*\{[^}]*?margin:72\.0pt 72\.0pt )20\.0pt", r"\g<1>0cm", three))

    def test_head_changed_disables_steps_3_4(self):
        self.assertFalse(layout.tight_margin_ok("@page WordSection1 {size:595.3pt 841.9pt; margin:1in;}"))
        L = Letter(kind="approve", lang="en")
        with mock.patch.object(layout, "tight_margin_ok", lambda head=None: False):
            self.assertEqual(layout.fit_steps(L), layout.EN_KEEP_FIT)
        self.assertEqual(layout.fit_steps(L), layout.EN_FIT_STEPS)


if __name__ == "__main__":
    unittest.main()
