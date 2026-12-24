# -*- coding: utf-8 -*-
"""ทดสอบการเลือกช่วงข้อความที่ห้ามตัดบรรทัด (core/wordbreak.py) — ไม่เปิด Word"""
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import app  # noqa: E402
from core import render, wordbreak  # noqa: E402

TH = ("<html><head><style>p{color:red}</style></head><body><p>ขอเรียนเชิญ\n รองศาสตราจารย์ ดร. สมชาย <b>ใจดี</b> จากคณะ<br>"
      "หลักสูตร ศิลปศาสตรมหาบัณฑิต (หลักสูตรนานาชาติ) จำนวน 5 คน ห้อง 419 วันที่ 21 มกราคม 2570</p>"
      "<p>เป็นอาจารย์พิเศษสอนนักศึกษาบัณฑิตวิทยาลัย</p></body></html>")
EN = ("<body><p>Dear Associate Professor Dr. Somchai Jaidee, Master of Science (International Program) at Room 401, "
      "November 12, 2026</p></body>")


def split(html, custom=()):
    u = wordbreak.units(html, list(custom))
    return {x["t"] for x in u if not x["soft"]}, {x["t"] for x in u if x["soft"]}


class UnitTests(unittest.TestCase):
    def no_package(self):
        return mock.patch.object(wordbreak, "_tokenize", False)

    def test_rules_work_without_pythainlp(self):
        with self.no_package():
            hard, soft = split(TH)
        self.assertTrue({"ศิลปศาสตรมหาบัณฑิต", "รองศาสตราจารย์", "บัณฑิตวิทยาลัย"} <= hard)
        self.assertTrue({"สมชาย", "ใจดี"} <= hard)                       # ไม่ตัดกลางชื่อ/กลางนามสกุล
        self.assertTrue({"รองศาสตราจารย์ ดร. สมชาย", "ดร. สมชาย", "(หลักสูตรนานาชาติ)", "5 คน", "ห้อง 419",
                         "21 มกราคม 2570"} <= soft)

    def test_first_and_last_name_may_be_on_two_lines(self):
        for html in (TH, EN):
            for t in set.union(*split(html)):
                self.assertNotIn("สมชาย ใจดี", t)
                self.assertNotIn("Somchai Jaidee", t)

    def test_title_directly_before_running_text_is_not_a_name(self):
        with self.no_package():
            hard, soft = split("<body>เป็นอาจารย์พิเศษสอนนักศึกษาบัณฑิตวิทยาลัยหลักสูตร</body>")
        self.assertEqual(soft, set())
        self.assertEqual(hard, {"อาจารย์", "บัณฑิตวิทยาลัย"})

    def test_english(self):
        hard, soft = split(EN)
        self.assertTrue({"Associate Professor Dr. Somchai", "Dr. Somchai", "(International Program)", "Room 401",
                         "November 12, 2026"} <= soft)
        self.assertEqual(hard, set())

    def test_dictionary_words(self):
        if not wordbreak._thai_tokenizer():
            self.skipTest("ไม่มี pythainlp")
        hard, _ = split("<body>ทั้งนี้ได้แจ้งให้ผู้บังคับบัญชาของท่านทราบแล้ว</body>")
        self.assertIn("ผู้บังคับบัญชา", hard)

    def test_long_units_first_and_custom_words(self):
        hard, _ = split(TH, ["จากคณะ", "คำที่ไม่มีในเอกสาร"])
        self.assertIn("จากคณะ", hard)
        self.assertNotIn("คำที่ไม่มีในเอกสาร", hard)
        lengths = [len(u["t"]) for u in wordbreak.units(TH, [])]
        self.assertEqual(lengths, sorted(lengths, reverse=True))

    def test_long_parenthesis_may_break(self):
        _, soft = split("<body>(" + "ข้อความยาว" * 6 + ")</body>")
        self.assertEqual(soft, set())


class SettingTests(unittest.TestCase):
    def test_words_saved_from_panel_are_used(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "settings.json"
            with mock.patch.object(app, "SETTINGS_FILE", f), mock.patch.object(wordbreak, "SETTINGS_FILE", f):
                self.assertEqual(wordbreak.custom_words(), [])
                before = app.form_sig("x", {}, {})
                app.update_settings({"nobreak_words": ["  จาก   คณะ ", "จาก คณะ", "", "ก", "x" * 500]})
                self.assertEqual(wordbreak.custom_words(), ["จาก คณะ"])
                self.assertNotEqual(app.form_sig("x", {}, {}), before)      # ตัวอย่างเดิมต้องสร้างใหม่
                app.update_settings({"format": "pdf"})
                self.assertEqual(app.load_settings()["nobreak_words"], ["จาก คณะ"])


class RenderTests(unittest.TestCase):
    def jobs(self, entry):
        seen = []

        def fake(jobs):
            seen.extend(json.loads(json.dumps(jobs)))
            return {j["in"]: "" for j in jobs}
        with tempfile.TemporaryDirectory() as d, mock.patch.object(render, "word_convert", fake):
            render.render([dict(src=Path("a"), outdir=Path(d), stem="a", kind="", notes=[], **entry(Path(d)))], log=lambda m: None)
        return seen

    def test_built_documents_get_units_but_users_word_files_do_not(self):
        self.assertTrue(self.jobs(lambda d: {"build": lambda logo: TH})[0]["units"])
        self.assertEqual(self.jobs(lambda d: {"build": lambda logo: TH, "nobreak": False})[0]["units"], [])

        def source(d):
            with zipfile.ZipFile(d / "s.docx", "w") as z:
                z.writestr("word/document.xml", "<document/>")
            return {"source": d / "s.docx"}
        self.assertEqual(self.jobs(source)[0]["units"], [])


if __name__ == "__main__":
    unittest.main()
