# -*- coding: utf-8 -*-
"""
ชุดผลลัพธ์ของแท็บหลายฉบับ (slot.batch): โฟลเดอร์ของรอบ 1 โฟลเดอร์ ข้างในมีโฟลเดอร์ละรายการ และไฟล์ ZIP ของทั้งรอบ

    บฑ.31 29-12-2569 11.05/
        TEST 501 สมชาย ใจดี/                       หนังสือของรายการนี้
        บฑ.31 29-12-2569 11.05.zip                 แตกแล้วได้โฟลเดอร์ละรายการ (ไม่มีโฟลเดอร์ครอบอีกชั้น)

แก้รายการแล้วสร้างใหม่ = ลงโฟลเดอร์รอบเดิม และทำ ZIP ใหม่ทั้งไฟล์ ให้ ZIP มีเฉพาะฉบับล่าสุดของรายการที่ยังอยู่บนหน้าจอ
"""
import os
import time
import zipfile
from pathlib import Path

from core.text import safe_stem

# Explorer ของ Windows เห็น ZIP ว่างทั้งไฟล์ ถ้ามีชื่อ "โฟลเดอร์/ไฟล์" ใดยาวเกิน 258 ไบต์ (วัดจริง 29 ธ.ค. 2569 — อักษรไทยตัวละ 3 ไบต์)
ENTRY_MAX = 256
NAME_MAX = 70      # ชื่อโฟลเดอร์รายการ: เหลือที่ให้ชื่อไฟล์ ไม่ให้ path ยาวเกินที่ Windows/Word เปิดได้



def cut(text: str, size: int) -> str:
    """ตัดข้อความให้ไม่เกิน size ไบต์ (UTF-8) โดยไม่ตัดกลางตัวอักษร"""
    return text.encode("utf-8")[:max(size, 0)].decode("utf-8", "ignore").rstrip(" .")


def entry_names(todo: list) -> list:
    """[(ชื่อโฟลเดอร์, [ไฟล์])] -> [(ไฟล์, ชื่อใน ZIP)] ไม่เกิน ENTRY_MAX: ย่อชื่อโฟลเดอร์ก่อน (เหลืออย่างน้อย 60 ไบต์) แล้วจึงย่อชื่อไฟล์"""
    out, used = [], set()
    for name, files in todo:
        room = max(60, ENTRY_MAX - 1 - max(len(f.name.encode("utf-8")) for f in files))
        folder, n = cut(name, room), 1
        while folder.casefold() in used:
            n += 1
            folder = f"{cut(name, room - 5)} ({n})"
        used.add(folder.casefold())
        taken = set()
        for f in files:
            size = ENTRY_MAX - 1 - len(folder.encode("utf-8")) - len(f.suffix.encode("utf-8"))
            stem, n = cut(f.stem, size), 1
            while (stem + f.suffix).casefold() in taken:
                n += 1
                stem = f"{cut(f.stem, size - 5)} ({n})"
            taken.add((stem + f.suffix).casefold())
            out.append((f, f"{folder}/{stem}{f.suffix}"))
    return out


class Bundle:
    def __init__(self, base: Path, prefix: str, chosen: Path = None, now=None):
        self.chosen = chosen             # โฟลเดอร์ที่ผู้ใช้เลือกตอนเริ่มรอบ (None = ข้างไฟล์ต้นฉบับ) — เปลี่ยนแล้วต้องเป็นรอบใหม่
        t = now or time.localtime()
        name = safe_stem(f"{prefix} {t.tm_mday:02d}-{t.tm_mon:02d}-{t.tm_year + 543} {t.tm_hour:02d}.{t.tm_min:02d}")
        self.base, n = Path(base), 1
        self.base.mkdir(parents=True, exist_ok=True)
        while True:
            self.dir = self.base / (name if n == 1 else f"{name} ({n})")
            try:
                self.dir.mkdir()
                break
            except FileExistsError:      # รอบก่อนในนาทีเดียวกัน
                n += 1
        self.names = {}                  # รหัสรายการ -> ชื่อโฟลเดอร์ (คงเดิมตลอดรอบ)
        self.files = {}                  # รหัสไฟล์ต้นฉบับ -> [ไฟล์ที่สร้างล่าสุด]

    @property
    def zip(self) -> Path:
        return self.dir / f"{self.dir.name}.zip"

    def folder(self, key: str, name: str) -> Path:
        """โฟลเดอร์ของรายการ — ชื่อซ้ำกับรายการอื่นในรอบ (อาจารย์และวิชาเดียวกัน) ต่อท้าย (2), (3)"""
        if key not in self.names:
            stem = safe_stem(safe_stem(name)[:NAME_MAX]) or "รายการ"
            used, new, n = {v.casefold() for v in self.names.values()}, stem, 1
            while new.casefold() in used:
                n += 1
                new = f"{stem} ({n})"
            self.names[key] = new
        return self.dir / self.names[key]

    def replace(self, iid: str, new: list, untouched) -> None:
        """จดไฟล์ล่าสุดของต้นฉบับนี้ และลบไฟล์เดิมของรอบนี้ที่ไม่ใช้แล้ว — เฉพาะไฟล์ที่ไม่มีใครแก้ (untouched)"""
        old = [f for f in self.files.pop(iid, []) if f not in new]
        if new:
            self.files[iid] = new
        for f in old:
            try:
                if untouched(f):
                    f.unlink()
                    f.parent.rmdir()     # ลบได้เฉพาะโฟลเดอร์ว่าง
            except OSError:
                pass                     # เปิดค้าง / ยังมีไฟล์อื่น — ปล่อยไว้ (ไม่อยู่ใน ZIP อยู่แล้ว)

    def pack(self, rows: list) -> dict:
        """ทำ ZIP จากรายการ [{'key','ids'}] — เขียนไฟล์ชั่วคราวให้เสร็จก่อนจึงแทนที่ของเดิม"""
        todo = [(self.names[r["key"]], [f for i in r["ids"] for f in self.files.get(i, []) if f.exists()])
                for r in rows if r["key"] in self.names]
        todo = [(name, files) for name, files in todo if files]
        out = {"dir": str(self.dir), "zip": "", "rows": len(todo), "files": sum(len(f) for _, f in todo), "error": ""}
        tmp = self.zip.with_suffix(".tmp")
        try:
            if not todo:
                self.zip.unlink(missing_ok=True)
                if not any(self.dir.iterdir()):      # ไม่มีฉบับไหนสำเร็จ — ไม่ทิ้งโฟลเดอร์ว่างไว้
                    self.dir.rmdir()
                return out
            with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
                for f, name in entry_names(todo):
                    z.write(f, name)
            os.replace(tmp, self.zip)
            out["zip"] = str(self.zip)
        except OSError as e:
            tmp.unlink(missing_ok=True)
            out["error"] = f"ทำไฟล์ ZIP ไม่ได้ — ปิดไฟล์ ZIP หรือไฟล์ในโฟลเดอร์ที่เปิดค้างอยู่ แล้วกด “เปิดไฟล์ ZIP” อีกครั้ง ({e.strerror or e})"
        return out
