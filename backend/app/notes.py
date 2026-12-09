"""A class note (voice or typed) → who came, marks, next class → a draft she confirms or fixes.

Gemini hears the note and lists each student mentioned *as said*; this code matches the names
to her students. A name that matches nobody, or more than one student, is asked about: never
guessed. Nothing is saved until she taps ✅ Save."""

import contextlib
import json
import uuid
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import students
from app.config import get_settings
from app.models import Attendance, Lesson, Mark, NextClass, Student, VoiceNote

PROMPT_VERSION = "note-v2"

SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "transcript": {"type": "STRING"},
        "class_date": {"type": "STRING", "description": "YYYY-MM-DD"},
        "students": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "name": {"type": "STRING"},
                    "attendance": {"type": "STRING", "enum": ["present", "absent", "not_said"]},
                    "score": {"type": "NUMBER", "nullable": True},
                    "out_of": {"type": "NUMBER", "nullable": True},
                    "test_name": {"type": "STRING", "nullable": True},
                    "next_class_date": {"type": "STRING", "nullable": True},
                    "next_class_time": {"type": "STRING", "nullable": True},
                    "paid_amount": {"type": "INTEGER", "nullable": True},
                },
                "required": ["name", "attendance"],
            },
        },
    },
    "required": ["transcript", "class_date", "students"],
}


def _today() -> date:
    return datetime.now(ZoneInfo(get_settings().timezone)).date()


def roster_lines(roster: list[Student]) -> str:
    out = []
    for st in roster:
        bits = [st.name]
        if st.grade:
            bits.append(f"class {st.grade}")
        bits.append(
            f"batch: {st.batch}"
            if st.mode == "batch" and st.batch
            else "batch"
            if st.mode == "batch"
            else "one-to-one"
        )
        out.append("- " + ", ".join(bits))
    return "\n".join(out) or "(no students yet)"


def instructions(roster: list[Student], today: date) -> str:
    return f"""You help a maths tutor in India keep records. She speaks Hindi and English mixed.
Today is {today:%A %d %B %Y} ({today.isoformat()}).

Her students:
{roster_lines(roster)}

From her note, return:
- transcript: what she said, word for word; Hindi words in Roman letters.
- class_date: the date of the class she is describing (usually today; "kal" about a class that
  happened means yesterday). YYYY-MM-DD.
- students: one entry per student she mentions:
  - name: if it is clearly one of her students above, write that student's name exactly as
    listed. If you are not sure who it is, or it is not on the list, write the name as you heard
    it, in English letters. Never pick a student just because the name is similar.
  - attendance: present / absent / not_said. If she says a whole batch came (or "sab aaye"),
    list every student of that batch. If she says "baaki sab absent", list the others of that
    batch as absent.
  - score and out_of for a test mark ("18 out of 25", "25 mein se 18"); test_name if she names
    the test. Leave them null if no mark is given. Never make up out_of.
  - next_class_date (YYYY-MM-DD) and next_class_time (HH:MM, 24-hour) if she says when the
    next class is. "Next class Thursday 5 baje" for everyone who came: give it to each student
    who was present. Leave null if not said.
  - paid_amount: rupees, if she says the student (or parent) paid fees ("Riya ki fees mil gayi,
    2000"). Leave null if no amount is said; never work one out.
Only include what she actually said."""


def _understand(parts: list[dict]) -> dict:
    from app.gemini import Gemini

    s = get_settings()
    if s.gemini_api_key is None:
        raise RuntimeError("GEMINI_API_KEY is not set")
    return Gemini(s.gemini_api_key.get_secret_value(), s.gemini_model).json(parts, SCHEMA)


# The AI call is swappable so tests can give canned answers.
understand = _understand


# ----- the draft ----------------------------------------------------------------------------
@dataclass
class Person:
    said: str
    attendance: str = "not_said"
    score: float | None = None
    out_of: float | None = None
    test: str | None = None
    next_date: str | None = None
    next_time: str | None = None
    paid: int | None = None
    student_id: str | None = None
    choices: list[str] = field(default_factory=list)  # student ids, when the name fits several
    skipped: bool = False

    @property
    def unclear(self) -> bool:
        return not self.skipped and self.student_id is None

    @property
    def needs_out_of(self) -> bool:
        """A mark that can't be saved as it stands (no "out of", or more than it)."""
        return self.score is not None and (
            not self.out_of or self.score < 0 or self.score > self.out_of
        )


@dataclass
class Draft:
    transcript: str
    held_on: str
    people: list[Person]

    def to_json(self) -> dict:
        return {
            "transcript": self.transcript,
            "held_on": self.held_on,
            "people": [p.__dict__ for p in self.people],
            "prompt": PROMPT_VERSION,
        }

    @classmethod
    def from_json(cls, d: dict) -> "Draft":
        return cls(d["transcript"], d["held_on"], [Person(**p) for p in d["people"]])

    @property
    def live(self) -> list[Person]:
        return [p for p in self.people if not p.skipped]

    @property
    def ready(self) -> bool:
        return not any(p.unclear or p.needs_out_of for p in self.live)


