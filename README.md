# Shalini's Tracker

A Telegram bot (and, soon, a dashboard) for a maths tutor: after a class she sends a voice note
in Hindi and English, and the bot records **attendance, test marks, fees (per class) and the
next class** for each student. Replies are in English. Nothing is ever sent to parents
automatically: parent messages are WhatsApp drafts she sends herself.

## Build steps
1. ✅ Foundation: database, bot, `/add`, `/students`, `/s name`
2. ✅ Voice (or typed) notes → attendance, marks, next class → ✅ Save / ✏️ Fix
3. ✅ Fees and payments (`/paid`, `/fees`, voice), 8 am message, WhatsApp drafts to parents
4. ✅ Next.js dashboard (`dashboard/`): Today, students (add/edit/archive), a student's
   record with payments, marks, corrections and WhatsApp drafts, record a class, attendance
   grid, fees
5. Monthly summary per student, export

## Rules the code keeps
- Only Telegram IDs in `TUTOR_TELEGRAM_ID` can use the bot.
- Classes, attendance, marks, payments and next-class rows are never edited or deleted (the
  database refuses); a mistake is fixed by a newer row that replaces the old one.
- The fee charged is saved with each attendance row, so changing a student's fee never changes
  what earlier classes cost. Absent classes are not charged.
- Parents' phones are encrypted (AES-GCM, `PII_KEY`) and found by a keyed hash (`HMAC_KEY`).
  **Back up `PII_KEY`:** without it the phones can't be read.
- Row-level security is on for every table, and Supabase's `anon`/`authenticated` roles have no
  access: only the server, as the database owner, reads the data.
- Names are never guessed: an unclear name is asked about.

## Commands
- Install: `python3 -m venv .venv && .venv/bin/pip install -e "backend[dev]"`
- Settings: copy `.env.example` to `.env` at the repo root (never commit it).
- Tests: `cd backend && pytest` (SQLite, no database needed)
- Migrate: `cd backend && alembic upgrade head` (Render does this on every deploy)
- Bot on your Mac: `cd backend && python -m app.cli poll` (removes the webhook; the live
  server sets it again when it restarts)
- Server: `uvicorn app.main:app --app-dir backend --reload`
- Dashboard login: `cd backend && python -m app.cli set-login` (you type the password)

## Hosting
Render (web service, Singapore, `render.yaml`) · Supabase Postgres · Vercel (dashboard).
