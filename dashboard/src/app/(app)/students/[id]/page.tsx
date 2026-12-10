import type { Metadata } from "next";
import Link from "next/link";

import {
  addMark, cancelMark, cancelPayment, editStudent, recordPayment, setActive, setAttendance, setNext,
} from "@/app/actions";
import { AttendanceToggle, ConfirmButton, MarkForm, NextForm, PaymentForm } from "@/components/Forms";
import { StudentForm } from "@/components/StudentForm";
import { load } from "@/lib/api";
import { day, initials, moment, plural, rupees, todayIso } from "@/lib/format";
import type { StudentDetail, StudentRow } from "@/lib/types";

export async function generateMetadata({ params }: { params: Promise<{ id: string }> }):
  Promise<Metadata> {
  const s = await load<StudentDetail>(`/students/${(await params).id}`);
  return { title: s.name };
}

export default async function Student({ params, searchParams }: {
  params: Promise<{ id: string }>;
  searchParams: Promise<{ added?: string; warning?: string; saved?: string }>;
}) {
  const [{ id }, { added, warning, saved }] = await Promise.all([params, searchParams]);
  const [s, all] = await Promise.all([
    load<StudentDetail>(`/students/${id}`), load<StudentRow[]>("/students"),
  ]);
  const today = todayIso();
  const batches = [...new Set(all.map((x) => x.batch).filter(Boolean) as string[])].sort();
  const total = s.present + s.absent;
  const ratio = total ? Math.round((100 * s.present) / total) : null;

  return (
    <div className="stack">
      <div>
        <Link href="/students" className="sub small">← Students</Link>
        <div className="row" style={{ marginTop: 8, alignItems: "center" }}>
          <span className="avatar lg">{initials(s.name)}</span>
          <div className="grow">
            <h1>{s.name}</h1>
            <p className="sub">
              {[s.grade, s.mode === "batch" ? `Batch: ${s.batch ?? "—"}` : "One-to-one",
                `${rupees(s.fee_per_class)} per class`].filter(Boolean).join(" · ")}
            </p>
          </div>
          {!s.active && <span className="pill warn">Archived</span>}
        </div>
      </div>
      {added && <p className="notice ok" role="status">✅ {s.name} saved.</p>}
      {saved === "details" && <p className="notice ok" role="status">✅ Details saved.</p>}
      {warning && <p className="notice warn">{warning}</p>}

      <div className="grid-stats">
        <div className={`card stat${s.due > 0 ? " due" : ""}`}>
          <span className="label">{s.due < 0 ? "Paid ahead" : "Fees due"}</span>
          <span className="value">{rupees(s.due)}</span>
          <span className="hint">{s.opening_due ? `${rupees(s.opening_due)} old dues · ` : ""}
            {rupees(s.charged)} charged · {rupees(s.paid)} paid</span>
        </div>
        <div className="card stat">
          <span className="label">This month</span>
          <span className="value">{s.month_present}<span className="sub" style={{ fontSize: "1rem" }}> present</span></span>
          <span className="hint">{plural(s.month_absent, "absence")}</span>
        </div>
        <div className="card stat">
          <span className="label">Attendance</span>
          <span className="value">{ratio === null ? "—" : `${ratio}%`}</span>
          <span className="hint">{s.present} of {plural(total, "class", "classes")}</span>
        </div>
        <div className="card stat">
          <span className="label">Next class</span>
          <span className="value" style={{ fontSize: "1.05rem", paddingTop: 6 }}>
            {s.next_class ? moment(s.next_class) : "—"}</span>
        </div>
      </div>

      {s.phone ? (
        s.drafts.length > 0 && (
          <section className="card">
            <div className="card-head">
              <h2>💬 Message {s.parent_name ?? "the parent"}</h2>
              <span className="sub small">Opens WhatsApp. You send it.</span>
            </div>
            <div className="row">
              {s.drafts.map((d) => (
                <a key={d.label} href={d.url} target="_blank" rel="noopener noreferrer"
                  className="btn wa sm" title={d.text}>{d.label}</a>
              ))}
            </div>
          </section>
        )
      ) : (
        <p className="notice warn">Add a parent&apos;s phone number (under Details) to get WhatsApp
          reminder drafts.</p>
      )}

      <div className="grid-2">
        <section className="card">
          <div className="card-head"><h2>💰 Record a payment</h2></div>
          <PaymentForm action={recordPayment.bind(null, s.id)} today={today}
            suggest={s.due > 0 ? s.due : undefined} />
        </section>
        <section className="card stack">
          <div>
            <div className="card-head"><h2>📝 Add a test mark</h2></div>
            <MarkForm action={addMark.bind(null, s.id)} today={today} />
          </div>
          <details className="more">
            <summary>⏭ Set the next class</summary>
            <div style={{ marginTop: 12 }}><NextForm action={setNext.bind(null, s.id)} today={today} /></div>
          </details>
        </section>
      </div>

      <section className="card">
        <div className="card-head">
          <h2>Classes</h2>
          <span className="sub small">Wrong mark? Tap the right one; the change is kept.</span>
        </div>
        {s.classes.length ? (
          <ul className="list">
            {s.classes.map((c) => (
              <li key={c.id} className="spread">
                <span>
                  <span className="name">{day(c.date)}</span>{" "}
                  <span className="sub small">{c.status === "present" ? rupees(c.fee) : "no charge"}</span>
                </span>
                <AttendanceToggle status={c.status} run={setAttendance.bind(null, c.id)} />
              </li>
            ))}
          </ul>
        ) : <p className="empty">No classes yet.</p>}
      </section>

      <div className="grid-2">
        <section className="card">
          <div className="card-head"><h2>Marks</h2></div>
          {s.marks.length ? (
            <ul className="list">
              {s.marks.map((m) => (
                <li key={m.id} className="spread">
                  <span className="grow">
                    <span className="name">{m.score}/{m.out_of}</span>{" "}
                    <span className="pill">{Math.round((100 * m.score) / m.out_of)}%</span>
                    <span className="sub small" style={{ display: "block" }}>
                      {[m.label, day(m.date)].filter(Boolean).join(" · ")}</span>
                  </span>
                  <ConfirmButton run={cancelMark.bind(null, m.id)}
                    ask={`Remove the mark ${m.score}/${m.out_of}?`}>Remove</ConfirmButton>
                </li>
              ))}
            </ul>
          ) : <p className="empty">No marks yet.</p>}
        </section>
        <section className="card">
          <div className="card-head"><h2>Payments</h2></div>
          {s.payments.length ? (
            <ul className="list">
              {s.payments.map((p) => (
                <li key={p.id} className="spread">
                  <span className="grow">
                    <span className="amount good">{rupees(p.amount)}</span>
                    <span className="sub small" style={{ display: "block" }}>
                      {[day(p.date), p.note, p.by_voice ? "🎙 voice note" : null]
                        .filter(Boolean).join(" · ")}</span>
                  </span>
                  <ConfirmButton run={cancelPayment.bind(null, p.id)}
                    ask={`Remove the payment of ${rupees(p.amount)}?`}>Remove</ConfirmButton>
                </li>
              ))}
            </ul>
          ) : <p className="empty">No payments yet.</p>}
        </section>
      </div>

      <section className="card">
        <details className="more" open={!s.phone && !s.grade}>
          <summary>✏️ Details: name, fee, class, parent, phone, old dues</summary>
          <div style={{ marginTop: 14 }}>
            <StudentForm action={editStudent.bind(null, s.id)} batches={batches} initial={s} />
          </div>
        </details>
      </section>

      <div className="row" style={{ justifyContent: "flex-end" }}>
        {s.active ? (
          <ConfirmButton run={setActive.bind(null, s.id, false)} className="btn sm danger"
            ask={`Archive ${s.name}? They leave your lists and the morning message. Their history is kept.`}>
            Archive student</ConfirmButton>
        ) : (
          <ConfirmButton run={setActive.bind(null, s.id, true)} className="btn sm"
            ask={`Bring ${s.name} back?`}>Bring back</ConfirmButton>
        )}
      </div>
    </div>
  );
}
