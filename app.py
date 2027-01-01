# -*- coding: utf-8 -*-
"""
หน้าโปรแกรม "ระบบปรับเอกสาร" (hub) แบบเว็บ — เปิดเป็นหน้าต่างแอปของ Microsoft Edge
ทำงานในเครื่องเท่านั้น: เซิร์ฟเวอร์ฟังที่ 127.0.0.1 และทุกคำขอต้องมี token

hub ไม่มีกฎของเอกสารใดเลย: รายชื่อประเภทเอกสารมาจาก doctypes/ (core.registry) หน้าจอสร้างจาก manifest
ของแต่ละประเภท และการอ่าน/แปลงไฟล์ส่งต่อให้ประเภทนั้น (core.doctype.DocType)
"""
import ctypes
import hashlib
import http.client
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

from core import ASSETS, BASE, registry, render, update, wordbreak
from core.bundle import Bundle
from core.doctype import Job
from core.outputs import Batch
from core.store import read_json, write_json
from core.text import safe_stem

WEB = BASE / "web"
GUIDES = BASE / "guides"           # คู่มือเล่มเต็ม (เล่มของแต่ละประเภทเอกสารอยู่ใน doctypes/<id>/guide.pdf)
BOOKS = {"user": "คู่มือการใช้งาน", "admin": "คู่มือติดตั้งและดูแล"}
DOWNLOADS = Path.home() / "Downloads"
SETTINGS_FILE = BASE / "settings.json"
HISTORY_FILE = BASE / "converted.json"
# ข้อมูลชั่วคราว (มีข้อมูลส่วนบุคคล): ลบเมื่อนำรายการออก เมื่อปิดโปรแกรม และล้างของค้างตอนเปิด (clean_temp)
# แยกโฟลเดอร์ตามโปรเซส — โปรแกรมที่ติดตั้งไว้สองที่เปิดพร้อมกันได้โดยไม่ลบของกันและกัน
TEMP = Path(tempfile.gettempdir()).resolve()
UPLOADS = TEMP / "fixletters_uploads" / str(os.getpid())
PREVIEWS = TEMP / "fixletters_preview" / str(os.getpid())
render.STAGE_ROOT = STAGE = TEMP / "fixletters_stage" / str(os.getpid())      # ผลลัพธ์พักที่นี่ก่อนย้ายไปปลายทาง (core/outputs.py)
TOKEN = secrets.token_urlsafe(16)
APP_WINDOW_TITLE = "ระบบปรับเอกสาร"   # ต้องตรงกับ <title> ใน web/index.html
DEFAULT_SETTINGS = {"format": "docx", "dest": "same", "outdir": "", "doctype": "", "options": {},
                    "nobreak_words": [],   # คำที่ห้ามตัดบรรทัด ที่ผู้ใช้เพิ่มเอง (core/wordbreak.py อ่านจาก settings.json)
                    "form_memory": {}}     # form_memory: ค่าช่องฟอร์มที่ติ๊ก remember {ประเภท: {key: ค่า}}
FORMATS = ("docx", "pdf", "both")     # รูปแบบไฟล์ที่ส่งออก: Word / PDF / Word + PDF

items = {}          # id -> {"path": Path, "origin": "path"|"upload", "doctype": id}
allowed = set()     # ไฟล์/โฟลเดอร์ที่อนุญาตให้เปิดจากหน้าเว็บ
dialog_lock = threading.Lock()
preview_lock = threading.Lock()
preview_files = {}  # รหัสลิงก์ -> (รหัสรายการ, ไฟล์ PDF ตัวอย่าง)
bundles = {}        # รหัสรอบ -> Bundle: โฟลเดอร์และ ZIP ของแท็บหลายฉบับ (core/bundle.py)
preview_cache = {}  # รหัสรายการ -> {"sig", "dir", "result"}: ผลจากปุ่มดูตัวอย่าง (มีทั้ง .docx และ .pdf) ใช้ซ้ำตอนบันทึก
last_ping = [0.0]
restart = threading.Event()   # อัปเดตแล้ว: เปิดโปรแกรมใหม่ แล้วปิดตัวนี้
jobs_running = [0]            # จำนวนงานแปลง/ดูตัวอย่างที่กำลังทำ — ห้ามอัปเดตระหว่างนี้
jobs_lock = threading.Lock()
settings_lock = threading.RLock()     # อ่าน-แก้-บันทึก settings.json ทีละคำขอ
incoming = []                 # ไฟล์ที่ส่งมาจากการเปิดโปรแกรมซ้ำ (ลากมาวางบนไอคอน) — หน้าจอรับไปตอน ping
MAX_JSON = 5 * 1048576        # ขนาดคำขอสูงสุดที่ไม่ใช่ไฟล์
MAX_UPLOAD_MB = 100           # ไฟล์ของประเภทเอกสารที่ไม่กำหนดขนาด
INSTALLS_FILE = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "as-document" / "installs.json"
# โปรแกรมที่เปิดอยู่ของโฟลเดอร์นี้ {"url", "version"} — เปิดซ้ำ = ไปที่หน้าต่างเดิม (hand_over)
RUN_FILE = INSTALLS_FILE.parent / f"running-{hashlib.sha1(os.path.normcase(BASE).encode()).hexdigest()[:8]}.json"
FILES = [a for a in sys.argv[1:] if not a.startswith("--")]


# ---------- ตั้งค่า ----------
def load_settings() -> dict:
    raw = read_json(SETTINGS_FILE, {})
    raw = raw if isinstance(raw, dict) else {}
    s = {**DEFAULT_SETTINGS, **{k: raw[k] for k in DEFAULT_SETTINGS if k in raw}}
    if s["format"] not in FORMATS:
        s["format"] = DEFAULT_SETTINGS["format"]
    opts = dict(raw.get("options") or {})
    if "want_approve" in raw or "mode" in raw:        # settings.json รุ่นก่อน hub (ตัวเลือกของ บฑ.31 อยู่ชั้นบนสุด)
        mode = {"bt31": "eform"}.get(raw.get("mode"), raw.get("mode"))
        opts.setdefault("bt31", {k: v for k, v in (("want_approve", raw.get("want_approve")), ("mode", mode))
                                 if v is not None})
    dts = registry.discover()
    s["options"] = {d.id: {**d.options, **opts.get(d.id, {})} for d in dts.values()}
    if s["doctype"] not in dts:
        s["doctype"] = next(iter(dts), "")
    return s


def save_settings(s: dict):
    clean = {k: s.get(k, v) for k, v in DEFAULT_SETTINGS.items()}
    write_json(SETTINGS_FILE, clean)


def reset_checks():
    """เปิดโปรแกรมใหม่: ช่องติ๊กทุกช่อง (ตัวเลือกแบบเปิด/ปิด) กลับเป็นค่าเริ่มต้นของประเภทเอกสาร (ไม่ติ๊ก)
    — รูปแบบไฟล์ ที่บันทึก และแท็บที่เปิด ยังจำไว้ตามเดิม"""
    s = load_settings()
    for d in registry.all_doctypes():
        o = s["options"].setdefault(d.id, {})
        o.update({k: v for k, v in d.options.items() if isinstance(v, bool)})
    save_settings(s)


