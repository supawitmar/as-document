# -*- coding: utf-8 -*-
"""บฑ.31 ไฟล์ Word: หนังสือ บฑกศ.39 (ถอดออกจากโปรแกรมแล้ว) ถูกปฏิเสธทั้งไฟล์ดิบและไฟล์ที่จัดแล้ว และไม่สร้างไฟล์
หนังสืออาจารย์พิเศษที่มีคำว่า "วิทยานิพนธ์" ยังรับปกติ · ข้อความทั้งหมดเป็นข้อความสมมติ ไม่เปิด Word"""
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))

from core.doctype import Job  # noqa: E402
from doctypes.bt31 import DOCTYPE, wordfile  # noqa: E402

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
FONT = '<w:rPr><w:rFonts w:ascii="TH Sarabun New" w:hAnsi="TH Sarabun New" w:cs="TH Sarabun New"/></w:rPr>'


def para(*runs, font=False):
    """runs: ข้อความแต่ละช่วง ("\n" = ขึ้นบรรทัดใหม่ใน run เดียวกัน)"""
    out = []
    for r in runs:
        parts = "<w:br/>".join(f'<w:t xml:space="preserve">{t}</w:t>' for t in r.split("\n"))
        out.append(f"<w:r>{FONT if font else ''}{parts}</w:r>")
    return "<w:p>" + "".join(out) + "</w:p>"


def docx(path: Path, paras: list) -> Path:
    xml = f'<?xml version="1.0"?><w:document xmlns:w="{W}"><w:body>{"".join(paras)}</w:body></w:document>'
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("word/document.xml", xml)
    return path


def bgks39(kind: str, font: bool) -> list:
    """หนังสือ บฑกศ.39 สมมติ — วลีตัวแยกถูกตัดข้าม run และขึ้นบรรทัดกลางวลี (เทียบโดยไม่สนช่องว่าง)"""
    subject = "ขออนุมัติแต่งตั้ง" if kind == "approve" else "ขอเชิญเป็น"
    return [para("ที่ อว 78.0/ทดสอบ", font=font), para(f"เรื่อง {subject}ผู้ทำหน้าที่ฯ", font=font),
            para("เรียน อาจารย์สมมติ ทดสอบ", font=font),  # allow-name
            para("ด้วยบัณฑิตวิทยาลัยขอเชิญท่านเป็นผู้ทำหน้าที่เพื่อ", "ให้ได้มา\nซึ่ง หัวข้อ วิทยานิพนธ์ของนักศึกษาสมมติ",
                 font=font),
            para("ขอแสดงความนับถือ", font=font)]


def adjunct(kind: str) -> list:
    subject = "ขออนุมัติอาจารย์พิเศษ" if kind == "approve" else "ขอเชิญเป็นอาจารย์พิเศษ"
    return [para("ที่ อว 78.0/ทดสอบ", font=True), para(f"เรื่อง {subject}", font=True),
            para("เรียน อาจารย์สมมติ ทดสอบ", font=True),  # allow-name
            para("ด้วยหลักสูตรขอเชิญท่านเป็นอาจารย์พิเศษ บรรยายเรื่องการเขียนวิทยานิพนธ์และหัวข้อวิจัย", font=True),
            para("ขอแสดงความนับถือ", font=True)]


def no_render(*a, **kw):
    raise AssertionError("ไม่ควรสร้างไฟล์")


class Bgks39Refused(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def cases(self):
        for kind in ("invite", "approve"):
            for font in (False, True):            # ไฟล์ดิบ / ไฟล์ที่จัดแล้ว (ฟอนต์ TH Sarabun)
                yield kind, font, docx(self.tmp / f"{kind}_{font}.docx", bgks39(kind, font))

    def test_inspect_refuses(self):
        for kind, font, f in self.cases():
            with self.subTest(kind=kind, formatted=font):
                self.assertEqual(wordfile.classify(f), "unsupported")
                for info in (wordfile.inspect(f), DOCTYPE.inspect(f)):
                    self.assertFalse(info["ok"])
                    self.assertEqual(info["reason"], wordfile.UNSUPPORTED_REASON)

    def test_formatted_would_be_accepted_without_mark(self):
        f = docx(self.tmp / "x.docx", [p.replace("ผู้ทำหน้าที่เพื่อ", "ผู้ทำหน้าที่") for p in bgks39("invite", True)])
        self.assertEqual(wordfile.classify(f), "formatted")      # ตัวแยกคือวลี ไม่ใช่โครงหนังสือ

    def test_convert_makes_nothing(self):
        cases = list(self.cases())
        jobs = [Job(id=str(i), path=f, outdir=self.tmp / "out") for i, (_, _, f) in enumerate(cases)]
        with mock.patch.object(wordfile.render, "render", no_render):
            out = DOCTYPE.convert(jobs, {}, pdf=True, extra={}, log=lambda m: None)
            self.assertEqual(wordfile.convert(cases[0][2], outdir=self.tmp / "out")["error"], wordfile.UNSUPPORTED_REASON)
        for j in jobs:
            self.assertFalse(out[j.id]["ok"])
            self.assertEqual(out[j.id]["outputs"], [])
            self.assertEqual(out[j.id]["error"], wordfile.UNSUPPORTED_REASON)
        self.assertFalse((self.tmp / "out").exists())


class AdjunctWithThesisWord(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_still_accepted(self):
        for kind in ("invite", "approve"):
            with self.subTest(kind=kind):
                f = docx(self.tmp / f"{kind}.docx", adjunct(kind))
                self.assertEqual(wordfile.classify(f), "formatted")
                info = DOCTYPE.inspect(f)
                self.assertTrue(info["ok"])
                self.assertEqual(info["kind_code"], kind)

    def test_still_converted(self):
        f = docx(self.tmp / "invite.docx", adjunct("invite"))
        seen = []

        def fake_render(entries, **kw):
            seen.extend(entries)
            return [dict(src=e["src"], kind=e["kind"], docx=None, pdf=Path("fake.pdf"), doc=None, notes=e["notes"],
                         error="") for e in entries]
        with mock.patch.object(wordfile.render, "render", fake_render):
            out = DOCTYPE.convert([Job(id="a", path=f, outdir=self.tmp)], {}, pdf=True, extra={}, log=lambda m: None)
        self.assertEqual(len(seen), 1)
        self.assertTrue(out["a"]["ok"])
        self.assertEqual(out["a"]["outputs"][0]["pdf"], Path("fake.pdf"))


if __name__ == "__main__":
    unittest.main()
