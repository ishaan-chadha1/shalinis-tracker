"""The dashboard's JSON API (/api/v1). Every route but /login needs `Authorization: Bearer`.

Corrections follow the history rule: a wrong attendance mark, payment or test mark is never
edited or deleted; a new row replaces it (and, to remove it, cancels it)."""

import uuid
from collections.abc import Iterator
from datetime import UTC, date, datetime, time, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import auth, drafts, fees, morning, pii, students
from app.config import get_settings
from app.db import session
from app.models import Attendance, Lesson, Mark, NextClass, Payment, Student

router = APIRouter(prefix="/api/v1")


def _tz() -> ZoneInfo:
    return ZoneInfo(get_settings().timezone)


def _today() -> date:
    return datetime.now(_tz()).date()


def db() -> Iterator[Session]:
    """One transaction per request. The commit runs after the response is sent, so every route
    that changes something calls _write() first: a refused change is then an error the
    dashboard sees, never a silent "saved"."""
    with session() as s:
        yield s


def _write(s: Session) -> None:
    s.flush()


def signed_in(authorization: str = Header(default=""), s: Session = Depends(db)) -> str:
    user = auth.user_for(s, authorization.removeprefix("Bearer ").strip())
    if user is None:
        raise HTTPException(401, "Please sign in again.")
    return user


def _local(at: datetime | None) -> str | None:
    if at is None:
        return None
    return (at if at.tzinfo else at.replace(tzinfo=UTC)).astimezone(_tz()).isoformat()


def _student(s: Session, sid: str) -> Student:
    st = students.get(s, sid)
    if st is None:
        raise HTTPException(404, "No such student.")
    return st


def _live(rows: list, *, cancellable: bool = False) -> list:
    return students._live(rows, cancellable=cancellable)


# ----- sign in ------------------------------------------------------------------------------
class LoginIn(BaseModel):
    username: str
    password: str


@router.post("/login")
def login(body: LoginIn, s: Session = Depends(db)) -> dict:
    try:
        token = auth.sign_in(s, body.username, body.password)
    except auth.TooMany:
        raise HTTPException(429, "Too many wrong tries. Wait 15 minutes.") from None
    if token is None:
        raise HTTPException(401, "Wrong username or password.")
    return {"token": token}


@router.get("/me")
def me(user: str = Depends(signed_in)) -> dict:
    return {"username": user}


# ----- students -----------------------------------------------------------------------------
class StudentIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    fee_per_class: int = Field(ge=0, le=100_000)
    opening_due: int = Field(default=0, ge=0, le=10_000_000)
    grade: str | None = Field(default=None, max_length=40)
    parent_name: str | None = Field(default=None, max_length=120)
    phone: str | None = None
    mode: Literal["batch", "one_to_one"] = "one_to_one"
    batch: str | None = Field(default=None, max_length=80)

    @field_validator("name", "grade", "parent_name", "phone", "batch", mode="before")
    @classmethod
    def _blank(cls, v):
        return (v.strip() or None) if isinstance(v, str) else v


class StudentPatch(StudentIn):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    fee_per_class: int | None = Field(default=None, ge=0, le=100_000)
    opening_due: int | None = Field(default=None, ge=0, le=10_000_000)
    mode: Literal["batch", "one_to_one"] | None = None
    active: bool | None = None


def _phone(raw: str | None) -> tuple[bytes | None, str | None, str | None]:
    if not raw:
        return None, None, None
    try:
        return pii.protect(raw)
    except pii.BadPhone:
        raise HTTPException(422, "That phone number doesn't look right.") from None


def _row(s: Session, st: Student) -> dict:
    c = students.card(s, st)
    return {
        "id": str(st.id), "name": st.name, "grade": st.grade, "parent_name": st.parent_name,
        "has_phone": st.phone_enc is not None, "phone_last4": st.phone_last4,
        "mode": st.mode, "batch": st.batch, "fee_per_class": st.fee_per_class,
        "opening_due": st.opening_due,
        "active": st.active, "due": c.due, "present": c.present, "absent": c.absent,
        "month_present": c.month_present, "month_absent": c.month_absent,
        "last_class": c.last_present.isoformat() if c.last_present else None,
        "next_class": _local(c.next_class),
    }  # fmt: skip


@router.get("/students")
def list_students(archived: bool = False, s: Session = Depends(db),
                  _: str = Depends(signed_in)) -> list[dict]:  # fmt: skip
    q = select(Student).where(Student.active.is_(not archived)).order_by(Student.name)
    return [_row(s, st) for st in s.scalars(q)]


