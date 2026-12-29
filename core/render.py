# -*- coding: utf-8 -*-
"""
แปลงเอกสาร Word HTML เป็น .docx (+ .pdf) ด้วย Microsoft Word — ใช้ร่วมกันทุกประเภทเอกสาร

ประเภทเอกสารส่ง "งาน" มาเป็นรายการ entry:
    {'src': Path, 'outdir': Path, 'stem': ชื่อไฟล์ไม่รวมนามสกุล, 'kind': ชื่อเรียกผลลัพธ์, 'notes': [...],
     'build': ฟังก์ชัน(logo_src) -> Word HTML ทั้งไฟล์, 'attach': [PDF ที่ต่อท้ายเอกสาร] (ไม่บังคับ)}
    ไฟล์ชื่อเดียวกันในปลายทางถูกเขียนทับ (ฉบับปรับปรุง) — ยกเว้นไฟล์เดิมเปิดค้างอยู่ จะได้ชื่อใหม่ (2) … แทน
    ทุกงานที่ใช้ 'build' กันการตัดบรรทัดกลางคำ/ชื่อ/ตัวเลขกับหน่วยให้เอง (core/wordbreak.py) — 'nobreak': False = ปิด
    หรือแทน 'build' ด้วย 'source': ไฟล์ Word ที่จัดรูปแบบแล้ว (.docx) — เปิดแล้วบันทึกตามต้นฉบับ ไม่สร้างใหม่
    (ตรวจก่อนด้วย core/docxsafe.py: ไฟล์ที่ดึงข้อมูลจากภายนอกไม่ส่งให้ Word)
เอกสารแนบต่อท้ายเฉพาะไฟล์ .pdf (หน้าจริงของ PDF) — ไฟล์ .docx เป็นหนังสืออย่างเดียว
ทุกงานในรอบเดียวแปลงใน Word ตัวเดียว (assets/to_docx.ps1); path ชั่วคราวเป็น ASCII เพราะส่งผ่าน PowerShell/COM
"""
import json
import shutil
import subprocess
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

from core import ASSETS, NO_WINDOW, wordbreak
from core.docxsafe import UnsafeDocx, safe_copy

LOGO_URL = "https://graduate.mahidol.ac.th/prof/admin/pic/logo_mu1.jpg"
LOGO_FILE = ASSETS / "logo_mu1.jpg"


def logo_source(tmp: Path) -> str:
    """คัดลอกโลโก้ไว้ข้างไฟล์ HTML ชั่วคราว ให้ Word ฝังรูปลงเอกสารได้แม้ไม่มีอินเทอร์เน็ต"""
    if not LOGO_FILE.exists():
        try:
            req = urllib.request.Request(LOGO_URL, headers={"User-Agent": "as-document (+https://github.com/supawitmar/as-document)"})
            with urllib.request.urlopen(req, timeout=15) as r:
                LOGO_FILE.write_bytes(r.read())
        except OSError:
            return LOGO_URL
    shutil.copy(LOGO_FILE, tmp / "logo.jpg")
    return "logo.jpg"


class WordStopped(Exception):
    """Word ไม่ตอบ หรือผู้ใช้กดยกเลิก — ข้อความพร้อมแสดง (ไม่บันทึกไฟล์ .doc แทน)"""


STALL = 180                    # วินาทีที่รอได้โดยไม่มีไฟล์เสร็จเพิ่ม (ปกติฉบับละ 3-8 วินาที)
PID_WAIT = 45                  # วินาทีที่รอหมายเลขโปรเซสของ Word ก่อนหยุด
cancelled = threading.Event()  # หน้าจอกด "ยกเลิก" (app.py ล้างก่อนเริ่มงานใหม่)
progress = {"done": 0, "total": 0}     # ความคืบหน้าของรอบที่กำลังแปลง
plan = {"done": 0, "total": 0}         # กดครั้งเดียวแต่เปิด Word หลายกลุ่ม (app.convert groups): เสร็จไปแล้ว / ทั้งหมด


