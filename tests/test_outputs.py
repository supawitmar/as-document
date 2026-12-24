# -*- coding: utf-8 -*-
"""ข้อมูลไม่หาย ไฟล์ไม่ทับกัน ไม่มีข้อมูลค้าง (core.store, core.outputs, app) — ไม่เปิด Word ชื่อทั้งหมดเป็นชื่อสมมติ"""
import http.client
import json
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import app  # noqa: E402
from core import outputs, registry, render  # noqa: E402
from core.doctype import DocType  # noqa: E402
from core.outputs import Batch  # noqa: E402
from core.store import JsonFile, read_json, write_json  # noqa: E402


class TempCase(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="hubout_")).resolve()
        self.addCleanup(shutil.rmtree, self.dir, True)
        p = mock.patch.object(outputs, "LEDGER", self.dir / "outputs.json")
        p.start()
        self.addCleanup(p.stop)


class StoreTests(TempCase):
    def test_damaged_file_is_recovered_not_overwritten(self):
        f = JsonFile(self.dir / "courses.json")
        f.save({"AAAA101": "One"})
        f.save({"AAAA101": "One", "BBBB202": "Two"})
        f.path.write_text('{"AAAA101": "One", "BBB', encoding="utf-8")        # บันทึกไม่จบ
        data = f.load({})
        self.assertEqual(data, {"AAAA101": "One"})                            # จากฉบับสำรอง
        self.assertTrue((self.dir / "courses.json.damaged").exists())
        data["CCCC303"] = "Three"
        f.save(data)
        self.assertEqual(f.load(), {"AAAA101": "One", "CCCC303": "Three"})

    def test_failed_write_keeps_old_file(self):
        p = self.dir / "a.json"
        write_json(p, {"a": 1})
        with mock.patch("core.store.os.replace", side_effect=OSError("disk")):
            with self.assertRaises(OSError):
                write_json(p, {"a": 2})
        self.assertEqual(read_json(p), {"a": 1})
        self.assertEqual(list(self.dir.glob("*.tmp")), [])

    def test_missing_file_gives_default(self):
        self.assertEqual(read_json(self.dir / "none.json", {"x": 1}), {"x": 1})
        self.assertFalse(list(self.dir.glob("*.damaged")))

    def test_settings_survive_simultaneous_saves(self):
        registry.discover()
        with mock.patch.object(app, "SETTINGS_FILE", self.dir / "settings.json"):
            ts = [threading.Thread(target=app.update_settings, args=({"options": {"bt31": {f"k{i}": i}}},)) for i in range(20)]
            [t.start() for t in ts]
            [t.join() for t in ts]
            self.assertEqual(len(read_json(app.SETTINGS_FILE)["options"]["bt31"].keys() & {f"k{i}" for i in range(20)}), 20)


