import pytest
from sqlalchemy import select

from app import notes, students
from app.db import session
from app.models import Attendance, Mark, NextClass, VoiceNote
from tests.conftest import say, tap
from tests.conftest import today as ist_today

TODAY = ist_today().isoformat()


def voice(bot, user=111, file_id="f1"):
    bot.handle(
        {
            "message": {
                "from": {"id": user},
                "chat": {"id": user, "type": "private"},
                "voice": {"file_id": file_id, "mime_type": "audio/ogg"},
            }
        }
    )


@pytest.fixture
def ai(monkeypatch):
    """Canned Gemini answers, in order; records what was sent."""
    answers, calls = [], []

    def fake(parts):
        calls.append(parts)
        return answers.pop(0)

    monkeypatch.setattr(notes, "understand", fake)
    return answers, calls


@pytest.fixture
def roster(engine):
    with session(engine) as s:
        for name, fee, batch in [
            ("Riya Sharma", 500, "MWF 5pm"),
            ("Aarav Mehta", 600, "MWF 5pm"),
            ("Kabir Rao", 400, None),
        ]:
            students.add(
                s,
                name=name,
                grade="9",
                parent_name=None,
                phone=None,
                mode="batch" if batch else "one_to_one",
                batch=batch,
                fee_per_class=fee,
            )


def person(name, attendance="present", **kw):
    return {"name": name, "attendance": attendance, **kw}


def answer(*people, transcript="Aaj Riya aur Aarav aaye"):
    return {"transcript": transcript, "class_date": TODAY, "students": list(people)}


def note_key(engine):
    with session(engine) as s:
        return s.scalars(select(VoiceNote).order_by(VoiceNote.created_at.desc())).first().id.hex


def labels(buttons):
    return [t for row in buttons for t, _ in row]


def test_voice_note_to_saved_class(bot, engine, ai, roster):
    answers, calls = ai
    answers.append(
        answer(
            person(
                "Riya Sharma",
                score=18,
                out_of=25,
                test_name="ch 4 test",
                next_class_date="2030-01-02",
                next_class_time="17:00",
            ),
            person("Aarav Mehta"),
            person("Kabir Rao", "absent"),
        )
    )
    bot.tg.audio["f1"] = b"OGG"
    voice(bot)
    assert calls[0][1]["inlineData"]["mimeType"] == "audio/ogg"
    assert "Riya Sharma" in calls[0][0]["text"]  # her students are in the prompt
    text, buttons = bot.tg.sent[-1][1], bot.tg.sent[-1][2]
    assert "✅ Present: Riya Sharma, Aarav Mehta" in text and "❌ Absent: Kabir Rao" in text
    assert "📝 Riya Sharma: 18/25 (ch 4 test)" in text
    assert "⏭ Next class Wed 2 Jan, 5:00 PM: Riya Sharma" in text
    assert "Aaj Riya aur Aarav aaye" in text
    assert labels(buttons) == ["✅ Save", "✏️ Fix", "🗑 Discard"]
    tap(bot, f"vn:{note_key(engine)}:save")
    assert bot.tg.last == "✅ Saved: 2 present, 1 absent, 1 mark, next class for 1."
    with session(engine) as s:
        fees = sorted((a.status, a.fee) for a in s.scalars(select(Attendance)))
        assert fees == [("absent", 0), ("present", 500), ("present", 600)]
        assert s.scalar(select(Mark.score)) == 18
        assert s.scalar(select(NextClass.at)) is not None
    tap(bot, f"vn:{note_key(engine)}:save")
    assert bot.tg.last == "That note was already saved."
    say(bot, "/s Riya")
    assert (
        "₹500 due" in bot.tg.last and "18/25" in bot.tg.last and "Wed 2 Jan, 5:00 PM" in bot.tg.last
    )


def test_two_students_with_one_name_are_asked_about(bot, engine, ai, roster):
    with session(engine) as s:
        students.add(
            s,
            name="Riya Kapoor",
            grade="10",
            parent_name=None,
            phone=None,
            mode="one_to_one",
            batch=None,
            fee_per_class=700,
        )
    ai[0].append(answer(person("Riya")))
    say(bot, "Riya came for class today")
    text, buttons = bot.tg.sent[-1][1], bot.tg.sent[-1][2]
    assert "Which “Riya” do you mean?" in text
    assert "✅ Save" not in labels(buttons)
    assert {"Riya Sharma (9)", "Riya Kapoor (10)"} <= set(labels(buttons))
    pick = next(d for row in buttons for t, d in row if t == "Riya Kapoor (10)")
    tap(bot, pick)
    assert "✅ Present: Riya Kapoor" in bot.tg.last and "✅ Save" in labels(bot.tg.sent[-1][2])
    tap(bot, f"vn:{note_key(engine)}:save")
    with session(engine) as s:
        assert s.scalar(select(Attendance.fee)) == 700


