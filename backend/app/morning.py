"""The 8 am message: today's classes and fees due. Each day is claimed in the database before
anything is sent, so two servers (e.g. during a deploy) can never send it twice."""

import logging
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import Engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import fees, students
from app.config import get_settings
from app.db import session
from app.models import BotState, NextClass

log = logging.getLogger("tracker")
SHOWN = 8


def todays_classes(s: Session, today: date) -> list[tuple[str, datetime]]:
    """(name, time) for students whose latest next class falls today, earliest first."""
    tz = ZoneInfo(get_settings().timezone)
    latest: dict = {}
    for nc in s.scalars(select(NextClass).order_by(NextClass.created_at)):
        latest[nc.student_id] = nc.at
    out = []
    for st in students.active(s):
        at = latest.get(st.id)
        if at is None:
            continue
        at = (at if at.tzinfo else at.replace(tzinfo=UTC)).astimezone(tz)
        if at.date() == today:
            out.append((st.name, at))
    return sorted(out, key=lambda x: (x[1], x[0]))


def compose(s: Session, today: date) -> str | None:
    from app.bot import e, rupees

    if not students.count(s):
        return None
    lines = [f"☀️ <b>Good morning!</b> {today:%A %-d %B}"]
    classes = todays_classes(s, today)
    if classes:
        lines.append("\n📚 <b>Today's classes</b>")
        for name, at in classes:
            when = "" if (at.hour, at.minute) == (0, 0) else f"{at:%-I:%M %p}: "
            lines.append(f"{when}{e(name)}")
    else:
        lines.append("\n📚 No classes noted for today.")
    owed = fees.dues(s)
    if owed:
        total = sum(d.amount for d in owed)
        lines.append(f"\n💰 <b>{rupees(total)} due</b> from {len(owed)} "
                     f"student{'s' if len(owed) != 1 else ''}")  # fmt: skip
        for d in owed[:SHOWN]:
            lines.append(f"{e(d.student.name)}: {rupees(d.amount)}")
        if len(owed) > SHOWN:
            lines.append(f"…and {len(owed) - SHOWN} more: /fees")
    lines.append("\n🎙 After each class, send me a voice note.")
    return "\n".join(lines)


def claim(engine: Engine | None, today: date) -> bool:
    """True for the one caller that gets to send today's message."""
    try:
        with session(engine) as s:
            s.add(BotState(chat_id=f"morning:{today.isoformat()}", step="sent", data={}))
        return True
    except IntegrityError:
        return False


def due_now(now: datetime) -> bool:
    """Between the set time and noon (so a restart after 8 still sends it)."""
    h, m = (int(x) for x in get_settings().morning_at.split(":"))
    return (now.hour, now.minute) >= (h, m) and now.hour < 12


def run(tg, engine: Engine | None = None, now: datetime | None = None) -> bool:
    now = now or datetime.now(ZoneInfo(get_settings().timezone))
    if not due_now(now) or not claim(engine, now.date()):
        return False
    with session(engine) as s:
        text = compose(s, now.date())
    if text:
        for chat in sorted(get_settings().morning_to):
            try:
                tg.send(chat, text)
            except Exception:
                log.exception("morning message to %s failed", chat)
    return True