class PlaceTests(TempCase):
    def made(self, text, name="หนังสือเชิญ", exts=("docx", "pdf")):
        d = Path(tempfile.mkdtemp(dir=self.dir))
        out = {"kind": "", "label": "", "docx": None, "pdf": None, "doc": None}
        for e in exts:
            out[e] = d / f"{name}.{e}"
            out[e].write_text(text + e, encoding="utf-8")
        return out

    def run_batch(self, *texts, sources=(), src=""):
        b, res = Batch(sources), []
        for t in texts:
            notes = []
            res.append((b.place(self.made(t), self.dir / "out", notes, src or t), notes))
        b.close()
        return res

    def test_same_name_in_one_round_keeps_both(self):
        (a, n1), (b, n2) = self.run_batch("ฉบับหนึ่ง", "ฉบับสอง")
        self.assertEqual((a["docx"].name, b["docx"].name, b["pdf"].name), ("หนังสือเชิญ.docx", "หนังสือเชิญ (2).docx", "หนังสือเชิญ (2).pdf"))
        self.assertEqual(a["docx"].read_text(encoding="utf-8"), "ฉบับหนึ่งdocx")
        self.assertEqual(n1, [])
        self.assertIn("ในรอบนี้", n2[0])

    def test_untouched_file_is_replaced_next_round(self):
        self.run_batch("เก่า")
        (r, notes), = self.run_batch("ใหม่")
        self.assertEqual((r["docx"].name, notes), ("หนังสือเชิญ.docx", []))
        self.assertEqual(r["docx"].read_text(encoding="utf-8"), "ใหม่docx")

    def test_edited_file_is_never_replaced(self):
        (r, _), = self.run_batch("เก่า")
        r["docx"].write_text("เจ้าหน้าที่แก้แล้ว", encoding="utf-8")
        for text in ("ใหม่", "ใหม่กว่า"):                       # รอบสามใช้ (2) เดิม ไม่งอก (3)
            (n, notes), = self.run_batch(text, src="Export (1).doc")
            self.assertEqual((n["docx"].name, n["pdf"].name), ("หนังสือเชิญ (2).docx", "หนังสือเชิญ (2).pdf"))
            self.assertIn("ถูกแก้ไข", notes[0])
        self.assertEqual(r["docx"].read_text(encoding="utf-8"), "เจ้าหน้าที่แก้แล้ว")

    def test_numbered_file_of_another_letter_is_never_replaced(self):
        (a, _), (b, _) = self.run_batch("หนึ่ง", "สอง")
        a["docx"].write_text("แก้แล้ว", encoding="utf-8")
        (c, _), = self.run_batch("หนึ่ง")
        self.assertEqual((c["docx"].name, c["pdf"].name), ("หนังสือเชิญ (3).docx", "หนังสือเชิญ (3).pdf"))
        self.assertEqual(b["docx"].read_text(encoding="utf-8"), "สองdocx")

    def test_unrecorded_file_is_replaced_as_before(self):
        (self.dir / "out").mkdir()
        (self.dir / "out" / "หนังสือเชิญ.docx").write_text("รุ่นก่อน", encoding="utf-8")
        (r, notes), = self.run_batch("ใหม่")
        self.assertEqual((r["docx"].name, notes), ("หนังสือเชิญ.docx", []))

    def test_source_file_is_never_replaced(self):
        src = self.dir / "out" / "หนังสือเชิญ.docx"
        src.parent.mkdir()
        src.write_text("ต้นฉบับ", encoding="utf-8")
        (r, notes), = self.run_batch("ใหม่", sources=[src])
        self.assertEqual((r["docx"].name, src.read_text(encoding="utf-8")), ("หนังสือเชิญ (2).docx", "ต้นฉบับ"))

    def test_open_file_gets_new_name(self):
        import msvcrt
        (r, _), = self.run_batch("เก่า")
        with open(r["pdf"], "r+b") as f:
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 100)
            try:
                (n, notes), = self.run_batch("ใหม่")
            finally:
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 100)
        self.assertEqual((n["docx"].name, n["pdf"].name), ("หนังสือเชิญ (2).docx", "หนังสือเชิญ (2).pdf"))
        self.assertIn("เปิดค้าง", notes[0])


class StageTests(TempCase):
    def test_same_stem_from_different_sources_do_not_collide(self):
        with mock.patch.object(render, "STAGE_ROOT", self.dir):
            d = self.dir / "r1"
            a, b = render.stage_dir(d, "x", "1.doc", "k"), render.stage_dir(d, "x", "2.doc", "k")
            self.assertNotEqual(a, b)
            self.assertEqual(render.stage_dir(d, "x", "2.doc", "k"), b)       # สร้างซ้ำเพื่อจัดให้พอดีหน้า = ที่เดิม
            render.release_stage(d)
            self.assertEqual(render.stage_dir(d, "x", "2.doc", "k"), a)
            render.release_stage(d)
        self.assertEqual(render.stage_dir(self.dir / "cli", "x", "2.doc", "k"), self.dir / "cli")