def _stop_word(proc, pid: int):
    """ปิดตัวสั่งงาน และ Word ตัวที่โปรแกรมเปิดเองเท่านั้น (ไม่แตะ Word ที่ผู้ใช้เปิดอยู่)"""
    proc.kill()
    if pid:
        subprocess.run(["taskkill", "/F", "/PID", str(pid), "/FI", "IMAGENAME eq WINWORD.EXE"], capture_output=True, **NO_WINDOW)


def word_convert(jobs: list) -> dict:
    """jobs: [{'in':..., 'docx':..., 'pdf':...}] (path ภาษาอังกฤษใน temp) -> {in: error or ''}
    Word ค้างเกิน STALL วินาที หรือกดยกเลิก -> WordStopped"""
    if cancelled.is_set():
        raise WordStopped("ยกเลิกแล้ว")
    jf = Path(jobs[0]["in"]).parent / "jobs.json"
    jf.write_text(json.dumps(jobs), encoding="utf-8")
    proc = subprocess.Popen(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
         str(ASSETS / "to_docx.ps1"), "-Jobs", str(jf)],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", **NO_WINDOW)
    lines, errs, seen = [], [], [time.monotonic()]
    progress.update(done=plan["done"], total=plan["total"] or len(jobs))

    def read_out():
        for ln in proc.stdout:
            lines.append(ln.rstrip("\n"))
            seen[0] = time.monotonic()
            if ln.startswith(("OK\t", "ERR\t")):
                progress["done"] += 1

    readers = [threading.Thread(target=read_out, daemon=True),
               threading.Thread(target=lambda: errs.append(proc.stderr.read()), daemon=True)]
    for t in readers:
        t.start()
    why = ""
    while proc.poll() is None:
        if cancelled.wait(0.2):
            why = "ยกเลิกแล้ว"
        elif time.monotonic() - seen[0] > STALL:
            why = "Microsoft Word ไม่ตอบสนอง — เปิด Word เองดูว่ามีหน้าต่างถามค้างอยู่ไหม แล้วลองใหม่"
        if why:
            def pid():
                return next((int(ln.split("\t")[1]) for ln in list(lines) if ln.startswith("PID\t")), 0)
            wait = time.monotonic() + PID_WAIT         # กดยกเลิกตั้งแต่ Word เพิ่งเปิด: รอรู้ว่าตัวไหนเป็นของเรา ไม่ทิ้งให้ค้าง
            while not pid() and proc.poll() is None and time.monotonic() < wait:
                time.sleep(0.1)
            _stop_word(proc, pid())
            break
    proc.wait()
    for t in readers:
        t.join(5)
    if why:
        raise WordStopped(why)
    results = {}
    for ln in lines:
        if ln.startswith(("OK\t", "ERR\t")):
            status, path, *msg = ln.split("\t")
            results[path] = "" if status == "OK" else (msg[0] if msg else "error")
    if not results:
        raise RuntimeError(("".join(errs) or "\n".join(lines) or "ไม่สามารถเรียก Microsoft Word").strip())
    return results


STAGE_ROOT = None              # app.py: โฟลเดอร์พักผลลัพธ์ก่อนย้ายไปปลายทาง (core/outputs.py)
_claims = {}                   # {(โฟลเดอร์พัก, ชื่อไฟล์): ต้นฉบับที่ใช้ชื่อนี้แล้ว}


def stage_dir(outdir: Path, stem: str, src, kind: str) -> Path:
    """ในโฟลเดอร์พัก: หนังสือคนละฉบับที่ได้ชื่อเดียวกันแยกโฟลเดอร์ย่อย ไม่ทับกัน — ฉบับเดิมที่สร้างซ้ำ (จัดให้พอดีหน้า) ได้ที่เดิม
    นอกโฟลเดอร์พัก (เรียกจากบรรทัดคำสั่ง) = โฟลเดอร์เดิม"""
    if not STAGE_ROOT or Path(STAGE_ROOT) not in Path(outdir).parents:
        return Path(outdir)
    d, n = Path(outdir), 1
    while _claims.setdefault((str(d), stem.lower()), (str(src), kind)) != (str(src), kind):
        n += 1
        d = Path(outdir) / str(n)
    return d


