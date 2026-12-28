# -*- coding: utf-8 -*-
"""
รอบที่รวบรวมไว้ในเครื่องนี้ (data/rounds.json — ไม่อยู่ใน git, ตัวอัปเดตไม่แตะ) ใช้เติมรายชื่อตอนแบ่งไฟล์เมื่อใบนำเป็นภาพสแกน
เก็บเฉพาะวันที่ + รหัส/หลักสูตร/ชื่อ 20 รอบล่าสุด · วันเดียวกันและรหัสชุดเดียวกัน = รอบเดิม (แทนที่)
"""
from pathlib import Path

from core.store import JsonFile
from core.thaidate import parse_date

FILE = Path(__file__).resolve().parent / "data" / "rounds.json"
KEEP = 20
COLS = ("sid", "prog", "name")


def short_date(iso: str) -> str:
    """2026-12-18 -> 18.12.69"""
    d = parse_date(iso)
    return f"{d.day:02d}.{d.month:02d}.{(d.year + 543) % 100:02d}" if d else ""


def load() -> list:
    """[{'date': ISO, 'students': [{'sid','prog','name'}]}] ใหม่สุดก่อน — ไฟล์ไม่มี/เสีย/รายการผิดรูป = ข้าม"""
    data = JsonFile(FILE).load({})
    items = data.get("rounds") if isinstance(data, dict) else None
    out = []
    for r in items if isinstance(items, list) else []:
        if not isinstance(r, dict) or not isinstance(r.get("date"), str) or not isinstance(r.get("students"), list):
            continue
        people = [{k: str(p.get(k) or "") for k in COLS} for p in r["students"] if isinstance(p, dict)]
        if people and short_date(r["date"]):
            out.append({"date": r["date"], "students": people})
    return out


def _key(r: dict) -> tuple:
    return r["date"], frozenset(p["sid"] for p in r["students"])


def remember(date: str, students: list):
    new = {"date": date, "students": [{k: p[k] for k in COLS} for p in students]}
    JsonFile(FILE).save({"rounds": [new, *(r for r in load() if _key(r) != _key(new))][:KEEP]})


def _labels() -> list:
    out, seen = [], {}
    for r in load():
        a, b = r["students"][0], r["students"][-1]
        s = f"{short_date(r['date'])} · {len(r['students'])} คน · {a['sid']} {a['name']}" + (f" … {b['sid']}" if b is not a else "")
        seen[s] = seen.get(s, 0) + 1
        out.append((s if seen[s] == 1 else f"{s} ({seen[s]})", r))
    return out


def options() -> list:
    """ตัวเลือกในช่อง "รอบที่รวบรวมไว้" """
    return [s for s, _ in _labels()]


def find(label: str) -> "dict | None":
    return next((r for s, r in _labels() if s == label), None)
