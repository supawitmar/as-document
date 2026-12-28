# -*- coding: utf-8 -*-
"""
ใบนำเสนอลงนามหน้าปก: รูปแบบหน้ากระดาษ -> Word HTML

ค่าทั้งหมดวัดจากฉบับ 18 ธ.ค. 2569 (tools/learn.py inspect + ตำแหน่งคำใน PDF) ระยะ x เป็น pt จากขอบซ้ายของพื้นที่พิมพ์
    ขอบ ซ้าย 3 / ขวา 2 / ล่าง 0 ซม. — โลโก้สี 75.95pt, "บันทึกข้อความ" 16pt หนากึ่งกลาง
    หัวบันทึกและเนื้อความ 16pt, รายชื่อ 15pt — ทุกบรรทัด exactly 18pt
    ส่วนท้าย 14pt exactly 16pt (คณบดี 18pt); ตัวอย่างจัดลายมือชื่อด้วยการเคาะเว้นวรรค ที่นี่ใช้แท็บกึ่งกลางบนแกนที่วัดได้
ใบนำต้องจบใน 1 หน้าเสมอ (ตอนแบ่งไฟล์นับว่าใบนำ = 1 หน้า): 1 คน = 1 บรรทัด ชื่อยาวเกินช่องจึงลดขนาดตัวอักษรของชื่อนั้น
"""
import re

from core.text import NB
from core.thaidate import MONTHS, parse_date
from core.wordhtml import esc, font_css, text_width_pt, wrap_document

FAMILY = "TH Sarabun New"
F16, F15, F14 = (font_css(FAMILY, s) for s in (16, 15, 14))
PAGE_MARGIN = "margin:72.0pt 72.0pt 0cm 72.0pt;"      # ค่าใน assets/word_head.html
MARGIN = dict(top=27.6, right=56.7, bottom=0.0, left=85.05)
WIDTH = 595.3 - MARGIN["left"] - MARGIN["right"]
EXACT18 = "line-height:18.0pt;mso-line-height-rule:exactly;"
EXACT16 = "line-height:16.0pt;mso-line-height-rule:exactly;"
JUSTIFY = "text-align:justify;text-justify:inter-cluster;"
TAB = "<span style='mso-tab-count:1'>&nbsp;&nbsp;&nbsp; </span>"
NB_HYPHEN = "‑"
NO_BREAK = "\u200d"               # "No-Width Non Break" ของ Word — ให้ "และแนวปฏิบัติ" "โดยมี" ขึ้นบรรทัดใหม่ทั้งคำเหมือนตัวอย่าง

LOGO = 101                        # px = 75.95pt
LOGO_LEFT = 8.65
LOGO_ROW = 76.0                   # ความสูงแถวโลโก้
TITLE_TOP = 22.0                  # ระยะเหนือ "บันทึกข้อความ" ในแถวโลโก้
HEAD_TOP = 10.0                   # ระยะเหนือ "ส่วนราชการ"
HEAD_END = 430.6                  # ท้ายเส้นประ
UNIT_TAB, DATE_TABS, SUBJECT_TAB = 136.4, (49.3, 78.0, 134.0), 60.4
INDENT = 56.7
LIST_TABS = (25.0, 189.8)         # รหัส หลักสูตร / ชื่อ
DASH_INDENT = 24.8
LEFT_AXIS, RIGHT_AXIS, BOX_AXIS, DEAN_AXIS = 118.6, 352.6, 109.5, 114.3
APPROVE = f"[{NB * 3}]{NB * 2}อนุมัติ{NB * 13}[{NB * 3}]{NB * 2}ไม่อนุมัติ"


def para(content: str, style: str = "", align: str = "", font: str = F16) -> str:
    attr = f" align={align}" if align else ""
    if align:
        style = f"text-align:{align};" + style
    return (f"<p class=MsoNormal{attr} style='{style.rstrip(';')}'><span lang=TH style='{font}'>"
            f"{content}<o:p></o:p></span></p>\n\n")


def blank(n: int, style: str, font: str) -> list:
    return [para("&nbsp;", style, font=font) for _ in range(n)]


def body(text: str) -> str:
    text = re.sub(r"(?<=[A-Za-z])-(?=[A-Za-z])", NB_HYPHEN, text)       # e-Thesis ไม่ถูกตัดเป็น "e-" / "Thesis"
    return para(esc(text), f"text-indent:{INDENT}pt;{JUSTIFY}{EXACT18}")


def head(logo_src: str) -> str:
    """โลโก้ชิดซ้าย + "บันทึกข้อความ" กึ่งกลาง (ตารางไม่มีเส้น 25/50/25%)"""
    cell = "valign=top style='padding:0cm 0cm 0cm 0cm'"
    logo = para(f'<img width={LOGO} height={LOGO} src="{logo_src}">', f"margin-left:{LOGO_LEFT}pt;")
    title = para("<b>บันทึกข้อความ</b>", f"margin-top:{TITLE_TOP}pt;", "center")
    return ("<table class=MsoNormalTable border=0 cellspacing=0 cellpadding=0 width=\"100%\" "
            "style='width:100.0%;border-collapse:collapse;mso-padding-alt:0cm 0cm 0cm 0cm'>\n"
            f"<tr style='height:{LOGO_ROW}pt;mso-height-rule:exactly'>\n"
            f"<td width=\"25%\" {cell}>{logo}</td>\n<td width=\"50%\" {cell}>{title}</td>\n"
            f"<td width=\"25%\" {cell}>{para('&nbsp;')}</td>\n</tr>\n</table>\n\n")


