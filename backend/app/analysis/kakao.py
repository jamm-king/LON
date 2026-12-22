"""카카오톡 내보내기 텍스트를 발화 목록으로 바꾼다."""
import csv
import io
import re
from dataclasses import dataclass, field
from datetime import date, datetime

SourceType = str  # "txt" 또는 "image"


@dataclass(frozen=True)
class Utterance:
    speaker: str
    text: str
    sent_at: datetime | None = None


@dataclass
class Conversation:
    utterances: list[Utterance]
    partner: str | None = None
    source_type: SourceType = "txt"
    speakers: list[str] = field(init=False)

    def __post_init__(self) -> None:
        seen: list[str] = []
        for u in self.utterances:
            if u.speaker not in seen:
                seen.append(u.speaker)
        self.speakers = seen


_HEADER = re.compile(r"^(?P<name>.+?) 님과 카카오톡 대화")
_AMPM = r"(?:(?P<ampm>오전|오후) )?"
_TIME = r"(?P<h>\d{1,2}):(?P<m>\d{2})"
_PC = re.compile(r"^\[(?P<speaker>[^\]]+)\] \[" + _AMPM + _TIME + r"\] ?(?P<text>.*)$")
_PC_DATE = re.compile(r"^-+ (?P<y>\d{4})년 (?P<mo>\d{1,2})월 (?P<d>\d{1,2})일 .*-+$")
_ANDROID = re.compile(
    r"^(?P<y>\d{4})년 (?P<mo>\d{1,2})월 (?P<d>\d{1,2})일 " + _AMPM + _TIME
    + r", (?P<speaker>.+?) : (?P<text>.*)$"
)
_IOS = re.compile(
    r"^(?P<y>\d{4})\. ?(?P<mo>\d{1,2})\. ?(?P<d>\d{1,2})\.? " + _AMPM + _TIME
    + r", (?P<speaker>.+?) : (?P<text>.*)$"
)
# 메시지가 아닌 날짜 줄과 시스템 알림(입장·퇴장 등)
_DATE_PREFIX = re.compile(r"^(\d{4}년 \d{1,2}월 \d{1,2}일|\d{4}\. ?\d{1,2}\. ?\d{1,2}\.)")
_CSV_HEAD = re.compile(r"^﻿?Date,User,Message\s*$")


def decode_export(data: bytes) -> str | None:
    """바이트를 글자로. 실패하면 None."""
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return data.decode("utf-16")
        except UnicodeDecodeError:
            return None
    for encoding in ("utf-8-sig", "cp949"):
        try:
            text = data.decode(encoding)
        except UnicodeDecodeError:
            continue
        if "\x00" in text:
            return None
        return text
    return None


def _clock(ampm: str | None, h: str, m: str) -> tuple[int, int]:
    hour = int(h)
    if ampm == "오전" and hour == 12:
        hour = 0
    elif ampm == "오후" and hour != 12:
        hour += 12
    return hour, int(m)


def _stamp(day: date | None, ampm: str | None, h: str, m: str) -> datetime | None:
    hour, minute = _clock(ampm, h, m)
    if day is None or hour > 23 or minute > 59:
        return None
    return datetime(day.year, day.month, day.day, hour, minute)


def _safe_date(y: str, mo: str, d: str) -> date | None:
    try:
        return date(int(y), int(mo), int(d))
    except ValueError:
        return None


def _parse_csv(text: str) -> list[Utterance]:
    rows = csv.reader(io.StringIO(text.lstrip("﻿")))
    next(rows, None)
    out: list[Utterance] = []
    for row in rows:
        if len(row) < 3 or not row[1].strip():
            continue
        try:
            sent_at = datetime.fromisoformat(row[0].strip())
        except ValueError:
            sent_at = None
        out.append(Utterance(row[1].strip(), row[2], sent_at))
    return out


def parse_kakao_text(text: str) -> Conversation:
    """내보내기 글 → 대화."""
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    partner = None
    for line in lines[:3]:
        found = _HEADER.match(line.strip().lstrip("﻿"))
        if found:
            partner = found.group("name").strip()
            break

    if lines and _CSV_HEAD.match(lines[0]):
        return Conversation(_parse_csv(text), partner)

    utterances: list[Utterance] = []
    current_day: date | None = None
    for raw in lines:
        line = raw.rstrip()
        pc_date = _PC_DATE.match(line)
        if pc_date:
            current_day = _safe_date(pc_date["y"], pc_date["mo"], pc_date["d"])
            continue

        pc = _PC.match(line)
        if pc:
            utterances.append(Utterance(
                pc["speaker"].strip(), pc["text"],
                _stamp(current_day, pc["ampm"], pc["h"], pc["m"]),
            ))
            continue

        mobile = _ANDROID.match(line) or _IOS.match(line)
        if mobile:
            day = _safe_date(mobile["y"], mobile["mo"], mobile["d"])
            utterances.append(Utterance(
                mobile["speaker"].strip(), mobile["text"],
                _stamp(day, mobile["ampm"], mobile["h"], mobile["m"]),
            ))
            continue

        if _DATE_PREFIX.match(line) or not utterances:
            continue  # 날짜 줄, 시스템 알림, 머리말
        last = utterances[-1]
        utterances[-1] = Utterance(last.speaker, f"{last.text}\n{line}", last.sent_at)

    cleaned = [
        Utterance(u.speaker, u.text.strip(), u.sent_at)
        for u in utterances
        if u.text.strip()
    ]
    return Conversation(cleaned, partner)


SNIFF_LINES = 500


def looks_like_kakao_text(data: bytes) -> bool:
    """카톡 내보내기 형식인지. 앞 500줄만 본다 (전체 파싱은 작업자가)."""
    text = decode_export(data)
    if text is None:
        return False
    head = "\n".join(text.splitlines()[:SNIFF_LINES])
    return len(parse_kakao_text(head).utterances) > 0