def release_stage(outdir: Path):
    """เลิกใช้โฟลเดอร์พักของรอบนี้"""
    for k in [k for k in _claims if Path(k[0]) == Path(outdir) or Path(outdir) in Path(k[0]).parents]:
        _claims.pop(k, None)
    shutil.rmtree(outdir, ignore_errors=True)


def save_file(src: Path, dest: Path, notes: list = None, move: bool = True) -> Path:
    """บันทึกไฟล์ผลลัพธ์: มีไฟล์ชื่อเดียวกันอยู่แล้ว = เขียนทับ (ถือเป็นฉบับปรับปรุง)
    ถ้าไฟล์เดิมเปิดค้างอยู่ (Word / โปรแกรมอ่าน PDF ล็อกไฟล์) บันทึกเป็นชื่อใหม่ (2), (3) … แทน และจดหมายเหตุ"""
    src, dest = Path(src), Path(dest)
    try:
        shutil.copyfile(src, dest)
    except PermissionError:
        alt = unique(dest)
        shutil.copyfile(src, alt)
        if notes is not None:
            notes.append(f"ไฟล์ “{dest.name}” เปิดค้างอยู่ จึงบันทึกเป็น “{alt.name}” แทน — "
                         "ปิดไฟล์เดิมแล้วกดสร้างใหม่ ถ้าต้องการเขียนทับ")
        dest = alt
    if move:
        src.unlink(missing_ok=True)
    return dest


def unique(path: Path) -> Path:
    """ชื่อที่ยังไม่มีไฟล์: ต่อท้าย (2), (3) … (ใช้เมื่อเขียนทับไฟล์เดิมไม่ได้)"""
    if not path.exists():
        return path
    n = 2
    while (p := path.with_name(f"{path.stem} ({n}){path.suffix}")).exists():
        n += 1
    return p


FORMATS = ("docx", "pdf", "both")


def merge_pdf(letter: Path, pdfs: list):
    """ต่อหน้าของ PDF แนบท้ายไฟล์ PDF หนังสือ"""
    import pymupdf
    merged = letter.with_name(letter.stem + "_m.pdf")
    with pymupdf.open(str(letter)) as out:
        for p in pdfs:
            with pymupdf.open(str(p)) as src:
                out.insert_pdf(src)
        out.save(str(merged), garbage=3, deflate=True)
    merged.replace(letter)