@router.post("/students", status_code=201)
def add_student(body: StudentIn, s: Session = Depends(db), _: str = Depends(signed_in)) -> dict:
    twins = [x.name for x in students.active(s) if x.name.lower() == body.name.lower()]
    _phone(body.phone)  # check it before saving anything
    st = students.add(s, name=body.name, grade=body.grade, parent_name=body.parent_name,
                      phone=body.phone, mode=body.mode,
                      batch=body.batch if body.mode == "batch" else None,
                      fee_per_class=body.fee_per_class, opening_due=body.opening_due)  # fmt: skip
    warning = (f"You now have {len(twins) + 1} students called {body.name}. Add a surname to "
               "tell them apart.") if twins else None  # fmt: skip
    _write(s)
    return {"id": str(st.id), "warning": warning}


@router.patch("/students/{sid}")
def edit_student(sid: str, body: StudentPatch, s: Session = Depends(db),
                 _: str = Depends(signed_in)) -> dict:  # fmt: skip
    st = _student(s, sid)
    sent = body.model_fields_set
    for f in (
        "name",
        "grade",
        "parent_name",
        "mode",
        "batch",
        "fee_per_class",
        "opening_due",
        "active",
    ):
        if f in sent and not (f in ("name", "mode", "fee_per_class", "opening_due", "active")
                              and getattr(body, f) is None):  # fmt: skip
            setattr(st, f, getattr(body, f))
    if "phone" in sent:
        st.phone_enc, st.phone_hash, st.phone_last4 = _phone(body.phone)
    if st.mode != "batch":
        st.batch = None
    _write(s)
    return _row(s, st)


@router.get("/students/{sid}")
def student(sid: str, s: Session = Depends(db), _: str = Depends(signed_in)) -> dict:
    st = _student(s, sid)
    att = list(s.execute(
        select(Attendance, Lesson.held_on).join(Lesson, Lesson.id == Attendance.lesson_id)
        .where(Attendance.student_id == st.id).order_by(Attendance.created_at)
    ))  # fmt: skip
    held = {a.id: d for a, d in att}
    classes = sorted(
        ({"id": str(a.id), "date": held[a.id].isoformat(), "status": a.status, "fee": a.fee}
         for a in _live([a for a, _ in att])),
        key=lambda x: x["date"], reverse=True,
    )  # fmt: skip
    marks = _live(list(s.scalars(select(Mark).where(Mark.student_id == st.id))), cancellable=True)
    pays = _live(list(s.scalars(select(Payment).where(Payment.student_id == st.id))),
                 cancellable=True)  # fmt: skip
    phone = students.phone(st)
    return {
        **_row(s, st), "phone": phone,
        "classes": classes,
        "marks": [{"id": str(m.id), "date": m.taken_on.isoformat(), "score": float(m.score),
                   "out_of": float(m.out_of), "label": m.label}
                  for m in sorted(marks, key=lambda m: m.taken_on, reverse=True)],
        "payments": [{"id": str(p.id), "date": p.paid_on.isoformat(), "amount": p.amount,
                      "note": None if (p.note or "").startswith("voice:") else p.note,
                      "by_voice": (p.note or "").startswith("voice:")}
                     for p in sorted(pays, key=lambda p: (p.paid_on, p.created_at),
                                     reverse=True)],
        "charged": sum(c["fee"] for c in classes if c["status"] == "present"),
        "paid": sum(p.amount for p in pays),
        "drafts": [{"label": label.removeprefix("💬 "), "url": drafts.link(phone, text),
                    "text": text} for label, text in drafts.texts(s, st)] if phone else [],
    }  # fmt: skip


# ----- payments, marks, next class ----------------------------------------------------------
class PaymentIn(BaseModel):
    amount: int = Field(gt=0, le=10_000_000)
    paid_on: date | None = None
    note: str | None = Field(default=None, max_length=200)


@router.post("/students/{sid}/payments", status_code=201)
def add_payment(sid: str, body: PaymentIn, s: Session = Depends(db),
                _: str = Depends(signed_in)) -> dict:  # fmt: skip
    st = _student(s, sid)
    p = fees.record(
        s, st.id, body.amount, body.paid_on or _today(), note=(body.note or "").strip() or None
    )
    _write(s)
    return {"id": str(p.id)}


def _cancel(s: Session, model, rid: str, extra) -> None:
    try:
        row = s.get(model, uuid.UUID(rid))
    except ValueError:
        row = None
    if row is None or row.cancelled:
        raise HTTPException(404, "Not found.")
    if s.scalar(select(model.id).where(model.replaces_id == row.id)):
        raise HTTPException(409, "That was already changed.")
    s.add(model(student_id=row.student_id, replaces_id=row.id, cancelled=True, **extra(row)))


