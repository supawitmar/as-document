# -*- coding: utf-8 -*-
"""ทดสอบประเภทเอกสาร cover_sign (เสนอลงนามหน้าปกรูปเล่มอิเล็กทรอนิกส์) — ไม่เรียก Word, PDF สร้างเองทั้งหมด, ชื่อทั้งหมดเป็นชื่อสมมติ"""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pymupdf

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core import ocr, render  # noqa: E402
from core.doctype import FIX_NOTE  # noqa: E402
from core.wordbreak import plain_lines  # noqa: E402
from doctypes.cover_sign import DOCTYPE, layout, load_data, pdfs, review, roster, rounds  # noqa: E402

NAMES = ["SOMCHAI JAIDEE", "SOMYING RAKRIAN", "MANA DEEJAI", "MANEE MEEJAI", "PITI CHUJAI"]
DATE = "2026-12-18"


def person(i: int) -> dict:
    return {"sid": f"67000{i + 1:02d}", "prog": "AAAA/M" if i % 2 == 0 else "BBBB/D",
            "name": NAMES[i % len(NAMES)] + ("" if i < len(NAMES) else " " + "ABCDEFGHIJ"[i - len(NAMES)])}


def make_pdf(path: Path, pages: list, **save) -> Path:
    """pages: [(ข้อความ, (กว้าง, สูง), rotation)]"""
    with pymupdf.open() as d:
        for text, size, rot in pages:
            p = d.new_page(width=size[0], height=size[1])
            if text:
                p.insert_text((40, 60), text)
            p.set_rotation(rot)
        d.save(str(path), **save)
    return path


def fake_render(entries, log=None, fmt=None, **kw):
    """แทน Word: ใบนำเป็น PDF ที่มีรายชื่อเป็นข้อความอังกฤษ (ฟอนต์ในตัว) ตำแหน่งเดียวกับใบนำจริง"""
    out = []
    for e in entries:
        lines = plain_lines(e["build"]("logo.jpg"))
        Path(e["outdir"]).mkdir(parents=True, exist_ok=True)
        docx, pdf = (Path(e["outdir"]) / f"{e['stem']}.{x}" for x in ("docx", "pdf"))
        docx.write_text("\n".join(lines), encoding="utf-8")
        cover_pdf(pdf, [p for ln in lines if (p := roster.person(ln)) and p["no"]])
        out.append(dict(src=e["src"], kind=e["kind"], docx=docx, pdf=pdf, doc=None, notes=e["notes"], error=""))
    return out


def cover_pdf(path: Path, people: list) -> Path:
    with pymupdf.open() as d:
        p = d.new_page(width=595.3, height=841.9)
        for n, x in enumerate(people):
            y = 326 + 18 * n
            p.insert_text((85, y), f"{x.get('no') or n + 1}.", fontsize=11)
            p.insert_text((110, y), f"{x['sid']} {x['prog']}", fontsize=11)
            p.insert_text((275, y), x["name"], fontsize=11)
        d.save(str(path))
    return path


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="cover_sign_"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        for p in (mock.patch.object(rounds, "FILE", self.tmp / "data" / "rounds.json"),
                  mock.patch.object(render, "render", side_effect=fake_render)):
            p.start()
            self.addCleanup(p.stop)

    def file(self, path: Path) -> dict:
        """ข้อมูลไฟล์แบบที่ hub ส่งให้"""
        return {"id": path.name, "name": path.name, "path": path, **DOCTYPE.inspect(path)}

    def sign_file(self, n: int, pages=2) -> dict:
        """ไฟล์หน้าลงนามของคนที่ n: หน้าแรกปกติ หน้าสองหมุน 270 และขนาดต่างกัน"""
        shapes = [((595, 842), 0), ((842, 595), 270), ((598, 843), 0)]
        return self.file(make_pdf(self.tmp / f"{n + 1}.pdf",
                                  [(f"P{n + 1}-{k + 1}", *shapes[k]) for k in range(pages)]))

    def combine_values(self, n: int) -> dict:
        rows = [{**person(i), "file": self.sign_file(i)} for i in range(n)]
        rows += [{"sid": "", "prog": "", "name": "", "file": None} for _ in range(15 - n)]
        return {"mode": "combine", "date": DATE, "students": rows}

    def split_values(self, path: Path, people: list) -> dict:
        rows = [{**{k: p[k] for k in ("sid", "prog", "name")}, "pages": ""} for p in people]
        rows += [{"sid": "", "prog": "", "name": "", "pages": ""} for _ in range(15 - len(rows))]
        return {"mode": "split", "signed": self.file(path), "round": "", "students": rows}

    def signed(self, n: int, cover=None) -> Path:
        """ไฟล์ที่ลงนามแล้ว: ใบนำ + คนละ 2 หน้า"""
        path = self.tmp / "signed.pdf"
        with pymupdf.open() as d:
            with pymupdf.open(str(cover or cover_pdf(self.tmp / "cover.pdf", [person(i) for i in range(n)]))) as c:
                d.insert_pdf(c)
            for i in range(n):
                with pymupdf.open(str(self.sign_file(i)["path"])) as s:
                    d.insert_pdf(s)
            d.save(str(path))
        return path