def test_unknown_name_skip_or_add_then_check(bot, engine, ai, roster):
    ai[0].append(answer(person("Riya Sharma"), person("Kavya")))
    say(bot, "Riya and Kavya came today")
    assert "“Kavya” isn't one of your students" in bot.tg.last
    key = note_key(engine)
    with session(engine) as s:
        students.add(
            s,
            name="Kavya Iyer",
            grade="8",
            parent_name=None,
            phone=None,
            mode="one_to_one",
            batch=None,
            fee_per_class=450,
        )
    tap(bot, f"vn:{key}:re")
    assert "✅ Present: Riya Sharma, Kavya Iyer" in bot.tg.last
    tap(bot, f"vn:{key}:save")
    assert bot.tg.last.startswith("✅ Saved: 2 present")


def test_skip_a_name(bot, engine, ai, roster):
    ai[0].append(answer(person("Riya Sharma"), person("Zoya")))
    say(bot, "Riya and Zoya came today")
    key = note_key(engine)
    i = 1
    tap(bot, f"vn:{key}:k{i}")
    assert "Zoya" not in bot.tg.last.split("<blockquote")[0]
    tap(bot, f"vn:{key}:save")
    assert bot.tg.last.startswith("✅ Saved: 1 present")


def test_fix_by_typing(bot, engine, ai, roster):
    answers, calls = ai
    answers.append(answer(person("Riya Sharma"), person("Kabir Rao", "absent")))
    answers.append(answer(person("Riya Sharma"), person("Kabir Rao", "present"), transcript=""))
    say(bot, "Riya came, Kabir absent today")
    key = note_key(engine)
    tap(bot, f"vn:{key}:fix")
    assert "What should I change?" in bot.tg.last
    say(bot, "Kabir was present")
    assert "Kabir Rao" in calls[1][1]["text"] and calls[1][2]["text"].endswith("Kabir was present")
    assert "✅ Present: Riya Sharma, Kabir Rao" in bot.tg.last and bot.tg.last.startswith("Updated")
    assert "Riya came, Kabir absent today" in bot.tg.last  # the original words are kept
    with session(engine) as s:
        fixes = s.scalar(select(VoiceNote.understood))["fixes"]
        assert fixes[0]["said"] == "Kabir was present" and fixes[0]["before"]["people"]
    tap(bot, f"vn:{key}:save")
    assert bot.tg.last.startswith("✅ Saved: 2 present, 0 absent")


def test_mark_without_out_of_must_be_fixed(bot, engine, ai, roster):
    ai[0].append(answer(person("Riya Sharma", "not_said", score=18)))
    say(bot, "Riya scored 18 in the test")
    assert "got 18 out of what?" in bot.tg.last
    assert "✅ Save" not in labels(bot.tg.sent[-1][2])


def test_discard(bot, engine, ai, roster):
    ai[0].append(answer(person("Riya Sharma")))
    say(bot, "Riya came for class today")
    tap(bot, f"vn:{note_key(engine)}:drop")
    assert bot.tg.last == "🗑 Discarded. Nothing was saved."
    with session(engine) as s:
        assert s.scalar(select(Attendance)) is None


def test_same_student_twice_is_merged(bot, engine, ai, roster):
    ai[0].append(answer(person("Riya Sharma"), person("Riya", "not_said", score=9, out_of=10)))
    say(bot, "Riya came, and Riya got 9 out of 10")
    assert "✅ Present: Riya Sharma" in bot.tg.last and "📝 Riya Sharma: 9/10" in bot.tg.last


def test_short_text_is_a_lookup_not_a_note(bot, engine, ai, roster):
    say(bot, "Kabir")
    assert "<b>Kabir Rao</b>" in bot.tg.last and not ai[1]


def test_ai_failure_is_reported(bot, engine, monkeypatch, roster):
    def boom(parts):
        raise RuntimeError("down")

    monkeypatch.setattr(notes, "understand", boom)
    say(bot, "Riya came for class today")
    assert "couldn't read that one" in bot.tg.last
    with session(engine) as s:
        assert s.scalar(select(VoiceNote.status)) == "failed"
