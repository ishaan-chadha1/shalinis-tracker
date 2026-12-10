import type { Metadata } from "next";
import Link from "next/link";

import { load } from "@/lib/api";
import { day, plural, rupees } from "@/lib/format";
import type { Fees } from "@/lib/types";

export const metadata: Metadata = { title: "Fees" };

export default async function FeesPage() {
  const f = await load<Fees>("/fees");
  return (
    <div className="stack">
      <div className="page-head">
        <div>
          <h1>Fees</h1>
          <p className="sub">Classes attended × each student&apos;s fee, plus any old dues, minus what&apos;s been paid.
            Absent classes aren&apos;t charged.</p>
        </div>
      </div>
      <div className="grid-stats">
        <div className="card stat due">
          <span className="label">Total due</span>
          <span className="value">{rupees(f.due_total)}</span>
          <span className="hint">{plural(f.dues.length, "student")}</span>
        </div>
      </div>
      <div className="grid-2">
        <section className="card">
          <div className="card-head"><h2>Who owes</h2></div>
          {f.dues.length ? (
            <ul className="list">
              {f.dues.map((d) => (
                <li key={d.id}>
                  <Link href={`/students/${d.id}`} className="item">
                    <span className="grow">
                      <span className="name ellipsis" style={{ display: "block" }}>{d.name}</span>
                      <span className="sub small">
                        {d.classes ? `${plural(d.classes, "class", "classes")} × ` : ""}
                        {rupees(d.fee_per_class)}{d.classes ? "" : " per class"}</span>
                    </span>
                    <span className="amount bad">{rupees(d.amount)}</span>
                    <span className="sub" aria-hidden>›</span>
                  </Link>
                </li>
              ))}
            </ul>
          ) : <p className="empty">Everyone is paid up. 🎉</p>}
          {f.dues.length > 0 && (
            <p className="sub small" style={{ marginTop: 10 }}>Open a student to record a payment or
              send a WhatsApp reminder.</p>
          )}
        </section>
        <section className="card">
          <div className="card-head"><h2>Recent payments</h2></div>
          {f.payments.length ? (
            <ul className="list">
              {f.payments.map((p) => (
                <li key={p.id}>
                  <Link href={`/students/${p.student_id}`} className="item">
                    <span className="grow">
                      <span className="name ellipsis" style={{ display: "block" }}>{p.name}</span>
                      <span className="sub small">{day(p.date)}</span>
                    </span>
                    <span className="amount good">{rupees(p.amount)}</span>
                  </Link>
                </li>
              ))}
            </ul>
          ) : <p className="empty">No payments yet.</p>}
        </section>
      </div>
    </div>
  );
}
