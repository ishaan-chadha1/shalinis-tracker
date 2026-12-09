"""The Telegram bot. Only the tutor's Telegram account(s) may use it; replies in English.

Step 1: /add (a student, question by question), /students, /s <name> (a student's card).
Voice notes arrive here too; reading them is step 2."""

import html
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import Engine

from app import pii, students
from app.config import get_settings
from app.db import session
from app.models import BotState, Student, VoiceNote

HELP = (
    "<b>Shalini's Tracker</b>\n\n"
    "🎙 After a class, send a voice note: who came, who was absent, any test marks, "
    "and when the next class is.\n\n"
    "/add: add a student\n"
    "/students: everyone\n"
    "/s name: one student (e.g. <code>/s Riya</code>)\n"
    "/cancel: stop what you're doing"
)

# /add asks these in order. (key, question, may skip)
ADD_STEPS = [
    ("name", "Student's full name?", False),
    ("grade", "Which class (and board)? e.g. <i>9 CBSE</i>", True),
    ("parent_name", "Parent's name?", True),
    ("phone", "Parent's phone number?", True),
    ("mode", "Batch or one-to-one?", False),
    ("batch", "Which batch? e.g. <i>Mon-Wed-Fri 5pm</i>", True),
    ("fee", "Fee per class, in ₹? e.g. <i>500</i>", False),
]
SKIP = [[("Skip", "add:skip")]]
MODE = [[("👥 Batch", "add:mode:batch"), ("👤 One-to-one", "add:mode:one_to_one")]]


def e(x: object) -> str:
    return html.escape(str(x))


def rupees(n: int) -> str:
    return f"₹{n:,}"


