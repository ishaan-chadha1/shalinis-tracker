"""Students: add, find by name, and the summary card (attendance, marks, fees, next class)."""

import difflib
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import pii
from app.config import get_settings
from app.models import Attendance, Lesson, Mark, NextClass, Payment, Student


def add(
    s: Session,
    *,
    name: str,
    grade: str | None,
    parent_name: str | None,
    phone: str | None,
    mode: str,
    batch: str | None,
    fee_per_class: int,
    opening_due: int = 0,
) -> Student:
    st = Student(
        name=name.strip(),
        grade=grade,
        parent_name=parent_name,
        mode=mode,
        batch=batch,
        fee_per_class=fee_per_class,
        opening_due=opening_due,
    )
    if phone:
        st.phone_enc, st.phone_hash, st.phone_last4 = pii.protect(phone)
    s.add(st)
    s.flush()
    return st


def active(s: Session) -> list[Student]:
    return list(s.scalars(select(Student).where(Student.active).order_by(Student.name)))


def find(s: Session, query: str) -> list[Student]:
    """Students whose name matches; an exact or unique match first. Never guesses beyond that."""
    q = query.strip().lower()
    everyone = active(s)
    exact = [x for x in everyone if x.name.lower() == q]
    if exact:
        return exact
    part = [x for x in everyone if q in x.name.lower() or x.name.lower().split()[0] == q]
    if part:
        return part
    names = {x.name.lower(): x for x in everyone}
    return [names[n] for n in difflib.get_close_matches(q, list(names), n=3, cutoff=0.75)]


def phone(st: Student) -> str | None:
    return pii.decrypt(st.phone_enc) if st.phone_enc else None


def _live(rows: list, *, cancellable: bool = False) -> list:
    """Rows that no later row replaces (and that aren't cancellations)."""
    replaced = {r.replaces_id for r in rows if r.replaces_id}
    return [r for r in rows if r.id not in replaced and not (cancellable and r.cancelled)]


@dataclass
class Card:
    student: Student
    present: int = 0
    absent: int = 0
    month_present: int = 0
    month_absent: int = 0
    charged: int = 0
    paid: int = 0
    marks: list[Mark] = field(default_factory=list)
    next_class: datetime | None = None
    last_present: date | None = None
    last_absent: date | None = None

    @property
    def due(self) -> int:
        return self.student.opening_due + self.charged - self.paid

    @property
    def due_classes(self) -> int | None:
        """How many classes the due amount is for, only when that's a whole number of classes
        (not with old dues or a part payment)."""
        fee = self.student.fee_per_class
        if self.student.opening_due or not fee or self.due <= 0 or self.due % fee:
            return None
        return self.due // fee


def card(s: Session, st: Student, today: date | None = None) -> Card:
    today = today or datetime.now(ZoneInfo(get_settings().timezone)).date()
    c = Card(st)
    att = list(
        s.execute(
            select(Attendance, Lesson.held_on)
            .join(Lesson, Lesson.id == Attendance.lesson_id)
            .where(Attendance.student_id == st.id)
            .order_by(Attendance.created_at)
        )
    )
    rows = _live([a for a, _ in att])
    held = {a.id: d for a, d in att}
    for a in rows:
        key = "last_present" if a.status == "present" else "last_absent"
        setattr(c, key, max(getattr(c, key) or held[a.id], held[a.id]))
        this_month = (held[a.id].year, held[a.id].month) == (today.year, today.month)
        if a.status == "present":
            c.present += 1
            c.month_present += this_month
            c.charged += a.fee
        else:
            c.absent += 1
            c.month_absent += this_month
    pays = _live(
        list(s.scalars(select(Payment).where(Payment.student_id == st.id))), cancellable=True
    )
    c.paid = sum(p.amount for p in pays)
    marks = _live(list(s.scalars(select(Mark).where(Mark.student_id == st.id))), cancellable=True)
    c.marks = sorted(marks, key=lambda m: (m.taken_on, m.created_at), reverse=True)[:3]
    c.next_class = s.scalar(
        select(NextClass.at)
        .where(NextClass.student_id == st.id)
        .order_by(NextClass.created_at.desc())
        .limit(1)
    )
    return c


def count(s: Session) -> int:
    return s.scalar(select(func.count()).select_from(Student).where(Student.active)) or 0


def get(s: Session, sid: str | uuid.UUID) -> Student | None:
    try:
        return s.get(Student, uuid.UUID(str(sid)))
    except ValueError:
        return None
