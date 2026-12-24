# -*- coding: utf-8 -*-
"""
ตรวจไฟล์ .docx ที่ผู้ใช้นำเข้า ก่อนส่งให้ Microsoft Word เปิด

Word ดึงแม่แบบ/รูป/ข้อความจากที่อยู่ภายนอกที่ฝังในไฟล์เองโดยไม่ถาม — ไฟล์ที่ถูกดัดแปลงจึงให้ Word ไปโหลดของผู้อื่นได้
    - แม่แบบภายนอก (attachedTemplate): ตัดออกจากสำเนา (ไม่มีผลกับหน้าตาเอกสาร)
    - ลิงก์ภายนอกอื่นที่ Word โหลดเอง และ field ที่ดึงไฟล์/โปรแกรมอื่น: ไม่รับ บอกเหตุผล
ลิงก์ที่ผู้อ่านกดเอง (hyperlink) ใช้ได้ตามปกติ · มาโครปิดที่ assets/to_docx.ps1 (AutomationSecurity) อีกชั้น
"""
import re
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

MAX_XML = 200 * 1024 * 1024      # ขนาดรวมของ XML หลังแตก zip (กันไฟล์ที่บีบอัดมาผิดปกติ)
FIELDS = re.compile(r"(?:^|[\s\\{])(INCLUDEPICTURE|INCLUDETEXT|DDEAUTO|DDE|LINK|IMPORT)(?=\s|$)", re.I)
TEMPLATE_TAG = re.compile(rb"<(?:\w+:)?attachedTemplate\b[^>]*?(?:/>|>\s*</(?:\w+:)?attachedTemplate\s*>)")


class UnsafeDocx(ValueError):
    pass


def _name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _root(data: bytes):
    if b"<!DOCTYPE" in data or "<!DOCTYPE".encode("utf-16-le") in data or "<!DOCTYPE".encode("utf-16-be") in data:
        raise UnsafeDocx("โครงสร้างไฟล์ Word ผิดปกติ")
    return ET.fromstring(data)


def _strip_template(name: str, data: bytes) -> bytes:
    if name.endswith("settings.xml"):
        return TEMPLATE_TAG.sub(b"", data)
    root = _root(data)
    drop = [r for r in root if r.get("Type", "").endswith("/attachedTemplate")]
    if not drop:
        return data
    for r in drop:
        root.remove(r)
    ET.register_namespace("", root.tag[1:].split("}")[0])
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def _check(name: str, data: bytes):
    root = _root(data)
    if name.endswith(".rels"):
        for r in root:
            kind = r.get("Type", "").rsplit("/", 1)[-1]
            if r.get("TargetMode", "").lower() == "external" and kind != "hyperlink":
                raise UnsafeDocx("ไฟล์ Word นี้ลิงก์รูปหรือเนื้อหาจากภายนอกไฟล์")
            if kind in ("aFChunk", "vbaProject"):
                raise UnsafeDocx("ไฟล์ Word นี้มีเนื้อหาชนิดอื่นฝังอยู่")
        return
    codes = "".join((e.text or "") if _name(e.tag) == "instrText" else " " if _name(e.tag) == "fldChar" else "" for e in root.iter())
    codes += " " + " ".join(v for e in root.iter() if _name(e.tag) == "fldSimple" for k, v in e.attrib.items() if _name(k) == "instr")
    if FIELDS.search(codes):
        raise UnsafeDocx("ไฟล์ Word นี้มีคำสั่งดึงข้อมูลจากไฟล์หรือโปรแกรมอื่น")


HOW_TO_FIX = " — โปรแกรมไม่เปิดเพื่อความปลอดภัย ถ้าเชื่อถือที่มา ให้คัดลอกข้อความไปไฟล์ Word ใหม่แล้วลองอีกครั้ง"


def safe_copy(src: Path, dest: Path):
    """คัดลอก .docx ไป dest โดยตัดแม่แบบภายนอก — ไฟล์ที่ไม่ปลอดภัย/อ่านไม่ได้ = UnsafeDocx (ข้อความพร้อมแสดง)"""
    try:
        with zipfile.ZipFile(src) as z, zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as out:
            infos = z.infolist()
            if len({i.filename.lower() for i in infos}) != len(infos):
                raise UnsafeDocx("โครงสร้างไฟล์ Word ผิดปกติ")
            if sum(i.file_size for i in infos if i.filename.lower().endswith((".xml", ".rels"))) > MAX_XML:
                raise UnsafeDocx("ไฟล์ Word ใหญ่ผิดปกติ")
            for i in infos:
                data, low = z.read(i), i.filename.lower()
                if low.endswith((".xml", ".rels")):
                    if low.endswith(("settings.xml", ".rels")):
                        data = _strip_template(low, data)
                    _check(low, data)
                out.writestr(i.filename, data)
    except UnsafeDocx as e:
        Path(dest).unlink(missing_ok=True)
        raise UnsafeDocx(str(e) + HOW_TO_FIX) from None
    except (zipfile.BadZipFile, ET.ParseError, RuntimeError, NotImplementedError, EOFError) as e:
        Path(dest).unlink(missing_ok=True)
        raise UnsafeDocx("เปิดไฟล์ Word ไม่ได้ (ไฟล์เสียหรือมีรหัสผ่าน)") from e