def update_settings(patch: dict) -> dict:
    with settings_lock:
        s = load_settings()
        for k, v in patch.items():
            if k == "options":        # รวมทีละประเภทเอกสาร
                for dt_id, o in (v or {}).items():
                    s["options"][dt_id] = {**s["options"].get(dt_id, {}), **o}
            elif k == wordbreak.SETTINGS_KEY:
                s[k] = wordbreak.clean_words(v)
            elif k in DEFAULT_SETTINGS:
                s[k] = v
        save_settings(s)
        return load_settings()


# ---------- รายการไฟล์ ----------
def register(path: Path, origin: str, doctype: str) -> dict:
    path = path.resolve()
    for iid, it in items.items():
        if it["path"] == path and it["doctype"] == doctype:
            return describe(iid)
    iid = uuid.uuid4().hex[:10]
    items[iid] = {"path": path, "origin": origin, "doctype": doctype}
    if origin == "path":
        allowed.add(path.parent)
    return describe(iid)


def describe(iid: str) -> dict:
    it = items[iid]
    dt = registry.get(it["doctype"])
    size_mb = it["path"].stat().st_size / 1048576 if it["path"].exists() else 0
    try:
        if dt.max_mb and size_mb > dt.max_mb:
            info = {"ok": False, "reason": f"ไฟล์ขนาด {size_mb:.1f} MB เกินกำหนด (ไม่เกิน {dt.max_mb} MB)"}
        else:
            info = dt.inspect(it["path"])
            it["info"] = info
            # ช่องที่กำหนดขนาดเองได้ (เช่น ตารางสอน) — ตรวจหลังรู้ว่าไฟล์นี้เป็นของช่องไหน
            slot_max = next((s.get("max_mb") for s in dt.ui.get("slots", []) if s.get("id") == info.get("slot")), None)
            if slot_max and size_mb > slot_max:
                info = {**info, "ok": False, "reason": f"ไฟล์ขนาด {size_mb:.1f} MB เกินกำหนด (ไม่เกิน {slot_max} MB)"}
    except Exception as e:      # ประเภทเอกสารอ่านไฟล์ไม่ได้ — แสดงเป็นแถวที่ใช้ไม่ได้ แทนที่จะล้มทั้งหน้า
        info = {"ok": False, "reason": f"อ่านไฟล์ไม่ได้: {e}"}
    folder = str(it["path"].parent) if it["origin"] == "path" else ""
    return {**info, "subtitle": info.get("subtitle") or folder, "id": iid, "name": it["path"].name,
            "origin": it["origin"], "folder": folder, "doctype": it["doctype"]}


def collect(args: list, prefer: str) -> list:
    """ไฟล์/โฟลเดอร์จากบรรทัดคำสั่ง (หรือที่ลากมาวางบนไอคอน) -> [(path, doctype)]"""
    out = []
    for a in args:
        p = Path(a)
        if p.is_dir():
            dt = registry.get(prefer) if prefer else None
            out += [(f, prefer) for f in (dt.collect_dir(p) if dt else [])]
        elif p.exists() and (dt := registry.for_path(p, prefer)):
            out.append((p, dt.id))
    return out


def converted_log() -> set:
    """ไฟล์ที่เคยแปลงแล้ว (path + เวลาแก้ไข) — ชื่อไฟล์ผลลัพธ์ไม่ได้อ้างชื่อต้นฉบับ จึงต้องจดไว้"""
    done = read_json(HISTORY_FILE)
    if isinstance(done, list):
        return set(done)
    else:
        # ครั้งแรก: นับไฟล์ที่เคยแปลงด้วยชื่อแบบเดิม "Export (xx) - หนังสือ….docx" ว่าแปลงแล้ว
        old = {x.name.split(" - ")[0] for x in DOWNLOADS.glob("Export* - *.docx")}
        return {source_key(p) for p in DOWNLOADS.glob("Export*.doc") if p.stem in old}


def source_key(p: Path) -> str:
    return f"{p.resolve()}|{int(p.stat().st_mtime)}"


def remember_converted(paths: list):
    done = converted_log()
    done.update(source_key(p) for p in paths if p.exists())
    write_json(HISTORY_FILE, sorted(done)[-2000:], indent=0)


def new_in_downloads(doctype: str, days: int = 3) -> list:
    """ไฟล์ใน Downloads ตามรูปแบบชื่อของประเภทเอกสาร ที่ดาวน์โหลดภายใน 3 วันและยังไม่เคยแปลง (ใหม่สุดก่อน)"""
    try:
        pattern = (registry.get(doctype).downloads or {}).get("glob")
    except ValueError:
        return []
    if not pattern:
        return []
    done = converted_log()
    since = time.time() - days * 86400
    new = [p for p in DOWNLOADS.glob(pattern) if p.stat().st_mtime >= since and source_key(p) not in done]
    return sorted(new, key=lambda p: p.stat().st_mtime, reverse=True)


def ask(kind: str, initial: str, picker: dict = None):
    """เปิดหน้าต่างเลือกไฟล์/โฟลเดอร์ของ Windows (ได้ path จริง)"""
    import tkinter as tk
    from tkinter import filedialog
    with dialog_lock:
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        try:
            if kind == "files":
                return list(filedialog.askopenfilenames(
                    parent=root, title=picker.get("title", "เลือกไฟล์"), initialdir=initial,
                    filetypes=picker.get("filters") or [("ทุกไฟล์", "*.*")]))
            return filedialog.askdirectory(parent=root, title="เลือกโฟลเดอร์สำหรับบันทึกไฟล์", initialdir=initial)
        finally:
            root.destroy()


def preview_sig(doctype: str, iid: str, options: dict, extra: dict, companions: list) -> str:
    """ลายเซ็นของสิ่งที่ใช้สร้างเอกสาร — ถ้าเปลี่ยน (ตัวเลือก/ข้อมูลที่กรอก/ไฟล์แนบ/ไฟล์ต้นฉบับ) ต้องสร้างใหม่"""
    comp = sorted(source_key(items[c]["path"]) for c in companions if c in items and c != iid and items[c]["path"].exists())
    return json.dumps([doctype, source_key(items[iid]["path"]), options, extra or {}, comp, wordbreak.custom_words()], sort_keys=True, ensure_ascii=False)


def wanted_exts(fmt: str) -> list:
    return {"pdf": ["pdf"], "both": ["docx", "pdf"]}.get(fmt, ["docx"])


def from_preview(doctype: str, job: Job, options: dict, extra: dict, companions: list, fmt: str):
    """ใช้ไฟล์ที่สร้างไว้ตอนดูตัวอย่าง (ถ้ายังตรงกับตัวเลือกปัจจุบัน) — ไม่ต้องเปิด Word ซ้ำ"""
    c = preview_cache.get(job.id)
    if not c or not c["result"].get("ok") or c["sig"] != preview_sig(doctype, job.id, options, extra, companions):
        return None
    return cached_result(c["result"], fmt)


