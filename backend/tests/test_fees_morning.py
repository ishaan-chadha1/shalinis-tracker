from datetime import date, datetime, timedelta
from urllib.parse import unquote
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select

from app import morning, notes, students
from app.db import session
from app.models import Attendance, Lesson, NextClass, Payment
from tests.conftest import say, tap
from tests.conftest import today as ist_today

IST = ZoneInfo("Asia/Kolkata")


@pytest.fixture
def riya(engine):
    with session(engine) as s:
        st = students.add(
            s,
            name="Riya Sharma",
            grade="9",
            parent_name="Meena",
            phone="9876543210",
            mode="one_to_one",
            batch=None,
            fee_per_class=500,
        )
        for d, status in [
            (date(2026, 12, 1), "present"),
            (date(2026, 12, 3), "absent"),
            (date(2026, 12, 5), "present"),
            (date(2026, 12, 7), "present"),
        ]:
            les = Lesson(held_on=d)
            s.add(les)
            s.flush()
            s.add(
                Attendance(
                    lesson_id=les.id,
                    student_id=st.id,
                    status=status,
                    fee=500 if status == "present" else 0,
                )
            )
        return st.id


def buttons(bot):
    return [b for row in bot.tg.sent[-1][2] or [] for b in row]


def test_paid_command_confirm_once(bot, engine, riya):
    say(bot, "/paid riya 1000")
    assert "Record <b>₹1,000</b> from Riya Sharma" in bot.tg.last
    tap(bot, f"ps:{riya.hex}")
    assert bot.tg.last == "✅ ₹1,000 from Riya Sharma recorded: ₹500 still due."
    tap(bot, f"ps:{riya.hex}")  # a second tap saves nothing
    assert bot.tg.last == "That was already handled."
    with session(engine) as s:
        assert [p.amount for p in s.scalars(select(Payment))] == [1000]


def test_paid_asks_amount_and_card_button(bot, engine, riya):
    say(bot, "/s Riya")
    assert ("💰 Record payment", f"pr:{riya.hex}") in buttons(bot)
    tap(bot, f"pr:{riya.hex}")
    assert "How much did Riya Sharma pay" in bot.tg.last
    say(bot, "lots")
    assert "number of rupees" in bot.tg.last
    say(bot, "Rs 2,000")
    tap(bot, f"ps:{riya.hex}")
    assert "₹500 paid ahead" in bot.tg.last


def test_cancel_payment(bot, engine, riya):
    say(bot, "/paid Riya 700")
    tap(bot, "pay:cancel")
    tap(bot, f"ps:{riya.hex}")
    with session(engine) as s:
        assert s.scalar(select(Payment)) is None


def test_fees_list(bot, engine, riya):
    say(bot, "/fees")
    assert "₹1,500 due</b> from 1 student" in bot.tg.last
    assert "Riya Sharma: ₹1,500 (3 classes)" in bot.tg.last


def test_whatsapp_drafts_on_the_card(bot, engine, riya):
    with session(engine) as s:
        s.add(NextClass(student_id=riya, at=datetime(2030, 1, 2, 11, 30, tzinfo=ZoneInfo("UTC"))))
    say(bot, "/s Riya")
    links = {label: unquote(url) for label, url in buttons(bot) if url.startswith("https://")}
    assert set(links) == {"💬 Fees reminder", "💬 Absent", "💬 Next class"}
    assert all(u.startswith("https://wa.me/919876543210?text=") for u in links.values())
    assert (
        "Namaste Meena, this is Shalini Ma'am. A gentle reminder that ₹1,500 is due for 3 "
        "classes of Riya's maths tuition." in links["💬 Fees reminder"]
    )
    assert "didn't come to maths class on Thursday, 3 December" in links["💬 Absent"]
    assert "next maths class is on Wednesday, 2 January at 5:00 PM" in links["💬 Next class"]


def test_no_phone_no_drafts(bot, engine):
    with session(engine) as s:
        students.add(
            s,
            name="Kabir",
            grade=None,
            parent_name=None,
            phone=None,
            mode="one_to_one",
            batch=None,
            fee_per_class=400,
        )
    say(bot, "/s Kabir")
    assert [label for label, _ in buttons(bot)] == ["💰 Record payment"]


def test_payment_in_a_voice_note(bot, engine, riya, monkeypatch):
    monkeypatch.setattr(
        notes,
        "understand",
        lambda parts: {
            "transcript": "Riya ki fees mil gayi 1500",
            "class_date": ist_today().isoformat(),
            "students": [{"name": "Riya Sharma", "attendance": "not_said", "paid_amount": 1500}],
        },
    )
    say(bot, "Riya ki fees mil gayi 1500")
    assert "💰 Riya Sharma paid ₹1,500" in bot.tg.last
    save = next(d for t, d in buttons(bot) if t == "✅ Save")
    tap(bot, save)
    assert bot.tg.last == "✅ Saved: ₹1,500 received."
    with session(engine) as s:
        assert students.card(s, students.get(s, riya)).due == 0
        assert s.scalar(select(Lesson).where(Lesson.held_on == ist_today())) is None


def test_morning_message_once_a_day(bot, engine, riya):
    today = date(2026, 12, 9)
    with session(engine) as s:
        s.add(NextClass(student_id=riya, at=datetime(2026, 12, 9, 17, 0, tzinfo=IST)))
    at = datetime(2026, 12, 9, 8, 0, tzinfo=IST)
    assert not morning.run(bot.tg, engine, at - timedelta(minutes=1))  # too early
    assert morning.run(bot.tg, engine, at)
    text = bot.tg.last
    assert "Good morning!</b> Wednesday 9 December" in text
    assert "5:00 PM: Riya Sharma" in text and "₹1,500 due</b> from 1 student" in text
    sent = len(bot.tg.sent)
    assert not morning.run(bot.tg, engine, at + timedelta(minutes=1))  # already sent today
    assert len(bot.tg.sent) == sent
    assert morning.run(bot.tg, engine, at + timedelta(days=1))  # next day: again
    assert "No classes noted for today." in bot.tg.last
    _ = today


def test_morning_after_noon_is_skipped(bot, engine, riya):
    assert not morning.run(bot.tg, engine, datetime(2026, 12, 9, 12, 5, tzinfo=IST))
