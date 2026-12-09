import type { Metadata } from "next";
import Link from "next/link";

import { load } from "@/lib/api";
import { day } from "@/lib/format";
import type { Grid } from "@/lib/types";

export const metadata: Metadata = { title: "Attendance" };

export default async function Attendance({ searchParams }: {
  searchParams: Promise<{ month?: string }>;
}) {
  const { month } = await searchParams;
  const g = await load<Grid>(`/attendance${month ? `?month=${encodeURIComponent(month)}` : ""}`);
  const title = day(`${g.month}-01`, { weekday: undefined, day: undefined, month: "long",
    year: "numeric" });
  const withClasses = g.students.filter((s) => s.present + s.absent > 0);
  const rest = g.students.filter((s) => s.present + s.absent === 0);
  return (
    <div className="stack">
      <div className="page-head">
        <div>
          <h1>Attendance</h1>
          <p className="sub">{title}</p>
        </div>
        <div className="row">
          <Link href={`/attendance?month=${g.prev}`} className="btn sm">← Previous</Link>
          {g.next && <Link href={`/attendance?month=${g.next}`} className="btn sm">Next →</Link>}
        </div>
      </div>
      {g.days.length === 0 ? (
        <div className="card"><p className="empty">No classes in {title}.</p></div>
      ) : (
        <div className="table-wrap">
          <table className="grid">
            <thead>
              <tr>
                <th>Student</th>
                {g.days.map((d) => (
                  <th key={d}>
                    <div style={{ color: "var(--text)", fontSize: "0.88rem" }}>{Number(d.slice(8))}</div>
                    <div>{day(d, { day: undefined, month: undefined })}</div>
                  </th>
                ))}
                <th>Present</th>
                <th>Absent</th>
              </tr>
            </thead>
            <tbody>
              {withClasses.map((s) => (
                <tr key={s.id}>
                  <td><Link href={`/students/${s.id}`} className="name">{s.name}</Link></td>
                  {g.days.map((d) => (
                    <td key={d}>
                      {s.days[d] === "present" ? <span className="dot p" title="Present">✓</span>
                        : s.days[d] === "absent" ? <span className="dot a" title="Absent">✗</span>
                          : <span className="sub">·</span>}
                    </td>
                  ))}
                  <td className="amount good">{s.present}</td>
                  <td className="amount bad">{s.absent}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {rest.length > 0 && g.days.length > 0 && (
        <p className="sub small">No classes this month: {rest.map((s) => s.name).join(", ")}</p>
      )}
    </div>
  );
}