def cached_result(result: dict, fmt: str):
    """ผลจากตอนดูตัวอย่าง เฉพาะรูปแบบไฟล์ที่เลือก — ไม่ครบ = None (ให้แปลงใหม่) · fixed = ได้ตามที่สร้างไว้เสมอ"""
    exts, outs = wanted_exts(fmt), result.get("outputs", [])
    if outs and all(o.get("fixed") for o in outs):
        ok = all(any(o.get(e) for e in ("docx", "pdf")) and all(Path(o[e]).exists() for e in ("docx", "pdf") if o.get(e)) for o in outs)
        return result if ok else None
    # ทุกฉบับต้องมีไฟล์ตามรูปแบบที่เลือกอย่างน้อยหนึ่งแบบ (ไฟล์ Word ที่จัดแล้วได้ PDF อย่างเดียว)
    if not outs or not all(any(o.get(e) and Path(o[e]).exists() for e in exts) for o in outs):
        return None
    return {**result, "outputs": [{**o, "doc": None, **{e: None for e in ("docx", "pdf") if e not in exts}} for o in outs]}


def deliver(r: dict, outdir: Path, batch: Batch, src="") -> dict:
    """ย้ายไฟล์ของผลหนึ่งรายการไปโฟลเดอร์ปลายทาง ตามกฎไม่ทับกันของ core/outputs.py"""
    notes = list(r.get("notes", []))
    try:
        outs = [batch.place(o, Path(outdir) / safe_stem(o["subdir"]) if o.get("subdir") else outdir, notes, src)
                for o in r.get("outputs", [])]
    except OSError as e:
        return {**r, "ok": False, "outputs": [], "notes": notes,
                "error": f"บันทึกไฟล์ลง “{outdir}” ไม่ได้ — ตรวจว่าโฟลเดอร์ยังอยู่และเขียนได้ ({e.strerror or e})"}
    return {**r, "outputs": outs, "notes": notes}


def new_stage() -> Path:
    d = STAGE / uuid.uuid4().hex[:12]
    d.mkdir(parents=True, exist_ok=True)
    return d


def pack(r: dict) -> dict:
    """ผลของประเภทเอกสาร -> ผลที่ส่งให้หน้าจอ (path เป็นข้อความ) และอนุญาตให้เปิดไฟล์ที่ได้"""
    outputs = [{k: str(o.get(k) or "") for k in ("kind", "label", "docx", "pdf", "doc")} for o in r.get("outputs", [])]
    for o in outputs:
        for f in (o["docx"], o["pdf"], o["doc"]):
            if f:
                allowed.update({Path(f), Path(f).parent})
    return {"ok": bool(r.get("ok")), "error": r.get("error", ""), "notes": r.get("notes", []), "outputs": outputs,
            "docx": next((f for o in outputs for f in (o["docx"], o["pdf"]) if f), "")}


def batch_of(doctype: str) -> dict:
    return next((s["batch"] for s in registry.get(doctype).ui.get("slots", []) if s.get("batch")), {})


def bundle_rows(doctype: str, data: dict) -> list:
    """รายการบนหน้าจอของแท็บหลายฉบับ [{"key", "ids"}] — ตรวจจำนวนไม่ให้เกินที่ประเภทเอกสารกำหนด"""
    rows = [{"key": str(r.get("key")), "ids": list(r.get("ids") or [])} for r in data.get("rows") or [] if r.get("key") in items]
    top = batch_of(doctype).get("max")
    if top and len(rows) > top:
        raise ValueError(f"ทำได้ไม่เกิน {top} รายการต่อรอบ")
    return rows


def row_name(iid: str) -> str:
    """ชื่อโฟลเดอร์ของรายการ: ชื่อสั้นจาก inspect (folder) หรือ pair หรือชื่อไฟล์ที่จะได้"""
    info = items[iid].get("info") or {}
    first = (info.get("outputs_preview") or [""])[0]
    return info.get("folder") or info.get("pair") or (first.get("name") if isinstance(first, dict) else first) or items[iid]["path"].stem


def pack_bundle(rid: str, rows: list) -> dict:
    out = {"id": rid, **bundles[rid].pack(rows)}
    allowed.update(Path(p) for p in (out["dir"], out["zip"]) if p)
    return out


def convert_bundle(doctype: str, data: dict, settings: dict) -> dict:
    """แท็บหลายฉบับ: แปลงลงโฟลเดอร์ของแต่ละรายการในโฟลเดอร์ของรอบ แล้วทำ ZIP — รอบเดิมใช้โฟลเดอร์เดิมจนกว่าจะเปลี่ยนที่บันทึก"""
    req = data["bundle"]
    rows, ids = bundle_rows(doctype, req), [i for g in data["groups"] for i in g["ids"] if i in items]
    chosen = Path(settings["outdir"]) if settings.get("dest") == "folder" and settings.get("outdir") else None
    lead = next((items[r["key"]] for r in rows), None)
    if not lead:
        raise ValueError("ไม่พบไฟล์ในรายการ")
    base = chosen or (lead["path"].parent if lead["origin"] == "path" else DOWNLOADS)
    rid = req.get("id")
    if rid not in bundles or bundles[rid].chosen != chosen or not bundles[rid].dir.exists():
        rid = uuid.uuid4().hex[:10]
        try:
            bundles[rid] = Bundle(base, batch_of(doctype).get("folder") or registry.get(doctype).name, chosen)
        except OSError as e:
            raise ValueError(f"สร้างโฟลเดอร์ใน “{base}” ไม่ได้ — ตรวจว่าโฟลเดอร์ยังอยู่และเขียนได้ ({e.strerror or e})")
    b = bundles[rid]
    dest = {i: b.folder(r["key"], row_name(r["key"])) for r in rows for i in r["ids"]}
    try:
        results = convert(doctype, ids, settings, data.get("extra") or {}, groups=data["groups"], dest=dest, bundle=b, keep=set(dest))
    finally:
        packed = pack_bundle(rid, rows)
    return {"results": results, "bundle": packed}


