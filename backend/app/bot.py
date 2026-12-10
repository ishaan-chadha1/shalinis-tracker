"""The Telegram bot. Only the tutor's Telegram account(s) may use it; replies in English.

/add (a student, question by question), /students, /s <name> (a student's card), and class
notes: a voice note (or a typed one) → a draft of attendance, marks and next class → ✅ Save
or ✏️ Fix (typed or spoken)."""

import html
import logging
import uuid
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import Engine

from app import drafts, fees, notes, pii, students
from app.config import get_settings
from app.db import session
from app.models import BotState, Student, VoiceNote

log = logging.getLogger("tracker")

HELP = (
    "<b>Shalini's Tracker</b>\n\n"
    "🎙 After a class, send a voice note (Hindi or English): who came, who was absent, any "
    "test marks, and when the next class is. I'll show you what I understood to ✅ Save or "
    "✏️ Fix. You can also type it.\n\n"
    "/add: add a student\n"
    "/students: everyone\n"
    "/s name: one student, with WhatsApp drafts for the parent (e.g. <code>/s Riya</code>)\n"
    "/paid name amount: record fees (e.g. <code>/paid Riya 2000</code>)\n"
    "/fees: who owes what\n"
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
            self._tap(str(chat["id"]), cb["data"], cb["id"], cb["message"].get("message_id"))
            return
        msg = update.get("message")
        if not msg:
            return
        user, chat = msg.get("from", {}), msg["chat"]
        if not self._allowed(user, chat):
            return
        chat_id = str(chat["id"])
        if voice := (msg.get("voice") or msg.get("audio")):
            self._voice(chat_id, voice["file_id"], voice.get("mime_type") or "audio/ogg")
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
        elif cmd == "/paid":
            self._clear(chat_id)
            self._paid_command(chat_id, arg)
        elif cmd == "/fees":
            self._clear(chat_id)
            self._fees(chat_id)
        elif cmd.startswith("/"):
            self.tg.send(chat_id, "I don't know that one.\n\n" + HELP)
        else:
            with session(self.engine) as s:
                step = self._state(s, chat_id).step
                named = students.find(s, text) if len(text.split()) <= 3 else []
            if step.startswith("add:"):
                self._add_answer(chat_id, text)
            elif step.startswith("fix:"):
                self._fix(chat_id, step.removeprefix("fix:"), typed=text)
            elif step.startswith("payamt:"):
                self._pay_amount(chat_id, step.removeprefix("payamt:"), text)
            elif named or len(text.split()) < 3:
                self._lookup(chat_id, text, quiet=True)
            else:
                self._note(chat_id, typed=text)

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
    def _tap(self, chat_id: str, data: str, callback_id: str, message_id: int | None = None):
        self.tg.answer(callback_id)
        if data.startswith("vn:"):
            self._note_tap(chat_id, data, message_id)
        elif data.startswith(("pr:", "pp:", "ps:")) or data == "pay:cancel":
            self._pay_tap(chat_id, data, message_id)
        elif data == "add:skip":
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
            text, buttons = self.card_text(s, st), self.card_buttons(s, st)
        self.tg.send(chat_id, text, buttons)

    def card_buttons(self, s, st: Student) -> list[list[tuple[str, str]]]:
        rows: list[list[tuple[str, str]]] = []
        phone = students.phone(st)
        if phone:
            msgs = [(label, drafts.link(phone, text)) for label, text in drafts.texts(s, st)]
            rows += [msgs[i : i + 2] for i in range(0, len(msgs), 2)]
        rows.append([("💰 Record payment", f"pr:{st.id.hex}")])
        return rows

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
                    f"{float(m.score):g}/{float(m.out_of):g}"
                    + (f" {e(m.label)}" if m.label else "")
                    + f" ({m.taken_on:%-d %b})"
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
        if st.opening_due:
            lines.append(f"(includes {rupees(st.opening_due)} from before the tracker)")
        if c.next_class:
            at = c.next_class
            if at.tzinfo is None:  # some databases hand back UTC without the zone
                at = at.replace(tzinfo=UTC)
            at = at.astimezone(tz)
            when = f"{at:%a %-d %b}"
            if (at.hour, at.minute) != (0, 0):  # a time was given
                when += f", {at:%-I:%M %p}"
            lines.append(f"<b>Next class</b>: {when}")
        return "\n".join(lines)

    # ----- fees -----------------------------------------------------------------------
    def _fees(self, chat_id: str) -> None:
        with session(self.engine) as s:
            owed = fees.dues(s)
            if not owed:
                self.tg.send(chat_id, "💰 Nobody owes anything right now.")
                return
            total = sum(d.amount for d in owed)
            lines = [
                f"💰 <b>{rupees(total)} due</b> from {len(owed)} "
                f"student{'s' if len(owed) != 1 else ''}\n"
            ]
            for d in owed:
                n = f" ({d.classes} class{'es' if d.classes != 1 else ''})" if d.classes else ""
                lines.append(f"{e(d.student.name)}: {rupees(d.amount)}{n}")
            buttons = [[(d.student.name, f"s:{d.student.id}")] for d in owed[:20]]
        self.tg.send(chat_id, "\n".join(lines) + "\n\nTap a name for a WhatsApp reminder.", buttons)

    def _paid_command(self, chat_id: str, arg: str) -> None:
        words = arg.split()
        amount = fees.parse_amount(words[-1]) if words else None
        name = " ".join(words[:-1] if amount else words)
        if not name:
            self.tg.send(chat_id, "Who paid, and how much? e.g. <code>/paid Riya 2000</code>")
            return
        with session(self.engine) as s:
            found = [(x.id, x.name, x.grade) for x in students.find(s, name)]
        if not found:
            self.tg.send(chat_id, f"No student called “{e(name)}”. /students to see everyone.")
        elif len(found) > 1:
            amt = amount or 0
            self.tg.send(
                chat_id,
                "Which one?",
                [[(n + (f" ({g})" if g else ""), f"pp:{i.hex}:{amt}")] for i, n, g in found],
            )
        elif amount:
            self._pay_confirm(chat_id, found[0][0].hex, amount)
        else:
            self._pay_ask(chat_id, found[0][0].hex)

    def _pay_ask(self, chat_id: str, key: str) -> None:
        with session(self.engine) as s:
            st = students.get(s, uuid.UUID(hex=key))
            self._set(s, chat_id, f"payamt:{key}", {})
            name = st.name
        self.tg.send(chat_id, f"How much did {e(name)} pay, in ₹? (/cancel to stop)")

    def _pay_amount(self, chat_id: str, key: str, text: str) -> None:
        amount = fees.parse_amount(text)
        if amount is None:
            self.tg.send(chat_id, "Just the number of rupees, e.g. 2000.")
            return
        self._pay_confirm(chat_id, key, amount)

    def _pay_confirm(self, chat_id: str, key: str, amount: int) -> None:
        with session(self.engine) as s:
            st = students.get(s, uuid.UUID(hex=key))
            self._set(s, chat_id, f"pay:{key}", {"amount": amount})
            name = st.name
        self.tg.send(
            chat_id,
            f"Record <b>{rupees(amount)}</b> from {e(name)}, paid today?",
            [[("✅ Save", f"ps:{key}"), ("✖ Cancel", "pay:cancel")]],
        )

    def _pay_tap(self, chat_id: str, data: str, message_id: int | None) -> None:
        if data == "pay:cancel":
            self._clear(chat_id)
            self.tg.send(chat_id, "Cancelled. Nothing was saved.")
            return
        kind, key, *rest = data.split(":")
        if kind == "pr":
            self._pay_ask(chat_id, key)
            return
        if kind == "pp":
            amount = int(rest[0]) if rest and rest[0].isdigit() else 0
            if amount:
                self._pay_confirm(chat_id, key, amount)
            else:
                self._pay_ask(chat_id, key)
            return
        with session(self.engine) as s:  # ps: save, once
            state = self._state(s, chat_id)
            if state.step != f"pay:{key}":
                self.tg.send(chat_id, "That was already handled.")
                return
            amount = int(state.data["amount"])
            st = students.get(s, uuid.UUID(hex=key))
            fees.record(s, st.id, amount, notes._today())
            self._set(s, chat_id, "idle", {})
            due = students.card(s, st).due
            name = st.name
        left = (
            f"{rupees(due)} still due"
            if due > 0
            else f"{rupees(-due)} paid ahead"
            if due < 0
            else "all paid up"
        )
        if message_id:
            self.tg.edit(chat_id, message_id, f"Record {rupees(amount)} from {e(name)}")
        self.tg.send(chat_id, f"✅ {rupees(amount)} from {e(name)} recorded: {left}.")

    # ----- class notes ----------------------------------------------------------------
    def _voice(self, chat_id: str, file_id: str, mime: str) -> None:
        with session(self.engine) as s:
            step = self._state(s, chat_id).step
        if step.startswith("fix:"):
            self._fix(chat_id, step.removeprefix("fix:"), file_id=file_id, mime=mime)
        else:
            if step.startswith("add:"):
                self._clear(chat_id)
                self.tg.send(chat_id, "(I've stopped adding the student; /add to start again.)")
            self._note(chat_id, file_id=file_id, mime=mime)

    def _note(
        self,
        chat_id: str,
        *,
        file_id: str | None = None,
        mime: str = "audio/ogg",
        typed: str | None = None,
    ) -> None:
        self.tg.send(chat_id, "🎙 Listening…" if file_id else "✍️ Reading…")
        self.tg.typing(chat_id)
        with session(self.engine) as s:
            note = VoiceNote(
                telegram_file_id=file_id or "typed", status="received", transcript=typed
            )
            s.add(note)
            s.flush()
            note_id = note.id
        try:
            audio = self.tg.download(file_id) if file_id else None
            with session(self.engine) as s:
                draft = notes.from_note(s, audio=audio, mime=mime, typed=typed)
                note = s.get(VoiceNote, note_id)
                note.transcript, note.status = draft.transcript, "draft"
                note.understood = {**draft.to_json(), "fixes": []}
                text, buttons = notes.summary(s, draft), notes.buttons(s, note_id, draft)
        except Exception:
            log.exception("could not read note %s", note_id)
            with session(self.engine) as s:
                s.get(VoiceNote, note_id).status = "failed"
            self.tg.send(chat_id, "Sorry, I couldn't read that one. Please try again in a minute.")
            return
        self.tg.send(chat_id, text, buttons)

    def _load(self, s, key: str) -> tuple[VoiceNote | None, notes.Draft | None]:
        try:
            note = s.get(VoiceNote, uuid.UUID(hex=key))
        except ValueError:
            return None, None
        if note is None or note.status != "draft" or not note.understood:
            return note, None
        return note, notes.Draft.from_json(note.understood)

    def _keep(self, note: VoiceNote, draft: notes.Draft) -> None:
        note.understood = {**draft.to_json(), "fixes": (note.understood or {}).get("fixes", [])}

    def _note_tap(self, chat_id: str, data: str, message_id: int | None) -> None:
        _, key, action = data.split(":", 2)
        with session(self.engine) as s:
            note, draft = self._load(s, key)
            if draft is None:
                done = {"saved": "already saved", "discarded": "discarded"}
                state = done.get(note.status if note else "", "already handled")
                self.tg.send(chat_id, f"That note was {state}.")
                return
            if action == "save":
                if not draft.ready:
                    self.tg.send(chat_id, "There's still a question to answer first.")
                    return
                counts = notes.save(s, note, draft)
                note.status = "saved"
                final = notes.summary(s, draft)
            elif action == "drop":
                note.status = "discarded"
                final = notes.summary(s, draft)
            elif action == "fix":
                self._set(s, chat_id, f"fix:{key}", {})
                self.tg.send(
                    chat_id,
                    "What should I change? Type it or send a voice note, e.g. "
                    "<i>Kabir was present</i> or <i>Riya got 20, not 18</i>.\n/cancel to "
                    "leave it as it is.",
                )
                return
            else:
                if action.startswith("p"):  # picked a student for an unclear name
                    i, j = (int(x) for x in action[1:].split("."))
                    p = draft.people[i]
                    p.student_id, p.choices = p.choices[j], []
                elif action.startswith("k"):
                    draft.people[int(action[1:])].skipped = True
                elif action == "re":
                    for p in draft.people:
                        if p.unclear:
                            found = students.find(s, p.said)
                            if len(found) == 1:
                                p.student_id, p.choices = str(found[0].id), []
                            else:
                                p.choices = [str(x.id) for x in found]
                self._keep(note, draft)
                text, buttons = notes.summary(s, draft), notes.buttons(s, note.id, draft)
                if message_id:
                    self.tg.edit(chat_id, message_id, text, buttons)
                else:
                    self.tg.send(chat_id, text, buttons)
                return
        if message_id:
            self.tg.edit(chat_id, message_id, final)
        if action == "drop":
            self.tg.send(chat_id, "🗑 Discarded. Nothing was saved.")
            return
        parts = []
        if counts["present"] or counts["absent"]:
            parts += [f"{counts['present']} present", f"{counts['absent']} absent"]
        if counts["marks"]:
            parts.append(f"{counts['marks']} mark{'s' if counts['marks'] != 1 else ''}")
        if counts["next"]:
            parts.append(f"next class for {counts['next']}")
        if counts["paid"]:
            parts.append(f"{rupees(counts['paid'])} received")
        self.tg.send(chat_id, "✅ Saved: " + ", ".join(parts) + ".")

    def _fix(
        self,
        chat_id: str,
        key: str,
        *,
        typed: str | None = None,
        file_id: str | None = None,
        mime: str = "audio/ogg",
    ) -> None:
        self.tg.typing(chat_id)
        try:
            audio = self.tg.download(file_id) if file_id else None
            with session(self.engine) as s:
                note, draft = self._load(s, key)
                self._set(s, chat_id, "idle", {})
                if draft is None:
                    self.tg.send(chat_id, "That note was already handled.")
                    return
                before = draft.to_json()
                new = notes.apply_fix(s, draft, audio=audio, mime=mime, typed=typed)
                fixes = [
                    *(note.understood or {}).get("fixes", []),
                    {
                        "before": before,
                        "said": typed or f"voice:{file_id}",
                        "at": datetime.now(UTC).isoformat(),
                    },
                ]
                note.understood = {**new.to_json(), "fixes": fixes}
                text, buttons = notes.summary(s, new), notes.buttons(s, note.id, new)
        except Exception:
            log.exception("could not apply fix to %s", key)
            self.tg.send(chat_id, "Sorry, I couldn't apply that. Tap ✏️ Fix to try again.")
            return
        self.tg.send(chat_id, "Updated:\n\n" + text, buttons)
