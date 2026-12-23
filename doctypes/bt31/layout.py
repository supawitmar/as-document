# -*- coding: utf-8 -*-
"""
บฑ.31: รูปแบบหน้ากระดาษของหนังสือ (Letter -> Word HTML) — "format" ที่เรียนรู้จากไฟล์ตัวอย่างที่เจ้าหน้าที่จัดแล้ว

ทุกค่าในไฟล์นี้มาจากการเทียบไฟล์ Export ดิบกับไฟล์ที่เจ้าหน้าที่แก้แล้ว — ถ้ารูปแบบที่ต้องการเปลี่ยน
ให้ขอไฟล์ตัวอย่างใหม่ แล้วเทียบด้วย tools/learn.py (ดู doctypes/README.md)
"""
import re
import zipfile
from pathlib import Path

from core import render
from core.text import clean
from core.wordhtml import esc, font_css, label_table, lines_html, signature_block, wrap_document

from .letter import Letter, kind_name

# ---------- รูปแบบตามไฟล์ตัวอย่าง ----------
FONT = font_css("TH Sarabun New", 16)
LH = "line-height:18.0pt;mso-line-height-rule:exactly;"
TAB = "tab-stops:2.0cm"
INDENT = ("<span style='mso-spacerun:yes'> </span>"
          "<span style='mso-tab-count:1'>               </span>")
SIGN_CENTER = 0.75     # แกนกลางของบล็อกลายมือชื่อ (สัดส่วนจากขอบซ้ายของพื้นที่พิมพ์) ตามไฟล์ตัวอย่าง
#   ผู้ลงนามแต่ละคนกำหนดแกนของตัวเองได้ (signers.json "layout" -> Letter.sign_center) ไม่ระบุ = ค่านี้
# บรรทัด เรียน/Dear ที่ยาวเกิน 1 บรรทัด: บรรทัดต่อไปเยื้องเข้า
#   อังกฤษ 27.7pt = 8 เว้นวรรค (≈ 1 ซม.) ตามไฟล์ตัวอย่าง (ปรับ) 19 ต.ค. 2569 (วัดจาก PDF ที่ Word สร้าง)
#   ไทย 24.6pt = ความกว้าง "เรียน " (TH Sarabun New 16pt) ให้ตรงกับข้อความหลังคำว่า เรียน — เจ้าของเลือก 3 พ.ย. 2569
#   ค่าคงที่ใช้ได้เพราะบรรทัดนี้มาถึงเสมอเป็น "เรียน" + เว้นวรรค 1 ช่อง (ทุกทางอ่านผ่าน clean() ซึ่งยุบช่องว่างซ้ำ)
TO_HANG = "margin-left:27.7pt;text-indent:-27.7pt;"
TO_HANG_TH = "margin-left:24.6pt;text-indent:-24.6pt;"

DOC_TYPES = {
    # ย่อหน้าว่างหลังคำลงท้าย, ย่อหน้าว่างท้ายเอกสาร, ระยะห่างตัวอักษรของย่อหน้าแรกหลังตาราง
    # หนังสือภาษาไทยพิมพ์ข้อมูลติดต่ออาจารย์ผู้รับผิดชอบวิชาใต้ลายเซ็น ชิดซ้าย เว้น 1 บรรทัด ตามไฟล์จากระบบ
    #   (ตัวอย่าง 14 ต.ค. 2569 ตัดออก — เจ้าของให้ใส่กลับทุกฉบับ 23 ธ.ค. 2569)
    "approve": dict(blank_after_closing=True, tail_blank=True, first_closing_spacing=""),
    "invite": dict(blank_after_closing=False, tail_blank=False, first_closing_spacing=".3pt"),
    "generic": dict(blank_after_closing=False, tail_blank=False, first_closing_spacing=""),
}

# ข้อมูลติดต่อที่มีแต่หัวข้อ (ไม่มีชื่อ/เบอร์) — ข้ามบรรทัดนั้น
CONTACT_LABEL_ONLY = re.compile(r"^(?:ติดต่อ(?:อาจารย์)?ผู้รับผิดชอบวิชา|โทรศัพท์|โทร\.?)\s*[:\-–]?\s*$")
# หนังสือไทยต้องจบใน 1 หน้า: ถ้า Word จัดแล้วล้น สร้างใหม่โดยตัดย่อหน้าว่างท้ายทีละขั้น (ไม่ย่อฟอนต์)
#   ขั้น 1 ตัดย่อหน้าว่างท้ายเอกสาร (tail_blank) / ขั้น 2 ตัดย่อหน้าว่างหลังคำลงท้ายด้วย (blank_after_closing)
FIT_DROPS = {1: ("tail_blank",), 2: ("tail_blank", "blank_after_closing")}

