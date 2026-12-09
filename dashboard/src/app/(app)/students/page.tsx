import type { Metadata } from "next";
import Link from "next/link";

import { StudentList } from "@/components/StudentList";
import { load } from "@/lib/api";
import { plural } from "@/lib/format";
import type { StudentRow } from "@/lib/types";

export const metadata: Metadata = { title: "Students" };

export default async function Students({ searchParams }: {
  searchParams: Promise<{ archived?: string }>;
}) {
  const archived = (await searchParams).archived === "1";
  const students = await load<StudentRow[]>(`/students${archived ? "?archived=true" : ""}`);
  return (
    <div className="stack">
      <div className="page-head">
        <div>
          <h1>{archived ? "Archived students" : "Students"}</h1>
          <p className="sub">{plural(students.length, "student")}</p>
        </div>
        <div className="row">
          <Link href={archived ? "/students" : "/students?archived=1"} className="btn ghost sm">
            {archived ? "← Current students" : "Archived"}
          </Link>
          {!archived && <Link href="/students/new" className="btn primary">+ Add student</Link>}
        </div>
      </div>
      {students.length === 0 && !archived ? (
        <div className="card stack" style={{ maxWidth: 520 }}>
          <p>No students yet.</p>
          <div><Link href="/students/new" className="btn primary">+ Add your first student</Link></div>
        </div>
      ) : (
        <StudentList students={students} />
      )}
    </div>
  );
}