class WordControlTests(TempCase):
    def fake_word(self, script):
        real = subprocess.Popen
        return mock.patch.object(render.subprocess, "Popen",
                                 lambda a, **k: real([sys.executable, "-u", "-c", script], **k))

    def jobs(self):
        return [{"in": str(self.dir / "a.htm")}, {"in": str(self.dir / "b.htm")}]

    def test_hung_word_is_reported(self):
        with self.fake_word("import time; print('OK\\ta'); time.sleep(30)"), mock.patch.object(render, "STALL", 1), mock.patch.object(render, "PID_WAIT", 0.5), \
                mock.patch.object(render.subprocess, "run") as kill:
            t = time.monotonic()
            with self.assertRaisesRegex(render.WordStopped, "ไม่ตอบสนอง"):
                render.word_convert(self.jobs())
        self.assertLess(time.monotonic() - t, 10)
        kill.assert_not_called()                                 # ไม่รู้ว่า Word ตัวไหนเป็นของเรา = ไม่ปิดของใคร

    def test_cancel_stops_only_our_word(self):
        render.cancelled.clear()
        threading.Timer(1, render.cancelled.set).start()
        try:
            with self.fake_word("import time; print('PID\\t4242'); time.sleep(30)"), \
                    mock.patch.object(render.subprocess, "run") as kill:
                with self.assertRaisesRegex(render.WordStopped, "ยกเลิกแล้ว"):
                    render.word_convert(self.jobs())
            args = kill.call_args[0][0]
            self.assertIn("4242", args)
            self.assertIn("IMAGENAME eq WINWORD.EXE", args)
        finally:
            render.cancelled.clear()

    def test_stopped_word_leaves_no_doc_fallback(self):
        with mock.patch.object(render, "word_convert", side_effect=render.WordStopped("ยกเลิกแล้ว")):
            r = render.render([dict(src=Path("a"), outdir=self.dir / "o", stem="a", kind="", notes=[],
                                    build=lambda logo: "<p>x</p>")], log=lambda m: None)
        self.assertEqual((r[0]["error"], r[0]["doc"]), ("ยกเลิกแล้ว", None))
        self.assertEqual(list((self.dir / "o").glob("*")), [])


class FakeFiles(DocType):
    id = "zz_files_test"
    name = "ไฟล์ทดสอบ"
    max_mb = 1
    ui = {"modes": [], "slots": [{"id": "s", "title": "s", "accept": [".txt"]}]}

    def inspect(self, path):
        return {"ok": True, "slot": "s"}

    def convert(self, jobs, options, pdf, extra, log=print):
        out = {}
        for j in jobs:
            d = render.stage_dir(j.outdir, "หนังสือ", j.path, "k")
            d.mkdir(parents=True, exist_ok=True)
            (d / "หนังสือ.docx").write_text(j.path.read_text(encoding="utf-8"), encoding="utf-8")
            out[j.id] = {"ok": True, "error": "", "notes": [], "outputs": [{"kind": "k", "label": "", "docx": d / "หนังสือ.docx", "pdf": None, "doc": None}]}
        return out


