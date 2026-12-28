# -*- coding: utf-8 -*-
"""
อ่านตัวหนังสือในหน้า PDF รวมหน้าที่เป็นภาพสแกน ด้วยตัวอ่านของ Windows (Windows.Media.Ocr)
ไม่ใช้อินเทอร์เน็ต ไม่ต้องติดตั้งเพิ่ม · อ่านภาษาอังกฤษได้ดี ภาษาไทยอ่านไม่ได้ (ได้ตัวอักษรละตินมั่ว ๆ)

read_pdfs([path, ...]) -> {path: [หน้า, ...]}   หน้า = {'source': "text" | "ocr" | "", 'lines': [{'t', 'x', 'y'}]}
    source  "text" = ข้อความจริงในไฟล์ (ไทยเชื่อถือได้) · "ocr" = อ่านจากภาพ · "" = อ่านไม่ได้ (เครื่องไม่มีตัวอ่าน/ผิดพลาด)
    x, y    มุมซ้ายบนของบรรทัด 0..1 ตามหน้าที่ตาเห็น (หมุนหน้าแล้ว)
ใช้เพื่อเตือนให้คนตรวจเท่านั้น ห้ามใช้ผลที่อ่านได้ไปแก้เอกสารหรือห้ามผู้ใช้ทำงานต่อ
"""
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path

from . import NO_WINDOW

SCRIPT = Path(__file__).resolve().parent.parent / "assets" / "ocr.ps1"
MIN_TEXT = 200          # ตัวอักษรขั้นต่ำที่ถือว่าหน้ามีข้อความจริง (น้อยกว่านี้ = ภาพสแกนที่มีตราประทับทับ)
WIDTH = 1700            # ความกว้างภาพที่ส่งให้อ่าน (จุด)
MAX_PAGES = 60
TIMEOUT = 90
_cache = {}
_lock = threading.Lock()


def _key(path: Path):
    s = path.stat()
    return str(path), s.st_mtime_ns, s.st_size


def _text_lines(page) -> list:
    import pymupdf
    out = []
    for b in page.get_text("dict")["blocks"]:
        for ln in b.get("lines", []):
            t = "".join(s["text"] for s in ln["spans"]).strip()
            if t:
                r = pymupdf.Rect(ln["bbox"]) * page.rotation_matrix
                out.append({"t": t, "x": r.x0 / page.rect.width, "y": r.y0 / page.rect.height})
    return out


def _ocr(images: list) -> list:
    """ภาพ -> บรรทัดของแต่ละภาพ (None = อ่านภาพนั้นไม่ได้)"""
    out = [None] * len(images)
    if not images:
        return out
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(SCRIPT),
                        "-Dir", str(images[0].parent)], capture_output=True, timeout=TIMEOUT, **NO_WINDOW)
    cur = None
    for row in r.stdout.decode("utf-8", "replace").splitlines():
        c = row.split("\t", 3)
        if c[0] == "P" and len(c) > 1 and c[1].isdigit() and int(c[1]) < len(out):
            cur = out[int(c[1])] = []
        elif c[0] == "L" and len(c) == 4 and cur is not None:
            cur.append({"t": c[3], "x": float(c[1]), "y": float(c[2])})
    return out


def read_pdfs(paths: list) -> dict:
    import pymupdf
    with _lock:
        result, todo, tmp = {}, [], Path(tempfile.mkdtemp(prefix="fixletters_ocr_"))
        try:
            images = []
            for path in dict.fromkeys(Path(p) for p in paths):
                try:
                    k = _key(path)
                    if k in _cache:
                        result[path] = _cache[k]
                        continue
                    pages = []
                    with pymupdf.open(str(path), filetype="pdf") as d:
                        for page in d:
                            lines = _text_lines(page)
                            real = sum(len(ln["t"]) for ln in lines) >= MIN_TEXT
                            pages.append({"source": "text" if real else "", "lines": lines if real else []})
                            if not real and len(images) < MAX_PAGES:
                                z = WIDTH / page.rect.width
                                f = tmp / f"{len(images):03d}.png"
                                page.get_pixmap(matrix=pymupdf.Matrix(z, z), colorspace=pymupdf.csGRAY).save(str(f))
                                images.append(f)
                                todo.append(pages[-1])
                    result[path] = pages
                except Exception:                    # ไฟล์เสีย/ถูกเอาออกระหว่างอ่าน — ไม่มีคำเตือนสำหรับไฟล์นี้
                    result[path] = []
            try:
                for page, lines in zip(todo, _ocr(images)):
                    if lines is not None:
                        page.update(source="ocr", lines=lines)
            except (OSError, subprocess.SubprocessError):
                pass
            for path, pages in result.items():
                if pages and all(p["source"] for p in pages):          # อ่านไม่ครบ = ลองใหม่ครั้งหน้า
                    _cache[_key(path)] = pages
            while len(_cache) > 100:
                _cache.pop(next(iter(_cache)))
            return result
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