def _date(raw: str | None, fallback: date) -> date:
    try:
        return date.fromisoformat(raw or "")
    except ValueError:
        return fallback


def build(s: Session, answer: dict, transcript: str | None = None) -> Draft:
    """Gemini's answer → a draft with names matched to students (or left unclear)."""
    today = _today()
    held = _date(answer.get("class_date"), today)
    if held > today:
        held = today
    by_student: dict[str, Person] = {}
    people: list[Person] = []
    for raw in answer.get("students") or []:
        said = (raw.get("name") or "").strip()
        if not said:
            continue
        p = Person(
            said=said, attendance=raw.get("attendance") or "not_said",
            score=raw.get("score"), out_of=raw.get("out_of"), test=raw.get("test_name"),
            next_date=raw.get("next_class_date"), next_time=raw.get("next_class_time"),
            paid=raw.get("paid_amount") if (raw.get("paid_amount") or 0) > 0 else None,
        )  # fmt: skip
        found = students.find(s, said)
        if len(found) == 1:
            p.student_id = str(found[0].id)
        else:
            p.choices = [str(x.id) for x in found]
        if p.student_id and p.student_id in by_student:  # the same student twice: merge
            q = by_student[p.student_id]
            for k in ("score", "out_of", "test", "next_date", "next_time", "paid"):
                setattr(q, k, getattr(q, k) or getattr(p, k))
            if p.attendance != "not_said":
                q.attendance = p.attendance
            continue
        if p.student_id:
            by_student[p.student_id] = p
        people.append(p)
    return Draft(transcript or answer.get("transcript") or "", held.isoformat(), people)


def from_note(s: Session, *, audio: bytes | None = None, mime: str = "audio/ogg",
              typed: str | None = None) -> Draft:  # fmt: skip
    from app.gemini import audio as audio_part
    from app.gemini import text

    roster = students.active(s)
    parts = [text(instructions(roster, _today()))]
    parts.append(audio_part(audio, mime) if audio is not None else text(f"Her note: {typed}"))
    return build(s, understand(parts), typed if audio is None else None)


def apply_fix(s: Session, draft: Draft, *, audio: bytes | None = None, mime: str = "audio/ogg",
              typed: str | None = None) -> Draft:  # fmt: skip
    """Her correction (typed or spoken) applied to the draft; returns the new draft."""
    from app.gemini import audio as audio_part
    from app.gemini import text

    current = {
        "class_date": draft.held_on,
        "students": [
            {"name": _name(s, p), "attendance": p.attendance, "score": p.score,
             "out_of": p.out_of, "test_name": p.test, "next_class_date": p.next_date,
             "next_class_time": p.next_time, "paid_amount": p.paid}
            for p in draft.live
        ],
    }  # fmt: skip
    parts = [
        text(instructions(students.active(s), _today())),
        text("This is what was understood from her note so far:\n" + json.dumps(current)
             + "\n\nShe now gives a correction. Return the whole corrected record (same format),"
             " changing only what she corrects. Keep the transcript empty."),
        audio_part(audio, mime) if audio is not None else text(f"Her correction: {typed}"),
    ]  # fmt: skip
    new = build(s, understand(parts), draft.transcript)
    return new


def _name(s: Session, p: Person) -> str:
    if p.student_id and (st := students.get(s, p.student_id)):
        return st.name
    return p.said


# ----- showing it ---------------------------------------------------------------------------
def _when(d: str | None, t: str | None) -> str | None:
    if not d:
        return None
    try:
        day = date.fromisoformat(d)
    except ValueError:
        return None
    out = f"{day:%a %-d %b}"
    if t:
        with contextlib.suppress(ValueError):
            out += ", " + datetime.combine(day, time.fromisoformat(t)).strftime("%-I:%M %p")
    return out