class Manifest(Base):
    def test_tabs_have_forms_and_known_icons(self):
        m = DOCTYPE.manifest()
        self.assertEqual((m["id"], m["color"], m["max_mb"], DOCTYPE.order), ("cover_sign", "teal", 100, 20))
        self.assertEqual([x["id"] for x in m["modes"]], ["combine", "split"])
        self.assertEqual(set(m["forms"]), {"combine", "split"})
        icons = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
        for x in [m, *m["modes"]]:
            self.assertRegex(icons, rf"(?m)^  {x['icon']}: '<")
        json.dumps(m)

    def test_hints_say_whether_word_is_used(self):
        forms = DOCTYPE.manifest()["forms"]
        self.assertIn("ไม่ใช้ Microsoft Word", forms["split"]["idle_hint"])
        self.assertIn("Microsoft Word", forms["combine"]["idle_hint"])
        self.assertTrue(all(f["busy_hint"] for f in forms.values()))

    def test_round_options_follow_saved_rounds(self):
        def options():
            fields = [f for s in DOCTYPE.manifest()["forms"]["split"]["sections"] for f in s["fields"]]
            return next(f for f in fields if f["key"] == "round")["options"]
        self.assertEqual(options(), [])
        rounds.remember(DATE, [person(0), person(1)])
        self.assertEqual(len(options()), 1)
        self.assertIn("18.12.69", options()[0])
        self.assertIn("2 คน", options()[0])


class Inspect(Base):
    def test_pages_and_unusable_files(self):
        self.assertEqual({k: self.sign_file(0)[k] for k in ("ok", "pages")}, {"ok": True, "pages": 2})
        broken = self.tmp / "broken.pdf"
        broken.write_bytes(b"not a pdf at all")
        empty = self.tmp / "empty.pdf"
        empty.write_bytes(b"")
        locked = make_pdf(self.tmp / "locked.pdf", [("x", (595, 842), 0)],
                          encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="1", owner_pw="2")
        for p, word in ((broken, "เสีย"), (empty, "เสีย"), (locked, "รหัสผ่าน")):
            r = DOCTYPE.inspect(p)
            self.assertFalse(r["ok"], p.name)
            self.assertIn(word, r["reason"])


class CheckCombine(Base):
    def errors(self, change=None, n=3) -> dict:
        v = self.combine_values(n)
        if change:
            change(v["students"], v)
        with mock.patch.object(pdfs, "inspect", side_effect=AssertionError("ห้ามเปิด PDF ซ้ำระหว่างพิมพ์")):
            return DOCTYPE.check_form(v)["errors"]

    def test_ok_and_output_names(self):
        r = DOCTYPE.check_form(self.combine_values(3))
        self.assertEqual((r["ok"], r["errors"], r["warnings"]), (True, {}, []))
        self.assertEqual([(o["name"], o["ext"]) for o in r["outputs_preview"]],
                         [("เสนอลงนามหน้าปกรูปเล่มอิเล็กทรอนิกส์ 18.12.69", "pdf"),
                          ("เสนอลงนามหน้าปกรูปเล่มอิเล็กทรอนิกส์ 18.12.69", "docx")])

    def test_empty_table_and_date(self):
        def clear(rows, v):
            rows[:] = [{"sid": "", "prog": "", "name": "", "file": None}] * 15
            v["date"] = ""
        self.assertEqual(set(self.errors(clear)), {"date", "students"})

    def test_cell_errors(self):
        cases = {
            "students.1.sid": lambda r, v: r[1].update(sid="670002"),           # 6 หลัก (เคยหลุดไปในใบนำจริง)
            "students.0.prog": lambda r, v: r[0].update(prog="AAAA"),
            "students.2.name": lambda r, v: r[2].update(name="  "),
            "students.2.sid": lambda r, v: r[2].update(sid=r[0]["sid"]),
            "students.1.file": lambda r, v: r[1].update(file=None),
            "students.0.file": lambda r, v: r[0].update(file=self.sign_file(9, pages=3)),
            "students.4.sid": lambda r, v: r.__setitem__(4, {"sid": "", "prog": "", "name": "", "file": self.sign_file(4)}),
        }
        for key, change in cases.items():
            self.assertIn(key, self.errors(change), key)
        self.assertIn("6 หลัก", self.errors(cases["students.1.sid"])["students.1.sid"])
        self.assertIn("แถว 1", self.errors(cases["students.2.sid"])["students.2.sid"])
        self.assertIn("3 หน้า", self.errors(cases["students.0.file"])["students.0.file"])

    def test_blank_row_in_the_middle(self):
        e = self.errors(lambda r, v: r[1].update(sid="", prog="", name="", file=None))
        self.assertEqual(set(e), {"students.1.sid"})

    def test_same_file_twice(self):
        e = self.errors(lambda r, v: r[2].update(file=r[0]["file"]))
        self.assertIn("students.2.file", e)

    def test_program_code_forms(self):
        for prog, ok in (("aaaa/m", True), ("AAAA / D", True), ("AAAA/X", False), ("AAA/M", False), ("AAAAM", False)):
            e = self.errors(lambda r, v: r[0].update(prog=prog))
            self.assertEqual("students.0.prog" not in e, ok, prog)

    def test_warns_when_file_number_is_not_the_row_number(self):
        v = self.combine_values(3)
        v["students"][0]["file"], v["students"][1]["file"] = v["students"][1]["file"], v["students"][0]["file"]
        r = DOCTYPE.check_form(v)
        self.assertTrue(r["ok"])
        self.assertIn("2.pdf", r["warnings"][0])


