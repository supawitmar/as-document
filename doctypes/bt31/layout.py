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
from core.doctype import FIX_NOTE
from core.text import clean
from core.wordhtml import PAGE_HEAD, esc, font_css, label_table, lines_html, signature_block, wrap_document

from .letter import Letter, attachment_helps, kind_name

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
# ระยะก่อนคำลงท้าย (Sincerely yours) = ย่อหน้าว่าง 16pt 1 ย่อหน้า ทุกฉบับ ทั้งที่มีและไม่มีย่อหน้าปิดท้าย
#   ตามไฟล์ที่เจ้าของแก้ 24 ธ.ค. 2569 (วัดใน Word: baseline บรรทัดก่อนลายเซ็น -> Sincerely yours 41.8pt)
#   แทน margin-bottom 12pt ของย่อหน้าปิดท้ายเดิม (ฉบับที่ไม่มีย่อหน้าปิดท้าย ลายเซ็นเคยติดตาราง)
# หนังสืออังกฤษต้องจบใน 1 หน้าเหมือนไทย: ล้นแล้วสร้างใหม่ทีละขั้น (ไม่ย่อฟอนต์/บีบตัวอักษร/ลดที่ว่างลงนาม)
#   ขั้น 1 ตัดย่อหน้าว่างท้ายเอกสาร (tail) / ขั้น 2 ระยะก่อนคำลงท้ายกลับเป็น 12pt แบบเดิม
#   (ไม่มีย่อหน้าปิดท้าย = เว้นเหนือลายเซ็น 12pt ไม่กลับไปติดตาราง)
#   ย่อหน้าว่างใช้ฟอนต์ TH SarabunPSK 16pt (ฟอนต์เดียวกับบล็อกลายเซ็น) ตามไฟล์ของเจ้าของ — ความสูงบรรทัดต่างจาก TH Sarabun New
SIGN_FONT_EN = "TH SarabunPSK"
#   ย่อหน้าปิดท้ายเว้นใต้ 2.3pt = ที่ว่างใต้ข้อความในแถวตาราง เพื่อให้ระยะเท่ากับฉบับที่ลายเซ็นต่อจากตาราง (41.8pt ทั้งคู่)
CLOSING_AFTER_EN = "margin-bottom:2.3pt;"
EN_SIGN_GAP = 12
#   ยังล้นหลังขั้น 2 (เนื้อหายาว): ลดบรรทัดว่างช่วงหัวจดหมาย/เนื้อความต่อ (ไม่แตะฟอนต์ ระยะบรรทัดข้อความ ขอบ โลโก้ ที่ว่างลงนาม)
#   ขั้น 3 บรรทัดว่างก่อนย่อหน้าปิดท้ายเหลือ 1 บรรทัด (approve มี 2)
#   ขั้น 4 บรรทัดว่างที่เหลือ (ก่อน Dear, ก่อนเนื้อความแต่ละย่อหน้า, ก่อนย่อหน้าปิดท้าย) สูงเท่ากัน EN_SECTION_GAP pt
#     (จากเดิม 1 บรรทัด ≈ 21.3pt) — ต่ำสุดที่ยังเห็นเป็นคนละส่วน · ยังล้นอีก = ใช้ผลขั้น EN_KEEP_FIT (ไม่บีบเปล่าประโยชน์)
EN_FIT_STEPS = 4
EN_KEEP_FIT = 2
EN_SECTION_GAP = 6
#   ขั้น 3–4 ตั้งขอบล่างของหน้าเฉพาะเอกสารฉบับนั้นเป็น EN_TIGHT_BOTTOM pt (word_head ตั้ง 0) — กันบรรทัดลายเซ็นลงชิดขอบกระดาษ
#   จนเครื่องพิมพ์ตัด (ขั้น 4 เคยลงถึง 832.8pt จาก 841.9) Word นับเป็น 2 หน้าเองเมื่อเนื้อหาเกิน จึงใช้การนับหน้าเดิมได้
#   ถ้าหาข้อความขอบใน word_head ไม่พบ (head เปลี่ยน) ไม่ใช้ขั้น 3–4 เลย (ไม่บีบโดยไม่มีขอบกัน) — เทสต์แจ้ง
EN_TIGHT_BOTTOM = 20
PAGE_MARGIN = re.compile(r"(@page WordSection1\s*\{[^}]*?margin:72\.0pt 72\.0pt )0cm( 72\.0pt;)")


def tight_margin_ok(head: str = None) -> bool:
    return len(PAGE_MARGIN.findall(head if head is not None else PAGE_HEAD.read_text(encoding="utf-8"))) == 1