def convert(doctype: str, ids: list, settings: dict, extra: dict = None, companions=(), groups=None,
            dest: dict = None, bundle: Bundle = None, keep=()) -> dict:
    """groups: [{"ids", "options", "companions"}] = กดครั้งเดียวแต่แต่ละกลุ่มใช้ตัวเลือกของตัวเอง (แท็บหลายฉบับ)
    dest: โฟลเดอร์ปลายทางของแต่ละไฟล์ · bundle/keep: จดไฟล์ของรอบ และเก็บกวาดไฟล์ของต้นฉบับที่ไม่อยู่ใน keep (ดู convert_bundle)"""
    groups = groups or [{"ids": ids, "companions": companions}]
    ids = [i for g in groups for i in g["ids"]]
    dt = registry.get(doctype)
    chosen = Path(settings["outdir"]) if settings.get("dest") == "folder" and settings.get("outdir") else None
    stage = new_stage()
    jobs = [Job(i, items[i]["path"], stage) for i in ids if i in items and items[i]["doctype"] == doctype]
    # ต้นฉบับของแต่ละรายการ (ไฟล์ที่ลากมาวางได้ path ใหม่ทุกครั้ง จึงใช้ชื่อไฟล์)
    local = {j.id: items[j.id]["origin"] == "path" for j in jobs}
    src = {j.id: j.path if local[j.id] else j.path.name for j in jobs}
    dest = {j.id: (dest or {}).get(j.id) or chosen or (j.path.parent if local[j.id] else DOWNLOADS) for j in jobs}
    fmt, extra = settings.get("format"), extra or {}
    results = {}
    batch = Batch(j.path for j in jobs)             # ชื่อไฟล์ซ้ำกันข้ามกลุ่มก็ไม่ทับกัน

    def run(g: dict):
        opts = {**settings["options"].get(doctype, {}), **(g.get("options") or {})}
        comps, todo = [c for c in g.get("companions") or [] if c in items], []
        with preview_lock:                          # ระหว่างคัดลอก ห้ามสร้าง/ลบตัวอย่าง
            for j in (j for j in jobs if j.id in g["ids"]):
                r = None if j.id in comps else from_preview(doctype, j, opts, extra.get(j.id), comps, fmt)
                if r:
                    results[j.id] = deliver(r, dest[j.id], batch, src[j.id])
                else:
                    todo.append(j)
        if any(j.id not in comps for j in todo):    # มีหนังสือที่ยังไม่ได้ดูตัวอย่าง (หรือเปลี่ยนตัวเลือกหลังดู) -> แปลงด้วย Word
            made = dt.convert(todo, opts, "both" if fmt == "both" else fmt == "pdf", extra, log=lambda m: None)
            results.update({jid: deliver(r, dest[jid], batch, src[jid]) for jid, r in made.items()})
        render.plan["done"] += sum(j not in comps for j in g["ids"])

    try:
        if len(groups) > 1:
            render.plan.update(done=0, total=sum(j not in (g.get("companions") or []) for g in groups for j in g["ids"]))
        for g in groups:
            run(g)
        if bundle:
            for i in {*ids, *(k for k in bundle.files if k not in keep and k in items)}:      # เอาออกจากหน้าจอแล้ว = ไม่ลบไฟล์ที่สร้างไว้
                r = results.get(i) if i in keep else None
                bundle.replace(i, [Path(o[e]) for o in (r or {}).get("outputs", []) for e in ("docx", "pdf", "doc") if o.get(e)],
                               batch.untouched)
    finally:
        render.plan.update(done=0, total=0)
        batch.close()
        render.release_stage(stage)
    out = {jid: pack(r) for jid, r in results.items()}
    remember_converted([j.path for j in jobs if local[j.id] and out.get(j.id, {}).get("ok")])
    return out


def preview(doctype: str, iid: str, options: dict, extra: dict, companions=()) -> dict:
    """ปุ่ม "ดูตัวอย่าง": สร้าง PDF ชั่วคราว (ไม่บันทึกลงโฟลเดอร์ผลลัพธ์) แล้วคืนลิงก์ให้หน้าจอแสดง"""
    if iid not in items or items[iid]["doctype"] != doctype:
        raise ValueError("ไม่พบไฟล์ในรายการ")
    dt = registry.get(doctype)
    opts = {**load_settings()["options"].get(doctype, {}), **(options or {})}
    with preview_lock:
        drop_preview(iid)                                  # ตัวอย่างเดิมของรายการนี้
        outdir = PREVIEWS / iid / uuid.uuid4().hex[:8]
        outdir.mkdir(parents=True, exist_ok=True)
        comp = [Job(c, items[c]["path"], outdir) for c in companions if c in items and c != iid]
        r = dt.preview(Job(iid, items[iid]["path"], outdir), opts, extra or {}, log=lambda m: None, companions=comp)
        preview_cache[iid] = {"sig": preview_sig(doctype, iid, opts, extra, list(companions)), "dir": outdir, "result": r}
        return preview_pages(iid, r)


def preview_pages(owner: str, r: dict) -> dict:
    """ลิงก์ PDF ตัวอย่างให้หน้าจอแสดง (เปิดได้ระหว่างที่ตัวอย่างยังอยู่ใน preview_cache)"""
    pages = []
    for o in r.get("outputs", []):
        if o.get("pdf") and Path(o["pdf"]).exists():
            key = uuid.uuid4().hex[:12]
            preview_files[key] = (owner, Path(o["pdf"]))
            pages.append({"kind": o.get("kind", ""), "label": o.get("label", ""), "url": f"/preview/{key}/{quote(Path(o['pdf']).name)}"})
    if pages:
        return {"ok": True, "error": "", "notes": r.get("notes", []), "pages": pages}
    return {"ok": False, "error": r.get("error") or "สร้างตัวอย่างไม่ได้ — ต้องใช้ Microsoft Word ในเครื่อง",
            "notes": r.get("notes", []), "pages": []}


# ---------- ทางเข้าแบบฟอร์มกรอกข้อมูล (ประเภทเอกสารที่มี ui["form"] เช่น ext_ebook) ----------
def form_of(dt, values: dict) -> dict:
    """ฟอร์มของแท็บที่เปิดอยู่ (values["mode"]) หรือฟอร์มเดียวของประเภทเอกสาร"""
    forms = dt.ui.get("forms")
    return (forms.get((values or {}).get("mode")) or next(iter(forms.values()))) if forms else dt.ui.get("form") or {}


def form_fields(dt, values: dict = None) -> list:
    return [f for sec in form_of(dt, values).get("sections", []) for f in sec.get("fields", [])]


def form_file(doctype: str, v):
    """ไฟล์ในฟอร์ม: หน้าจอส่งมาแค่รหัส — path มาจากรายการที่โปรแกรมรับไว้เท่านั้น (ไม่เชื่อ path จากหน้าจอ)"""
    iid = v.get("id") if isinstance(v, dict) else None
    it = items.get(iid)
    if not it or it["doctype"] != doctype or not it["path"].exists():
        return None
    return {**(it.get("info") or {}), "id": iid, "name": it["path"].name, "path": it["path"]}


def item_pdf(iid: str):
    """ไฟล์ PDF ที่รับไว้ในรายการ ให้หน้าจอเปิดดูได้ — path มาจากรายการเท่านั้น (ไม่ใช่ PDF หรือไม่อยู่ในรายการ = None)"""
    p = (items.get(iid) or {}).get("path")
    return p if p and p.suffix.lower() == ".pdf" and p.exists() else None


def form_values(doctype: str, values: dict) -> dict:
    """ค่าจากหน้าจอ -> ค่าที่ส่งให้ประเภทเอกสาร (เติมข้อมูลไฟล์ของช่อง file และ table)"""
    out = dict(values or {})
    for f in form_fields(registry.get(doctype), out):
        v = out.get(f["key"])
        if f.get("type") == "file":
            out[f["key"]] = form_file(doctype, v)
        elif f.get("type") == "table":
            rows = [r for r in v if isinstance(r, dict)][:f.get("rows", 50)] if isinstance(v, list) else []
            out[f["key"]] = [{**{c["key"]: str(r.get(c["key"]) or "") for c in f.get("columns", [])},
                              **({"file": form_file(doctype, r.get("file"))} if f.get("files") else {})} for r in rows]
    return out


