# -*- coding: utf-8 -*-
"""
ไฟล์ข้อมูล JSON (รายชื่อวิชา, ผู้ลงนาม, คำแปลที่ผู้ใช้กรอก, ค่าตั้งของโปรแกรม)

ข้อมูลของแต่ละประเภทเก็บใน doctypes/<ประเภท>/data/ — ถ้าเครื่องนี้ยังมีไฟล์ชื่อเดียวกันในที่เก่า (legacy)
จะรวมเข้ามาให้ครั้งแรกที่อ่าน (ค่าจากไฟล์เดิมชนะ เพราะเป็นค่าที่ผู้ใช้แก้/เรียนรู้ไว้)

ข้อมูลต้องไม่หาย: เขียนลงไฟล์ชั่วคราวแล้วสลับชื่อ (ไฟดับ/ปิดเครื่องกลางคันก็ยังได้ฉบับเดิมครบ), เก็บฉบับก่อนหน้าเป็น .bak
และไฟล์ที่อ่านไม่ได้ถูกเก็บเป็น .damaged แล้วใช้ .bak แทน — ไม่เขียนทับด้วยข้อมูลว่าง
"""
import json
import os
import shutil
import threading
import time
from pathlib import Path

_write_lock = threading.Lock()


def write_text(path: Path, text: str):
    """เขียนทั้งไฟล์แบบสลับชื่อ — ผู้อ่านเห็นฉบับเก่าหรือใหม่ที่ครบเท่านั้น"""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}-{threading.get_ident()}.tmp")
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        for wait in (0.05, 0.1, 0.2, 0.4, 0.8, 0):       # โปรแกรมป้องกันไวรัส/ซิงก์ไฟล์อาจเปิดไฟล์ค้างชั่วครู่
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                if not wait:
                    raise
                time.sleep(wait)
    finally:
        tmp.unlink(missing_ok=True)


def _parse(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def read_json(path: Path, default=None):
    """อ่าน JSON — ไม่มีไฟล์ = default, ไฟล์เสีย = เก็บเป็น .damaged แล้วใช้ .bak (ไม่มี .bak = default)"""
    path = Path(path)
    if not path.exists():
        return default
    data = _parse(path)
    if data is not None:
        return data
    try:
        path.read_bytes()
    except OSError:                 # เปิดไม่ได้ชั่วคราว ไม่ใช่ไฟล์เสีย
        time.sleep(0.2)
        data = _parse(path)
        return default if data is None else data
    try:
        shutil.copyfile(path, path.with_name(path.name + ".damaged"))
    except OSError:
        pass
    old = _parse(path.with_name(path.name + ".bak"))
    return default if old is None else old


def write_json(path: Path, data, sort_keys: bool = False, indent: int = 2):
    path = Path(path)
    text = json.dumps(data, ensure_ascii=False, indent=indent, sort_keys=sort_keys)
    with _write_lock:
        old = _parse(path) if path.exists() else None
        if old is not None and old != data:
            try:
                shutil.copyfile(path, path.with_name(path.name + ".bak"))
            except OSError:
                pass
        write_text(path, text)


class JsonFile:
    def __init__(self, path: Path, legacy: Path = None, sort_keys: bool = False):
        self.path = Path(path)
        self.legacy = Path(legacy) if legacy else None
        self.sort_keys = sort_keys

    def _migrate(self):
        if not self.legacy or not self.legacy.exists():
            return
        old = _parse(self.legacy)
        if isinstance(old, dict):
            cur = read_json(self.path)
            self.save({**(cur if isinstance(cur, dict) else {}), **old})
        try:
            self.legacy.replace(self.legacy.with_name(self.legacy.name + ".migrated"))
        except OSError:
            pass

    def exists(self) -> bool:
        self._migrate()
        return self.path.exists()

    def load(self, default=None):
        """อ่านไฟล์ (ไม่มี/อ่านไม่ได้และไม่มีฉบับสำรอง -> default)"""
        self._migrate()
        return read_json(self.path, default)

    def save(self, data):
        write_json(self.path, data, sort_keys=self.sort_keys)