# หนังสือภาษาอังกฤษ (ตามไฟล์ตัวอย่าง (EN)): บรรทัดว่างก่อนย่อหน้าท้าย, เยื้องด้วย tab หรือ &nbsp;,
# ย่อหน้าว่างท้ายเอกสาร (ระยะ margin-bottom)
EN_TYPES = {
    "approve": dict(closing_breaks=2, closing_indent="nbsp", tail=(12, 14)),
    "invite": dict(closing_breaks=1, closing_indent="tab", tail=(12,)),
    "generic": dict(closing_breaks=1, closing_indent="tab", tail=(12,)),
}


def para(content: str, align: str = "", line_height=True, justify="", space_after=False, style="") -> str:
    """justify: "" | "thai" (กระจายแบบ inter-cluster) | "plain" """
    attr = ""
    if align:
        attr = f" align={align}"
        style += f"text-align:{align};"
    if space_after:
        style = "margin-bottom:14.0pt;" + style
    if justify:
        style += "text-align:justify;" + ("text-justify:inter-cluster;" if justify == "thai" else "")
    if line_height:
        style += LH
    style += TAB
    return f"<p class=MsoNormal{attr} style='{style}'><span lang=TH style='{FONT}'>{content}<o:p></o:p></span></p>\n\n"


def para_en(content: str, align="", justify=False, margin_bottom=0, tab_stop="", font=FONT, style="") -> str:
    """ย่อหน้าภาษาอังกฤษ: ระยะบรรทัดปกติ (single) ตามไฟล์ตัวอย่าง (EN)"""
    style += f"margin-bottom:{margin_bottom}.0pt;" if margin_bottom else ""
    attr = f" align={align}" if align else ""
    if align:
        style += f"text-align:{align};"
    if justify:
        style += "text-align:justify;"
    if tab_stop:
        style += f"tab-stops:{tab_stop};"
    style_attr = f" style='{style.rstrip(';')}'" if style else ""
    return f"<p class=MsoNormal{attr}{style_attr}><span style='{font}'>{content}<o:p></o:p></span></p>\n\n"


def build_html_en(L: Letter, logo_src: str) -> str:
    prof = EN_TYPES[L.kind]
    h = L.header
    indent13 = "&nbsp;" * 13
    out = [para_en(f'<img width=90 height=90 src="{logo_src}">', align="center"),
           para_en(lines_html(L.address), align="center"),
           para_en(lines_html([x for x in (h.get("ref"), h.get("date"), h.get("subject")) if x]))]
    if h.get("to"):
        out += [para_en("&nbsp;"), para_en(esc(h["to"]), style=TO_HANG)]
    for p in L.body:
        out.append(para_en("<br>\n" + indent13 + esc(p), justify=True))

    if L.rows:
        out.append(label_table(L.rows, lambda c, a: para_en(c, align=a), cellspacing=""))

    if L.closing:
        indent = INDENT if prof["closing_indent"] == "tab" else indent13
        content = "<br>\n" * prof["closing_breaks"] + "<br>\n<br>\n".join(indent + esc(p) for p in L.closing)
        out.append(para_en(content, justify=True, margin_bottom=12,
                           tab_stop="42.55pt" if prof["closing_indent"] == "tab" else ""))

    if L.signature:
        # ฟอนต์ TH SarabunPSK และบรรทัดว่าง 3 บรรทัดสำหรับลงนาม ตามไฟล์ตัวอย่าง (EN)
        first, *others = [clean(x) for x in L.signature]
        out.append(signature_block([first, "", "", ""] + others, "TH SarabunPSK", thai=False, center=L.sign_center or SIGN_CENTER))
    if L.contact:
        out.append(para_en(lines_html([""] + L.contact)))
    for mb in prof["tail"]:
        out.append(para_en("&nbsp;", margin_bottom=mb))
    return wrap_document(out)


def contact_lines(L: Letter) -> list:
    return [c for c in (clean(x) for x in L.contact) if c and not CONTACT_LABEL_ONLY.match(c)]


def fit_steps(L: Letter) -> int:
    """จำนวนขั้นที่ลดย่อหน้าว่างได้ (หนังสือที่ไม่มีย่อหน้าว่างท้าย = 0)"""
    prof = DOC_TYPES[L.kind]
    return max([0] + [n for n, drops in FIT_DROPS.items() if prof[drops[-1]]]) if L.lang == "th" else 0


