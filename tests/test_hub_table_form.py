# -*- coding: utf-8 -*-
"""ฟอร์มหลายแท็บ + ตาราง + ไฟล์ของ hub (ui["forms"]) ด้วยประเภทเอกสารจำลอง — ไม่เปิด Word ไม่แตะ settings.json จริง"""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import app  # noqa: E402
from core import registry  # noqa: E402
from core.doctype import DocType  # noqa: E402

TABLE = {"key": "people", "label": "รายชื่อ", "type": "table", "rows": 3, "files": {"label": "ไฟล์", "accept": [".pdf"]},
         "columns": [{"key": "sid", "label": "รหัส"}, {"key": "pages", "label": "หน้า", "readonly": True}, {"key": "name", "label": "ชื่อ"}]}


class Fake(DocType):
    id = "zz_table_test"
    name = "ตารางทดสอบ"
    ui = {"modes": [{"id": "join", "label": "รวม"}, {"id": "cut", "label": "แบ่ง"}],
          "forms": {"join": {"sections": [{"fields": [TABLE, {"key": "by", "label": "ผู้ทำ", "type": "text", "remember": True}]}]},
                    "cut": {"sections": [{"fields": [{"key": "src", "label": "ไฟล์รวม", "type": "file", "fills": True}]}]}}}

    def __init__(self):
        self.seen, self.saved = [], []

    def form_saved(self, values):
        self.saved.append(values["mode"])
        if values.get("by") == "พัง":
            raise OSError("ดิสก์เต็ม")

    def inspect(self, path):
        return {"ok": True, "reason": "", "pages": 2}

    def check_form(self, values):
        self.seen.append(values)
        errors = {f"people.{i}.sid": "รหัสต้อง 7 หลัก" for i, r in enumerate(values.get("people", [])) if r["name"] and len(r["sid"]) != 7}
        return {"ok": not errors, "errors": errors, "warnings": [], "outputs_preview": []}

    def convert_form(self, values, options, pdf, outdir, log=print):
        self.seen.append(values)
        outs = []
        for name in ("6700001", "6700002"):
            f = Path(outdir) / f"{name}.pdf"
            f.write_text(name, encoding="utf-8")
            outs.append({"kind": "หน้าลงนาม", "label": name, "docx": None, "pdf": f, "doc": None, "fixed": True, "subdir": "ชุด 1/2"})
        return {"ok": True, "error": "", "notes": [], "outputs": outs}

    def fill_form(self, key, values):
        return {"values": {"people": [{"sid": "6700001", "name": values[key]["name"]}]}, "notes": ["อ่านแล้ว"], "error": ""}


class TableFormTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="hubtable_"))
        registry.discover()
        self.dt = Fake()
        registry._doctypes[self.dt.id] = self.dt
        self.patches = [mock.patch.object(app, "SETTINGS_FILE", self.tmp / "settings.json"),
                        mock.patch.object(app, "DOWNLOADS", self.tmp / "Downloads"),
                        mock.patch.object(app, "PREVIEWS", self.tmp / "preview"),
                        mock.patch("core.outputs.LEDGER", self.tmp / "outputs.json")]
        for p in self.patches:
            p.start()
        self.file = self.tmp / "1.pdf"
        self.file.write_bytes(b"x")
        self.fid = app.register(self.file, "upload", self.dt.id)["id"]

    def tearDown(self):
        for p in self.patches:
            p.stop()
        registry._doctypes.pop(self.dt.id, None)
        app.items.pop(self.fid, None)
        app.preview_cache.pop(f"form:{self.dt.id}", None)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def settings(self, **kw):
        return {**app.load_settings(), **kw}

    def test_file_path_comes_from_the_program_not_the_page(self):
        rows = [{"sid": "6700001", "name": "SOMCHAI JAIDEE", "extra": "x", "file": {"id": self.fid, "path": "C:/Windows/win.ini", "pages": 99}},
                {"sid": "", "name": "", "file": {"id": "ไม่มีจริง", "path": "C:/Windows/win.ini"}}]
        v = app.form_values(self.dt.id, {"mode": "join", "people": rows})["people"]
        self.assertEqual((v[0]["file"]["path"], v[0]["file"]["pages"]), (self.file.resolve(), 2))
        self.assertNotIn("extra", v[0])
        self.assertIsNone(v[1]["file"])

    def test_only_listed_pdf_can_be_viewed(self):
        self.assertEqual(app.item_pdf(self.fid), self.file.resolve())
        for bad in ("", "ไม่มีจริง", "..", str(self.file)):
            self.assertIsNone(app.item_pdf(bad))
        doc = self.tmp / "a.docx"
        doc.write_bytes(b"x")
        with mock.patch.dict(app.items, {"d1": {**app.items[self.fid], "path": doc}}):
            self.assertIsNone(app.item_pdf("d1"))
        self.file.unlink()
        self.assertIsNone(app.item_pdf(self.fid))

    def test_review_gets_real_files_and_sends_only_warnings(self):
        self.assertEqual(app.form_review(self.dt.id, {"mode": "join"}), {"warnings": {}})
        self.dt.review_form = lambda v: {"warnings": {"people.0": [v["people"][0]["file"]["path"].name], "people.1": []}}
        r = app.form_review(self.dt.id, {"mode": "join", "people": [{"sid": "1", "file": {"id": self.fid}}]})
        self.assertEqual(r, {"warnings": {"people.0": ["1.pdf"]}})

    def test_file_of_another_doctype_is_not_used(self):
        app.items[self.fid]["doctype"] = "bt31"
        self.assertIsNone(app.form_values(self.dt.id, {"mode": "cut", "src": {"id": self.fid}})["src"])

    def test_bad_table_values_do_not_break(self):
        for bad in (None, "x", 5, {"a": 1}, ["x", None, {"sid": None}]):
            v = app.form_values(self.dt.id, {"mode": "join", "people": bad})["people"]
            self.assertTrue(all(set(r) == {"sid", "pages", "name", "file"} for r in v))
        self.assertEqual(len(app.form_values(self.dt.id, {"mode": "join", "people": [{}] * 50})["people"]), 3)

    def test_form_follows_mode(self):
        self.assertEqual([f["key"] for f in app.form_fields(self.dt, {"mode": "cut"})], ["src"])
        self.assertEqual([f["key"] for f in app.form_fields(self.dt, {"mode": "?"})], ["people", "by"])

    def test_error_names_the_row(self):
        r = app.form_convert(self.dt.id, {"mode": "join", "people": [{}, {"sid": "670001", "name": "SOMCHAI"}]}, self.settings())
        self.assertFalse(r["ok"])
        self.assertIn("รายชื่อ แถว 2: รหัสต้อง 7 หลัก", r["error"])

    def test_fixed_outputs_go_to_subfolder_in_every_format(self):
        for fmt in ("docx", "pdf", "both"):
            r = app.form_convert(self.dt.id, {"mode": "cut", "src": {"id": self.fid}}, self.settings(format=fmt))
            self.assertTrue(r["ok"], r)
            self.assertEqual([Path(o["pdf"]).relative_to(self.tmp / "Downloads").as_posix() for o in r["outputs"]],
                             ["ชุด 12/6700001.pdf", "ชุด 12/6700002.pdf"])
            self.assertEqual(r["manifest"]["id"], self.dt.id)

    def test_preview_is_reused_for_fixed_outputs(self):
        v = {"mode": "cut", "src": {"id": self.fid}}
        self.assertEqual(len(app.form_preview(self.dt.id, v, {})["pages"]), 2)
        made = len([s for s in self.dt.seen])
        self.assertTrue(app.form_convert(self.dt.id, v, self.settings(format="docx"))["ok"])
        self.assertEqual(len(self.dt.seen), made + 1)          # ตรวจฟอร์มอย่างเดียว ไม่สร้างใหม่
        self.assertEqual(self.dt.saved, ["cut"])               # ใช้ไฟล์จากตัวอย่างก็ต้องจำรอบ — แต่ดูตัวอย่างเฉย ๆ ไม่จำ

    def test_failed_memory_does_not_fail_the_files(self):
        r = app.form_convert(self.dt.id, {"mode": "join", "people": [], "by": "พัง"}, self.settings())
        self.assertTrue(r["ok"])
        self.assertIn("จำข้อมูลรอบนี้ไว้ไม่ได้", r["notes"][-1])

    def test_remember_only_fields_of_the_open_tab(self):
        app.form_convert(self.dt.id, {"mode": "join", "people": [], "by": "สมชาย"}, self.settings())
        app.form_convert(self.dt.id, {"mode": "cut"}, self.settings())
        self.assertEqual(app.load_settings()["form_memory"][self.dt.id], {"by": "สมชาย"})

    def test_fill_and_paste(self):
        r = app.form_fill(self.dt.id, "src", {"mode": "cut", "src": {"id": self.fid}})
        self.assertEqual((r["values"]["people"][0]["name"], r["notes"]), ("1.pdf", ["อ่านแล้ว"]))
        r = app.form_paste(self.dt.id, "people", "6700001\tSOMCHAI JAIDEE\r\n\r\n6700002\tSOMYING RAKRIAN\n")
        self.assertEqual(r["rows"], [{"sid": "6700001", "name": "SOMCHAI JAIDEE"}, {"sid": "6700002", "name": "SOMYING RAKRIAN"}])


if __name__ == "__main__":
    unittest.main()
