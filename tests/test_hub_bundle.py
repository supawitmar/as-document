# -*- coding: utf-8 -*-
"""แท็บหลายฉบับ: โฟลเดอร์ละรายการ + ZIP ของรอบ (core/bundle.py, app.convert_bundle)"""
import shutil
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import app
from core import outputs
from core.bundle import ENTRY_MAX, NAME_MAX, Bundle, entry_names


class FakeType:
    """สร้างไฟล์ชื่อ <ต้นฉบับ>.docx ที่มีตัวเลือกอยู่ในเนื้อไฟล์ — ต้นฉบับชื่อ bad* = สร้างไม่ได้"""
    id, name, ui = "fake", "ทดสอบ", {"slots": [{"id": "multi", "batch": {"max": 5, "folder": "บฑ.31"}}]}

    def convert(self, jobs, options, pdf, extra, log=None):
        out = {}
        for j in jobs:
            if j.path.stem.startswith("bad"):
                out[j.id] = {"ok": False, "error": "x", "notes": [], "outputs": []}
                continue
            f = j.outdir / f"{j.path.stem}.docx"
            f.write_text(str(options.get("want")), encoding="utf-8")
            out[j.id] = {"ok": True, "error": "", "notes": [], "outputs": [{"kind": "k", "label": "", "docx": f, "pdf": None, "doc": None}]}
        return out


class BundleTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.out = self.dir / "out"
        self.items = {}
        for p in (mock.patch.object(app, "items", self.items), mock.patch.object(app, "bundles", {}),
                  mock.patch.object(app, "allowed", set()), mock.patch.object(app, "STAGE", self.dir / "stage"),
                  mock.patch.object(app, "HISTORY_FILE", self.dir / "h.json"),
                  mock.patch.object(outputs, "LEDGER", self.dir / "l.json"),
                  mock.patch.object(app.registry, "get", lambda _id: FakeType())):
            p.start()
            self.addCleanup(p.stop)

    def add(self, iid, name=None, pair=""):
        p = self.dir / f"{iid}_src" / f"{name or iid}.doc"
        p.parent.mkdir()
        p.write_text("x")
        self.items[iid] = {"path": p, "origin": "upload", "doctype": "fake", "info": {"pair": pair}}

    def go(self, rows, ids=None, want=False, rid=None, out=None):
        """rows: {รายการ: [ไฟล์]} · ids: ไฟล์ที่สร้างรอบนี้ (ไม่ระบุ = ทั้งหมด)"""
        ids = ids or [i for v in rows.values() for i in v]
        return app.convert_bundle("fake", {"groups": [{"ids": ids, "options": {"want": want}, "companions": []}],
                                           "bundle": {"id": rid, "rows": [{"key": k, "ids": v} for k, v in rows.items()]}},
                                  {"dest": "folder", "outdir": str(out or self.out), "format": "docx", "options": {}})

    def zipped(self, r):
        with zipfile.ZipFile(r["bundle"]["zip"]) as z:
            self.assertIsNone(z.testzip())
            return {n: z.read(n).decode() for n in z.namelist()}

    def loose(self, r):
        d = Path(r["bundle"]["dir"])
        return sorted(p.relative_to(d).as_posix() for p in d.rglob("*") if p.is_file() and p.suffix != ".zip")

    def test_one_folder_per_row(self):
        for i in range(1, 6):
            self.add(f"i{i}", pair=f"บฑ.31 TEST 50{i} สมชาย ใจดี")
        self.add("a1")
        r = self.go({"i1": ["i1", "a1"], **{f"i{i}": [f"i{i}"] for i in range(2, 6)}})
        names = sorted(self.zipped(r))
        self.assertEqual(len({n.split("/")[0] for n in names}), 5)
        self.assertEqual([n for n in names if "501" in n], ["บฑ.31 TEST 501 สมชาย ใจดี/a1.docx", "บฑ.31 TEST 501 สมชาย ใจดี/i1.docx"])
        self.assertEqual(self.loose(r), names)                       # โฟลเดอร์กับ ZIP ตรงกัน
        self.assertEqual((r["bundle"]["rows"], r["bundle"]["files"]), (5, 6))
        self.assertTrue(app.is_allowed(Path(r["bundle"]["zip"])))

    def test_more_than_max_refused(self):
        for i in range(6):
            self.add(f"i{i}")
        with self.assertRaisesRegex(ValueError, "ไม่เกิน 5"):
            self.go({f"i{i}": [f"i{i}"] for i in range(6)})
        self.assertFalse(self.out.exists())

    def test_same_lecturer_and_course_twice(self):
        for i in ("i1", "i2"):
            self.add(i, name="same", pair="บฑ.31 TEST 501 สมชาย ใจดี")
        self.assertEqual(sorted(self.zipped(self.go({"i1": ["i1"], "i2": ["i2"]}))),
                         ["บฑ.31 TEST 501 สมชาย ใจดี (2)/same.docx", "บฑ.31 TEST 501 สมชาย ใจดี/same.docx"])

    def test_remake_one_row_keeps_the_rest(self):
        self.add("i1"), self.add("i2")
        rows = {"i1": ["i1"], "i2": ["i2"]}
        a = self.go(rows)
        b = self.go(rows, ids=["i1"], want=True, rid=a["bundle"]["id"])
        self.assertEqual(a["bundle"]["zip"], b["bundle"]["zip"])
        self.assertEqual(self.zipped(b), {"i1/i1.docx": "True", "i2/i2.docx": "False"})

    def test_unticked_partner_is_removed_unless_edited(self):
        for edited in (False, True):
            for i in ("i1", "a1"):
                self.items.pop(i, None)
                shutil.rmtree(self.dir / f"{i}_src", True)
                self.add(i)
            a = self.go({"i1": ["i1", "a1"]})
            if edited:
                (Path(a["bundle"]["dir"]) / "i1" / "a1.docx").write_text("แก้เอง", encoding="utf-8")
            b = self.go({"i1": ["i1"]}, rid=a["bundle"]["id"])
            self.assertEqual(list(self.zipped(b)), ["i1/i1.docx"])
            self.assertEqual(self.loose(b), ["i1/a1.docx", "i1/i1.docx"] if edited else ["i1/i1.docx"])

    def test_row_taken_off_the_screen_keeps_its_files(self):
        self.add("i1"), self.add("i2"), self.add("i3")
        a = self.go({"i1": ["i1"], "i2": ["i2"]})
        del self.items["i1"]
        b = self.go({"i2": ["i2"], "i3": ["i3"]}, ids=["i3"], rid=a["bundle"]["id"])
        self.assertEqual(sorted(self.zipped(b)), ["i2/i2.docx", "i3/i3.docx"])
        self.assertIn("i1/i1.docx", self.loose(b))

    def test_failed_row_not_in_zip(self):
        self.add("i1"), self.add("bad1")
        r = self.go({"i1": ["i1"], "bad1": ["bad1"]})
        self.assertEqual(list(self.zipped(r)), ["i1/i1.docx"])
        self.assertFalse(r["results"]["bad1"]["ok"])

    def test_nothing_made_leaves_no_folder(self):
        self.add("bad1")
        r = self.go({"bad1": ["bad1"]})
        self.assertEqual((r["bundle"]["zip"], list(self.out.iterdir())), ("", []))

    def test_new_destination_is_a_new_round(self):
        self.add("i1")
        a = self.go({"i1": ["i1"]})
        b = self.go({"i1": ["i1"]}, rid=a["bundle"]["id"], out=self.dir / "out2")
        self.assertNotEqual(a["bundle"]["id"], b["bundle"]["id"])
        self.assertTrue(Path(a["bundle"]["zip"]).exists() and Path(b["bundle"]["zip"]).is_relative_to(self.dir / "out2"))

    def test_zip_again_takes_edited_file(self):
        self.add("i1")
        a = self.go({"i1": ["i1"]})
        (Path(a["bundle"]["dir"]) / "i1" / "i1.docx").write_text("แก้เอง", encoding="utf-8")
        b = {"bundle": app.pack_bundle(a["bundle"]["id"], [{"key": "i1", "ids": ["i1"]}])}
        self.assertEqual(self.zipped(b), {"i1/i1.docx": "แก้เอง"})

    def test_entries_short_enough_for_explorer(self):
        """ชื่อเกิน 258 ไบต์แม้ไฟล์เดียว = Explorer เห็น ZIP ว่างทั้งไฟล์"""
        long, title = "ก" * NAME_MAX, "หนังสือขออนุมัติ " + "ข" * 40
        todo = [(long, [Path(f"{title}.docx"), Path(f"{title}.pdf")]), (long + "x", [Path("ค" * 150 + "1.pdf"), Path("ค" * 150 + "2.pdf")]),
                ("สั้น", [Path("a.pdf")])]
        names = [n for _, n in entry_names(todo)]
        self.assertLessEqual(max(len(n.encode("utf-8")) for n in names), ENTRY_MAX)
        self.assertEqual((len({n.casefold() for n in names}), len({n.split("/")[0] for n in names})), (5, 3))
        self.assertTrue(names[0].endswith(f"/{title}.docx"))      # ย่อโฟลเดอร์ก่อน ชื่อไฟล์ที่เจ้าของกำหนดคงเดิม
        self.assertEqual(names[-1], "สั้น/a.pdf")

    def test_names(self):
        t = time.strptime("2026-12-29 11:05", "%Y-%m-%d %H:%M")
        a, b = Bundle(self.out, "บฑ.31", now=t), Bundle(self.out, "บฑ.31", now=t)
        self.assertEqual((a.dir.name, b.dir.name), ("บฑ.31 29-12-2569 11.05", "บฑ.31 29-12-2569 11.05 (2)"))
        self.assertLessEqual(len(a.folder("x", "ก" * 200).name), NAME_MAX)
        self.assertEqual(a.folder("y", '../a:b/c').parent, a.dir)
        self.assertEqual(a.folder("z", "..").parent, a.dir)
        self.assertNotEqual(a.folder("z", ".."), a.dir)


if __name__ == "__main__":
    unittest.main()
