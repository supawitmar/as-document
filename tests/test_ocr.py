# -*- coding: utf-8 -*-
"""core/ocr.py: หน้าที่มีข้อความจริงไม่ต้องอ่านภาพ, หน้าภาพส่งให้ตัวอ่านครั้งเดียว, อ่านไม่ได้ต้องไม่ล้ม — ไม่เรียกตัวอ่านของ Windows จริง"""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pymupdf

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from core import ocr  # noqa: E402


class OcrTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        ocr._cache.clear()

    def pdf(self, *texts, rotate=0, name="a.pdf"):
        d = pymupdf.open()
        for t in texts:
            p = d.new_page()
            for i, line in enumerate(t.split("\n")):
                p.insert_text((72, 90 + 20 * i), line)
            p.set_rotation(rotate)
        f = Path(self.dir.name) / name
        d.save(f)
        d.close()
        return f

    def reply(self, out):
        return mock.patch.object(ocr.subprocess, "run", return_value=mock.Mock(stdout=out.encode("utf-8")))

    LONG = "\n".join(["Thesis entitled SOMETHING LONG ENOUGH TO COUNT AS REAL TEXT"] * 5)

    def test_real_text_needs_no_reader(self):
        with mock.patch.object(ocr.subprocess, "run") as run:
            page, = ocr.read_pdfs([f := self.pdf(self.LONG)])[f]
        run.assert_not_called()
        self.assertEqual((page["source"], len(page["lines"])), ("text", 5))
        self.assertTrue(0 < page["lines"][0]["y"] < 0.2)

    def test_scanned_pages_are_read_once(self):
        f = self.pdf(self.LONG, "stamp", "")
        with self.reply("P\t0\r\nL\t0.9\t0.05\tii\r\nL\t0.4\t0.1\tThesis\r\nP\t1\r\n") as run:
            pages = ocr.read_pdfs([f, f])[f]
            ocr.read_pdfs([f])
        self.assertEqual(run.call_count, 1)
        self.assertEqual([p["source"] for p in pages], ["text", "ocr", "ocr"])
        self.assertEqual(pages[1]["lines"][0], {"t": "ii", "x": 0.9, "y": 0.05})

    def test_no_reader_or_error_is_quiet_and_retried(self):
        f = self.pdf("")
        for bad in (dict(return_value=mock.Mock(stdout=b"")), dict(side_effect=subprocess.TimeoutExpired("x", 1)), dict(side_effect=OSError())):
            with mock.patch.object(ocr.subprocess, "run", **bad) as run:
                self.assertEqual(ocr.read_pdfs([f])[f], [{"source": "", "lines": []}])
            run.assert_called_once()

    def test_broken_or_missing_file(self):
        bad = Path(self.dir.name) / "bad.pdf"
        bad.write_bytes(b"x")
        gone = Path(self.dir.name) / "gone.pdf"
        self.assertEqual(ocr.read_pdfs([bad, gone]), {bad: [], gone: []})

    def test_position_follows_what_the_eye_sees(self):
        f = self.pdf(self.LONG, rotate=180)
        page, = ocr.read_pdfs([f])[f]
        self.assertGreater(page["lines"][0]["y"], 0.8)

    def test_images_are_deleted(self):
        seen = []

        def run(cmd, **kw):
            seen.append(Path(cmd[-1]))
            self.assertTrue(any(seen[0].glob("*.png")))
            return mock.Mock(stdout=b"")
        with mock.patch.object(ocr.subprocess, "run", side_effect=run):
            ocr.read_pdfs([self.pdf("")])
        self.assertFalse(seen[0].exists())


if __name__ == "__main__":
    unittest.main()
