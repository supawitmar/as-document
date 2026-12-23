# -*- coding: utf-8 -*-
"""
กันการตัดบรรทัดที่ไม่เหมาะสม ภาษาไทยและอังกฤษ — ใช้กับเอกสารทุกประเภทที่สร้างผ่าน core.render (เจ้าของสั่ง 23 ธ.ค. 2569)

units(html) บอกว่าข้อความช่วงใดในเอกสารห้ามถูกตัดบรรทัดตรงกลาง แล้ว assets/to_docx.ps1 (NoBreak) ถาม Word ว่าบรรทัดจริง
ตัดที่ไหน และล็อกเฉพาะช่วงที่ถูกตัดผิด — ส่วนอื่นของเอกสารไม่ถูกแตะ ค้นหา/แก้ไขใน Word ได้ตามปกติ
    ตัวล็อก: U+200D ระหว่างตัวอักษร ("No-Width Non Break" ของ Word มองไม่เห็น) และเว้นวรรคแบบไม่ตัด (U+00A0)
    (U+2060 / U+FEFF ใช้ไม่ได้: Word สลับฟอนต์แล้วสระลอย)

สองระดับ:
    "hard" ห้ามตัดเสมอ      คำในพจนานุกรม, ชื่อปริญญา, ตำแหน่งวิชาการ, ชื่อหรือนามสกุล (แต่ละคำ), คำที่ผู้ใช้เพิ่ม
    "soft" ไม่ตัดถ้าไม่ทำให้บรรทัดก่อนหน้าโหว่เกินไป   ตำแหน่ง + ดร. + ชื่อ, ตัวเลข + หน่วย, ข้อความสั้นในวงเล็บ, วันที่
    ชื่อกับนามสกุลแยกคนละบรรทัดได้ (เจ้าของเลือก)

คำไทยทั่วไปใช้ PyThaiNLP (newmm, พจนานุกรมในแพ็กเกจ ไม่ต่ออินเทอร์เน็ต) — ไม่มีแพ็กเกจก็ทำงานได้ เหลือเฉพาะกฎในไฟล์นี้
"""
import html as _html
import json
import os
import re

from core import BASE

SETTINGS_FILE = BASE / "settings.json"
SETTINGS_KEY = "nobreak_words"      # คำที่ผู้ใช้เพิ่มในแผงตัวเลือก (เฉพาะเครื่อง)
MIN_WORD = 4                        # คำสั้นกว่านี้ Word ไม่ตัดกลางอยู่แล้ว และเสี่ยงไปตรงกับส่วนของคำอื่น
MAX_PAREN = 32                      # วงเล็บยาวกว่านี้ตัดบรรทัดข้างในได้
MAX_CUSTOM, MAX_CUSTOM_LEN = 200, 80

_TH = "ก-๎"
_NAME = rf"[{_TH}]{{2,20}}(?![{_TH}])"     # ชื่อคน: คำไทยสั้นที่จบด้วยเว้นวรรค/เครื่องหมาย (กันไปกวาดเนื้อความที่เขียนติดกัน)
_START = rf"(?<![{_TH}.])"
_RANK = r"(?:ผู้ช่วยศาสตราจารย์|รองศาสตราจารย์|ศาสตราจารย์(?:เกียรติคุณ|คลินิก)?|อาจารย์)"
_ABBR = r"(?:ผศ|รศ|ศ|อ|ดร|นพ|พญ|ทพ|ทพญ|สพ|ภก|ภญ|กภ|พล|พ)\."
_PERSON = r"(?:นางสาว|นาง|นาย|น\.ส\.)"
_TITLES = rf"(?:{_RANK} |{_PERSON} ?|{_ABBR} ?)+"
_DEGREE = (r"(?:(?:ศิลป|วิทยา|วิศวกรรม|สาธารณสุข|พยาบาล|ศึกษา|ครุ|เภสัช|สัตวแพทย|ทันตแพทย|แพทย|สังคม|นิติ|รัฐ|รัฐประศาสน|"
           r"ดุริยางค|เศรษฐ|มานุษยวิทยา|สถาปัตยกรรม)ศาสตร|ปรัชญา|บริหารธุรกิจ|การจัดการ|เทคโนโลยี|บัญชี)"
           r"(?:มหา|ดุษฎี)?บัณฑิต")
_UNIT = (r"(?:คน|ท่าน|บาท(?:ถ้วน)?|หน่วยกิต|ชั่วโมง|นาที|ครั้ง|วัน(?!ที่)|สัปดาห์|เดือน|ปี|ภาคการศึกษา|ฉบับ|เล่ม|หน้า|ชุด|รายการ|น\.|"
         r"students?|persons?|hours?|days?|weeks?|months?|years?|credits?|copies|copy|a\.m\.|p\.m\.|am|pm)")
_MONTH = (r"(?:มกราคม|กุมภาพันธ์|มีนาคม|เมษายน|พฤษภาคม|มิถุนายน|กรกฎาคม|สิงหาคม|กันยายน|ตุลาคม|พฤศจิกายน|ธันวาคม)")
_MONTH_EN = r"(?:January|February|March|April|May|June|July|August|September|October|November|December)"
_NUM = r"[0-9๐-๙](?:[0-9๐-๙,./]*[0-9๐-๙])?"
_EN_TITLE = r"(?:Dr|Mr|Mrs|Ms|Prof|Asst|Assoc)\."
_EN_RANK = r"(?:(?:Assistant|Associate) Professor|Professor(?: Emeritus)?|Lecturer|Miss)"
_EN_NAME = r"[A-Z][A-Za-z'’\-]*"

