# -*- coding: utf-8 -*-
"""
บฑ.31: แบบจำลองหนังสือ (Letter) + กฎข้อความที่ใช้ทั้งไฟล์ Export และ PDF e-Form
(แก้ตัวพิมพ์/เวลา, ชื่อวิชาภาษาอังกฤษ, ชื่อไฟล์ผลลัพธ์)
"""
import re
from dataclasses import dataclass, field
from pathlib import Path

from core import BASE
from core.store import JsonFile
from core.text import NB, THAI, clean, safe_stem

DATA = Path(__file__).resolve().parent / "data"
COURSES = JsonFile(DATA / "courses.json", legacy=BASE / "courses.json", sort_keys=True)   # รหัสวิชา -> ชื่อภาษาอังกฤษ
COURSES_FILE = COURSES.path
SIGNERS = JsonFile(DATA / "signers.json", legacy=BASE / "signers.json")
SIGNERS_FILE = SIGNERS.path
# ผู้ลงนาม: หนังสือภาษาไทยเลือกได้ในโปรแกรม (th_choices — เก็บคนเดิมไว้เป็นตัวเลือก, ค่าเริ่มต้น th_default)
#   หนังสือภาษาอังกฤษใช้คนเดียว (en) · เจ้าของเปลี่ยนผู้ลงนามไทยเป็นคนใหม่ 23 ธ.ค. 2569
DEFAULT_SIGNERS = {
    "th_default": "th-2",
    "th_choices": [
        {"id": "th-2", "lines": ["(ผู้ช่วยศาสตราจารย์ ดร.สินีวัลยา วิชิต)",  # allow-name
                                 "รองคณบดีฝ่ายวิเทศสัมพันธ์ พัฒนาเครือข่าย และกิจการนักศึกษา",
                                 "ปฏิบัติหน้าที่แทนรองคณบดีฝ่ายแผนและพัฒนาคุณภาพ",
                                 "ปฏิบัติหน้าที่แทนคณบดีบัณฑิตวิทยาลัย มหาวิทยาลัยมหิดล"]},
        {"id": "th-1", "lines": ["(รองศาสตราจารย์ ดร. กภ.วรินทร์ กฤตยาเกียรณ)",
                                 "รองคณบดีฝ่ายแผนและพัฒนาคุณภาพ",
                                 "ปฏิบัติหน้าที่แทนคณบดีบัณฑิตวิทยาลัย"]},
    ],
    "en": ["(Associate Professor Dr. Warin Krityakiarana)",
           "Deputy Dean for Planning and Quality Assurance",
           "Acting as Dean of the Faculty of Graduate Studies, Mahidol University"],
}
SIGN_OFF_TH = "ขอแสดงความนับถือ"

COURSE_CODE = re.compile(r"^(?:วิชา\s*)?([A-Z]{2,6}\s?\d{3,4})\s*:?$")
CREDITS = re.compile(r"\s*\d+(?:\s*\([\d\s\-]+\))?\s*(?:หน่วยกิต|credits?)\s*$", re.I)
COURSE_LABELS = {"วิชา", "COURSE", "SUBJECT"}
EN_LABELS = {"วิชา": "COURSE", "หัวข้อ": "TOPIC", "วันที่": "DATE", "เวลา": "TIME", "สถานที่": "PLACE"}
SMALL_WORDS = r"Of|In|And|For|The|At|On|To|With|From|By"
NO_TITLE_TH = re.compile(r"(?<!\S)อื่น\s?ๆ\s+")   # ระบบใส่ "อื่นๆ" แทนตำแหน่งทางวิชาการที่ไม่ได้ระบุ
SUPERVISOR_INFORMED = re.compile(r"\s*ทั้งนี้\s*ได้แจ้งให้ผู้บังคับบัญชาของท่าน\s*ทราบแล้ว")
TIME_RANGE = re.compile(r"(\d{1,2}[.:]\d{2})\s*-\s*(\d{1,2}[.:]\d{2})")
# ระดับปริญญาที่ระบบใส่หลังคำว่า "หลักสูตร" (เช่น "หลักสูตร ปริญญาโท X", "หลักสูตร และ ปริญญาเอก X") — ตัดออก
#   "และ" ต้องเป็นคำเดี่ยว (มีช่องว่างทั้งสองข้าง) เพื่อไม่ให้กระทบชื่อหลักสูตรเช่น "หลักสูตรและการสอน"
DEGREE_WORDS = re.compile(r"หลักสูตร(?:\s*ปริญญา(?:ตรี|โท|เอก)|\s+และ(?=\s))+\s*")
# เรื่องของหนังสือ — ใช้แทนเรื่องที่ระบบใส่มา (ตามไฟล์ตัวอย่างที่เจ้าหน้าที่แก้ 14 ต.ค. 2569)
#   ภาษาอังกฤษ: บรรทัด "Subject ..." ใต้วันที่ (ไฟล์ Export จากระบบไม่มีบรรทัดนี้)
SUBJECTS = {
    "th": {"invite": "เรื่อง ขอเรียนเชิญเป็นอาจารย์ผู้สอน",
           "approve": "เรื่อง ขออนุมัติให้บุคลากรในสังกัดเป็นอาจารย์ผู้สอน"},
    "en": {"invite": "Subject Course Instructor Invitation",
           "approve": "Subject Approval Request: Staff as Course Instructor"},
}
# ตัวเลือก "สอนมากกว่า 1 รายการ": ทุกแถวในตารางยกเว้นวิชา แสดงข้อความนี้แทนรายละเอียด
ATTACHMENT_TEXT = {"th": "รายละเอียดตามเอกสารแนบ", "en": "See attachment"}
KIND_NAMES = {"approve": "หนังสืออนุมัติ", "invite": "หนังสือเชิญ", "generic": "หนังสือ"}