class Combine(Base):
    def test_pages_are_unchanged_and_in_row_order(self):
        v = self.combine_values(3)
        v["students"][0]["prog"] = "aaaa/m"
        r = DOCTYPE.convert_form(v, {}, False, self.tmp / "out")
        self.assertTrue(r["ok"], r["error"])
        pdf, docx = r["outputs"]
        self.assertTrue(pdf["fixed"] and docx["fixed"])
        self.assertEqual((pdf["docx"], docx["pdf"]), (None, None))
        self.assertEqual(pdf["pdf"].name, "เสนอลงนามหน้าปกรูปเล่มอิเล็กทรอนิกส์ 18.12.69.pdf")
        self.assertIn("1. 6700001 AAAA/M SOMCHAI JAIDEE", " ".join(docx["docx"].read_text(encoding="utf-8").split()))
        with pymupdf.open(str(pdf["pdf"])) as d:
            self.assertEqual(len(d), 7)
            for i in range(3):
                self.assertEqual([d[1 + 2 * i + k].get_text().strip() for k in (0, 1)], [f"P{i + 1}-1", f"P{i + 1}-2"])
                self.assertEqual([d[1 + 2 * i + k].rotation for k in (0, 1)], [0, 270])
                self.assertEqual(tuple(d[2 + 2 * i].mediabox)[2:], (842, 595))
            self.assertEqual([(t, p) for _, t, p in d.get_toc()],
                             [("ใบนำ", 1), ("1. 6700001", 2), ("2. 6700002", 4), ("3. 6700003", 6)])

    def test_stamp_form_field_and_image_survive(self):
        v = self.combine_values(1)
        path = self.tmp / "special.pdf"
        with pymupdf.open() as d:
            d.new_page(), d.new_page()
            a, b = d[0], d[1]
            a.add_stamp_annot(pymupdf.Rect(100, 100, 300, 160), stamp=0)
            w = pymupdf.Widget()
            w.field_name, w.field_type, w.field_value = "sign", pymupdf.PDF_WIDGET_TYPE_TEXT, "SIGNED"
            w.rect = pymupdf.Rect(100, 200, 300, 230)
            a.add_widget(w)
            pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 60, 40))
            for x in range(60):
                for y in range(40):
                    pix.set_pixel(x, y, (x * 4, y * 6, 90))
            b.insert_image(pymupdf.Rect(50, 50, 350, 250), stream=pix.tobytes("jpeg"))
            d.save(str(path))
        with pymupdf.open(str(path)) as d:
            before = [p.get_pixmap(dpi=72).samples for p in d]
            image = d.xref_stream_raw(d[1].get_images()[0][0])
        v["students"][0]["file"] = self.file(path)
        r = DOCTYPE.convert_form(v, {}, True, self.tmp / "out")
        with pymupdf.open(str(r["outputs"][0]["pdf"])) as d:
            self.assertEqual([p.get_pixmap(dpi=72).samples for p in d][1:], before)
            self.assertEqual(d.xref_stream_raw(d[2].get_images()[0][0]), image)      # ภาพไม่ถูกบีบซ้ำ

    def test_refuses_wrong_input_without_word(self):
        v = self.combine_values(2)
        v["students"][1]["sid"] = "670002"
        r = DOCTYPE.convert_form(v, {}, True, self.tmp / "out")
        self.assertFalse(r["ok"])
        self.assertIn("แถว 2", r["error"])
        render.render.assert_not_called()

    def test_word_failure_is_an_error_not_a_partial_file(self):
        def broken(entries, **kw):
            return [dict(src=e["src"], kind=e["kind"], docx=None, pdf=None, doc=None, notes=[], error="Word ไม่ทำงาน") for e in entries]
        with mock.patch.object(render, "render", side_effect=broken):
            r = DOCTYPE.convert_form(self.combine_values(1), {}, True, self.tmp / "out")
        self.assertEqual((r["ok"], r["outputs"]), (False, []))
        self.assertIn("Word ไม่ทำงาน", r["error"])
        self.assertEqual(rounds.load(), [])


class Cover(Base):
    def lines(self, n: int) -> list:
        office, signers = load_data()
        return [" ".join(x.replace("\u200d", "").split())
                for x in plain_lines(layout.build_cover(DATE, [person(i) for i in range(n)], office, signers, "logo.jpg"))]

    def test_text(self):
        text = self.lines(2)
        self.assertIn("วันที่ 18 ธันวาคม พ.ศ. 2569", text)
        self.assertTrue(any("โดยมีจำนวน 2 ราย ดังต่อไปนี้" in x for x in text))
        self.assertIn("2. 6700002 BBBB/D SOMYING RAKRIAN", text)
        self.assertEqual(sum(1 for x in text if roster.person(x)), 2)
        self.assertFalse(any(0xE000 <= ord(c) <= 0xF8FF for x in text for c in x))
        for s in [x for group in load_data()[1].values() for x in group]:
            self.assertTrue(any(s in x for x in text), s)

    def test_long_name_gets_smaller_type_instead_of_a_second_line(self):
        self.assertEqual(layout.name_size("SOMCHAI JAIDEE"), 15)
        self.assertLess(layout.name_size("SOMCHAI " + "JAIDEERAKRIAN" * 5), 15)