def build_html(L: Letter, logo_src: str, fit: int = 0) -> str:
    """fit: ขั้นการลดย่อหน้าว่างท้าย (FIT_DROPS) เมื่อหนังสือภาษาไทยล้น 1 หน้า"""
    if L.lang == "en":
        return build_html_en(L, logo_src)
    prof = {**DOC_TYPES[L.kind], **{k: False for k in FIT_DROPS.get(fit, ())}}
    h = L.header
    out = [para(f'<img width=90 height=90 src="{logo_src}">', align="center", line_height=False)]
    if L.address:
        out.append(para(lines_html(L.address), align="right", line_height=False))
    out.append(para(lines_html(["", h.get("ref", ""), h.get("date", ""), h.get("subject", "")])))
    out += [para("&nbsp;"), para(esc(clean(h.get("to", ""))) or "&nbsp;", style=TO_HANG_TH)]
    for p in L.body:
        out.append(para("<br>\n" + INDENT + esc(p), justify="thai"))

    if L.rows:
        out.append(label_table(L.rows, lambda c, a: para(c, align=a)))

    if L.closing:
        parts = [esc(p) for p in L.closing]
        if prof["first_closing_spacing"]:
            parts[0] = f"<span style='letter-spacing:{prof['first_closing_spacing']}'>{parts[0]}</span>"
        content = "<br>\n" + "<br>\n<br>\n".join(INDENT + p for p in parts)
        out.append(para(content, justify="plain", space_after=True))
    if prof["blank_after_closing"]:
        out.append(para("&nbsp;", space_after=True))

    if L.signature:
        first, *others = [clean(x) for x in L.signature]
        out.append(signature_block([first, "", "", ""] + others, "TH Sarabun New", thai=True,
                                   center=L.sign_center or SIGN_CENTER, extra_style=LH + TAB))
    contact = contact_lines(L)
    if contact:
        out.append(para(lines_html([""] + contact)))
    if prof["tail_blank"]:
        out.append(para("&nbsp;", align="right"))
    return wrap_document(out)


def pdf_pages(path) -> int:
    import pymupdf
    with pymupdf.open(str(path)) as doc:
        return doc.page_count


def letter_pages(res: dict, attach=()) -> int:
    """จำนวนหน้าของหนังสือที่ Word สร้าง (ไม่นับตารางสอนที่ต่อท้าย PDF) — นับไม่ได้ = 0"""
    try:
        if res.get("pdf"):
            return pdf_pages(res["pdf"]) - sum(pdf_pages(a) for a in attach if Path(a).exists())
        if res.get("docx"):
            with zipfile.ZipFile(res["docx"]) as z:
                m = re.search(r"<Pages>(\d+)</Pages>", z.read("docProps/app.xml").decode("utf-8", "replace"))
            return int(m.group(1)) if m else 0
    except Exception:
        return 0
    return 0


def render_letters(entries: list, pdf=False, keep_doc=False, log=print, fmt=None) -> list:
    """สร้างไฟล์จาก Letter ที่จัดรูปแบบแล้ว
    entries: [{'src': Path, 'letter': Letter, 'outdir': Path, 'stem': str, 'notes': [...]}]
    หนังสือภาษาไทยที่ล้น 1 หน้า: สร้างใหม่โดยลดย่อหน้าว่างท้าย (FIT_DROPS) ถ้ายังล้นแจ้งในหมายเหตุ"""
    # tighten: คำเดียวตกบรรทัดท้ายย่อหน้า → Word บีบตัวอักษรบรรทัดก่อนหน้าให้คำนั้นขึ้นไปอยู่ด้วย (assets/to_docx.ps1)
    def job(e, fit=0):
        return dict(src=e["src"], outdir=e["outdir"], stem=e["stem"], notes=e["notes"], kind=kind_name(e["letter"]),
                    attach=e.get("attach") or [], tighten=True,
                    build=lambda logo, L=e["letter"]: build_html(L, logo, fit))

    def pages(i):
        return letter_pages(results[i], entries[i].get("attach") or ()) if entries[i]["letter"].lang == "th" else 0

    results = render.render([job(e) for e in entries], pdf=pdf, keep_doc=keep_doc, log=log, fmt=fmt)
    for fit in sorted(FIT_DROPS):
        over = [i for i in range(len(entries)) if fit_steps(entries[i]["letter"]) >= fit and pages(i) > 1]
        if not over:
            continue
        log(f"หนังสือ {len(over)} ฉบับยาวเกิน 1 หน้า — สร้างใหม่โดยลดย่อหน้าว่างท้าย")
        for i, r in zip(over, render.render([job(entries[i], fit) for i in over], pdf=pdf, keep_doc=keep_doc,
                                            log=log, fmt=fmt)):
            results[i] = r
    for i, r in enumerate(results):
        n = pages(i)
        if n > 1:
            r["notes"].append(f"หนังสือยาวเกิน 1 หน้า ({n} หน้า) แม้ลดบรรทัดว่างท้ายแล้ว — แก้ข้อความในไฟล์ Word "
                              "แล้วสร้าง PDF ใหม่")
            log(f"!! {Path(r['src']).name}: ยาวเกิน 1 หน้า ({n} หน้า)")
    return results
