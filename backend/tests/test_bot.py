from datetime import date

from app import students
from app.db import session
from app.models import Attendance, Lesson, Payment
from tests.conftest import say, tap


def add_riya(bot):
    say(bot, "/add")
    say(bot, "Riya Sharma")
    say(bot, "9 CBSE")
    say(bot, "Meena Sharma")
    say(bot, "98765 43210")
    tap(bot, "add:mode:batch")
    say(bot, "Mon-Wed-Fri 5pm")
    say(bot, "₹500")


def test_strangers_are_turned_away(bot):
    say(bot, "/start", user=999)
    assert "private bot" in bot.tg.last and "999" in bot.tg.last


def test_add_a_student(bot, engine):
    add_riya(bot)
    assert "Save this student?" in bot.tg.last and "+919876543210" in bot.tg.last
    tap(bot, "add:save")
    assert "Saved <b>Riya Sharma</b>" in bot.tg.last and "1 student." in bot.tg.last
    with session(engine) as s:
        (st,) = students.active(s)
        assert st.fee_per_class == 500 and st.mode == "batch" and st.batch == "Mon-Wed-Fri 5pm"
        assert st.phone_last4 == "3210" and b"9876543210" not in st.phone_enc
        assert students.phone(st) == "+919876543210"
    tap(bot, "add:save")  # a second tap saves nothing
    with session(engine) as s:
        assert students.count(s) == 1


def test_skip_and_one_to_one_skips_batch(bot, engine):
    say(bot, "/add")
    say(bot, "Aarav")
    tap(bot, "add:skip")
    tap(bot, "add:skip")
    tap(bot, "add:skip")
    tap(bot, "add:mode:one_to_one")
    assert "Fee per class" in bot.tg.last
    say(bot, "lots")
    assert "number of rupees" in bot.tg.last
    say(bot, "700")
    tap(bot, "add:save")
    with session(engine) as s:
        (st,) = students.active(s)
        assert st.phone_enc is None and st.grade is None and st.mode == "one_to_one"


def test_bad_phone_is_asked_again(bot):
    say(bot, "/add")
    say(bot, "Kabir")
    say(bot, "8")
    say(bot, "Mr Rao")
    say(bot, "12")
    assert "doesn't look like a phone" in bot.tg.last


def test_cancel(bot, engine):
    add_riya(bot)
    tap(bot, "add:cancel")
    with session(engine) as s:
        assert students.count(s) == 0


def test_card_counts_present_classes_and_payments(bot, engine):
    add_riya(bot)
    tap(bot, "add:save")
    with session(engine) as s:
        (st,) = students.active(s)
        for d, status in [
            (date(2026, 12, 1), "present"),
            (date(2026, 12, 3), "absent"),
            (date(2026, 12, 5), "present"),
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
        s.add(Payment(student_id=st.id, amount=300, paid_on=date(2026, 12, 6), cancelled=False))
    say(bot, "/s riya")
    card = bot.tg.last
    assert "<b>Riya Sharma</b> · 9 CBSE" in card
    assert "2 present, 1 absent" in card or "all time 2/3" in card
    assert "₹700 due" in card


def test_lookup_by_first_name_and_unknown(bot):
    add_riya(bot)
    tap(bot, "add:save")
    say(bot, "Riya")  # plain text looks a student up
    assert "<b>Riya Sharma</b>" in bot.tg.last
    say(bot, "/s Zed")
    assert "No student called" in bot.tg.last


def test_settings_ignore_pasted_newlines(monkeypatch):
    from app.config import Settings

    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@h:5432/postgres\n")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:abc\n")
    monkeypatch.setenv("TUTOR_TELEGRAM_ID", " 1, 2\n")
    s = Settings()
    assert s.database_url.endswith("/postgres")
    assert s.telegram_bot_token.get_secret_value() == "123:abc"
    assert s.tutors == {"1", "2"}