@router.post("/payments/{pid}/cancel")
def cancel_payment(pid: str, s: Session = Depends(db), _: str = Depends(signed_in)) -> dict:
    _cancel(s, Payment, pid, extra=lambda r: {"amount": r.amount, "paid_on": r.paid_on})
    _write(s)
    return {"ok": True}


class MarkIn(BaseModel):
    score: float = Field(ge=0)
    out_of: float = Field(gt=0)
    label: str | None = Field(default=None, max_length=120)
    taken_on: date | None = None


@router.post("/students/{sid}/marks", status_code=201)
def add_mark(sid: str, body: MarkIn, s: Session = Depends(db), _: str = Depends(signed_in)):
    st = _student(s, sid)
    if body.score > body.out_of:
        raise HTTPException(422, "The score can't be more than the total.")
    m = Mark(
        student_id=st.id,
        taken_on=body.taken_on or _today(),
        score=body.score,
        out_of=body.out_of,
        label=(body.label or "").strip() or None,
        cancelled=False,
    )
    s.add(m)
    s.flush()
    _write(s)
    return {"id": str(m.id)}


@router.post("/marks/{mid}/cancel")
def cancel_mark(mid: str, s: Session = Depends(db), _: str = Depends(signed_in)) -> dict:
    _cancel(
        s,
        Mark,
        mid,
        extra=lambda r: {
            "taken_on": r.taken_on,
            "score": r.score,
            "out_of": r.out_of,
            "label": r.label,
        },
    )
    _write(s)
    return {"ok": True}


class NextIn(BaseModel):
    date: date
    time: str | None = None  # "17:00"


@router.post("/students/{sid}/next")
def set_next(sid: str, body: NextIn, s: Session = Depends(db), _: str = Depends(signed_in)):
    st = _student(s, sid)
    try:
        t = time.fromisoformat(body.time) if body.time else time(0, 0)
    except ValueError:
        raise HTTPException(422, "Use a time like 17:00.") from None
    s.add(NextClass(student_id=st.id, at=datetime.combine(body.date, t, _tz())))
    _write(s)
    return {"ok": True}


# ----- classes and attendance ---------------------------------------------------------------
class ClassIn(BaseModel):
    held_on: date
    attendance: dict[str, Literal["present", "absent"]]


@router.post("/classes", status_code=201)
def add_class(body: ClassIn, s: Session = Depends(db), _: str = Depends(signed_in)) -> dict:
    if not body.attendance:
        raise HTTPException(422, "Mark at least one student.")
    if body.held_on > _today():
        raise HTTPException(422, "That date is in the future.")
    marked = [(_student(s, sid), status) for sid, status in body.attendance.items()]
    lesson = Lesson(held_on=body.held_on)
    s.add(lesson)
    s.flush()
    for st, status in marked:
        s.add(Attendance(lesson_id=lesson.id, student_id=st.id, status=status,
                         fee=st.fee_per_class if status == "present" else 0))  # fmt: skip
    _write(s)
    return {"id": str(lesson.id)}


class AttendanceIn(BaseModel):
    status: Literal["present", "absent"]


@router.post("/attendance/{aid}")
def change_attendance(aid: str, body: AttendanceIn, s: Session = Depends(db),
                      _: str = Depends(signed_in)) -> dict:  # fmt: skip
    try:
        row = s.get(Attendance, uuid.UUID(aid))
    except ValueError:
        row = None
    if row is None:
        raise HTTPException(404, "Not found.")
    if s.scalar(select(Attendance.id).where(Attendance.replaces_id == row.id)):
        raise HTTPException(409, "That was already changed. Reload the page.")
    if row.status == body.status:
        return {"id": str(row.id)}
    st = s.get(Student, row.student_id)
    new = Attendance(lesson_id=row.lesson_id, student_id=row.student_id, status=body.status,
                     fee=st.fee_per_class if body.status == "present" else 0,
                     replaces_id=row.id)  # fmt: skip
    s.add(new)
    s.flush()
    _write(s)
    return {"id": str(new.id)}


