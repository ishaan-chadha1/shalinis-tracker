"""Payments and what each student owes (present classes x their fee then, plus
old dues, minus payments)."""

import uuid
from dataclasses import dataclass
from datetime import date

from sqlalchemy.orm import Session

from app import students
from app.models import Payment, Student


def record(s: Session, student_id: uuid.UUID, amount: int, paid_on: date,
           note_id: uuid.UUID | None = None, note: str | None = None) -> Payment:  # fmt: skip
    """Adds a payment. Everything is set before it's written: payments are never updated."""
    p = Payment(student_id=student_id, amount=amount, paid_on=paid_on, cancelled=False,
                note=f"voice:{note_id}" if note_id else note)  # fmt: skip
    s.add(p)
    s.flush()
    return p


@dataclass
class Due:
    student: Student
    amount: int  # ₹
    classes: int | None  # when the amount is exactly that many classes


def dues(s: Session) -> list[Due]:
    """Students who owe something, most first."""
    cards = [students.card(s, st) for st in students.active(s)]
    out = [Due(c.student, c.due, c.due_classes) for c in cards if c.due > 0]
    return sorted(out, key=lambda d: -d.amount)


def parse_amount(text: str) -> int | None:
    t = text.lower().replace("₹", "").replace(",", "").replace("rs.", "").replace("rs", "")
    t = t.replace("/-", "").strip()
    return int(t) if t.isdigit() and 0 < int(t) < 10_000_000 else None