class ReadCover(Base):
    def test_old_thai_glyph_codes(self):
        self.assertEqual(roster.plain("ฝ\uf705าย ส\uf70aวน ข\uf70bอความ อิเล็กทรอนิกส\uf70e เป\uf712น ป\uf701ด ป\uf710น"),
                         "ฝ่าย ส่วน ข้อความ อิเล็กทรอนิกส์ เป็น ปิด ปัน")
        self.assertEqual(roster.plain("จ ำนวน จํานวน"), "จำนวน จำนวน")

    def test_date_even_when_marks_are_lost(self):
        for s in ("วันที่ 18 ธันวาคม พ.ศ. 2569", "วันที        18     ธ\uf710นวาคม      พ.ศ. 2569", "วนท 18 ธนวาคม 2569",
                  "วันที่ ๑๘ ธันวาคม พ.ศ. ๒๕๖๙"):
            self.assertEqual(str(roster.find_date(s)), DATE, s)
        self.assertIsNone(roster.find_date("มหาวิทยาลัยมหิดล พ.ศ. 2569"))

    def test_people_from_first_page(self):
        r = roster.read_cover(cover_pdf(self.tmp / "c.pdf", [person(i) for i in range(12)]))
        self.assertTrue(r["text"])
        self.assertEqual(r["students"], [person(i) for i in range(12)])

    def test_missing_number_leaves_a_blank_row(self):
        people = [{**person(i), "no": i + 1} for i in (0, 1, 3)]
        r = roster.read_cover(cover_pdf(self.tmp / "c.pdf", people))
        self.assertEqual([p["sid"] for p in r["students"]], ["6700001", "6700002", "", "6700004"])


class Fill(Base):
    def test_signed_file_fills_table_with_page_numbers(self):
        r = DOCTYPE.fill_form("signed", self.split_values(self.signed(3), []))
        self.assertEqual(r["error"], "")
        rows = r["values"]["students"]
        self.assertEqual([x["pages"] for x in rows if x["sid"]], ["2–3", "4–5", "6–7"])
        self.assertEqual([x["name"] for x in rows if x["sid"]], NAMES[:3])

    def test_scanned_cover_is_not_guessed(self):
        rounds.remember(DATE, [person(0), person(1)])
        blank = make_pdf(self.tmp / "blank.pdf", [("", (595, 842), 0)])
        r = DOCTYPE.fill_form("signed", self.split_values(self.signed(2, cover=blank), []))
        self.assertFalse(any(x["sid"] or x["name"] for x in r["values"].get("students", [])))
        self.assertTrue(r["notes"][0].startswith(FIX_NOTE))
        self.assertIn("สแกน", r["notes"][0])
        self.assertIn("รอบ", r["notes"][0])

    def test_scanned_cover_keeps_rows_already_typed(self):
        blank = make_pdf(self.tmp / "blank.pdf", [("", (595, 842), 0)])
        r = DOCTYPE.fill_form("signed", self.split_values(self.signed(2, cover=blank), [person(0), person(1)]))
        self.assertEqual([x["name"] for x in r["values"]["students"][:2]], NAMES[:2])

    def test_unreadable_number_on_cover_must_be_fixed_but_good_reading_is_only_a_note(self):
        people = [{**person(i), "no": i + 1} for i in (0, 2)]
        r = DOCTYPE.fill_form("signed", self.split_values(self.signed(3, cover=cover_pdf(self.tmp / "c.pdf", people)), []))
        self.assertEqual([n.startswith(FIX_NOTE) for n in r["notes"]], [False, True])
        self.assertIn("ลำดับ 2", r["notes"][1])

    def test_round_fills_table(self):
        rounds.remember(DATE, [person(0), person(1)])
        v = self.split_values(self.signed(2), [])
        v["round"] = rounds.options()[0]
        rows = DOCTYPE.fill_form("round", v)["values"]["students"]
        self.assertEqual([(x["sid"], x["pages"]) for x in rows if x["sid"]], [("6700001", "2–3"), ("6700002", "4–5")])

    def test_short_id_on_cover_is_kept_for_the_user_to_fix(self):
        people = [person(0), {**person(1), "sid": "670002"}]
        path = self.signed(2, cover=cover_pdf(self.tmp / "c.pdf", people))
        rows = DOCTYPE.fill_form("signed", self.split_values(path, []))["values"]["students"]
        self.assertEqual(rows[1]["sid"], "670002")
        self.assertIn("students.1.sid", DOCTYPE.check_form({**self.split_values(path, people)})["errors"])