def summary(s: Session, draft: Draft) -> str:
    from app.bot import e

    held = date.fromisoformat(draft.held_on)
    lines = [f"📅 <b>Class on {held:%a %-d %b}</b>" + (" (today)" if held == _today() else "")]
    live = draft.live
    for label, status in (("✅ Present", "present"), ("❌ Absent", "absent")):
        names = [e(_name(s, p)) for p in live if p.attendance == status and not p.unclear]
        if names:
            lines.append(f"{label}: " + ", ".join(names))
    marks = [p for p in live if p.score is not None and not p.unclear]
    for p in marks:
        out_of = f"/{p.out_of:g}" if p.out_of else " out of ?"
        lines.append(f"📝 {e(_name(s, p))}: {p.score:g}{out_of}" + (f" ({e(p.test)})" if p.test
                     else ""))  # fmt: skip
    for p in live:
        if p.paid and not p.unclear:
            lines.append(f"💰 {e(_name(s, p))} paid ₹{p.paid:,}")
    nexts: dict[str, list[str]] = {}
    for p in live:
        if not p.unclear and (w := _when(p.next_date, p.next_time)):
            nexts.setdefault(w, []).append(e(_name(s, p)))
    for w, names in nexts.items():
        lines.append(f"⏭ Next class {w}: " + ", ".join(names))
    already = _already(s, draft)
    if already:
        lines.append(f"\n⚠️ Already has a class saved on {held:%-d %b}: " + ", ".join(already)
                     + ". Saving adds another class.")  # fmt: skip
    for p in live:
        if p.unclear and p.choices:
            lines.append(f"\n❓ Which “{e(p.said)}” do you mean?")
        elif p.unclear:
            lines.append(f"\n❓ “{e(p.said)}” isn't one of your students. /add them, then tap "
                         "🔄 Check names; or tap Skip.")  # fmt: skip
        elif p.needs_out_of:
            lines.append(f"\n❓ {e(_name(s, p))} got {p.score:g} out of what? Tap ✏️ Fix and "
                         "tell me.")  # fmt: skip
    if not any(
        p.attendance != "not_said" or p.score is not None or p.next_date or p.paid for p in live
    ):
        lines.append(
            "\nI didn't hear any attendance, marks, payments or next class. Tap ✏️ Fix to tell me."
        )
    if draft.transcript:
        lines.append(f"\n<blockquote expandable>🎙 {e(draft.transcript)}</blockquote>")
    return "\n".join(lines)


def _already(s: Session, draft: Draft) -> list[str]:
    ids = [uuid.UUID(p.student_id) for p in draft.live if p.student_id
           and p.attendance != "not_said"]  # fmt: skip
    if not ids:
        return []
    rows = s.execute(
        select(Student.name).join(Attendance, Attendance.student_id == Student.id)
        .join(Lesson, Lesson.id == Attendance.lesson_id)
        .where(Lesson.held_on == date.fromisoformat(draft.held_on), Student.id.in_(ids))
    ).scalars()  # fmt: skip
    return sorted(set(rows))


def buttons(s: Session, note_id: uuid.UUID, draft: Draft) -> list[list[tuple[str, str]]]:
    k = note_id.hex
    rows: list[list[tuple[str, str]]] = []
    for i, p in enumerate(draft.people):
        if p.skipped or not p.unclear:
            continue
        for j, sid in enumerate(p.choices[:4]):
            st = students.get(s, sid)
            label = st.name + (f" ({st.grade})" if st and st.grade else "") if st else "?"
            rows.append([(label, f"vn:{k}:p{i}.{j}")])
        rows.append([(f"Skip “{p.said[:20]}”", f"vn:{k}:k{i}")])
    if any(p.unclear and not p.choices for p in draft.live):
        rows.append([("🔄 Check names", f"vn:{k}:re")])
    first = [("✅ Save", f"vn:{k}:save")] if draft.ready else []
    rows.append([*first, ("✏️ Fix", f"vn:{k}:fix"), ("🗑 Discard", f"vn:{k}:drop")])
    return rows


# ----- saving -------------------------------------------------------------------------------
def save(s: Session, note: VoiceNote, draft: Draft) -> dict[str, int]:
    """Writes the class, attendance (with each student's fee then), marks and next classes."""
    held = date.fromisoformat(draft.held_on)
    tz = ZoneInfo(get_settings().timezone)
    live = [p for p in draft.live if p.student_id]
    counts = {"present": 0, "absent": 0, "marks": 0, "next": 0, "paid": 0}
    if any(p.attendance in ("present", "absent") for p in live):
        lesson = Lesson(held_on=held, note_id=note.id)
        s.add(lesson)
        s.flush()
        for p in live:
            if p.attendance not in ("present", "absent"):
                continue
            st = students.get(s, p.student_id)
            fee = st.fee_per_class if p.attendance == "present" else 0
            s.add(Attendance(lesson_id=lesson.id, student_id=st.id, status=p.attendance, fee=fee))
            counts[p.attendance] += 1
    for p in live:
        sid = uuid.UUID(p.student_id)
        if p.score is not None and p.out_of:
            s.add(Mark(student_id=sid, taken_on=held, score=p.score, out_of=p.out_of,
                       label=p.test, note_id=note.id, cancelled=False))  # fmt: skip
            counts["marks"] += 1
        if p.paid:
            from app import fees

            fees.record(s, sid, p.paid, held, note.id)
            counts["paid"] += p.paid
        if p.next_date:
            day = _date(p.next_date, held + timedelta(days=1))
            try:
                at = time.fromisoformat(p.next_time) if p.next_time else time(0, 0)
            except ValueError:
                at = time(0, 0)
            when = datetime.combine(day, at, tz).astimezone(UTC)  # stored in UTC, shown in IST
            s.add(NextClass(student_id=sid, at=when, note_id=note.id))
            counts["next"] += 1
    return counts
