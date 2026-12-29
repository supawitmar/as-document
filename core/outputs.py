# -*- coding: utf-8 -*-
"""
วางไฟล์ผลลัพธ์ลงโฟลเดอร์ปลายทาง — hub แปลงลงโฟลเดอร์พักก่อน แล้วย้ายด้วยกฎเดียวกันทุกประเภทเอกสาร:
    - ไฟล์เดิมที่โปรแกรมสร้างและไม่มีใครแก้ = เขียนทับ (ถือเป็นฉบับปรับปรุง — เจ้าของกำหนด)
    - ชื่อซ้ำกับหนังสืออีกฉบับในรอบเดียวกัน / ไฟล์ต้นฉบับ / ไฟล์ที่ถูกแก้หลังโปรแกรมสร้าง / ไฟล์ที่เปิดค้าง
      = ไม่ทับ บันทึกเป็น (2), (3) … พร้อมหมายเหตุ (ชื่อที่มีเลขใช้ซ้ำได้เฉพาะเมื่อมาจากต้นฉบับเดียวกัน — ไม่ทับหนังสืออีกฉบับ)
ลายนิ้วมือ [sha256, ต้นฉบับ] ของไฟล์ที่สร้างจดใน outputs.json (เฉพาะเครื่อง) — ไฟล์ที่ไม่เคยจด (รุ่นก่อน 1.10) ถือว่าทับได้ตามเดิม
"""
import hashlib
import os
import shutil
from pathlib import Path

from core import BASE
from core.store import read_json, write_json

LEDGER = BASE / "outputs.json"
KEEP = 3000
EXTS = ("docx", "pdf", "doc")


def _sha(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def _key(p: Path) -> str:
    return os.path.normcase(os.path.abspath(p))


class Batch:
    """ผลลัพธ์ของการกดแปลงหนึ่งครั้ง — sources: ไฟล์ต้นฉบับที่ห้ามเขียนทับ"""

    def __init__(self, sources=()):
        self.taken = {_key(s): "source" for s in sources}
        led = read_json(LEDGER, {})
        self.ledger = led if isinstance(led, dict) else {}

    def _blocked(self, dest: Path, numbered: bool, src: str) -> str:
        """เหตุผลที่ห้ามใช้ชื่อนี้ ("" = ใช้ได้)"""
        k = _key(dest)
        if k in self.taken:
            return self.taken[k]
        if not dest.exists():
            return ""
        sha, made_from = (self.ledger.get(k) or ["", None])[:2]
        if numbered and made_from != src:
            return "other"
        try:
            return "" if not sha or _sha(dest) == sha else "edited"
        except OSError:
            return "open"

    def place(self, output: dict, outdir: Path, notes: list, src: str = "") -> dict:
        """คัดลอกไฟล์ของเอกสารหนึ่งฉบับ (docx/pdf/doc ใช้เลขเดียวกัน) ไป outdir — คืน output ที่ชี้ไฟล์ปลายทาง"""
        files = {e: Path(output[e]) for e in EXTS if output.get(e) and Path(output[e]).exists()}
        new = {**output, **{e: None for e in EXTS}}
        if not files:
            return new
        outdir = Path(outdir)
        outdir.mkdir(parents=True, exist_ok=True)
        first, n = "", 1
        while True:
            dests = {e: outdir / (f.name if n == 1 else f"{f.stem} ({n}){f.suffix}") for e, f in files.items()}
            why = next((w for d in dests.values() if (w := self._blocked(d, n > 1, str(src)))), "")
            if not why:
                try:
                    for d in dests.values():           # ตรวจว่าเขียนได้ทุกไฟล์ก่อน — ไม่ให้ .docx กับ .pdf ได้คนละเลข
                        if d.exists():
                            open(d, "r+b").close()
                    for e, d in dests.items():
                        shutil.copyfile(files[e], d)
                    break
                except PermissionError:
                    if not any(d.exists() for d in dests.values()):
                        raise                          # โฟลเดอร์เขียนไม่ได้ ไม่ใช่ไฟล์เปิดค้าง
                    why = "open"
            first = first or why
            n += 1
        for e, d in dests.items():
            self.taken[_key(d)] = "batch"
            self.ledger.pop(_key(d), None)
            self.ledger[_key(d)] = [_sha(files[e]), str(src)]
            new[e] = d
        if first:
            old, now = next(iter(files.values())).stem, next(iter(dests.values())).stem
            notes.append({
                "batch": f"มีหนังสืออีกฉบับในรอบนี้ชื่อ “{old}” เหมือนกัน — ฉบับนี้บันทึกเป็น “{now}”",
                "source": f"ชื่อเดียวกับไฟล์ต้นฉบับ จึงบันทึกเป็น “{now}”",
                "edited": f"ไฟล์ “{old}” เดิมถูกแก้ไขหลังโปรแกรมสร้าง จึงไม่เขียนทับ — ฉบับใหม่บันทึกเป็น “{now}”",
                "open": f"ไฟล์ “{old}” เปิดค้างอยู่ จึงบันทึกเป็น “{now}” แทน — ปิดไฟล์เดิมแล้วสร้างใหม่ ถ้าต้องการเขียนทับ",
            }[first])
        return new

    def untouched(self, f: Path) -> bool:
        """ไฟล์ที่โปรแกรมสร้างและยังไม่มีใครแก้"""
        sha = (self.ledger.get(_key(f)) or [""])[0]
        return bool(sha) and Path(f).exists() and _sha(f) == sha

    def close(self):
        """จดลายนิ้วมือไฟล์ที่สร้างรอบนี้ (จดไม่ได้ไม่ทำให้งานล้ม)"""
        try:
            write_json(LEDGER, dict(list(self.ledger.items())[-KEEP:]), indent=0)
        except OSError:
            pass