class Split(Base):
    def test_each_student_gets_their_own_pages_without_word(self):
        people = [person(i) for i in range(3)]
        v = self.split_values(self.signed(3), people)
        with mock.patch.object(render, "word_convert", side_effect=AssertionError("ห้ามเปิด Word")):
            r = DOCTYPE.convert_form(v, {}, False, self.tmp / "out")
        self.assertTrue(r["ok"], r["error"])
        render.render.assert_not_called()
        self.assertEqual([o["pdf"].name for o in r["outputs"]], ["6700001.pdf", "6700002.pdf", "6700003.pdf"])
        for i, o in enumerate(r["outputs"]):
            self.assertEqual((o["fixed"], o["label"], o["docx"]), (True, people[i]["sid"], None))
            with pymupdf.open(str(o["pdf"])) as d:
                self.assertEqual([p.get_text().strip() for p in d], [f"P{i + 1}-1", f"P{i + 1}-2"])
                self.assertEqual([p.rotation for p in d], [0, 270])

    def test_folder_name_from_round_date_or_file_name(self):
        v = self.split_values(self.signed(1), [person(0)])
        self.assertEqual(DOCTYPE.convert_form(v, {}, False, self.tmp / "o1")["outputs"][0]["subdir"], "หน้าลงนาม signed")
        rounds.remember(DATE, [person(0)])
        v["round"] = rounds.options()[0]
        self.assertEqual(DOCTYPE.convert_form(v, {}, False, self.tmp / "o2")["outputs"][0]["subdir"], "หน้าลงนาม 18.12.69")

    def test_page_count_must_match(self):
        v = self.split_values(self.signed(3), [person(0), person(1)])
        e = DOCTYPE.check_form(v)["errors"]["signed"]
        self.assertIn("7 หน้า", e)
        self.assertIn("5 หน้า", e)
        r = DOCTYPE.convert_form(v, {}, False, self.tmp / "out")
        self.assertEqual((r["ok"], r["outputs"]), (False, []))
        self.assertIn("7 หน้า", r["error"])
        self.assertIn("5 หน้า", r["error"])

    def test_row_order_must_match_readable_cover(self):
        v = self.split_values(self.signed(2), [person(1), person(0)])
        self.assertIn("students.0.sid", DOCTYPE.check_form(v)["errors"])

    def test_corrected_id_is_only_a_warning(self):
        people = [person(0), {**person(1), "sid": "670002"}]
        path = self.signed(2, cover=cover_pdf(self.tmp / "c.pdf", people))
        r = DOCTYPE.check_form(self.split_values(path, [person(0), person(1)]))
        self.assertEqual(r["errors"], {})
        self.assertIn("670002", r["warnings"][0])

    def test_needs_file_and_names(self):
        v = {"mode": "split", "signed": None, "round": "", "students": []}
        self.assertEqual(set(DOCTYPE.check_form(v)["errors"]), {"signed", "students"})

    def test_combined_then_split_gives_back_the_same_pages(self):
        v = self.combine_values(4)
        merged = DOCTYPE.convert_form(v, {}, False, self.tmp / "out")["outputs"][0]["pdf"]
        s = self.split_values(merged, [])
        s["students"] = DOCTYPE.fill_form("signed", s)["values"]["students"]
        r = DOCTYPE.convert_form(s, {}, False, self.tmp / "back")
        self.assertEqual(len(r["outputs"]), 4, r["error"])
        for row, o in zip(v["students"], r["outputs"]):
            with pymupdf.open(str(row["file"]["path"])) as a, pymupdf.open(str(o["pdf"])) as b:
                self.assertEqual([p.get_pixmap(dpi=50).samples for p in a], [p.get_pixmap(dpi=50).samples for p in b])


class Paste(Base):
    def rows(self, text: str) -> list:
        return DOCTYPE.parse_paste("students", text)["rows"]

    def test_many_shapes_give_the_same_rows(self):
        want = [{"sid": "6700001", "prog": "AAAA/M", "name": "SOMCHAI JAIDEE"},
                {"sid": "6700002", "prog": "BBBB/D", "name": "สมหญิง รักเรียน"}]
        shapes = {
            "มีลำดับ": "1.\t6700001 AAAA/M\tSOMCHAI JAIDEE\n2.\t6700002 BBBB/D\tสมหญิง รักเรียน",
            "ไม่มีลำดับ": "6700001 AAAA/M\tSOMCHAI JAIDEE\n6700002 BBBB/D\tสมหญิง รักเรียน",
            "แยกคอลัมน์หมด": "1\t6700001\tAAAA/M\tSOMCHAI JAIDEE\r\n2\t6700002\tBBBB/D\tสมหญิง รักเรียน\r\n",
            "ชื่อมาก่อน": "SOMCHAI JAIDEE\t6700001\tAAAA/M\nสมหญิง รักเรียน\t6700002\tBBBB/D",
            "ชื่อ/สกุลคนละช่อง": "6700001\tAAAA/M\tSOMCHAI\tJAIDEE\n6700002\tBBBB/D\tสมหญิง\tรักเรียน",
            "ช่องว่าง + แถวว่าง": "1. 6700001 AAAA/M     SOMCHAI  JAIDEE\n\n \t \n2. 6700002 bbbb / d    สมหญิง รักเรียน",
            "ช่องละบรรทัด": "1.\n6700001 AAAA/M\nSOMCHAI JAIDEE\n2.\n6700002\nBBBB/D\nสมหญิง รักเรียน",
            "nbsp + เลขไทย": "๑.\xa0๖๗๐๐๐๐๑\xa0AAAA/M\xa0SOMCHAI JAIDEE\n2.\u200b6700002 BBBB/D สมหญิง รักเรียน",
        }
        for name, text in shapes.items():
            r = DOCTYPE.parse_paste("students", text)
            self.assertEqual((r["rows"], r["notes"]), (want, []), name)

    def test_unreadable_lines_are_reported(self):
        r = DOCTYPE.parse_paste("students", "6700001 AAAA/M\tSOMCHAI JAIDEE\nโปรดตรวจสอบด้วย")
        self.assertEqual(len(r["rows"]), 1)
        self.assertIn("โปรดตรวจสอบด้วย", r["notes"][0])

    def test_header_row_is_reported_too(self):
        r = DOCTYPE.parse_paste("students", "ลำดับ\tรหัส\tหลักสูตร\tชื่อ-สกุล\n1\t6700001\tAAAA/M\tSOMCHAI JAIDEE")
        self.assertEqual(len(r["rows"]), 1)
        self.assertEqual(len(r["notes"]), 1)

    def test_year_is_not_an_id(self):
        r = DOCTYPE.parse_paste("students", "ประกาศ พ.ศ. 2569\n6700001 AAAA/M\tSOMCHAI JAIDEE")
        self.assertEqual((len(r["rows"]), len(r["notes"])), (1, 1))

    def test_short_id_is_kept(self):
        self.assertEqual(self.rows("670001 AAAA/M\tSOMCHAI JAIDEE")[0]["sid"], "670001")

    def test_single_columns(self):
        self.assertEqual(self.rows("SOMCHAI JAIDEE\nMANA DEEJAI"), [{"name": "SOMCHAI JAIDEE"}, {"name": "MANA DEEJAI"}])
        self.assertEqual(self.rows("6700001\n6700002"), [{"sid": "6700001"}, {"sid": "6700002"}])

    def test_more_than_fifteen(self):
        r = DOCTYPE.parse_paste("students", "\n".join(f"67000{i:02d} AAAA/M SOMCHAI JAIDEE" for i in range(17)))
        self.assertEqual(len(r["rows"]), 15)
        self.assertIn("17", r["notes"][0])


