import Link from "next/link";

import { logout } from "@/app/actions";

import { load } from "@/lib/api";
import { day, plural, rupees, timeOnly } from "@/lib/format";
import type { Overview } from "@/lib/types";

export default async function Today({ searchParams }: {
  searchParams: Promise<{ saved?: string }>;
}) {
  const [o, { saved }] = await Promise.all([load<Overview>("/overview"), searchParams]);
  const hour = Number(new Date().toLocaleString("en-IN", { hour: "numeric", hour12: false,
    timeZone: "Asia/Kolkata" }));
  const greet = hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon" : "Good evening";

  if (o.students === 0)
    return (
      <div className="stack">
        <div className="page-head"><h1>{greet}!</h1></div>
        <div className="card stack" style={{ maxWidth: 560 }}>
          <h2>Let&apos;s add your first student</h2>
          <p className="sub">Just a name and the fee per class. Everything else is optional,
            and you can add it later.</p>
          <div><Link href="/students/new" className="btn primary">+ Add a student</Link></div>
          <p className="sub small">You can also add students from Telegram with /add.</p>
        </div>
      </div>
    );

  return (
    <div className="stack">
      <div className="page-head">
        <div>
          <h1>{greet}!</h1>
          <p className="sub">{day(o.today, { weekday: "long", month: "long" })}</p>
        </div>
        <div className="row">
          <Link href="/class" className="btn">Record a class</Link>
          <Link href="/students/new" className="btn primary">+ Add student</Link>
        </div>
      </div>
      {saved && <p className="notice ok" role="status">✅ {saved}</p>}

      <div className="grid-stats">
        <div className="card stat due">
          <span className="label">Fees due</span>
          <span className="value">{rupees(o.due_total)}</span>
          <span className="hint">{plural(o.dues.length, "student")}</span>
        </div>
        <div className="card stat">
          <span className="label">Collected this month</span>
          <span className="value">{rupees(o.month.collected)}</span>
          <span className="hint">{rupees(o.month.charged)} for classes this month</span>
        </div>
        <div className="card stat">
          <span className="label">Classes this month</span>
          <span className="value">{o.month.classes}</span>
          <span className="hint">{o.month.present} present · {o.month.absent} absent</span>
        </div>
        <div className="card stat">
          <span className="label">Students</span>
          <span className="value">{o.students}</span>
          <span className="hint"><Link href="/students" style={{ color: "var(--accent)" }}>
            See all →</Link></span>
        </div>
      </div>

      <div className="grid-2">
        <section className="card">
          <div className="card-head"><h2>📚 Today&apos;s classes</h2></div>
          {o.classes_today.length ? (
            <ul className="list">
              {o.classes_today.map((c) => (
                <li key={c.name + c.at} className="spread">
                  <span className="name">{c.name}</span>
                  <span className="pill accent">{timeOnly(c.at) || "Today"}</span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="empty">No classes noted for today. When you mention the next class in a
              voice note, it shows up here.</p>
          )}
        </section>

        <section className="card">
          <div className="card-head">
            <h2>💰 Fees due</h2>
            {o.dues.length > 0 && <Link href="/fees" className="btn ghost sm">All →</Link>}
          </div>
          {o.dues.length ? (
            <ul className="list">
              {o.dues.slice(0, 6).map((d) => (
                <li key={d.id}>
                  <Link href={`/students/${d.id}`} className="item">
                    <span className="grow ellipsis name">{d.name}</span>
                    {d.classes ? <span className="sub small">{plural(d.classes, "class", "classes")}</span> : null}
                    <span className="amount bad">{rupees(d.amount)}</span>
                  </Link>
                </li>
              ))}
            </ul>
          ) : (
            <p className="empty">Everyone is paid up. 🎉</p>
          )}
        </section>
      </div>

      <section className="card">
        <div className="card-head">
          <h2>Recent classes</h2>
          <Link href="/attendance" className="btn ghost sm">Attendance →</Link>
        </div>
        {o.recent.length ? (
          <ul className="list">
            {o.recent.map((r) => (
              <li key={r.id} className="stack" style={{ gap: 6 }}>
                <div className="spread">
                  <span className="name">{day(r.date)}</span>
                  <span className="sub small">{r.by_voice ? "🎙 voice note" : "added here"}</span>
                </div>
                <div className="row" style={{ gap: 6 }}>
                  {r.present.map((n) => <span key={n} className="pill good">✓ {n}</span>)}
                  {r.absent.map((n) => <span key={n} className="pill bad">✗ {n}</span>)}
                </div>
              </li>
            ))}
          </ul>
        ) : (
          <p className="empty">No classes yet. Send a voice note to the Telegram bot after a class,
            or <Link href="/class" style={{ color: "var(--accent)" }}>record one here</Link>.</p>
        )}
      </section>
      <form action={logout} className="phone-only" style={{ textAlign: "center" }}>
        <button className="btn ghost sm">Sign out</button>
      </form>
    </div>
  );
}
