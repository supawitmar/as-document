# -*- coding: utf-8 -*-
"""เมนู "คู่มือการทำ …": ไฟล์ guide.pdf ของแต่ละประเภทเอกสาร"""
import http.client
import sys
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

import pymupdf

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import app
from core import registry


class GuideTest(unittest.TestCase):
    def setUp(self):
        registry.discover()
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)

    def get(self, path, token=True):
        c = http.client.HTTPConnection("127.0.0.1", self.srv.server_address[1], timeout=10)
        c.request("GET", path, headers={"X-Token": app.TOKEN} if token else {})
        r = c.getresponse()
        data = r.read()
        c.close()
        return r.status, data

    def test_every_type_has_a_readable_guide(self):
        for d in registry.all_doctypes():
            with self.subTest(d.id):
                self.assertTrue(d.manifest()["guide"])
                status, data = self.get(f"/guide/{d.id}/guide.pdf")
                self.assertEqual(status, 200)
                with pymupdf.open(stream=data, filetype="pdf") as doc:
                    self.assertGreaterEqual(doc.page_count, 4)
                    text = "".join(doc[0].get_text().split())
                self.assertIn("คู่มือการทำ", text)

    def test_no_file_means_no_menu(self):
        d = registry.get("bt31")
        with mock.patch.object(type(d), "guide_file", lambda self: None):
            self.assertFalse(d.manifest()["guide"])
            self.assertEqual(self.get("/guide/bt31/guide.pdf")[0], 404)

    def test_unknown_type_and_no_token(self):
        self.assertEqual(self.get("/guide/nope/guide.pdf")[0], 404)
        self.assertEqual(self.get("/guide/../app.py/x.pdf")[0], 404)
        self.assertEqual(self.get("/guide/bt31/guide.pdf", token=False)[0], 403)


if __name__ == "__main__":
    unittest.main()
