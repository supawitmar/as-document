# -*- coding: utf-8 -*-
"""
รวม/แบ่งไฟล์ PDF หน้าลงนาม โดยคงหน้าเดิมทุกอย่าง (การหมุน ขนาดหน้า ภาพไม่บีบซ้ำ ตราประทับ/annotation)

ช่องฟอร์มและลายเซ็นดิจิทัลเป็น "ช่อง" ของไฟล์ ไม่ใช่เนื้อหน้า — ย้ายหน้าแล้วหายหรือชื่อช่องชนกันระหว่างไฟล์
จึงฝังภาพที่เห็นลงในหน้าก่อน (bake) · Stamp และ annotation อื่นคัดลอกไปเป็น annotation ตามเดิม
"""
from pathlib import Path

PER_STUDENT = 2


class BadPdf(Exception):
    """ใช้ไฟล์ไม่ได้ — ข้อความพร้อมแสดงให้เจ้าหน้าที่"""


def open_pdf(path: Path):
    import pymupdf
    try:
        d = pymupdf.open(str(path), filetype="pdf")
    except Exception:
        raise BadPdf("ไฟล์เสียหรือไม่ใช่ PDF — เปิดดูแล้วบันทึกเป็น PDF ใหม่") from None
    if d.needs_pass:
        d.close()
        raise BadPdf("ไฟล์ใส่รหัสผ่านไว้ — เอารหัสผ่านออกแล้ววางใหม่")
    if not d.is_pdf or not len(d):
        d.close()
        raise BadPdf("ไฟล์เสียหรือไม่ใช่ PDF — เปิดดูแล้วบันทึกเป็น PDF ใหม่")
    return d


def inspect(path: Path) -> dict:
    try:
        with open_pdf(path) as d:
            return {"ok": True, "reason": "", "pages": len(d)}
    except BadPdf as e:
        return {"ok": False, "reason": str(e), "pages": 0}


def _add(out, src, first: int = 0, last: int = -1):
    out.insert_pdf(src, from_page=first, to_page=last)


def _open_flat(path: Path):
    d = open_pdf(path)
    if d.is_form_pdf:
        d.bake(annots=False, widgets=True)
    return d


def _save(out, dest: Path) -> Path:
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    out.save(str(dest), garbage=3, deflate=True)
    return dest


def merge(cover: Path, items: list, dest: Path) -> Path:
    """items: [(ชื่อ bookmark, ไฟล์)] — ใบนำเป็นหน้าแรก แล้วต่อด้วยไฟล์ตามลำดับ"""
    import pymupdf
    with pymupdf.open() as out:
        with open_pdf(cover) as c:
            if len(c) != 1:
                raise BadPdf(f"ใบนำยาว {len(c)} หน้า ต้องจบใน 1 หน้า — ย่อชื่อหรือข้อความผู้ลงนามที่ยาวผิดปกติ")
            _add(out, c)
        toc = [[1, "ใบนำ", 1]]
        for title, path in items:
            with _open_flat(path) as s:
                if len(s) != PER_STUDENT:
                    raise BadPdf(f"{title}: ไฟล์มี {len(s)} หน้า ต้อง {PER_STUDENT} หน้า")
                toc.append([1, title, len(out) + 1])
                _add(out, s)
        out.set_toc(toc)
        return _save(out, dest)


def count_error(pages: int, people: int) -> str:
    """จำนวนหน้าของไฟล์ที่ลงนามแล้วต้องเท่ากับใบนำ 1 + คนละ 2 — ตรง = "" """
    need = 1 + PER_STUDENT * people
    return "" if pages == need else (f"ไฟล์มี {pages} หน้า แต่รายชื่อ {people} คน ต้องมี {need} หน้า "
                                     f"(ใบนำ 1 + คนละ {PER_STUDENT}) — ตรวจว่าไฟล์ครบและรายชื่อตรงกับใบนำ")


def page_label(i: int) -> str:
    """เลขหน้าในไฟล์รวมของคนที่ i (เริ่มที่ 0) เช่น "2–3" """
    a = 2 + PER_STUDENT * i
    return f"{a}–{a + PER_STUDENT - 1}"


def split(signed: Path, stems: list, outdir: Path) -> list:
    """แบ่งเป็นไฟล์ละ 1 คน (ไม่รวมใบนำ) — จำนวนหน้าไม่ตรง = BadPdf ไม่สร้างไฟล์ใด"""
    import pymupdf
    with _open_flat(signed) as s:
        bad = count_error(len(s), len(stems))
        if bad:
            raise BadPdf(bad)
        files = []
        for i, stem in enumerate(stems):
            with pymupdf.open() as out:
                a = 1 + PER_STUDENT * i
                _add(out, s, a, a + PER_STUDENT - 1)
                files.append(_save(out, Path(outdir) / f"{stem}.pdf"))
        return files