@dataclass
class Letter:
    kind: str = "generic"                        # "invite" | "approve" | "generic"
    lang: str = "th"                             # "th" | "en"
    address: list = field(default_factory=list)  # ที่อยู่ (TH) / ชื่อสถาบันกึ่งกลาง (EN)
    header: dict = field(default_factory=dict)   # ref, date, subject, to
    body: list = field(default_factory=list)     # ย่อหน้าก่อนตาราง
    rows: list = field(default_factory=list)     # [(label, value)]
    closing: list = field(default_factory=list)  # ย่อหน้าหลังตาราง
    signature: list = field(default_factory=list)
    contact: list = field(default_factory=list)


# ---------- ปรับข้อความ ----------
def fix_text(s: str) -> str:
    s = TIME_RANGE.sub(r"\1 - \2", clean(s))
    return re.sub(r"(\d[.:]\d{2})\s*น\.", r"\1 น.", s)     # "12.00น." -> "12.00 น."


def fix_degree(s: str) -> str:
    """ตัดระดับปริญญาหลังคำว่า "หลักสูตร":
    'หลักสูตร ปริญญาโท วิทยาศาสตรมหาบัณฑิต' -> 'หลักสูตร วิทยาศาสตรมหาบัณฑิต'
    'หลักสูตร และ ปริญญาเอก ปรัชญาดุษฎีบัณฑิต' -> 'หลักสูตร ปรัชญาดุษฎีบัณฑิต'"""
    return DEGREE_WORDS.sub("หลักสูตร ", s)


def subject_of(L: "Letter") -> str:
    return SUBJECTS.get(L.lang, {}).get(L.kind) or L.header.get("subject", "")


def fix_en(s: str) -> str:
    """แก้ตัวพิมพ์ที่ระบบสร้างผิดในหนังสือภาษาอังกฤษ (ตามไฟล์ตัวอย่าง (EN))"""
    s = fix_text(s)
    s = re.sub(r"\bDR\.", "Dr.", s)
    s = re.sub(r"\bOther\s+(?=(?:Dr|Mr|Mrs|Ms|Miss)\b)", "", s)          # คำนำหน้า "Other" จากระบบ
    # ตำแหน่งซ้ำจากระบบ: "Assistant Professor Asst.prof.dr. X" -> "Assistant Professor Dr. X"
    s = re.sub(r"(?i)\b((?:Assistant|Associate) Professor)\s+(?:Asst|Assoc)\.\s*Prof\.?\s*(Dr\.)?\s*",
               lambda m: m[1] + (" Dr. " if m[2] else " "), s)
    s = re.sub(r"\bDr\.(?:\s*Dr\.)+\s*", "Dr. ", s)                        # "Dr. Dr.Somchai" -> "Dr. Somchai"
    s = re.sub(r"\b([A-Z])\.([a-z])\.", lambda m: f"{m[1]}.{m[2].upper()}.", s)   # M.d. -> M.D.
    s = re.sub(r"\b[A-Z]{3,}(?:\s+[A-Z]{2,})+\b", lambda m: m[0].title(), s)     # FACULTY OF SCIENCE
    s = re.sub(rf"(?<=[A-Za-z)] )({SMALL_WORDS})(?= )", lambda m: m[1].lower(), s)  # Master Of Science
    s = re.sub(r"\(\s*international\s+program\s*\)", "(International Program)", s, flags=re.I)
    s = re.sub(r"\s+([,.;:])", r"\1", s)
    s = re.sub(r",(?:\s*,)+", ",", s)
    s = re.sub(r"\b(M\.D\.|Ph\.D\.) to\b", r"\1, to", s)
    return s