TITLE = "EFFECTS OF QUIET PARK WALKING ROUTES ON SLEEP QUALITY IN OFFICE WORKERS"


def en_page(name="Mr. Somchai Jaidee,", title=TITLE, committee="Advisory", no="i", date="on 19 November 2026", source="ocr") -> dict:
    """หน้าลงนามภาษาอังกฤษตามที่ core.ocr อ่านได้ (ชื่อเรื่องตัดบรรทัดกลางเรื่อง)"""
    words = title.split()
    rows = [(0.92, 0.06, no), (0.47, 0.10, "Thesis"), (0.47, 0.12, "entitled"),
            (0.10, 0.14, " ".join(words[:6])), (0.15, 0.16, " ".join(words[6:])),
            (0.22, 0.21, "was submitted to the Faculty of Graduate Studies, Mahidol University"), (0.41, 0.24, date),
            (0.37, 0.27, f"Thesis {committee} Committee"), (0.07, 0.36, name), (0.07, 0.38, "Candidate")]
    return {"source": source, "lines": [{"t": t, "x": x, "y": y} for x, y, t in rows if t]}


def th_page(committee="ที่ปรึกษา", no="ก", title="การจัดการขยะในตลาดนัดริมคลอง", date="วันที่ 20 ตุลาคม 2569", shift=False) -> dict:
    """หน้าภาษาไทยที่มีข้อความจริง — shift: PDF จาก Word ที่รหัสอักษรเลื่อนทั้งชุด (ก = U+00D6)"""
    rows = [(0.92, 0.04, no), (0.46, 0.10, "วิทยานิพนธ์"), (0.48, 0.12, "เรื่อง"), (0.2, 0.14, title),
            (0.28, 0.17, "ได้รับการพิจารณาให้นับเป็นส่วนหนึ่งของการศึกษาตามหลักสูตร"), (0.42, 0.22, date),
            (0.40, 0.26, f"คณะกรรมการ{committee}วิทยานิพนธ์"), (0.1, 0.34, "สมชาย ใจดี,"), (0.1, 0.37, "ผู้วิจัย")]
    enc = (lambda t: "".join(chr(0xD6 + ord(c) - (0x0E01 if ord(c) <= 0x0E3A else 0x0E05)) if "ก" <= c <= "๎" else c for c in t)) if shift else str
    return {"source": "text", "lines": [{"t": enc(t), "x": x, "y": y} for x, y, t in rows]}


def th_scan(no="n") -> dict:
    """หน้าภาษาไทยที่เป็นภาพ: ตัวอ่านได้ละตินมั่ว ๆ"""
    rows = [(0.90, 0.06, no), (0.46, 0.11, "abnqr stw%"), (0.41, 0.23, "{ui 5 abcnuu 2569"), (0.51, 0.38, "Ph.D. (Business)")]
    return {"source": "ocr", "lines": [{"t": t, "x": x, "y": y} for x, y, t in rows if t]}


