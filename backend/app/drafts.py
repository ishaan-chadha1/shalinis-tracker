"""WhatsApp drafts to a parent. They open WhatsApp with the text filled in; Shalini edits and
sends them herself. Nothing is ever sent automatically."""

from datetime import UTC, datetime
from urllib.parse import quote
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import students
from app.config import get_settings
from app.models import Attendance, Lesson, Student

SIGN = "Shalini Ma'am"


def _hello(st: Student) -> str:
    return f"Namaste{' ' + st.parent_name if st.parent_name else ''}, this is {SIGN}."


def _first(st: Student) -> str:
    return st.name.split()[0]


def _last_absent(s: Session, st: Student):
    return s.scalar(
        select(Lesson.held_on).join(Attendance, Attendance.lesson_id == Lesson.id)
        .where(Attendance.student_id == st.id, Attendance.status == "absent")
        .order_by(Lesson.held_on.desc()).limit(1)
    )  # fmt: skip


def texts(s: Session, st: Student) -> list[tuple[str, str]]:
    """(button label, message) for each draft that has something to say."""
    c = students.card(s, st)
    first, out = _first(st), []
    if c.due > 0:
        n = round(c.due / st.fee_per_class) if st.fee_per_class else None
        classes = f" for {n} class{'es' if n != 1 else ''}" if n else ""
        out.append(("💬 Fees reminder", f"{_hello(st)} A gentle reminder that ₹{c.due:,} is "
                    f"due{classes} of {first}'s maths tuition. Thank you!"))  # fmt: skip
    if day := _last_absent(s, st):
        out.append(("💬 Absent", f"{_hello(st)} {first} didn't come to maths class on "
                    f"{day:%A, %-d %B}. I hope all is well."))  # fmt: skip
    if c.marks:
        m = c.marks[0]
        test = f" in the {m.label}" if m.label else " in the test"
        out.append(("💬 Marks", f"{_hello(st)} {first} scored {float(m.score):g} out of "
                    f"{float(m.out_of):g}{test} on {m.taken_on:%-d %B}."))  # fmt: skip
    if c.next_class:
        tz = ZoneInfo(get_settings().timezone)
        at = c.next_class if c.next_class.tzinfo else c.next_class.replace(tzinfo=UTC)
        at = at.astimezone(tz)
        if at > datetime.now(tz):
            when = f"{at:%A, %-d %B}" + ("" if (at.hour, at.minute) == (0, 0)
                                          else f" at {at:%-I:%M %p}")  # fmt: skip
            out.append(("💬 Next class", f"{_hello(st)} {first}'s next maths class is on "
                        f"{when}."))  # fmt: skip
    return out


def link(phone: str, text: str) -> str:
    return f"https://wa.me/{phone.lstrip('+')}?text={quote(text)}"