@router.get("/attendance")
def attendance_month(month: str | None = None, s: Session = Depends(db),
                     _: str = Depends(signed_in)) -> dict:  # fmt: skip
    today = _today()
    try:
        y, m = (int(x) for x in (month or f"{today:%Y-%m}").split("-"))
        first = date(y, m, 1)
    except ValueError:
        raise HTTPException(422, "Month must look like 2026-12.") from None
    nxt = date(y + (m == 12), m % 12 + 1, 1)
    rows = list(s.execute(
        select(Attendance, Lesson.held_on).join(Lesson, Lesson.id == Attendance.lesson_id)
        .where(Lesson.held_on >= first, Lesson.held_on < nxt).order_by(Attendance.created_at)
    ))  # fmt: skip
    held = {a.id: d for a, d in rows}
    # rows replaced by a later correction (which may itself fall in the month) are dropped
    replaced = set(s.scalars(select(Attendance.replaces_id).where(
        Attendance.replaces_id.in_([a.id for a, _ in rows]))))  # fmt: skip
    grid: dict[str, dict[str, str]] = {}
    days: set[str] = set()
    for a, _ in rows:
        if a.id in replaced:
            continue
        d = held[a.id].isoformat()
        days.add(d)
        grid.setdefault(str(a.student_id), {})[d] = a.status
    ids = {uuid.UUID(k) for k in grid}
    everyone = [st for st in s.scalars(select(Student).order_by(Student.name))
                if st.active or st.id in ids]  # fmt: skip
    return {
        "month": f"{y:04d}-{m:02d}",
        "prev": f"{(first - timedelta(days=1)):%Y-%m}",
        "next": f"{nxt:%Y-%m}" if nxt <= today else None,
        "days": sorted(days),
        "students": [{"id": str(st.id), "name": st.name, "days": grid.get(str(st.id), {}),
                      "present": sum(v == "present" for v in grid.get(str(st.id), {}).values()),
                      "absent": sum(v == "absent" for v in grid.get(str(st.id), {}).values())}
                     for st in everyone],
    }  # fmt: skip


# ----- overview and fees --------------------------------------------------------------------
def _recent_classes(s: Session, limit: int = 8) -> list[dict]:
    lessons = list(
        s.scalars(
            select(Lesson).order_by(Lesson.held_on.desc(), Lesson.created_at.desc()).limit(limit)
        )
    )
    if not lessons:
        return []
    rows = list(
        s.scalars(
            select(Attendance)
            .where(Attendance.lesson_id.in_([x.id for x in lessons]))
            .order_by(Attendance.created_at)
        )
    )
    names = {st.id: st.name for st in s.scalars(select(Student))}
    out = []
    for les in lessons:
        live = _live([a for a in rows if a.lesson_id == les.id])
        out.append({
            "id": str(les.id), "date": les.held_on.isoformat(), "by_voice": les.note_id is not None,
            "present": sorted(names[a.student_id] for a in live if a.status == "present"),
            "absent": sorted(names[a.student_id] for a in live if a.status == "absent"),
        })  # fmt: skip
    return out


@router.get("/overview")
def overview(s: Session = Depends(db), _: str = Depends(signed_in)) -> dict:
    today = _today()
    owed = fees.dues(s)
    first = today.replace(day=1)
    month_rows = _live(list(s.scalars(
        select(Attendance).join(Lesson, Lesson.id == Attendance.lesson_id)
        .where(Lesson.held_on >= first))))  # fmt: skip
    pays = _live(list(s.scalars(select(Payment))), cancellable=True)
    return {
        "today": today.isoformat(),
        "students": students.count(s),
        "classes_today": [{"name": n, "at": at.isoformat()}
                          for n, at in morning.todays_classes(s, today)],
        "due_total": sum(d.amount for d in owed),
        "dues": [{"id": str(d.student.id), "name": d.student.name, "amount": d.amount,
                  "classes": d.classes} for d in owed],
        "month": {
            "classes": len({a.lesson_id for a in month_rows}),
            "present": sum(a.status == "present" for a in month_rows),
            "absent": sum(a.status == "absent" for a in month_rows),
            "charged": sum(a.fee for a in month_rows if a.status == "present"),
            "collected": sum(p.amount for p in pays if p.paid_on >= first),
        },
        "recent": _recent_classes(s),
    }  # fmt: skip


@router.get("/fees")
def fees_page(s: Session = Depends(db), _: str = Depends(signed_in)) -> dict:
    owed = fees.dues(s)
    pays = _live(list(s.scalars(select(Payment))), cancellable=True)
    names = {st.id: st.name for st in s.scalars(select(Student))}
    recent = sorted(pays, key=lambda p: (p.paid_on, p.created_at), reverse=True)[:30]
    return {
        "due_total": sum(d.amount for d in owed),
        "dues": [{"id": str(d.student.id), "name": d.student.name, "amount": d.amount,
                  "classes": d.classes, "fee_per_class": d.student.fee_per_class}
                 for d in owed],
        "payments": [{"id": str(p.id), "student_id": str(p.student_id),
                      "name": names.get(p.student_id, "?"), "amount": p.amount,
                      "date": p.paid_on.isoformat()} for p in recent],
    }  # fmt: skip