class Review(Base):
    """คำเตือนจากการอ่านหน้าลงนาม — ไม่เรียกตัวอ่านจริง"""

    def warn(self, *files, names=("SOMCHAI JAIDEE", "SOMYING RAKRIAN", "MANA DEEJAI")) -> dict:
        v = self.combine_values(len(files))
        for row, name in zip(v["students"], names):
            row["name"] = name
        read = {row["file"]["path"]: pages for row, pages in zip(v["students"], files)}
        with mock.patch.object(ocr, "read_pdfs", side_effect=lambda paths: {p: read[p] for p in paths}):
            return DOCTYPE.review_form(v)["warnings"]

    def pair(self, second=None, **first):
        return [en_page(**first), en_page(**{"committee": "Examination", "no": "ii", **(second or {})})]

    def test_only_combine_form_asks_for_review(self):
        forms = DOCTYPE.manifest()["forms"]
        self.assertTrue(forms["combine"]["review"])
        self.assertFalse(forms["split"].get("review"))
        with mock.patch.object(ocr, "read_pdfs", side_effect=AssertionError("ไม่ต้องอ่าน")):
            self.assertEqual(DOCTYPE.review_form({"mode": "split"}), {"warnings": {}})

    def test_good_file_is_silent(self):
        self.assertEqual(self.warn(self.pair()), {})
        self.assertEqual(self.warn([th_page(), th_page("สอบ", "ข")]), {})
        self.assertEqual(self.warn([th_page(shift=True), th_page("สอบ", "ข", shift=True)]), {})
        self.assertEqual(self.warn([th_scan(), th_scan("")]), {})

    def test_title_with_an_extra_word(self):
        w = self.warn(self.pair({"title": "Big " + TITLE.title()}))
        self.assertEqual(list(w), ["students.0"])
        self.assertIn("ชื่อเรื่อง", w["students.0"][0])
        self.assertIn("หน้า 2 มีคำว่า “Big” เกินมา", w["students.0"][0])

    def test_title_with_a_repeated_beginning(self):
        w = self.warn(self.pair({"title": "Semi Semiannual Survey of Canal Boats"}, title="SEMIANNUAL SURVEY OF CANAL BOATS"))
        self.assertIn("“Semi”", w["students.0"][0])

    def test_title_with_a_missing_short_word_or_changed_word(self):
        w = self.warn(self.pair({"title": TITLE.replace("IN OFFICE", "OFFICE")}))
        self.assertIn("หน้า 1 มีคำว่า “IN” เกินมา", w["students.0"][0])
        w = self.warn(self.pair({"title": TITLE.replace("SLEEP", "MEMORY")}))
        self.assertIn("“SLEEP”", w["students.0"][0])
        self.assertIn("“MEMORY”", w["students.0"][0])

    def test_title_reading_noise_is_not_a_difference(self):
        for t in (TITLE.replace("ROUTES", "R0UTES"), TITLE.replace("QUALITY", "QUAIITY"), TITLE.replace("QUIET PARK", "QUIETPARK"),
                  TITLE.replace("PARK WALKING", "PARK-WALKING"), TITLE.replace("WALKING", "WA1KING."), TITLE.replace(" IN ", " fN ")):
            self.assertEqual(self.warn(self.pair({"title": t})), {}, t)

    def test_title_not_found_is_silent(self):
        bad = en_page(committee="Examination", no="ii")
        bad["lines"] = [x for x in bad["lines"] if "submitted" not in x["t"]]
        self.assertEqual(self.warn([en_page(), bad]), {})

    def test_thai_title(self):
        w = self.warn([th_page(), th_page("สอบ", "ข", title="การจัดการขยะเปียกในตลาดนัดริมคลอง")])
        self.assertIn("ชื่อเรื่อง", w["students.0"][0])

    def test_swapped_pages(self):
        for name, pages in {
            "อังกฤษ": [en_page(committee="Examination", no="ii"), en_page()],
            "เลขหน้าอย่างเดียว": [en_page(committee="", no="11"), en_page(committee="", no="i")],
            "ไทย": [th_page("สอบ", "ข"), th_page()],
            "ไทยรหัสเลื่อน": [th_page("สอบ", "ข", shift=True), th_page(shift=True)],
            "ไทยสแกน": [th_scan(""), th_scan("n")],
        }.items():
            w = self.warn(pages)
            self.assertIn("สลับ", w["students.0"][0], name)
            self.assertEqual(len(w["students.0"]), 1, name)

    def test_letter_n_on_an_english_page_is_not_a_thai_page_number(self):
        self.assertEqual(self.warn([en_page(committee="", no=""), en_page(committee="", no="n")]), {})

    def test_name_of_another_row(self):
        a, b = self.pair(), self.pair({"name": "Miss Somying Rakrian"}, name="Miss Somying Rakrian")
        w = self.warn(b, a)
        self.assertEqual(set(w), {"students.0", "students.1"})
        self.assertIn("แถว 2", w["students.0"][0])
        self.assertIn("แถว 1", w["students.1"][0])

    def test_name_of_someone_not_in_the_table(self):
        w = self.warn(self.pair({"name": "Piti Chujai,"}, name="Piti Chujai,"))
        self.assertIn("Piti Chujai", w["students.0"][0])

    def test_name_reading_noise_and_titles_are_silent(self):
        for n in ("Pol.Capt. Somchai Jaidee,", "Somchal Jaldee", "JAIDEE Somchai", "Asst. Prof. Dr. Somchai Jaidee"):
            self.assertEqual(self.warn(self.pair({"name": n}, name=n)), {}, n)
        self.assertEqual(self.warn(self.pair({"name": "Somch. J."}, name="SQM(CHAI")), {})      # ลายเซ็น ไม่ใช่ชื่อพิมพ์
        self.assertEqual(self.warn(self.pair({"name": "Xqrt Wvbnm"})), {})                       # หน้าหนึ่งตรงแล้ว

    def test_row_without_english_name_is_silent(self):
        for n in ("", "สมชาย ใจดี"):
            self.assertEqual(self.warn(self.pair({"name": "Piti Chujai"}, name="Piti Chujai"), names=(n,)), {}, n)

    def test_exam_dates(self):
        w = self.warn(self.pair({"date": "on 20 November 2026"}))
        self.assertIn("วันที่", w["students.0"][0])
        self.assertIn("19 พฤศจิกายน 2569", w["students.0"][0])
        self.assertIn("20 พฤศจิกายน 2569", w["students.0"][0])
        for d in ("on November 19, 2026", "on! 19 November 2026", "on", "on 2 Novemb 2026"):
            self.assertEqual(self.warn(self.pair({"date": d})), {}, d)
        self.assertIn("วันที่", self.warn([th_page(), th_page("สอบ", "ข", date="วันที่ 21 ตุลาคม 2569")])["students.0"][0])

    def test_unreadable_or_failed_reading_is_silent(self):
        empty = {"source": "", "lines": []}
        self.assertEqual(self.warn([empty, empty]), {})
        self.assertEqual(self.warn([]), {})
        with mock.patch.object(ocr, "read_pdfs", side_effect=OSError("x")):
            self.assertEqual(DOCTYPE.review_form(self.combine_values(1)), {"warnings": {}})

    def test_wrong_page_count_is_not_read(self):
        v = self.combine_values(1)
        v["students"][0]["file"] = self.sign_file(5, pages=3)
        with mock.patch.object(ocr, "read_pdfs", side_effect=AssertionError("ไม่ต้องอ่าน")):
            self.assertEqual(DOCTYPE.review_form(v), {"warnings": {}})