# ---------- ชื่อวิชาภาษาอังกฤษ (เรียนรู้จากหนังสือเชิญ / PDF) ----------
def load_courses() -> dict:
    return COURSES.load({})


def save_courses(courses: dict):
    COURSES.save(courses)


def course_of(L: Letter):
    """คืน (index, code, name) ของแถววิชาในตาราง"""
    for i, (label, value) in enumerate(L.rows):
        m = COURSE_CODE.match(label)
        if m:
            return i, m.group(1).replace(" ", ""), CREDITS.sub("", value).strip()
        if label.upper() in COURSE_LABELS:
            vm = re.match(r"([A-Z]{2,6}\s?\d{3,4})\s*:?\s*(.*)", value)
            if vm:
                return i, vm.group(1).replace(" ", ""), CREDITS.sub("", vm.group(2)).strip()
    return None


def use_attachment(L: Letter):
    """หัวข้อ/วันที่/เวลา/สถานที่ (TOPIC/DATE/TIME/PLACE) -> "รายละเอียดตามเอกสารแนบ" / "See attachment"
    ใช้โครงเดียวกับการสอนครั้งเดียว: วิชา + หัวข้อ/วันที่/เวลา/สถานที่ อย่างละแถว (ไม่ซ้ำตามจำนวนครั้งที่สอน)"""
    c = course_of(L)
    text = ATTACHMENT_TEXT.get(L.lang, ATTACHMENT_TEXT["th"])
    rows, seen = [], set()
    for i, (label, value) in enumerate(L.rows):
        if c and i == c[0]:
            rows.append((label, value))
        elif label not in seen:
            seen.add(label)
            rows.append((label, text))
    L.rows = rows


def learn_course(L: Letter, courses: dict):
    c = course_of(L)
    if c and c[2] and not THAI.search(c[2]):
        courses[c[1]] = c[2]


# ---------- ชื่อเรียก / ชื่อไฟล์ ----------
def load_signers() -> dict:
    data = SIGNERS.load()
    if not isinstance(data, dict):
        SIGNERS.save(DEFAULT_SIGNERS)
        data = {}
    return {**DEFAULT_SIGNERS, **data}


def th_signers() -> list:
    """ผู้ลงนามหนังสือภาษาไทยให้เลือก [{'id', 'lines'}] — ค่าเริ่มต้น (th_default) อยู่ลำดับแรกเสมอ
    เครื่องที่ติดตั้งรุ่นก่อนอาจยังมีคีย์ "th" เดิม (ตัวอัปเดตรวมไฟล์ data ระดับคีย์บนสุด): ถ้าไม่ซ้ำกับใครในรายการ
    แปลว่าเครื่องนั้นแก้ผู้ลงนามเอง -> ต่อท้ายเป็นตัวเลือก, ถ้าซ้ำ -> ข้าม"""
    data = load_signers()
    choices = [{"id": str(c["id"]), "lines": [str(x) for x in c["lines"]]} for c in data.get("th_choices") or []
               if isinstance(c, dict) and c.get("id") and c.get("lines")]
    choices = choices or [dict(c) for c in DEFAULT_SIGNERS["th_choices"]]
    old = data.get("th")
    if isinstance(old, list) and any(clean(str(x)) for x in old) and \
            not any([clean(str(x)) for x in old] == [clean(x) for x in c["lines"]] for c in choices):
        choices.append({"id": "th-local", "lines": [str(x) for x in old]})
    default = data.get("th_default")
    return sorted(choices, key=lambda c: c["id"] != default)


