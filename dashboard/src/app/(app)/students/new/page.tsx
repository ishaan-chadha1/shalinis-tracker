import type { Metadata } from "next";
import Link from "next/link";

import { addStudent } from "@/app/actions";
import { StudentForm } from "@/components/StudentForm";
import { load } from "@/lib/api";
import type { StudentRow } from "@/lib/types";

export const metadata: Metadata = { title: "Add a student" };

export default async function NewStudent({ searchParams }: {
  searchParams: Promise<{ added?: string; warning?: string; mode?: string; batch?: string;
    fee?: string }>;
}) {
  const [{ added, warning, mode, batch, fee }, students] = await Promise.all([
    searchParams, load<StudentRow[]>("/students"),
  ]);
  const batches = [...new Set(students.map((s) => s.batch).filter(Boolean) as string[])].sort();
  return (
    <div className="stack" style={{ maxWidth: 680 }}>
      <div className="page-head">
        <div>
          <Link href="/students" className="sub small">← Students</Link>
          <h1>Add a student</h1>
          <p className="sub">Only the name and fee are needed. Add the rest now or later.</p>
        </div>
      </div>
      {added && (
        <p className="notice ok" role="status">✅ {added} saved. Add the next one
          {batch ? ` (same batch and fee kept)` : fee ? " (same fee kept)" : ""}, or{" "}
          <Link href="/students" style={{ textDecoration: "underline" }}>see all students</Link>.</p>
      )}
      {warning && <p className="notice warn">{warning}</p>}
      <div className="card">
        <StudentForm key={added ?? "first"} action={addStudent} adding batches={batches}
          initial={added ? {
            mode: mode === "batch" ? "batch" : "one_to_one",
            batch: batch ?? null,
            fee_per_class: fee && /^\d+$/.test(fee) ? Number(fee) : undefined,
          } : {}} />
      </div>
    </div>
  );
}
