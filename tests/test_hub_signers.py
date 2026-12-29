# -*- coding: utf-8 -*-
"""ชื่อผู้ลงนามเขียนแบบเดียวกันทุกประเภทเอกสาร: "ดร. กภ.ชื่อ" (เจ้าของกำหนด 29 ธ.ค. 2569)"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class SignerSpelling(unittest.TestCase):
    def test_title_spacing(self):
        files = sorted(ROOT.glob("doctypes/*/data/signers.json"))
        self.assertGreaterEqual(len(files), 3)
        found = 0
        for f in files:
            text = f.read_text(encoding="utf-8")
            found += len(re.findall(r"ดร\. กภ\.[ก-๙]", text))
            self.assertEqual(re.findall(r"ดร\.กภ\.|กภ\. ", text), [], f)
        self.assertGreaterEqual(found, 4)


if __name__ == "__main__":
    unittest.main()
