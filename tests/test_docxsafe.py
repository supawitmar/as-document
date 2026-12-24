# -*- coding: utf-8 -*-
"""ไฟล์ .docx ที่ดึงของจากภายนอกต้องไม่ถูกส่งให้ Word (core.docxsafe) — ไฟล์ทดสอบสร้างในเทสต์ทั้งหมด"""
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core import render  # noqa: E402
from core.docxsafe import UnsafeDocx, safe_copy  # noqa: E402

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG = "http://schemas.openxmlformats.org/package/2006/relationships"


def rels(*items):
    return f'<?xml version="1.0"?><Relationships xmlns="{PKG}">' + "".join(
        f'<Relationship Id="r{i}" Type="{R}/{kind}" Target="{target}"{" TargetMode=" + chr(34) + "External" + chr(34) if ext else ""}/>'
        for i, (kind, target, ext) in enumerate(items)) + "</Relationships>"


def document(body=""):
    return f'<?xml version="1.0"?><w:document xmlns:w="{W}"><w:body><w:p><w:r><w:t>ทดสอบ</w:t></w:r></w:p>{body}</w:body></w:document>'


class SafeCopy(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.dir = Path(self.t.name)
        self.addCleanup(self.t.cleanup)

    def docx(self, **parts):
        f = self.dir / "in.docx"
        files = {"word/document.xml": document(), "word/_rels/document.xml.rels": rels(("styles", "styles.xml", False))}
        files.update({k.replace("__", "/"): v for k, v in parts.pop("files", {}).items()})
        with zipfile.ZipFile(f, "w") as z:
            for k, v in files.items():
                z.writestr(k, v)
        return f

    def copy(self, files=None):
        out = self.dir / "out.docx"
        safe_copy(self.docx(files=files or {}), out)
        with zipfile.ZipFile(out) as z:
            return {n: z.read(n) for n in z.namelist()}

    def refused(self, files):
        with self.assertRaises(UnsafeDocx) as c:
            self.copy(files)
        self.assertFalse((self.dir / "out.docx").exists())
        return str(c.exception)

    def test_normal_file_is_copied_unchanged(self):
        src = self.docx()
        out = self.copy()
        with zipfile.ZipFile(src) as z:
            self.assertEqual(out, {n: z.read(n) for n in z.namelist()})

    def test_hyperlink_is_allowed(self):
        self.copy({"word/_rels/document.xml.rels": rels(("hyperlink", "https://example.com", True))})

    def test_external_template_is_removed(self):
        out = self.copy({
            "word/settings.xml": f'<w:settings xmlns:w="{W}" xmlns:r="{R}"><w:zoom w:percent="100"/><w:attachedTemplate r:id="r0"/></w:settings>',
            "word/_rels/settings.xml.rels": rels(("attachedTemplate", "http://127.0.0.1/t.dotm", True))})
        self.assertNotIn(b"attachedTemplate", out["word/settings.xml"] + out["word/_rels/settings.xml.rels"])
        self.assertNotIn(b"127.0.0.1", b"".join(out.values()))
        self.assertIn(b"zoom", out["word/settings.xml"])

    def test_external_content_is_refused(self):
        for kind in ("image", "oleObject", "subDocument", "frame"):
            for target in ("http://127.0.0.1/x", "file://server/share/x"):
                msg = self.refused({"word/_rels/document.xml.rels": rels((kind, target, True))})
                self.assertIn("ภายนอก", msg)
        self.refused({"word/_rels/header1.xml.rels": rels(("image", "http://127.0.0.1/x", True))})

    def test_embedded_foreign_content_is_refused(self):
        self.refused({"word/_rels/document.xml.rels": rels(("aFChunk", "x.html", False))})
        self.refused({"word/_rels/document.xml.rels": rels(("vbaProject", "vbaProject.bin", False))})

    def test_fields_that_load_other_files_are_refused(self):
        split = '<w:p><w:r><w:instrText> INCLUDE</w:instrText></w:r><w:r><w:instrText>PICTURE "http://127.0.0.1/x"</w:instrText></w:r></w:p>'
        self.refused({"word/document.xml": document(split)})
        self.refused({"word/document.xml": document('<w:fldSimple w:instr="DDEAUTO cmd x"/>')})
        self.copy({"word/document.xml": document('<w:fldSimple w:instr=" PAGE "/><w:p><w:r><w:instrText>HYPERLINK "https://a"</w:instrText></w:r></w:p>')})

    def test_broken_or_odd_files(self):
        bad = self.dir / "in.docx"
        bad.write_bytes(b"not a zip")
        with self.assertRaises(UnsafeDocx):
            safe_copy(bad, self.dir / "out.docx")
        self.refused({"word/document.xml": '<!DOCTYPE x [<!ENTITY a "b">]>' + document()[21:]})

    def test_render_never_sends_unsafe_file_to_word(self):
        good, sent = self.dir / "good.docx", []
        self.docx().replace(good)
        bad = self.docx(files={"word/_rels/document.xml.rels": rels(("image", "http://127.0.0.1/x", True))})

        def fake(jobs):
            sent.extend(jobs)
            for j in jobs:
                Path(j["pdf"]).write_bytes(b"%PDF")
            return {j["in"]: "" for j in jobs}

        def entry(src):
            return dict(src=src, source=src, outdir=self.dir / "o", stem=src.stem, kind="", notes=[])

        saved, render.word_convert = render.word_convert, fake
        try:
            r = render.render([entry(bad), entry(good)], fmt="pdf", log=lambda m: None)
            only_bad = render.render([entry(bad)], fmt="pdf", log=lambda m: None)
        finally:
            render.word_convert = saved
        self.assertEqual(len(sent), 1)
        self.assertIn("ภายนอก", r[0]["error"])
        self.assertIsNone(r[0]["pdf"])
        self.assertEqual((r[1]["error"], r[1]["pdf"].name), ("", "good.pdf"))
        self.assertTrue(only_bad[0]["error"])


class WordScript(unittest.TestCase):
    def test_macros_are_disabled_before_any_file_is_opened(self):
        ps = (ROOT / "assets" / "to_docx.ps1").read_text(encoding="utf-8")
        self.assertLess(ps.index("$word.AutomationSecurity = 3"), ps.index("Documents.Open("))


if __name__ == "__main__":
    unittest.main()
