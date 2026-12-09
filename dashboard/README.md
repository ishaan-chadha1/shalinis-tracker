# Dashboard

Next.js app for Shalini's Tracker. Every page is rendered on the server; it calls the tracker's
API (`TRACKER_API_URL`) with the sign-in token kept in an httpOnly cookie.

- Dev: `TRACKER_API_URL=http://localhost:8000 npm run dev`
- Checks: `npm run lint && npm run typecheck && npm run build`
- Vercel: root directory `dashboard`, env `TRACKER_API_URL=https://shalinis-tracker.onrender.com`,
  region sin1 (`vercel.json`).
- Login: create or change it with `cd backend && python -m app.cli set-login`.