def tight_margin(html: str) -> str:
    """ขอบล่างของหน้า 0 -> EN_TIGHT_BOTTOM pt (เฉพาะ @page WordSection1)"""
    return PAGE_MARGIN.sub(rf"\g<1>{EN_TIGHT_BOTTOM}.0pt\g<2>", html, count=1)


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


def sign_gap_en() -> str:
    """ย่อหน้าว่างก่อนคำลงท้ายของหนังสืออังกฤษ (TH SarabunPSK 16pt ชิดซ้าย ไม่มีระยะเพิ่ม)"""
    return para_en("&nbsp;", font=font_css(SIGN_FONT_EN, 16))


def build_html_en(L: Letter, logo_src: str, fit: int = 0) -> str:
    """fit: ขั้นลดที่ว่างเมื่อล้น 1 หน้า — 1 ตัดย่อหน้าว่างท้าย, 2 ระยะก่อนคำลงท้ายเหลือ 12pt,
    3 บรรทัดว่างก่อนย่อหน้าปิดท้ายเหลือ 1, 4 บรรทัดว่างช่วงหัวจดหมาย/เนื้อความเหลือ EN_SECTION_GAP pt"""
    prof = EN_TYPES[L.kind]
    blank_gap = bool(L.signature) and fit < 2
    breaks = min(prof["closing_breaks"], 1) if fit >= 3 else prof["closing_breaks"]
    # ขั้น 4: บรรทัดว่าง (<br> / ย่อหน้าว่าง) -> margin-top ของย่อหน้าถัดไป (ข้อความไม่เปลี่ยน)
    section = f"margin-top:{EN_SECTION_GAP}.0pt;" if fit >= 4 else ""
    h = L.header
    indent13 = "&nbsp;" * 13
    out = [para_en(f'<img width=90 height=90 src="{logo_src}">', align="center"),
           para_en(lines_html(L.address), align="center"),
           para_en(lines_html([x for x in (h.get("ref"), h.get("date"), h.get("subject")) if x]))]
    if h.get("to"):
        out += [para_en(esc(h["to"]), style=section + TO_HANG)] if section else \
            [para_en("&nbsp;"), para_en(esc(h["to"]), style=TO_HANG)]
    for p in L.body:
        out.append(para_en(indent13 + esc(p), justify=True, style=section) if section else
                   para_en("<br>\n" + indent13 + esc(p), justify=True))

    if L.rows:
        out.append(label_table(L.rows, lambda c, a: para_en(c, align=a), cellspacing=""))

    if L.closing:
        indent = INDENT if prof["closing_indent"] == "tab" else indent13
        tab = "42.55pt" if prof["closing_indent"] == "tab" else ""
        if section:     # ขั้น 4: ย่อหน้าปิดท้ายแยกเป็นย่อหน้าละ 1 ย่อหน้า เว้นเหนือ EN_SECTION_GAP pt แทนบรรทัดว่าง
            for k, p in enumerate(L.closing):
                last = k == len(L.closing) - 1
                out.append(para_en(indent + esc(p), justify=True, margin_bottom=EN_SIGN_GAP if last else 0,
                                   style=section, tab_stop=tab))
        else:
            content = "<br>\n" * breaks + "<br>\n<br>\n".join(indent + esc(p) for p in L.closing)
            out.append(para_en(content, justify=True, margin_bottom=0 if blank_gap else EN_SIGN_GAP,
                               style=CLOSING_AFTER_EN if blank_gap else "", tab_stop=tab))

    if L.signature:
        # ฟอนต์ TH SarabunPSK และบรรทัดว่าง 3 บรรทัดสำหรับลงนาม ตามไฟล์ตัวอย่าง (EN)
        if blank_gap:
            out.append(sign_gap_en())
        first, *others = [clean(x) for x in L.signature]
        gap = f"margin-top:{EN_SIGN_GAP}.0pt;" if not blank_gap and not L.closing else ""
        out.append(signature_block([first, "", "", ""] + others, SIGN_FONT_EN, thai=False,
                                   center=L.sign_center or SIGN_CENTER, extra_style=gap))
    if L.contact:
        out.append(para_en(lines_html([""] + L.contact)))
    for mb in prof["tail"] if fit < 1 else ():
        out.append(para_en("&nbsp;", margin_bottom=mb))
    return tight_margin(wrap_document(out)) if fit >= 3 else wrap_document(out)


def contact_lines(L: Letter) -> list:
    return [c for c in (clean(x) for x in L.contact) if c and not CONTACT_LABEL_ONLY.match(c)]


def fit_steps(L: Letter) -> int:
    """จำนวนขั้นที่ลดย่อหน้าว่างได้ (หนังสือที่ไม่มีย่อหน้าว่างท้าย = 0)"""
    if L.lang == "en":
        return EN_FIT_STEPS if tight_margin_ok() else EN_KEEP_FIT
    prof = DOC_TYPES[L.kind]
    return max([0] + [n for n, drops in FIT_DROPS.items() if prof[drops[-1]]]) if L.lang == "th" else 0