def render(entries: list, pdf=False, keep_doc=False, log=print, fmt=None) -> list:
    """สร้างไฟล์จาก entry ทั้งหมด (ดูหัวไฟล์) คืน
    [{'src', 'kind', 'docx': Path|None, 'pdf': Path|None, 'doc': Path|None, 'notes', 'error'}]
    fmt: 'docx' = Word อย่างเดียว / 'pdf' = PDF อย่างเดียว / 'both' — ไม่ระบุ = แบบเดิม (pdf=True -> 'both')
    ถ้า Word ใช้ไม่ได้ บันทึกเป็น .doc (Word HTML) แทน"""
    if not entries:
        return []
    fmt = fmt if fmt in FORMATS else ("both" if pdf else "docx")
    tmp = Path(tempfile.mkdtemp(prefix="fixletters_"))
    logo = logo_source(tmp)
    jobs = []
    for n, e in enumerate(entries):
        stem = e["stem"]
        od = stage_dir(e["outdir"], stem, e["src"], e["kind"])
        od.mkdir(parents=True, exist_ok=True)
        nobreak, unsafe = [], ""
        if e.get("source"):                     # ไฟล์ Word ที่มีอยู่แล้ว: คัดลอกไปที่ path ภาษาอังกฤษ แล้วให้ Word เปิด
            tmp_html = tmp / f"doc{n}.docx"
            try:
                safe_copy(Path(e["source"]), tmp_html)
            except UnsafeDocx as err:
                unsafe = str(err)
        else:
            tmp_html = tmp / f"doc{n}.htm"
            page = e["build"](logo)
            tmp_html.write_text(page, encoding="utf-8")
            if e.get("nobreak", True):
                nobreak = wordbreak.units(page)
        job = {"in": str(tmp_html), "tighten": bool(e.get("tighten")), "units": nobreak}
        if fmt != "pdf":
            job["docx"] = str(tmp / f"doc{n}.docx")
        if fmt != "docx":
            job["pdf"] = str(tmp / f"doc{n}.pdf")
        attach = [Path(a) for a in e.get("attach") or [] if Path(a).exists()]
        res = dict(src=e["src"], kind=e["kind"], docx=None, pdf=None, doc=None, notes=e["notes"], error=unsafe)
        if keep_doc and not e.get("source"):
            doc_tmp = tmp / f"doc{n}_keep.doc"
            doc_tmp.write_text(e["build"](LOGO_URL), encoding="utf-8")
            res["doc"] = save_file(doc_tmp, od / f"{stem}.doc", res["notes"])
            log(f"   .doc  -> {res['doc']}")
        jobs.append((job, od, stem, res, attach))

    log("กำลังแปลงด้วย Microsoft Word ...")
    try:
        todo = [j for j, _, _, res, _ in jobs if not res["error"]]
        status = word_convert(todo) if todo else {}
    except WordStopped as e:                    # ค้าง/ยกเลิก: ทุกฉบับในรอบนี้ไม่สำเร็จ ไม่มีไฟล์ค้างครึ่งทาง
        for _, _, _, res, _ in jobs:
            res["error"] = res["error"] or str(e)
        status = {}
    except RuntimeError as e:
        log(f"!! แปลงเป็น .docx ไม่สำเร็จ ({e}) — บันทึกเป็น .doc แทน")
        status = None

    results = []
    for job, od, stem, res, attach in jobs:
        name = Path(res["src"]).name
        if res["error"]:                         # ไม่ได้ส่งให้ Word (ไฟล์ไม่ปลอดภัย) หรือ Word หยุดกลางคัน
            log(f"!! {name}: {res['error']}")
            results.append(res)
            continue
        err = "Word ไม่ทำงาน" if status is None else status.get(job["in"], "ไม่ทราบสาเหตุ")
        if err and job["in"].endswith((".docx", ".doc")):      # ไฟล์ Word ต้นฉบับ: ไม่มีอะไรให้บันทึกแทน
            res.update(error=f"แปลงด้วย Word ไม่สำเร็จ: {err}")
            log(f"!! {name}: {err}")
        elif err:
            fb_tmp = Path(job["in"]).with_name(Path(job["in"]).stem + "_fallback.doc")
            fb_tmp.write_text(Path(job["in"]).read_text(encoding="utf-8")
                              .replace(f'src="{logo}"', f'src="{LOGO_URL}"'), encoding="utf-8")
            fallback = save_file(fb_tmp, od / f"{stem}.doc", res["notes"])
            res.update(error=err, doc=fallback)
            log(f"!! {name}: {err} -> บันทึกเป็น {fallback}")
        else:
            for ext in ("docx", "pdf"):
                if job.get(ext) and Path(job[ext]).exists():
                    if ext == "pdf" and attach:
                        merge_pdf(Path(job[ext]), attach)
                    res[ext] = save_file(Path(job[ext]), od / f"{stem}.{ext}", res["notes"])
                    log(f"OK {name} -> {res[ext]}")
            for note in res["notes"]:
                log(f"   หมายเหตุ: {note}")
        results.append(res)
    shutil.rmtree(tmp, ignore_errors=True)
    return results
