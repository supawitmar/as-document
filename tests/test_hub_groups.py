# -*- coding: utf-8 -*-
"""ทดสอบการแปลงครั้งเดียวหลายกลุ่ม (app.convert groups — แท็บ "ทำหลายฉบับ"): แต่ละกลุ่มใช้ตัวเลือก/ไฟล์แนบของตัวเอง"""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import app  # noqa: E402
from core import registry, render  # noqa: E402
from core.doctype import DocType  # noqa: E402


class FakeLetters(DocType):
    id = "zz_group_test"
    name = "หนังสือทดสอบ"
    options = {"want": False, "signer": ""}

    def __init__(self):
        self.calls = []

    def convert(self, jobs, options, pdf, extra, log=print):
        self.calls.append(([j.id for j in jobs], dict(options), dict(render.plan)))
        out = {}
        for j in jobs:
            if j.path.suffix == ".pdf":
                out[j.id] = {"ok": True, "error": "", "notes": [], "outputs": []}
                continue
            f = render.stage_dir(j.outdir, "หนังสือ", j.path, "ทดสอบ") / "หนังสือ.docx"
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(f"{j.id} want={options['want']} signer={options['signer']}", encoding="utf-8")
            out[j.id] = {"ok": True, "error": "", "notes": [], "outputs": [{"kind": "ทดสอบ", "label": "", "docx": f, "pdf": None, "doc": None}]}
        return out


class GroupTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="hubgroup_"))
        registry.discover()
        self.dt = FakeLetters()
        registry._doctypes[self.dt.id] = self.dt
        self.items = {}
        for i, ext in (("a", "doc"), ("b", "doc"), ("c", "doc"), ("s", "pdf")):
            p = self.tmp / f"{i}.{ext}"
            p.write_text(i, encoding="utf-8")
            self.items[i] = {"path": p, "doctype": self.dt.id, "origin": "upload"}
        self.patches = [mock.patch.object(app, "DOWNLOADS", self.tmp / "Downloads"), mock.patch.object(app, "STAGE", self.tmp / "stage"),
                        mock.patch.object(app, "items", self.items), mock.patch.object(app, "remember_converted", lambda p: None),
                        mock.patch("core.outputs.LEDGER", self.tmp / "ledger.json")]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        registry._doctypes.pop(self.dt.id, None)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def settings(self):
        return {"format": "docx", "dest": "same", "outdir": "", "options": {self.dt.id: {"want": False, "signer": "x"}}}

    def test_each_group_uses_its_own_options_and_companions(self):
        r = app.convert(self.dt.id, [], self.settings(), groups=[
            {"ids": ["a", "b"], "options": {"want": True}, "companions": []}, {"ids": ["s", "c"], "options": {"want": False}, "companions": ["s"]}])
        self.assertEqual([c[0] for c in self.dt.calls], [["a", "b"], ["s", "c"]])
        self.assertEqual([(c[1]["want"], c[1]["signer"]) for c in self.dt.calls], [(True, "x"), (False, "x")])
        self.assertTrue(all(r[i]["ok"] for i in "abc"))
        self.assertIn("want=True", Path(r["a"]["docx"]).read_text(encoding="utf-8"))
        self.assertIn("want=False", Path(r["c"]["docx"]).read_text(encoding="utf-8"))

    def test_same_file_name_across_groups_is_not_overwritten(self):
        r = app.convert(self.dt.id, [], self.settings(), groups=[{"ids": [i], "options": {"want": i == "a"}} for i in "abc"])
        names = [r[i]["docx"] for i in "abc"]
        self.assertEqual(len(set(names)), 3)
        for i in "abc":
            self.assertTrue(Path(r[i]["docx"]).read_text(encoding="utf-8").startswith(i + " "))

    def test_progress_counts_every_group(self):
        app.convert(self.dt.id, [], self.settings(), groups=[{"ids": ["a", "b"], "options": {}}, {"ids": ["s", "c"], "options": {}, "companions": ["s"]}])
        self.assertEqual([c[2] for c in self.dt.calls], [{"done": 0, "total": 3}, {"done": 2, "total": 3}])
        self.assertEqual(render.plan, {"done": 0, "total": 0})

    def test_without_groups_works_as_before(self):
        r = app.convert(self.dt.id, ["a", "s"], self.settings(), companions=["s"])
        self.assertEqual(self.dt.calls[0][0], ["a", "s"])
        self.assertEqual(self.dt.calls[0][2], {"done": 0, "total": 0})
        self.assertTrue(r["a"]["ok"])


if __name__ == "__main__":
    unittest.main()