def th_signer(signer_id: str = "") -> list:
    """บรรทัดผู้ลงนามที่เลือก — "" หรือ id ที่ไม่รู้จัก = ค่าเริ่มต้น"""
    choices = th_signers()
    return next((c["lines"] for c in choices if c["id"] == signer_id), choices[0]["lines"])


def signer_name(lines: list) -> str:
    """ชื่อผู้ลงนาม (บรรทัดในวงเล็บ) ไม่รวมวงเล็บ เช่น 'รองศาสตราจารย์ ดร. สมชาย ใจดี'"""
    return next((clean(x)[1:].rstrip(")").strip() for x in lines if clean(x).startswith("(")), "")


def use_signer(L: Letter, signer_id: str = "") -> list:
    """หนังสือภาษาไทย: ผู้ลงนามตามที่เลือกในโปรแกรม แทนที่ระบุในไฟล์ — คืนหมายเหตุถ้าไฟล์ระบุคนอื่น
    (เทียบเฉพาะชื่อ ไม่สนช่องว่าง)"""
    lines = th_signer(signer_id)
    was, now = signer_name(L.signature), signer_name(lines)
    L.signature = [SIGN_OFF_TH] + list(lines)
    if was and re.sub(r"\s", "", was) != re.sub(r"\s", "", now):
        return [f"ไฟล์ระบุผู้ลงนาม “{was}” — หนังสือใช้ “{now}” ตามที่เลือกในโปรแกรม"]
    return []


def lang_label(lang: str) -> str:
    return {"th": "หนังสือภาษาไทย · บฑ.31", "en": "หนังสือภาษาอังกฤษ · GR.31"}.get(lang, "ไม่ทราบภาษา")


def kind_name(L: Letter) -> str:
    return KIND_NAMES[L.kind] + (" (EN)" if L.lang == "en" else "")


def short_label(kind: str) -> str:
    """ชื่อสั้นบนปุ่มเปิดไฟล์: 'หนังสือเชิญ' -> 'เชิญ'"""
    return {"หนังสือเชิญ": "เชิญ", "หนังสืออนุมัติ": "อนุมัติ"}.get(kind, kind.replace("หนังสือ", ""))


# คำนำหน้าบุคคล (ไม่ใช่ตำแหน่งทางวิชาการ) — ตัดออกจากชื่อไฟล์
PERSONAL_PREFIX = re.compile(r"(?<!\S)(?:นางสาว\s*|น\.ส\.\s*|นาย\s*|นาง\s+|(?:Mr|Mrs|Ms)\.\s+|Miss\s+)")


def lecturer_name(L: Letter) -> str:
    """ชื่ออาจารย์พิเศษพร้อมตำแหน่งทางวิชาการ (และ ดร./Dr.) สำหรับตั้งชื่อไฟล์
    เช่น 'ผู้ช่วยศาสตราจารย์ ดร. สมชาย ใจดี' — ตัดคำนำหน้าบุคคลและวุฒิท้ายชื่อ (M.D.) ออก"""
    text = " ".join(L.body)
    if L.kind == "approve":
        m = re.search(r"ขอเรียนเชิญ\s*(.+?)\s*จาก", text) or re.search(r"to allow (.+?),? to give", text) \
            or re.search(r"invitation to (.+?),", text)
        name = m.group(1) if m else ""
    else:
        name = re.sub(r"^(?:เรียน|Dear)\s*", "", L.header.get("to", ""))
    name = re.sub(r",?\s*(?:M\.D\.|Ph\.D\.|D\.V\.M\.|M\.Sc\.|Pharm\.D\.).*$", "", clean(name))
    return clean(PERSONAL_PREFIX.sub("", name))


def output_stem(L: Letter) -> str:
    """หนังสือเชิญ บฑ.31 EGIT 617 ผู้ช่วยศาสตราจารย์ ดร. สมชาย ใจดี
    หนังสือขออนุมัติ GR.31 SCFS 522 Associate Professor Dr. Somchai Jaidee  (รหัสวิชาเว้นวรรคระหว่างตัวอักษรกับตัวเลข)"""
    kind = {"invite": "หนังสือเชิญ", "approve": "หนังสือขออนุมัติ"}.get(L.kind, "หนังสือ")
    c = course_of(L)
    code = re.sub(r"^([A-Za-z]+)\s*(\d)", r"\1 \2", c[1]) if c else ""
    return safe_stem(f"{kind} {'GR.31' if L.lang == 'en' else 'บฑ.31'} {code} {lecturer_name(L)}")