def form_error_text(dt, values: dict, errors: dict) -> str:
    """ข้อผิดพลาดของฟอร์มเป็นบรรทัดเดียว — ช่องในตารางบอกแถวและเหตุผล"""
    labels = {f["key"]: f.get("label", f["key"]) for f in form_fields(dt, values)}
    out = []
    for k, msg in errors.items():
        name, _, cell = k.partition(".")
        row = cell.split(".")[0]
        out.append(f"{labels.get(name, name)} แถว {int(row) + 1}: {msg}" if row.isdigit() else labels.get(name, name))
    return ", ".join(out[:5]) + (f" และอีก {len(out) - 5} จุด" if len(out) > 5 else "")


def form_sig(doctype: str, values: dict, options: dict) -> str:
    return json.dumps([doctype, values or {}, options or {}, wordbreak.custom_words()], sort_keys=True, ensure_ascii=False)


def form_check(doctype: str, values: dict) -> dict:
    r = registry.get(doctype).check_form(form_values(doctype, values))
    return {"ok": bool(r.get("ok")), "errors": r.get("errors") or {}, "warnings": r.get("warnings") or [],
            "outputs_preview": [p if isinstance(p, dict) else {"name": str(p)} for p in r.get("outputs_preview") or []]}


def form_preview(doctype: str, values: dict, options: dict) -> dict:
    dt = registry.get(doctype)
    opts = {**load_settings()["options"].get(doctype, {}), **(options or {})}
    owner = f"form:{doctype}"
    with preview_lock:
        drop_preview(owner)
        outdir = PREVIEWS / f"form-{doctype}" / uuid.uuid4().hex[:8]
        outdir.mkdir(parents=True, exist_ok=True)
        r = dt.preview_form(form_values(doctype, values), opts, outdir, log=lambda m: None)
        preview_cache[owner] = {"sig": form_sig(doctype, values, opts), "dir": outdir, "result": r}
        return preview_pages(owner, r)


def form_convert(doctype: str, values: dict, settings: dict) -> dict:
    """สร้างเอกสารจากฟอร์ม — ใช้ไฟล์ตอนดูตัวอย่างถ้าข้อมูล/ตัวเลือกยังเหมือนเดิม ไม่ต้องเปิด Word ซ้ำ"""
    dt = registry.get(doctype)
    values = values or {}
    chosen = Path(settings["outdir"]) if settings.get("dest") == "folder" and settings.get("outdir") else None
    outdir, fmt = chosen or DOWNLOADS, settings.get("format")
    opts = settings["options"].get(doctype, {})
    check = form_check(doctype, values)
    if check["errors"]:
        return {"ok": False, "error": "กรอกข้อมูลให้ครบ/ถูกต้องก่อน: " + form_error_text(dt, values, check["errors"]),
                "notes": [], "outputs": [], "docx": ""}
    c = preview_cache.get(f"form:{doctype}")
    r = None
    if c and c["result"].get("ok") and c["sig"] == form_sig(doctype, values, opts):
        r = cached_result(c["result"], fmt)
    stage, batch = new_stage(), Batch()
    try:
        if not r:
            r = dt.convert_form(form_values(doctype, values), opts, "both" if fmt == "both" else fmt == "pdf", stage, log=lambda m: None)
        out = pack(deliver(r, outdir, batch))
    finally:
        batch.close()
        render.release_stage(stage)
    if out["ok"]:
        remember_form(doctype, values)
        try:
            dt.form_saved(form_values(doctype, values))
        except Exception:                         # ไฟล์บันทึกแล้ว — จำข้อมูลไม่ได้ไม่ถือว่าสร้างไม่สำเร็จ
            out["notes"] = [*out["notes"], "จำข้อมูลรอบนี้ไว้ไม่ได้ — ไฟล์ที่สร้างใช้ได้ตามปกติ"]
        if dt.ui.get("forms"):                    # ตัวเลือกที่มาจากข้อมูลที่เพิ่งจำ (เช่น รอบที่รวบรวมไว้) ให้หน้าจอเห็นทันที
            out["manifest"] = dt.manifest()
    return out


def remember_form(doctype: str, values: dict):
    """จำค่าช่องที่ประเภทเอกสารกำหนด remember (เช่น ชื่อ/ตำแหน่งผู้เสนอ) ไว้เติมครั้งหน้า — เฉพาะเครื่องนี้"""
    keep = {f["key"]: values.get(f["key"], "") for f in form_fields(registry.get(doctype), values) if f.get("remember")}
    if keep:
        with settings_lock:
            s = load_settings()
            mem = dict(s.get("form_memory") or {})
            mem[doctype] = {**mem.get(doctype, {}), **keep}
            s["form_memory"] = mem
            save_settings(s)


def form_prefill(doctype: str, path: Path) -> dict:
    r = registry.get(doctype).prefill_form(Path(path))
    return {"values": r.get("values") or {}, "notes": r.get("notes") or [], "error": r.get("error") or ""}


def form_fill(doctype: str, key: str, values: dict) -> dict:
    """ช่องที่ใส่ fills ถูกเลือก (วางไฟล์/เลือกรายการ) -> ค่าที่จะเติมลงฟอร์ม"""
    r = registry.get(doctype).fill_form(key, form_values(doctype, values))
    return {"values": r.get("values") or {}, "notes": r.get("notes") or [], "error": r.get("error") or ""}


def form_review(doctype: str, values: dict) -> dict:
    """จุดที่ควรดูในไฟล์ที่วาง — เตือนอย่างเดียว ตรวจไม่ได้ก็ไม่ขวางงาน"""
    r = registry.get(doctype).review_form(form_values(doctype, values))
    return {"warnings": {k: [str(m) for m in v] for k, v in (r.get("warnings") or {}).items() if v}}


def form_paste(doctype: str, key: str, text: str) -> dict:
    r = registry.get(doctype).parse_paste(key, text)
    return {"rows": r.get("rows") or [], "notes": r.get("notes") or []}


def drop_preview(iid: str):
    c = preview_cache.pop(iid, None)
    if c:
        shutil.rmtree(c["dir"].parent, ignore_errors=True)
    for k in [k for k, (owner, _) in preview_files.items() if owner == iid]:
        del preview_files[k]


def upload_limit(doctype: str) -> int:
    """ขนาดไฟล์สูงสุด (ไบต์) ที่ประเภทเอกสารนี้รับ — หน้าจอและ describe() ตรวจตามช่องอีกชั้น"""
    try:
        dt = registry.get(doctype)
    except ValueError:
        return MAX_JSON
    mb = max([m for m in [dt.max_mb, *(s.get("max_mb") for s in dt.ui.get("slots", []))] if m] or [MAX_UPLOAD_MB])
    return int((mb + 1) * 1048576)


def forget_upload(path: Path):
    """ลบไฟล์ที่ลากมาวาง (สำเนาของโปรแกรม ไม่ใช่ไฟล์ต้นฉบับของผู้ใช้)"""
    if UPLOADS in path.parents:
        shutil.rmtree(path.parent, ignore_errors=True)