def build_html(L: Letter, logo_src: str, fit: int = 0) -> str:
    """fit: ขั้นการลดย่อหน้าว่างท้าย (FIT_DROPS / อังกฤษ EN_FIT_STEPS) เมื่อหนังสือล้น 1 หน้า"""
    if L.lang == "en":
        return build_html_en(L, logo_src, fit)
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


def overflow_note(L: Letter, n: int) -> str:
    """หมายเหตุหนังสือที่ยังเกิน 1 หน้า: ติ๊กสอนหลายรายการแล้วจะย่อแถวได้ -> แนะนำแนบตารางสอน · ไม่ช่วย -> ให้แก้ในไฟล์ Word"""
    if attachment_helps(L):
        return f"{FIX_NOTE}หนังสือยาวเกิน 1 หน้า ({n} หน้า) — ถ้าสอนหลายครั้ง ให้ติ๊ก “สอนมากกว่า 1 รายการ” แล้วแนบตารางสอน"
    return f"{FIX_NOTE}หนังสือยาวเกิน 1 หน้า ({n} หน้า) แม้ลดบรรทัดว่างท้ายแล้ว — แก้ข้อความในไฟล์ Word แล้วสร้าง PDF ใหม่"


def render_letters(entries: list, pdf=False, keep_doc=False, log=print, fmt=None) -> list:
    """สร้างไฟล์จาก Letter ที่จัดรูปแบบแล้ว
    entries: [{'src': Path, 'letter': Letter, 'outdir': Path, 'stem': str, 'notes': [...]}]
    หนังสือที่ล้น 1 หน้า: สร้างใหม่โดยลดย่อหน้าว่าง (ไทย FIT_DROPS / อังกฤษ EN_FIT_STEPS) ถ้ายังล้นแจ้งในหมายเหตุ"""
    # tighten: คำเดียวตกบรรทัดท้ายย่อหน้า → Word บีบตัวอักษรบรรทัดก่อนหน้าให้คำนั้นขึ้นไปอยู่ด้วย (assets/to_docx.ps1)
    def job(e, fit=0):
        return dict(src=e["src"], outdir=e["outdir"], stem=e["stem"], notes=e["notes"], kind=kind_name(e["letter"]),
                    attach=e.get("attach") or [], tighten=True,
                    build=lambda logo, L=e["letter"]: build_html(L, logo, fit))

    def pages(i):
        return letter_pages(results[i], entries[i].get("attach") or ()) if entries[i]["letter"].lang in ("th", "en") else 0

    def changes(i, fit):      # ขั้นนี้เปลี่ยนหนังสือฉบับนั้นจริงไหม (ไม่เปลี่ยน = ไม่ต้องสร้างใหม่)
        L = entries[i]["letter"]
        return build_html(L, "", fit) != build_html(L, "", used[i])

    def rerender(idx, fits):
        for i, r in zip(idx, render.render([job(entries[i], fits[i]) for i in idx], pdf=pdf, keep_doc=keep_doc,
                                           log=log, fmt=fmt)):
            results[i], used[i] = r, fits[i]

    results = render.render([job(e) for e in entries], pdf=pdf, keep_doc=keep_doc, log=log, fmt=fmt)
    used = [0] * len(entries)
    for fit in range(1, max(max(FIT_DROPS), EN_FIT_STEPS) + 1):
        over = [i for i in range(len(entries)) if fit_steps(entries[i]["letter"]) >= fit and pages(i) > 1
                and changes(i, fit)]
        if not over:
            continue
        log(f"หนังสือ {len(over)} ฉบับยาวเกิน 1 หน้า — สร้างใหม่โดยลดย่อหน้าว่าง")
        rerender(over, {i: fit for i in over})
    # อังกฤษที่บีบช่วงหัวจดหมาย/เนื้อความแล้วยังล้น: กลับไปใช้ผลขั้น EN_KEEP_FIT (สร้างใหม่ เพราะไฟล์ถูกเขียนทับแล้ว)
    back = [i for i in range(len(entries)) if entries[i]["letter"].lang == "en" and used[i] > EN_KEEP_FIT
            and pages(i) > 1]
    if back:
        rerender(back, {i: EN_KEEP_FIT for i in back})
    for i, r in enumerate(results):
        n = pages(i)
        if n > 1:
            r["notes"].append(overflow_note(entries[i]["letter"], n))
            log(f"!! {Path(r['src']).name}: ยาวเกิน 1 หน้า ({n} หน้า)")
    return results