class Bot:
    def __init__(self, tg, engine: Engine | None = None):
        self.tg = tg
        self.engine = engine

    # ----- entry ------------------------------------------------------------------------
    def handle(self, update: dict) -> None:
        if cb := update.get("callback_query"):
            user, chat = cb["from"], cb["message"]["chat"]
            if not self._allowed(user, chat):
                return
            self._tap(str(chat["id"]), cb["data"], cb["id"])
            return
        msg = update.get("message")
        if not msg:
            return
        user, chat = msg.get("from", {}), msg["chat"]
        if not self._allowed(user, chat):
            return
        chat_id = str(chat["id"])
        if voice := (msg.get("voice") or msg.get("audio")):
            self._voice(chat_id, voice["file_id"])
        elif text := (msg.get("text") or "").strip():
            self._text(chat_id, text)

    def _allowed(self, user: dict, chat: dict) -> bool:
        if chat.get("type") != "private":
            return False
        if str(user.get("id")) in get_settings().tutors:
            return True
        self.tg.send(
            chat["id"],
            f"This is a private bot.\n(Your Telegram ID is <code>{e(user.get('id'))}</code>.)",
        )
        return False

    # ----- state ------------------------------------------------------------------------
    def _state(self, s, chat_id: str) -> BotState:
        st = s.get(BotState, chat_id)
        if st is None:
            st = BotState(chat_id=chat_id, step="idle", data={})
            s.add(st)
        return st

    def _set(self, s, chat_id: str, step: str, data: dict) -> None:
        st = self._state(s, chat_id)
        st.step, st.data, st.updated_at = step, dict(data), datetime.now(UTC)

    # ----- text -------------------------------------------------------------------------
    def _text(self, chat_id: str, text: str) -> None:
        cmd, _, arg = text.partition(" ")
        cmd = cmd.lower().split("@")[0]
        if cmd in ("/start", "/help"):
            self._clear(chat_id)
            self.tg.send(chat_id, HELP)
        elif cmd == "/cancel":
            self._clear(chat_id)
            self.tg.send(chat_id, "Stopped. Nothing was saved.")
        elif cmd == "/add":
            self._add_start(chat_id)
        elif cmd == "/students":
            self._clear(chat_id)
            self._list(chat_id)
        elif cmd == "/s":
            self._clear(chat_id)
            self._lookup(chat_id, arg)
        elif cmd.startswith("/"):
            self.tg.send(chat_id, "I don't know that one.\n\n" + HELP)
        else:
            with session(self.engine) as s:
                step = self._state(s, chat_id).step
            if step.startswith("add:"):
                self._add_answer(chat_id, text)
            else:
                self._lookup(chat_id, text, quiet=True)

    def _clear(self, chat_id: str) -> None:
        with session(self.engine) as s:
            self._set(s, chat_id, "idle", {})

    # ----- /add -------------------------------------------------------------------------
    def _add_start(self, chat_id: str) -> None:
        with session(self.engine) as s:
            self._set(s, chat_id, "add:name", {})
        self.tg.send(chat_id, "Adding a student. (/cancel to stop)\n\n" + ADD_STEPS[0][1])

    def _ask(self, chat_id: str, key: str) -> None:
        q = next(x for x in ADD_STEPS if x[0] == key)
        buttons = MODE if key == "mode" else (SKIP if q[2] else None)
        self.tg.send(chat_id, q[1], buttons)

    def _next_key(self, key: str, data: dict) -> str | None:
        keys = [k for k, _, _ in ADD_STEPS]
        i = keys.index(key) + 1
        while i < len(keys):
            if keys[i] == "batch" and data.get("mode") != "batch":
                i += 1
                continue
            return keys[i]
        return None

    def _add_answer(self, chat_id: str, text: str | None) -> None:
        """text None = Skip."""
        with session(self.engine) as s:
            st = self._state(s, chat_id)
            key, data = st.step.removeprefix("add:"), dict(st.data)
            if key == "confirm":
                self.tg.send(chat_id, "Tap ✅ Save or ✖ Cancel above.")
                return
            error = None
            if text is None:
                data[key] = None
            elif key == "name" and len(text) < 2:
                error = "Please type the student's name."
            elif key == "phone":
                try:
                    data[key] = pii.normalise(text)
                except pii.BadPhone:
                    error = "That doesn't look like a phone number. Try again, or tap Skip."
            elif key == "mode":
                error = "Tap 👥 Batch or 👤 One-to-one."
            elif key == "fee":
                digits = text.replace("₹", "").replace(",", "").replace("rs", "").strip()
                if not digits.isdigit():
                    error = "Just the number of rupees, e.g. 500."
                else:
                    data[key] = int(digits)
            else:
                data[key] = text.strip()[:120]
            if error:
                self.tg.send(chat_id, error, MODE if key == "mode" else None)
                return
            nxt = self._next_key(key, data)
            self._set(s, chat_id, f"add:{nxt or 'confirm'}", data)
        if nxt:
            self._ask(chat_id, nxt)
        else:
            self._add_confirm(chat_id, data)

    def _add_confirm(self, chat_id: str, d: dict) -> None:
        mode = "Batch" if d.get("mode") == "batch" else "One-to-one"
        lines = [
            f"<b>{e(d['name'])}</b>",
            f"Class: {e(d.get('grade') or '—')}",
            f"Parent: {e(d.get('parent_name') or '—')}",
            f"Phone: {e(d.get('phone') or '—')}",
            f"{mode}" + (f": {e(d['batch'])}" if d.get("batch") else ""),
            f"Fee: {rupees(d['fee'])} per class",
        ]
        self.tg.send(
            chat_id,
            "Save this student?\n\n" + "\n".join(lines),
            [[("✅ Save", "add:save"), ("✖ Cancel", "add:cancel")]],
        )

    def _add_save(self, chat_id: str) -> None:
        with session(self.engine) as s:
            st = self._state(s, chat_id)
            if st.step != "add:confirm":
                self.tg.send(chat_id, "That was already handled.")
                return
            d = dict(st.data)
            twin = [x for x in students.active(s) if x.name.lower() == d["name"].lower()]
            new = students.add(
                s,
                name=d["name"],
                grade=d.get("grade"),
                parent_name=d.get("parent_name"),
                phone=d.get("phone"),
                mode=d["mode"],
                batch=d.get("batch"),
                fee_per_class=d["fee"],
            )
            self._set(s, chat_id, "idle", {})
            n = students.count(s)
            sid = new.id
        note = (
            (
                f"\n\n⚠️ You now have {len(twin) + 1} students called {e(d['name'])}. "
                "Add a surname to tell them apart."
            )
            if twin
            else ""
        )
        self.tg.send(
            chat_id,
            f"✅ Saved <b>{e(d['name'])}</b>. You have {n} student{'s' if n != 1 else ''}.{note}",
            [[("👀 See card", f"s:{sid}"), ("➕ Add another", "add:new")]],
        )

    # ----- buttons ----------------------------------------------------------------------
    def _tap(self, chat_id: str, data: str, callback_id: str) -> None:
        self.tg.answer(callback_id)
        if data == "add:skip":
            with session(self.engine) as s:
                key = self._state(s, chat_id).step.removeprefix("add:")
            if any(k == key and skip for k, _, skip in ADD_STEPS):
                self._add_answer(chat_id, None)
        elif data.startswith("add:mode:"):
            with session(self.engine) as s:
                st = self._state(s, chat_id)
                if st.step != "add:mode":
                    return
                d = {**st.data, "mode": data.removeprefix("add:mode:")}
                nxt = self._next_key("mode", d)
                self._set(s, chat_id, f"add:{nxt}", d)
            self._ask(chat_id, nxt)
        elif data == "add:save":
            self._add_save(chat_id)
        elif data == "add:cancel":
            self._clear(chat_id)
            self.tg.send(chat_id, "Cancelled. Nothing was saved.")
        elif data == "add:new":
            self._add_start(chat_id)
        elif data.startswith("s:"):
            self._show(chat_id, data.removeprefix("s:"))

    # ----- looking up -------------------------------------------------------------------
    def _list(self, chat_id: str) -> None:
        with session(self.engine) as s:
            everyone = [(x.id, x.name, x.grade) for x in students.active(s)]
        if not everyone:
            self.tg.send(chat_id, "No students yet. /add to add one.")
            return
        rows = [[(f"{n}" + (f" ({g})" if g else ""), f"s:{i}")] for i, n, g in everyone[:60]]
        self.tg.send(chat_id, f"<b>{len(everyone)} students</b>", rows)

    def _lookup(self, chat_id: str, query: str, *, quiet: bool = False) -> None:
        if not query.strip():
            self.tg.send(chat_id, "Whose card? e.g. <code>/s Riya</code>")
            return
        with session(self.engine) as s:
            found = [(x.id, x.name, x.grade) for x in students.find(s, query)]
        if len(found) == 1:
            self._show(chat_id, str(found[0][0]))
        elif found:
            self.tg.send(
                chat_id,
                "Which one?",
                [[(n + (f" ({g})" if g else ""), f"s:{i}")] for i, n, g in found],
            )
        elif quiet:
            self.tg.send(
                chat_id,
                "I didn't catch that. Send a voice note after a class, or "
                "/help to see what I can do.",
            )
        else:
            self.tg.send(chat_id, f"No student called “{e(query)}”. /students to see everyone.")

    def _show(self, chat_id: str, sid: str) -> None:
        with session(self.engine) as s:
            st = students.get(s, sid)
            if st is None:
                self.tg.send(chat_id, "I couldn't find that student.")
                return
            self.tg.send(chat_id, self.card_text(s, st))

    def card_text(self, s, st: Student) -> str:
        c = students.card(s, st)
        tz = ZoneInfo(get_settings().timezone)
        lines = [f"<b>{e(st.name)}</b>" + (f" · {e(st.grade)}" if st.grade else "")]
        who = [x for x in (st.parent_name, students.phone(st)) if x]
        if who:
            lines.append("Parent: " + e(" · ".join(who)))
        lines.append(("👥 " + e(st.batch or "Batch")) if st.mode == "batch" else "👤 One-to-one")
        lines.append("")
        lines.append(
            f"<b>Attendance</b> this month: {c.month_present} present, "
            f"{c.month_absent} absent (all time {c.present}/{c.present + c.absent})"
        )
        if c.marks:
            lines.append(
                "<b>Marks</b>: "
                + "; ".join(
                    f"{m.score:g}/{m.out_of:g}"
                    + (f" {e(m.label)}" if m.label else "")
                    + f" ({m.taken_on:%d %b})"
                    for m in c.marks
                )
            )
        status = (
            f"{rupees(c.due)} due"
            if c.due > 0
            else f"{rupees(-c.due)} paid ahead"
            if c.due < 0
            else "all paid"
        )
        lines.append(f"<b>Fees</b>: {rupees(st.fee_per_class)} per class · {status}")
        if c.next_class:
            lines.append(f"<b>Next class</b>: {c.next_class.astimezone(tz):%a %d %b, %-I:%M %p}")
        return "\n".join(lines)

    # ----- voice ------------------------------------------------------------------------
    def _voice(self, chat_id: str, file_id: str) -> None:
        with session(self.engine) as s:
            s.add(VoiceNote(telegram_file_id=file_id, status="received"))
        self.tg.send(
            chat_id,
            "🎙 Got your voice note and saved it. Reading voice notes is coming "
            "in the next update; I'll go back and read this one then.",
        )