def clean_temp(hours: float = 0):
    """ลบข้อมูลชั่วคราวของโปรแกรมใน %TEMP% (ไฟล์ที่ลากมาวาง ตัวอย่าง ผลลัพธ์พัก และของค้างจากรอบที่ปิดกลางคัน)
    hours: ลบเฉพาะที่เก่ากว่านี้"""
    limit = time.time() - hours * 3600
    for d in TEMP.glob("fixletters_*"):
        try:
            if d.is_dir() and not d.is_symlink() and (not hours or d.stat().st_mtime < limit):
                shutil.rmtree(d, ignore_errors=True)
        except OSError:
            pass


def is_allowed(p: Path) -> bool:
    return p in allowed or p.parent in allowed and p.suffix.lower() in (".docx", ".pdf", ".doc")


REQUIRED_LIBS = {"pymupdf": "pymupdf", "PIL": "pillow"}     # ชื่อที่ import -> ชื่อที่ pip


def missing_libs() -> list:
    import importlib.util
    return [pip for mod, pip in REQUIRED_LIBS.items() if importlib.util.find_spec(mod) is None]


def books() -> list:
    """คู่มือเล่มเต็มของโปรแกรม (guides/) ที่มีไฟล์อยู่จริง"""
    return [{"id": k, "label": label} for k, label in BOOKS.items() if (GUIDES / f"{k}.pdf").is_file()]


def init_payload() -> dict:
    s = load_settings()
    initial = [register(p, "path", d) for p, d in collect(FILES, s["doctype"])]
    if initial and initial[0]["doctype"] != s["doctype"]:     # เปิดพร้อมไฟล์ -> ไปที่ประเภทเอกสารของไฟล์นั้น
        s = update_settings({"doctype": initial[0]["doctype"]})
    return {"settings": s, "doctypes": [d.manifest() for d in registry.all_doctypes()],
            "load_errors": {k: v.strip().splitlines()[-1] for k, v in registry.errors.items()},
            "missing_libs": missing_libs(), "version": update.read_version()["version"], "python": sys.executable.replace("pythonw.exe", "python.exe"),
            "items": initial, "downloads": str(DOWNLOADS), "books": books(),
            "downloads_new": {d.id: len(new_in_downloads(d.id)) for d in registry.all_doctypes() if d.downloads}}