class Rounds(Base):
    def test_saved_only_when_hub_says_files_are_delivered(self):
        v = self.combine_values(2)
        self.assertTrue(DOCTYPE.preview_form(v, {}, self.tmp / "p")["ok"])
        self.assertTrue(DOCTYPE.convert_form(v, {}, False, self.tmp / "c")["ok"])
        self.assertEqual(rounds.load(), [])
        DOCTYPE.form_saved(v)
        self.assertEqual(rounds.load(), [{"date": DATE, "students": [person(0), person(1)]}])
        self.assertNotIn(self.tmp.name, rounds.FILE.read_text(encoding="utf-8"))      # ไม่เก็บ path

    def test_same_day_same_people_replaced_and_twenty_kept(self):
        for name in ("SOMCHAI JAIDEE", "SOMCHAI JAIDEEYING"):
            rounds.remember(DATE, [{**person(0), "name": name}, person(1)])
        self.assertEqual([r["students"][0]["name"] for r in rounds.load()], ["SOMCHAI JAIDEEYING"])
        rounds.remember(DATE, [person(2)])
        self.assertEqual(len(rounds.load()), 2)
        for d in range(1, 26):
            rounds.remember(f"2027-01-{d:02d}", [person(0)])
        self.assertEqual(len(rounds.load()), 20)
        self.assertEqual(rounds.load()[0]["date"], "2027-01-25")

    def test_options_are_unique(self):
        rounds.remember(DATE, [person(0), person(2)])
        rounds.remember(DATE, [person(0), person(3)])
        opts = rounds.options()
        self.assertEqual(len(set(opts)), 2)
        self.assertEqual([rounds.find(o)["students"][1]["sid"] for o in opts], ["6700004", "6700003"])
        self.assertIsNone(rounds.find("ไม่มีรอบนี้"))

    def test_damaged_file_is_not_fatal(self):
        rounds.FILE.parent.mkdir(parents=True, exist_ok=True)
        for text in ("{เสีย", "[]", '{"rounds": 5}', '{"rounds": [1, {"date": 3}, {"date": "x", "students": [2]}]}'):
            rounds.FILE.write_text(text, encoding="utf-8")
            self.assertEqual(rounds.load(), [], text)
            self.assertEqual(rounds.options(), [])
        rounds.remember(DATE, [person(0)])
        self.assertEqual(len(rounds.load()), 1)

    def test_split_does_not_add_a_round(self):
        DOCTYPE.form_saved(self.split_values(self.signed(1), [person(0)]))
        self.assertEqual(rounds.load(), [])

    def test_round_remembered_through_hub_after_preview(self):
        """กดดูตัวอย่างก่อนแล้วกดสร้าง: hub ใช้ไฟล์จากตัวอย่าง แต่รอบต้องถูกจำและขึ้นในตัวเลือกทันที"""
        import app
        v = self.combine_values(2)
        with mock.patch.object(app, "SETTINGS_FILE", self.tmp / "settings.json"), \
             mock.patch.object(app, "PREVIEWS", self.tmp / "pv"), mock.patch.object(app, "STAGE", self.tmp / "st"), \
             mock.patch("core.outputs.LEDGER", self.tmp / "outputs.json"), mock.patch.dict(app.items, clear=True):
            for i, row in enumerate(v["students"][:2]):
                row["file"] = {"id": app.register(row["file"]["path"], "upload", "cover_sign")["id"]}
            settings = {**app.load_settings(), "dest": "folder", "outdir": str(self.tmp / "dest")}
            self.assertTrue(app.form_preview("cover_sign", v, {})["ok"])
            r = app.form_convert("cover_sign", v, settings)
            app.drop_preview("form:cover_sign")
        self.assertTrue(r["ok"], r["error"])
        self.assertEqual(render.render.call_count, 1)
        self.assertEqual(sorted(p.suffix for p in (self.tmp / "dest").iterdir()), [".docx", ".pdf"])
        opts = next(f for s in r["manifest"]["forms"]["split"]["sections"] for f in s["fields"] if f["key"] == "round")["options"]
        self.assertEqual(len(opts), 1)


if __name__ == "__main__":
    unittest.main()
