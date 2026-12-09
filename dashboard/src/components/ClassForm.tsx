"use client";

import { useActionState, useMemo, useState } from "react";

import { recordClass } from "@/app/actions";
import { Notice, Submit } from "@/components/Submit";
import type { StudentRow } from "@/lib/types";

type Mark = "present" | "absent" | undefined;

export function ClassForm({ students, today }: { students: StudentRow[]; today: string }) {
  const [state, action] = useActionState(recordClass, undefined);
  const [marks, setMarks] = useState<Record<string, Mark>>({});
  const [q, setQ] = useState("");
  const batches = useMemo(
    () => [...new Set(students.filter((s) => s.batch).map((s) => s.batch!))].sort(),
    [students],
  );
  const set = (id: string, m: Mark) => setMarks((x) => ({ ...x, [id]: x[id] === m ? undefined : m }));
  const batchPresent = (b: string) =>
    setMarks((x) => {
      const next = { ...x };
      for (const s of students) if (s.batch === b) next[s.id] = "present";
      return next;
    });
  const marked = Object.values(marks).filter(Boolean);
  const present = marked.filter((m) => m === "present").length;
  const shown = students.filter((s) => !q || s.name.toLowerCase().includes(q.toLowerCase()));

  return (
    <form action={action} className="form">
      <Notice state={state} />
      <div className="row" style={{ alignItems: "flex-end" }}>
        <div className="field" style={{ flex: "0 1 200px" }}>
          <label htmlFor="held_on">Date of the class</label>
          <input id="held_on" name="held_on" type="date" className="input" defaultValue={today}
            max={today} required />
        </div>
        <input className="input" style={{ flex: "1 1 200px" }} type="search" value={q}
          onChange={(e) => setQ(e.target.value)} placeholder="Find a student…"
          aria-label="Find a student" />
      </div>
      {batches.length > 0 && (
        <div className="row" style={{ gap: 8 }}>
          <span className="sub small">Whole batch came:</span>
          {batches.map((b) => (
            <button key={b} type="button" className="btn sm" onClick={() => batchPresent(b)}>
              ✓ {b}
            </button>
          ))}
        </div>
      )}
      <div className="card" style={{ padding: "6px 18px" }}>
        <ul className="list">
          {shown.map((s) => (
            <li key={s.id} className="spread">
              <span className="grow">
                <span className="name ellipsis" style={{ display: "block" }}>{s.name}</span>
                <span className="sub small">{s.mode === "batch" ? s.batch ?? "Batch" : "One-to-one"}</span>
              </span>
              {marks[s.id] && <input type="hidden" name={`att:${s.id}`} value={marks[s.id]} />}
              <div className="seg att" role="group" aria-label={`${s.name}: attendance`}>
                <button type="button" className="p" aria-pressed={marks[s.id] === "present"}
                  onClick={() => set(s.id, "present")}>Present</button>
                <button type="button" className="a" aria-pressed={marks[s.id] === "absent"}
                  onClick={() => set(s.id, "absent")}>Absent</button>
              </div>
            </li>
          ))}
        </ul>
      </div>
      <div className="spread" style={{ position: "sticky", bottom: 0, background: "var(--bg)",
        padding: "10px 0" }}>
        <span className="sub">{marked.length ? `${present} present, ${marked.length - present} absent`
          : "Tap Present or Absent for each student who had class."}</span>
        <Submit>Save class</Submit>
      </div>
    </form>
  );
}