# ---------- HTTP ----------
class Handler(BaseHTTPRequestHandler):
    timeout = 120             # คำขอที่ส่งข้อมูลค้างไม่ครบ: ไม่ถือสายไว้ตลอด

    def log_message(self, *a):
        pass

    def _local(self) -> bool:
        """รับเฉพาะคำขอจากหน้าของโปรแกรมเอง — กันเว็บอื่นหลอกเบราว์เซอร์ให้เรียกเข้ามา (DNS rebinding / ข้ามเว็บ)"""
        port = self.server.server_address[1]
        hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
        origin = self.headers.get("Origin")
        return (self.headers.get("Host") or "").lower() in hosts and (
            origin is None or origin.lower() in {f"http://{h}" for h in hosts})

    def _length(self, limit: int) -> int:
        """ขนาดข้อมูลของคำขอ — ผิดรูปหรือเกิน limit = ValueError"""
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = -1
        if n < 0:
            raise ValueError("คำขอไม่ถูกต้อง")
        if n > limit:
            raise ValueError(f"ข้อมูลใหญ่เกินกำหนด (ไม่เกิน {limit // 1048576} MB)")
        return n

    def _send(self, code=200, body=b"", ctype="application/json; charset=utf-8", headers=None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        self.send_header("Referrer-Policy", "no-referrer")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"))

    def _refuse(self, error: str, code: int):
        """ปฏิเสธ POST: ตอบก่อน แล้วอ่านข้อมูลที่ค้างทิ้ง (ไม่เกิน 32 MB / 5 วินาที)
        ปิดสายทั้งที่ยังมีข้อมูลค้าง Windows จะตัดสายทันที หน้าจอจึงไม่ได้ข้อความบอกสาเหตุ"""
        self.close_connection = True
        self._json({"error": error}, code)
        try:
            self.connection.shutdown(socket.SHUT_WR)
            self.connection.settimeout(1)
            left, end = 32 * 1048576, time.monotonic() + 5
            while left > 0 and time.monotonic() < end:
                chunk = self.rfile.read1(65536)
                if not chunk:
                    break
                left -= len(chunk)
        except OSError:
            pass

    def _authorized(self, query) -> bool:
        return secrets.compare_digest(self.headers.get("X-Token") or query.get("token", [""])[0], TOKEN)

    def do_GET(self):
        if not self._local():
            return self._json({"error": "forbidden"}, 403)
        url = urlparse(self.path)
        if url.path in ("/", "/index.html"):
            nonce = secrets.token_urlsafe(16)
            html = (WEB / "index.html").read_text(encoding="utf-8").replace("{{TOKEN}}", TOKEN).replace("{{NONCE}}", nonce)
            return self._send(200, html.encode("utf-8"), "text/html; charset=utf-8", {"Content-Security-Policy": (
                f"default-src 'none'; script-src 'nonce-{nonce}'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
                "font-src https://fonts.gstatic.com; img-src 'self' data:; connect-src 'self'; frame-src 'self'; "
                "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")})
        if url.path == "/api/alive":
            return self._json({"app": "as-document"})
        if url.path == "/icon.png":
            return self._send(200, (ASSETS / "app_icon.png").read_bytes(), "image/png")
        q = parse_qs(url.query)
        if not self._authorized(q):
            return self._json({"error": "forbidden"}, 403)
        last_ping[0] = time.time()
        if url.path == "/api/init":
            return self._json(init_payload())
        if url.path == "/api/progress":
            return self._json(dict(render.progress))
        if url.path.startswith(("/preview/", "/file/")):      # /preview/<รหัสลิงก์>/<ชื่อ>.pdf · /file/<รหัสรายการ>/<ชื่อ>.pdf
            key = url.path.split("/")[2]
            f = item_pdf(key) if url.path.startswith("/file/") else preview_files.get(key, ("", None))[1]
            if not f or not f.exists():
                return self._json({"error": "not found"}, 404)
            return self._send(200, f.read_bytes(), "application/pdf",
                              {"Content-Disposition": f"inline; filename*=UTF-8''{quote(f.name)}"})
        if url.path.startswith("/guide/"):             # /guide/<รหัสประเภทเอกสาร>/<ชื่อ>.pdf
            try:
                dt = registry.get(url.path.split("/")[2])
            except ValueError:
                return self._json({"error": "not found"}, 404)
            f = dt.guide_file()
            if not f:
                return self._json({"error": "not found"}, 404)
            return self._send(200, f.read_bytes(), "application/pdf",
                              {"Content-Disposition": f"inline; filename*=UTF-8''{quote(safe_stem(f'คู่มือการทำ {dt.name}'))}.pdf"})
        if url.path.startswith("/book/"):              # /book/<รหัสเล่ม>/<ชื่อ>.pdf
            book = next((b for b in books() if b["id"] == url.path.split("/")[2]), None)
            if not book:
                return self._json({"error": "not found"}, 404)
            name = quote(safe_stem(f"{book['label']} ระบบปรับเอกสาร"))
            return self._send(200, (GUIDES / f"{book['id']}.pdf").read_bytes(), "application/pdf",
                              {"Content-Disposition": f"inline; filename*=UTF-8''{name}.pdf"})
        if url.path == "/api/downloads_count":
            return self._json({"count": len(new_in_downloads(q.get("doctype", [""])[0]))})
        return self._json({"error": "not found"}, 404)

    def do_POST(self):
        if not self._local():
            return self._refuse("forbidden", 403)
        url = urlparse(self.path)
        q = parse_qs(url.query)
        if not self._authorized(q):
            return self._refuse("forbidden", 403)
        last_ping[0] = time.time()
        upload = url.path in ("/api/upload_raw", "/api/form/prefill_raw")
        try:
            n = self._length(upload_limit(q.get("doctype", [""])[0]) if upload else MAX_JSON)
        except ValueError as e:
            return self._refuse(str(e), 413)
        if upload:                                       # ไฟล์ที่ลากมาวาง: รับเป็นไบต์ตรง ๆ (ไฟล์ใหญ่ไม่กินหน่วยความจำ)
            try:
                if url.path == "/api/form/prefill_raw":          # วางไฟล์บนฟอร์ม -> เติมช่องให้อัตโนมัติ (ไม่เพิ่มเป็นรายการ)
                    doctype = q.get("doctype", [""])[0]
                    f = self.save_upload(q, n, doctype)
                    try:
                        return self._json(form_prefill(doctype, f))
                    finally:
                        forget_upload(f)                 # อ่านค่าแล้วไม่ต้องใช้ไฟล์อีก
                return self._json(self.upload_raw(q, n))
            except Exception as e:
                return self._json({"error": str(e)}, 500)
        try:
            data = json.loads(self.rfile.read(n) or b"{}") if n else {}
        except ValueError:
            return self._json({"error": "bad json"}, 400)
        try:
            return self._json(self.route(url.path, data))
        except Exception as e:  # ส่งข้อผิดพลาดกลับไปแสดงบนหน้าจอ
            return self._json({"error": str(e)}, 500)

    def upload_raw(self, q, n: int) -> dict:
        doctype = q.get("doctype", [""])[0]
        return {"item": register(self.save_upload(q, n, doctype), "upload", doctype)}

    def save_upload(self, q, n: int, doctype: str) -> Path:
        registry.get(doctype)
        name = Path(q.get("name", ["file"])[0] or "file").name
        d = UPLOADS / uuid.uuid4().hex[:8]
        d.mkdir(parents=True, exist_ok=True)
        with open(d / name, "wb") as f:
            left = n
            while left > 0:
                chunk = self.rfile.read(min(left, 1 << 20))
                if not chunk:
                    break
                f.write(chunk)
                left -= len(chunk)
        if left:
            shutil.rmtree(d, ignore_errors=True)
            raise ValueError("รับไฟล์ไม่ครบ — ลองวางไฟล์อีกครั้ง")
        return d / name

    def route(self, path, data):
        doctype = data.get("doctype") or ""
        if path == "/api/ping":
            got = [incoming.pop(0) for _ in range(len(incoming))]
            return {"ok": True, "items": got}
        if path == "/api/attach":                        # เปิดโปรแกรมซ้ำ: รับไฟล์ แล้วเปิดหน้าต่างถ้าปิดไปแล้ว
            s = load_settings()
            incoming.extend(register(p, "path", d) for p, d in collect(data.get("files") or [], s["doctype"]))
            if not app_window_open():
                open_window(f"http://127.0.0.1:{self.server.server_address[1]}/")
            return {"ok": True}
        if path == "/api/cancel":
            render.cancelled.set()
            return {"ok": True}
        if path == "/api/update/check":
            return update.check()
        if path == "/api/update/apply":
            with jobs_lock:
                if jobs_running[0]:
                    raise ValueError("กำลังแปลงไฟล์อยู่ — รอให้เสร็จก่อนแล้วค่อยกดอัปเดต")
                jobs_running[0] += 1          # กันไม่ให้เริ่มแปลงไฟล์ระหว่างอัปเดต
            try:
                r = update.apply(log=lambda m: None)
            finally:
                with jobs_lock:
                    jobs_running[0] -= 1
            relaunch = "--serve" not in sys.argv
            if relaunch:
                threading.Timer(1.0, relaunch_app).start()
            return {**r, "relaunch": relaunch}
        if path == "/api/pick_files":
            picker = registry.get(doctype).pickers.get(data.get("pick"), {})
            return {"items": [register(Path(p), "path", doctype) for p in ask("files", str(DOWNLOADS), picker)]}
        if path == "/api/pick_folder":
            s = load_settings()
            return {"path": ask("folder", s.get("outdir") or str(DOWNLOADS)) or ""}
        if path == "/api/downloads":
            return {"items": [register(p, "path", doctype) for p in new_in_downloads(doctype)]}
        if path == "/api/remove":
            for i in data.get("ids", []):
                it = items.pop(i, None)
                with preview_lock:
                    drop_preview(i)
                if it and it["origin"] == "upload":
                    forget_upload(it["path"])
            return {"ok": True}
        if path == "/api/settings":
            return {"settings": update_settings(data)}
        if path == "/api/preview":
            with job():
                return preview(doctype, data.get("id") or "", data.get("options") or {}, data.get("extra") or {},
                               data.get("companions") or [])
        if path == "/api/convert":
            s = load_settings()
            patch = data.get("settings", {})
            s.update({k: v for k, v in patch.items() if k in DEFAULT_SETTINGS and k != "options"})
            for dt_id, o in (patch.get("options") or {}).items():
                s["options"][dt_id] = {**s["options"].get(dt_id, {}), **o}
            with job():
                if data.get("bundle") and data.get("groups"):
                    return convert_bundle(doctype, data, s)
                return {"results": convert(doctype, data.get("ids", []), s, data.get("extra") or {},
                                           data.get("companions") or [], data.get("groups"))}
        if path == "/api/bundle":              # ปุ่ม "เปิดไฟล์ ZIP": ทำ ZIP ใหม่จากไฟล์ล่าสุด (รวมที่แก้ใน Word แล้ว) แล้วเปิดโฟลเดอร์
            rid = data.get("id")
            if rid not in bundles or not bundles[rid].dir.exists():
                raise ValueError("ไม่พบโฟลเดอร์ของรอบนี้ — อาจถูกย้ายหรือลบไปแล้ว")
            with job():
                return pack_bundle(rid, bundle_rows(doctype, data))
        if path == "/api/form/check":
            return form_check(doctype, data.get("values") or {})
        if path == "/api/form/review":
            return form_review(doctype, data.get("values") or {})
        if path == "/api/form/fill":
            return form_fill(doctype, data.get("key") or "", data.get("values") or {})
        if path == "/api/form/paste":
            return form_paste(doctype, data.get("key") or "", str(data.get("text") or "")[:100000])
        if path == "/api/form/preview":
            with job():
                return form_preview(doctype, data.get("values") or {}, data.get("options") or {})
        if path == "/api/form/convert":
            s = load_settings()
            patch = data.get("settings", {})
            s.update({k: v for k, v in patch.items() if k in ("format", "dest", "outdir")})
            for dt_id, o in (patch.get("options") or {}).items():
                s["options"][dt_id] = {**s["options"].get(dt_id, {}), **o}
            with job():
                return form_convert(doctype, data.get("values") or {}, s)
        if path == "/api/form/prefill_pick":
            pre = (registry.get(doctype).ui.get("form") or {}).get("prefill") or {}
            pats = " ".join("*" + e for e in pre.get("accept") or [".pdf"])
            picked = ask("files", str(DOWNLOADS), {"title": pre.get("label", "เลือกไฟล์"),
                                                   "filters": [(pre.get("label", "ไฟล์"), pats), ("ทุกไฟล์", "*.*")]})
            return form_prefill(doctype, picked[0]) if picked else {"values": {}, "notes": [], "error": ""}
        if path in ("/api/open", "/api/reveal"):
            p = Path(data.get("path") or "")
            if not p.exists() or not is_allowed(p):
                raise ValueError("ไม่อนุญาตให้เปิดไฟล์นี้")
            if path == "/api/open":
                os.startfile(p)
            elif p.is_dir():
                os.startfile(p)
            else:
                subprocess.Popen(f'explorer /select,"{p}"')
            return {"ok": True}
        raise ValueError("ไม่รู้จักคำสั่ง")


# ---------- เปิดหน้าต่าง ----------
def find_edge():
    for env in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
        base = os.environ.get(env)
        if base and (p := Path(base) / "Microsoft" / "Edge" / "Application" / "msedge.exe").exists():
            return p
    return None


class job:
    """นับงานแปลง/ดูตัวอย่างที่กำลังทำ (with job(): ...) — ระหว่างอัปเดตจะไม่รับงานใหม่"""
    def __enter__(self):
        with jobs_lock:
            if not jobs_running[0]:
                render.cancelled.clear()
            jobs_running[0] += 1

    def __exit__(self, *exc):
        with jobs_lock:
            jobs_running[0] -= 1


def remember_install():
    """จำตำแหน่งโปรแกรมนี้ (และ Python ที่ใช้) ให้ตัวอัปเดตแบบ manual หาเจอเสมอ — %LOCALAPPDATA%/as-document/installs.json"""
    try:
        known = json.loads(INSTALLS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        known = []
    me = {"dir": str(BASE), "python": sys.executable.replace("pythonw.exe", "python.exe"),
          "version": update.read_version()["version"], "seen": time.strftime("%Y-%m-%d %H:%M")}
    known = [me] + [k for k in known if isinstance(k, dict) and k.get("dir") != me["dir"] and Path(k.get("dir", "")).exists()]
    try:
        INSTALLS_FILE.parent.mkdir(parents=True, exist_ok=True)
        INSTALLS_FILE.write_text(json.dumps(known[:10], ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        pass


def relaunch_app():
    """หลังอัปเดต: เปิดโปรแกรมรุ่นใหม่ (หน้าต่างใหม่) แล้วให้ตัวนี้ปิดเอง"""
    RUN_FILE.unlink(missing_ok=True)                  # ให้ตัวใหม่เปิดเต็มตัว ไม่ส่งต่อกลับมาที่ตัวนี้
    pyw = Path(sys.executable).with_name("pythonw.exe")
    subprocess.Popen([str(pyw if pyw.exists() else sys.executable), str(BASE / "app.py")], cwd=str(BASE))
    restart.set()


def app_window_open() -> bool:
    return bool(ctypes.windll.user32.FindWindowW(None, APP_WINDOW_TITLE))


def open_window(url: str):
    edge = find_edge()
    if edge:
        subprocess.Popen([str(edge), f"--app={url}", "--window-size=1180,900"])
    else:
        webbrowser.open(url)


def focus_window():
    u = ctypes.windll.user32
    u.FindWindowW.restype = ctypes.c_void_p
    hwnd = u.FindWindowW(None, APP_WINDOW_TITLE)
    if hwnd:
        hwnd = ctypes.c_void_p(hwnd)
        if u.IsIconic(hwnd):
            u.ShowWindow(hwnd, 9)          # SW_RESTORE
        u.SetForegroundWindow(hwnd)


def call_running(url: str, method: str, path: str, body: dict = None, token: str = "") -> str:
    """คุยกับโปรแกรมที่เปิดอยู่ในเครื่องนี้ (ไม่ผ่าน proxy)"""
    c = http.client.HTTPConnection(urlparse(url).netloc, timeout=4)
    try:
        c.request(method, path, json.dumps(body) if body is not None else None, {"X-Token": token} if token else {})
        r = c.getresponse()
        text = r.read().decode("utf-8")
        if r.status != 200:
            raise OSError(f"HTTP {r.status}")
        return text
    finally:
        c.close()


def is_running(info) -> bool:
    try:
        return json.loads(call_running(info["url"], "GET", "/api/alive"))["app"] == "as-document"
    except Exception:
        return False


def hand_over() -> bool:
    """โปรแกรมของโฟลเดอร์นี้เปิดอยู่แล้ว (รุ่นเดียวกัน): ส่งไฟล์ให้ตัวนั้นและพาหน้าต่างขึ้นมา -> True"""
    info = read_json(RUN_FILE)
    if not isinstance(info, dict) or info.get("version") != update.read_version()["version"] or not is_running(info):
        return False
    try:
        page = call_running(info["url"], "GET", "/")
        token = page.split('const TOKEN = "', 1)[1].split('"', 1)[0]
        call_running(info["url"], "POST", "/api/attach", {"files": [os.path.abspath(f) for f in FILES]}, token)
    except Exception:
        return False
    focus_window()
    return True


def others_running() -> bool:
    return any(is_running(read_json(f)) for f in RUN_FILE.parent.glob("running-*.json") if f != RUN_FILE)


def main():
    serve = "--serve" in sys.argv
    if not serve and hand_over():
        return
    clean_temp(24 if serve or others_running() else 0)         # ของค้างจากครั้งก่อน (ปิดเครื่อง/ปิดกลางคัน)
    reset_checks()
    remember_install()
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    if serve:                   # สำหรับทดสอบ: เปิดเซิร์ฟเวอร์อย่างเดียว
        print(url, flush=True)
        threading.Event().wait()

    try:
        write_json(RUN_FILE, {"url": url, "version": update.read_version()["version"]})
    except OSError:
        pass
    open_window(url)
    # อยู่จนกว่าหน้าต่างแอปจะปิด (ตรวจจากชื่อหน้าต่าง) หรือหน้าเว็บหยุดส่งสัญญาณนาน
    last_ping[0] = time.time()
    seen = False
    while not restart.wait(3):
        if app_window_open():
            seen = True
            continue
        idle = time.time() - last_ping[0]
        if (seen and idle > 10) or idle > 150:
            break
    server.shutdown()
    if (read_json(RUN_FILE) or {}).get("url") == url:
        RUN_FILE.unlink(missing_ok=True)
    for d in (UPLOADS, PREVIEWS, STAGE):              # ไม่ทิ้งข้อมูลส่วนบุคคลไว้ใน %TEMP%
        shutil.rmtree(d, ignore_errors=True)
    if not others_running():
        shutil.rmtree(TEMP / "fixletters_docx", ignore_errors=True)


if __name__ == "__main__":
    main()