HARD = [re.compile(p) for p in (
    _DEGREE,
    _RANK,
    r"บัณฑิตวิทยาลัย|มหาวิทยาลัยมหิดล|อิเล็กทรอนิกส์",
    # ชื่อ และ นามสกุล ทีละคำ หลังตำแหน่ง/คำนำหน้า (พจนานุกรมไม่รู้จักชื่อคน จึงต้องจับจากตำแหน่ง)
    rf"{_START}{_TITLES}(?P<a>{_NAME})(?: (?P<b>{_NAME}))?",
)]
SOFT = [re.compile(p) for p in (
    rf"{_START}{_TITLES}{_NAME}",                       # รองศาสตราจารย์ ดร. สมชาย / นางสาวสมหญิง
    rf"(?:{_ABBR} ?)+{_NAME}",                          # เฉพาะ ดร. สมชาย (เมื่อยกทั้งชุดแล้วบรรทัดก่อนหน้าโหว่เกิน)
    rf"(?:{_EN_RANK} )?(?:{_EN_TITLE} ?)+{_EN_NAME}",     # Associate Professor Dr. Somchai
    rf"(?:{_EN_TITLE} ?)+{_EN_NAME}",
    rf"{_EN_RANK} (?!Dr\b|Prof\b){_EN_NAME}",
    r"(?:Assistant|Associate) Professor",
    rf"{_NUM} ?{_UNIT}(?![A-Za-z])",
    r"(?:ห้อง|ชั้น|อาคาร|ข้อ|ที่|เลขที่|มาตรา|บทที่|ครั้งที่) " + _NUM,
    rf"(?i:room|floor|building|no\.|chapter|section) {_NUM}|[0-9]+(?:st|nd|rd|th) (?i:floor|building)",
    rf"{_NUM} {_MONTH}(?: {_NUM})?|{_MONTH} {_NUM}",
    rf"{_MONTH_EN} [0-9]{{1,2}}, [0-9]{{4}}|{_MONTH_EN} [0-9]{{1,4}}",
    r"[0-9]{1,2}[.:][0-9]{2} ?[-–] ?[0-9]{1,2}[.:][0-9]{2}(?: น\.)?",
    rf"\([^()\n]{{1,{MAX_PAREN}}}\)",
    rf"[{_TH}]+ ๆ",
)]

_tokenize = None        # None = ยังไม่โหลด, False = ไม่มีแพ็กเกจ


def _thai_tokenizer():
    """โหลด PyThaiNLP ครั้งแรกที่ใช้ — ไม่มี/โหลดไม่ได้ = ใช้เฉพาะกฎในไฟล์นี้"""
    global _tokenize
    if _tokenize is None:
        os.environ.setdefault("PYTHAINLP_OFFLINE", "1")
        os.environ.setdefault("PYTHAINLP_READ_ONLY", "1")
        try:
            from pythainlp.tokenize import word_tokenize
            word_tokenize("ทดสอบ", engine="newmm")
            _tokenize = word_tokenize
        except Exception:
            _tokenize = False
    return _tokenize


def clean_words(words) -> list:
    """คำที่ผู้ใช้เพิ่ม: ตัดช่องว่างเกิน ตัวซ้ำ และคำสั้น/ยาวผิดปกติ"""
    out = []
    for w in words if isinstance(words, (list, tuple)) else []:
        w = re.sub(r"\s+", " ", str(w)).strip()
        if 2 <= len(w) <= MAX_CUSTOM_LEN and w not in out:
            out.append(w)
    return out[:MAX_CUSTOM]


def custom_words() -> list:
    try:
        return clean_words(json.loads(SETTINGS_FILE.read_text(encoding="utf-8")).get(SETTINGS_KEY))
    except (OSError, ValueError, AttributeError):
        return []


def plain_lines(html: str) -> list:
    """ข้อความของแต่ละบรรทัด/ย่อหน้าใน Word HTML (ช่องว่างซ้ำยุบแบบที่ Word ทำ, &nbsp; คงไว้)"""
    i = html.lower().find("<body")
    s = re.sub(r"(?is)<!--.*?-->|<(style|script)\b.*?</\1>", "", html[i:] if i >= 0 else html)
    s = re.sub(r"[ \t\r\n]+", " ", s)
    s = re.sub(r"(?i)<br\b[^>]*>|</(?:p|td|th|tr|div|h\d|li)>", "\n", s)
    s = _html.unescape(re.sub(r"<[^>]+>", "", s))
    return [t for t in (re.sub(r" {2,}", " ", ln).strip(" ") for ln in s.split("\n")) if t]


def units(html: str, custom=None) -> list:
    """ช่วงข้อความที่ห้ามตัดกลาง [{'t': ข้อความ, 'soft': bool}] เรียงยาวไปสั้น"""
    custom = custom_words() if custom is None else clean_words(custom)
    hard, soft = set(), set()
    tok = _thai_tokenizer()
    for line in plain_lines(html):
        hard.update(w for w in custom if w in line)
        for rx in HARD:
            for m in rx.finditer(line):
                hard.update(x for x in m.groupdict().values() if x) if rx.groupindex else hard.add(m.group())
        for rx in SOFT:
            soft.update(m.group() for m in rx.finditer(line))
        if tok and re.search(rf"[{_TH}]", line):
            hard.update(w for w in tok(line, engine="newmm") if re.fullmatch(rf"[{_TH}]{{{MIN_WORD},}}", w))
    soft -= hard
    out = [{"t": t, "soft": False} for t in hard] + [{"t": t, "soft": True} for t in soft]
    return sorted((u for u in out if len(u["t"]) >= 2), key=lambda u: (-len(u["t"]), u["t"]))