class HubTests(TempCase):
    def setUp(self):
        super().setUp()
        registry.discover()
        registry._doctypes["zz_files_test"] = FakeFiles()
        self.addCleanup(registry._doctypes.pop, "zz_files_test", None)
        self.addCleanup(app.items.clear)
        for k, v in {"SETTINGS_FILE": "settings.json", "HISTORY_FILE": "converted.json", "DOWNLOADS": "Downloads", "UPLOADS": "up",
                     "PREVIEWS": "pv", "STAGE": "stage", "RUN_FILE": "run/running-a.json"}.items():
            p = mock.patch.object(app, k, self.dir / v)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.object(render, "STAGE_ROOT", self.dir / "stage")
        p.start()
        self.addCleanup(p.stop)
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        self.port = self.srv.server_address[1]

    def req(self, method, path, body=None, **headers):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        h = {"X-Token": app.TOKEN, **{k.replace("_", "-"): v for k, v in headers.items()}}
        c.request(method, path, body if isinstance(body, bytes) or body is None else json.dumps(body), h)
        r = c.getresponse()
        data = r.read()
        c.close()
        return r.status, r, data

    def upload(self, text):
        s, _, b = self.req("POST", "/api/upload_raw?doctype=zz_files_test&name=a.txt", text.encode("utf-8"))
        self.assertEqual(s, 200, b)
        return json.loads(b)["item"]["id"]

    def test_two_letters_with_one_name_are_both_saved(self):
        ids = [self.upload("หนึ่ง"), self.upload("สอง")]
        r = app.convert("zz_files_test", ids, app.load_settings())
        files = [Path(r[i]["docx"]) for i in ids]
        self.assertEqual([f.read_text(encoding="utf-8") for f in files], ["หนึ่ง", "สอง"])
        self.assertEqual({f.parent for f in files}, {self.dir / "Downloads"})
        self.assertEqual(list((self.dir / "stage").glob("*")), [])            # โฟลเดอร์พักถูกลบ

    def test_removed_upload_is_deleted_from_disk(self):
        iid = self.upload("ข้อมูลส่วนบุคคล")
        self.assertTrue(list((self.dir / "up").rglob("*.txt")))
        self.req("POST", "/api/remove", {"ids": [iid]})
        self.assertFalse(list((self.dir / "up").rglob("*.txt")))

    def test_users_own_file_is_not_deleted(self):
        f = self.dir / "mine.txt"
        f.write_text("x", encoding="utf-8")
        iid = app.register(f, "path", "zz_files_test")["id"]
        self.req("POST", "/api/remove", {"ids": [iid]})
        self.assertTrue(f.exists())

    def test_requests_from_other_sites_are_refused(self):
        for h in ({"Host": "attacker.example"}, {"Host": f"attacker.example:{self.port}"}, {"Origin": "http://attacker.example"},
                  {"Origin": "null"}):
            for m, p in (("GET", "/"), ("GET", "/api/init"), ("POST", "/api/ping")):
                s, _, b = self.req(m, p, {} if m == "POST" else None, **h)
                self.assertEqual(s, 403, (h, p))
                self.assertNotIn(app.TOKEN.encode(), b)
        self.assertEqual(self.req("POST", "/api/ping", {}, Origin=f"http://127.0.0.1:{self.port}")[0], 200)
        self.assertEqual(self.req("GET", "/api/init", X_Token="wrong")[0], 403)

    def test_page_headers(self):
        s, r, b = self.req("GET", "/")
        csp = r.getheader("Content-Security-Policy")
        nonce = csp.split("'nonce-")[1].split("'")[0]
        self.assertIn(f'<script nonce="{nonce}">'.encode(), b)
        self.assertEqual(b.count(b"<script"), 1)
        self.assertNotIn(b"{{", b)
        self.assertEqual(r.getheader("X-Content-Type-Options"), "nosniff")

    def test_oversized_and_malformed_requests(self):
        self.assertEqual(self.req("POST", "/api/ping", None, Content_Length=str(50 * 2 ** 30))[0], 413)
        self.assertEqual(self.req("POST", "/api/upload_raw?doctype=zz_files_test&name=a.txt", None, Content_Length=str(3 * 1048576))[0], 413)
        self.assertEqual(self.req("POST", "/api/ping", None, Content_Length="abc")[0], 413)

    def test_refusal_reason_arrives_even_when_body_is_sent(self):
        """ปฏิเสธโดยไม่อ่านข้อมูลที่ส่งมา = Windows ตัดสาย ปลายทางไม่ได้คำตอบ"""
        for _ in range(8):
            s, _r, b = self.req("POST", "/api/ping", b"x" * (6 * 1048576))
            self.assertEqual(s, 413)
            self.assertIn("ใหญ่เกินกำหนด", json.loads(b)["error"])
            self.assertEqual(self.req("POST", "/api/ping", b"x" * 200000, Origin="null")[0], 403)

    def test_second_start_hands_files_to_running_window(self):
        f = self.dir / "drop.txt"
        f.write_text("x", encoding="utf-8")
        write_json(app.RUN_FILE, {"url": f"http://127.0.0.1:{self.port}/", "version": app.update.read_version()["version"]})
        with mock.patch.object(app, "FILES", [str(f)]), mock.patch.object(app, "open_window") as opened, \
                mock.patch.object(app, "app_window_open", return_value=False), mock.patch.object(app, "focus_window"):
            self.assertTrue(app.hand_over())
        opened.assert_called_once()                                          # หน้าต่างปิดไปแล้ว = เปิดให้ใหม่
        got = json.loads(self.req("POST", "/api/ping", {})[2])["items"]
        self.assertEqual([i["name"] for i in got], ["drop.txt"])
        self.assertEqual(json.loads(self.req("POST", "/api/ping", {})[2])["items"], [])

    def test_start_normally_when_nothing_is_running(self):
        self.assertFalse(app.hand_over())
        write_json(app.RUN_FILE, {"url": "http://127.0.0.1:9/", "version": app.update.read_version()["version"]})
        self.assertFalse(app.hand_over())
        write_json(app.RUN_FILE, {"url": f"http://127.0.0.1:{self.port}/", "version": "0.1"})      # เพิ่งอัปเดต
        self.assertFalse(app.hand_over())

    def test_clean_temp_removes_only_our_folders(self):
        with mock.patch.object(app, "TEMP", self.dir):
            for n in ("fixletters_uploads/9", "fixletters_abc", "other_app"):
                (self.dir / n).mkdir(parents=True)
            app.clean_temp(24)
            self.assertTrue((self.dir / "fixletters_abc").exists())           # มีโปรแกรมอื่นเปิดอยู่: ไม่ลบของใหม่
            app.clean_temp()
            self.assertEqual([p.name for p in self.dir.iterdir() if p.name.startswith(("fix", "other"))], ["other_app"])


if __name__ == "__main__":
    unittest.main()
