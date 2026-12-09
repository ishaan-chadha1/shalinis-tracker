"use client";

import Link from "next/link";
import { useMemo, useState } from "react";

import { initials, rupees } from "@/lib/format";
import type { StudentRow } from "@/lib/types";

export function StudentList({ students }: { students: StudentRow[] }) {
  const [q, setQ] = useState("");
  const [group, setGroup] = useState("all");
  const groups = useMemo(() => {
    const b = new Set(students.filter((s) => s.mode === "batch" && s.batch).map((s) => s.batch!));
    return [...b].sort();
  }, [students]);
  const shown = students.filter((s) => {
    const hay = `${s.name} ${s.grade ?? ""} ${s.parent_name ?? ""} ${s.batch ?? ""}`.toLowerCase();
    if (q && !hay.includes(q.toLowerCase())) return false;
    if (group === "one") return s.mode === "one_to_one";
    if (group === "due") return s.due > 0;
    if (group !== "all") return s.batch === group;
    return true;
  });
  return (
    <div className="stack">
      <div className="row">
        <input className="input" style={{ flex: "1 1 220px" }} type="search" value={q}
          onChange={(e) => setQ(e.target.value)} placeholder="Search by name, class, parent…"
          aria-label="Search students" />
        <select className="input" style={{ flex: "0 1 220px" }} value={group}
          onChange={(e) => setGroup(e.target.value)} aria-label="Show">
          <option value="all">Everyone</option>
          <option value="due">Fees due</option>
          <option value="one">One-to-one</option>
          {groups.map((g) => <option key={g} value={g}>Batch: {g}</option>)}
        </select>
      </div>
      <div className="card" style={{ padding: "6px 18px" }}>
        {shown.length ? (
          <ul className="list">
            {shown.map((s) => (
              <li key={s.id}>
                <Link href={`/students/${s.id}`} className="item">
                  <span className="avatar">{initials(s.name)}</span>
                  <span className="grow">
                    <span className="name ellipsis" style={{ display: "block" }}>{s.name}</span>
                    <span className="sub small ellipsis" style={{ display: "block" }}>
                      {[s.grade, s.mode === "batch" ? (s.batch ?? "Batch") : "One-to-one",
                        `${rupees(s.fee_per_class)}/class`].filter(Boolean).join(" · ")}
                    </span>
                  </span>
                  <span className="stack" style={{ gap: 4, alignItems: "flex-end" }}>
                    {s.due > 0 ? <span className="amount bad">{rupees(s.due)} due</span>
                      : <span className="pill good">Paid up</span>}
                    <span className="sub small">{s.month_present} this month</span>
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        ) : (
          <p className="empty" style={{ padding: "14px 0" }}>No students match.</p>
        )}
      </div>
    </div>
  );
}
