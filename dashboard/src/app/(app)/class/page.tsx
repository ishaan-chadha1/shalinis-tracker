import type { Metadata } from "next";
import Link from "next/link";

import { ClassForm } from "@/components/ClassForm";
import { load } from "@/lib/api";
import { todayIso } from "@/lib/format";
import type { StudentRow } from "@/lib/types";

export const metadata: Metadata = { title: "Record a class" };

export default async function RecordClass() {
  const students = await load<StudentRow[]>("/students");
  return (
    <div className="stack" style={{ maxWidth: 720 }}>
      <div className="page-head">
        <div>
          <h1>Record a class</h1>
          <p className="sub">Usually a voice note to the Telegram bot does this. Use this page when
            you&apos;d rather tap.</p>
        </div>
      </div>
      {students.length ? (
        <ClassForm students={students} today={todayIso()} />
      ) : (
        <div className="card stack">
          <p>Add a student first.</p>
          <div><Link href="/students/new" className="btn primary">+ Add student</Link></div>
        </div>
      )}
    </div>
  );
}
