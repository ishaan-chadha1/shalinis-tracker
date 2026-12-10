"""What the tracker stores. One tutor; her students; each class she holds, who came, test marks,
fees per class, payments, and the next class. History is added to, never rewritten: a class,
an attendance mark, a test mark or a payment is a row; a mistake is fixed by a newer row."""

import uuid
from datetime import UTC, date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    LargeBinary,
    Numeric,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import TypeDecorator

from app.db import Base

MODES = ("batch", "one_to_one")
ATTENDANCE = ("present", "absent")


class UTCDateTime(TypeDecorator):
    """A moment in time: stored as UTC, always read back with its zone (whatever the database
    or the server's own timezone). A time without a zone is refused."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("a time must carry its timezone")
        return value.astimezone(UTC)

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _now() -> datetime:
    return datetime.now(UTC)


def _id() -> Mapped[uuid.UUID]:
    return mapped_column(Uuid, primary_key=True, default=uuid.uuid4)


def _at() -> Mapped[datetime]:
    return mapped_column(UTCDateTime(), default=_now, nullable=False)


class Student(Base):
    """A student. Editable (a new phone, a new fee): the fee in force for a class is saved on
    the attendance row, so changing it never changes what earlier classes cost."""

    __tablename__ = "student"
    __table_args__ = (
        CheckConstraint("mode IN ('batch', 'one_to_one')", name="student_mode"),
        CheckConstraint("fee_per_class >= 0", name="student_fee"),
        CheckConstraint("opening_due >= 0", name="student_opening_due"),
    )

    id: Mapped[uuid.UUID] = _id()
    name: Mapped[str] = mapped_column(String(120))
    grade: Mapped[str | None] = mapped_column(String(40))  # "9", "10 ICSE", "XII"
    parent_name: Mapped[str | None] = mapped_column(String(120))
    # The parent's phone is encrypted; the hash finds it without decrypting; last 4 to tell apart.
    phone_enc: Mapped[bytes | None] = mapped_column(LargeBinary)
    phone_hash: Mapped[str | None] = mapped_column(String(64), index=True)
    phone_last4: Mapped[str | None] = mapped_column(String(4))
    mode: Mapped[str] = mapped_column(String(20), default="one_to_one")
    batch: Mapped[str | None] = mapped_column(String(80))  # e.g. "Mon-Wed-Fri 5pm"
    fee_per_class: Mapped[int] = mapped_column(Integer, default=0)  # ₹
    # ₹ already owed when the student was added (classes from before the tracker)
    opening_due: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = _at()


class Lesson(Base):
    """A class Shalini held on a day, from a voice note (or the dashboard)."""

    __tablename__ = "lesson"

    id: Mapped[uuid.UUID] = _id()
    held_on: Mapped[date] = mapped_column(Date, index=True)
    note_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("voice_note.id"))
    created_at: Mapped[datetime] = _at()


class Attendance(Base):
    """Who was there. The fee per class in force then is kept with it (D: fees per class)."""

    __tablename__ = "attendance"
    __table_args__ = (CheckConstraint("status IN ('present', 'absent')", name="attendance_status"),)

    id: Mapped[uuid.UUID] = _id()
    lesson_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("lesson.id"), index=True)
    student_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("student.id"), index=True)
    status: Mapped[str] = mapped_column(String(10))
    fee: Mapped[int] = mapped_column(Integer, default=0)  # ₹ charged for this class
    replaces_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("attendance.id"))
    created_at: Mapped[datetime] = _at()


class Mark(Base):
    """A test or exam mark."""

    __tablename__ = "mark"
    __table_args__ = (
        CheckConstraint("out_of > 0 AND score >= 0 AND score <= out_of", name="mark_range"),
    )

    id: Mapped[uuid.UUID] = _id()
    student_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("student.id"), index=True)
    taken_on: Mapped[date] = mapped_column(Date)
    score: Mapped[float] = mapped_column(Numeric(6, 2))
    out_of: Mapped[float] = mapped_column(Numeric(6, 2))
    label: Mapped[str | None] = mapped_column(String(120))  # "chapter 4 test"
    note_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("voice_note.id"))
    replaces_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mark.id"))
    cancelled: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = _at()


class Payment(Base):
    """Fees received."""

    __tablename__ = "payment"
    __table_args__ = (CheckConstraint("amount > 0", name="payment_amount"),)

    id: Mapped[uuid.UUID] = _id()
    student_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("student.id"), index=True)
    amount: Mapped[int] = mapped_column(Integer)  # ₹
    paid_on: Mapped[date] = mapped_column(Date)
    note: Mapped[str | None] = mapped_column(String(200))
    replaces_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("payment.id"))
    cancelled: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = _at()


class NextClass(Base):
    """When a student's next class is; the latest row wins."""

    __tablename__ = "next_class"

    id: Mapped[uuid.UUID] = _id()
    student_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("student.id"), index=True)
    at: Mapped[datetime] = mapped_column(UTCDateTime())
    note_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("voice_note.id"))
    created_at: Mapped[datetime] = _at()


class VoiceNote(Base):
    """A voice note and what was understood from it (step 2)."""

    __tablename__ = "voice_note"

    id: Mapped[uuid.UUID] = _id()
    telegram_file_id: Mapped[str] = mapped_column(String(200))
    transcript: Mapped[str | None] = mapped_column(Text)
    understood: Mapped[dict | None] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(20), default="received")
    created_at: Mapped[datetime] = _at()


class BotState(Base):
    """Where the conversation is (e.g. halfway through /add), per chat."""

    __tablename__ = "bot_state"

    chat_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    step: Mapped[str] = mapped_column(String(40), default="idle")
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = _at()


class DashboardLogin(Base):
    """A dashboard sign-in: username and a scrypt password hash. Changing the password signs
    every device out (tokens carry a fingerprint of the hash)."""

    __tablename__ = "dashboard_login"

    username: Mapped[str] = mapped_column(String(60), primary_key=True)
    password_hash: Mapped[str] = mapped_column(String(300))
    created_at: Mapped[datetime] = _at()