def head_line(label: str, cells: list, tabs: tuple, style: str = "") -> str:
    """ป้ายหนา + ค่าบนเส้นประที่ลากถึง HEAD_END"""
    stops = " ".join(f"{t:.1f}pt" for t in tabs) + f" right {HEAD_END}pt"
    dotted = "".join(TAB + esc(c) for c in cells) + TAB
    return para(f"<b>{esc(label)}</b><u style='text-underline:dotted'>{dotted}</u>", f"{style}tab-stops:{stops};{EXACT18}")


def name_size(name: str) -> float:
    """ขนาดตัวอักษรของชื่อให้อยู่ในบรรทัดเดียว (ปกติ 15pt)"""
    size = 15.0
    while size > 6 and text_width_pt(name, FAMILY, size) > WIDTH - LIST_TABS[1] - 4:
        size -= 0.5
    return size


def student_line(n: int, p: dict) -> str:
    size = name_size(p["name"])
    name = esc(p["name"]) if size == 15 else f"<span style='{font_css(FAMILY, size)}'>{esc(p['name'])}</span>"
    return para(f"{n}.{TAB}{esc(p['sid'])} {esc(p['prog'])}{TAB}{name}",
                "tab-stops:" + " ".join(f"{t}pt" for t in LIST_TABS) + ";" + EXACT18, font=F15)


def columns(cells: list, axes: tuple, style: str) -> str:
    """ข้อความหลายช่องในบรรทัดเดียว แต่ละช่องกึ่งกลางบนแกนของตัวเอง"""
    return para("".join(TAB + esc(c) for c in cells), "tab-stops:" + " ".join(f"center {a}pt" for a in axes) + ";" + style, font=F14)


def build_cover(date: str, students: list, office: dict, signers: dict, logo_src: str) -> str:
    d = parse_date(date)
    out = [head(logo_src),
           head_line("ส่วนราชการ/ หน่วยงาน", [office["unit"]], (UNIT_TAB,), f"margin-top:{HEAD_TOP}pt;"),
           head_line("วันที่", [str(d.day), MONTHS[d.month - 1], f"พ.ศ. {d.year + 543}"], DATE_TABS),
           head_line("เรื่อง", [office["subject"]], (SUBJECT_TAB,)),
           para(f"<b>เรียน</b> {esc(office['to'])}", EXACT18),
           *blank(1, EXACT18, F16),
           body("ตามที่ นักศึกษาได้ดำเนินการเสนอรูปเล่มอิเล็กทรอนิกส์ ผ่านระบบ e-Thesis Submission "
                "และผ่านการอนุมัติในระบบเป็นที่เรียบร้อยแล้วนั้น"),
           body(f"{office['unit']}ได้ตรวจสอบข้อมูลผ่านระบบ e-Thesis Submission พบว่านักศึกษาได้ส่งเอกสารเพื่อ{office['subject']}"
                f"ที่ถูกต้องและครบถ้วนเป็นไปตามประกาศ ข้อกำหนดและ{NO_BREAK}แนวปฏิบัติสำหรับการจัดทำรูปเล่มอิเล็กทรอนิกส์ "
                f"{office['guideline']} โดย{NO_BREAK}มีจำนวน {len(students)} ราย ดังต่อไปนี้")]
    out += [student_line(n, p) for n, p in enumerate(students, 1)]
    out += blank(1, EXACT18, F15)
    out.append(para(f"เรียน {esc(office['forward_to'])}", EXACT16, font=F14))
    out.append(para("- เพื่อโปรดพิจารณา", f"margin-left:{DASH_INDENT}pt;{EXACT16}", font=F14))
    out += blank(2, EXACT16, F14)
    left, right = signers["left"], signers["proposer"]
    for n in range(max(len(left), len(right))):
        out.append(columns([(x[n] if n < len(x) else "") for x in (left, right)], (LEFT_AXIS, RIGHT_AXIS), EXACT16))
    out += blank(1, EXACT16, F14)
    out.append(columns([APPROVE], (BOX_AXIS,), EXACT16))
    out += blank(1, EXACT18, F14) + blank(1, EXACT16, F14)
    out += [columns([x], (DEAN_AXIS,), EXACT18) for x in signers["approver"]]
    html = wrap_document(out)
    assert PAGE_MARGIN in html, "assets/word_head.html เปลี่ยนขอบกระดาษ — แก้ PAGE_MARGIN ใน layout.py"
    m = MARGIN
    return html.replace(PAGE_MARGIN, f"margin:{m['top']}pt {m['right']}pt {m['bottom']}pt {m['left']}pt;", 1)
