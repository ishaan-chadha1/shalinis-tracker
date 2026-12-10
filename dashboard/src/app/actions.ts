"use server";

import { cookies } from "next/headers";
import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";

import { api, ApiError, COOKIE } from "@/lib/api";
import type { FormState } from "@/lib/types";

const text = (fd: FormData, k: string) => String(fd.get(k) ?? "").trim();
const num = (fd: FormData, k: string) => {
  const v = text(fd, k).replace(/[₹,\s]/g, "");
  return v === "" ? NaN : Number(v);
};

function fail(e: unknown): FormState {
  if (e instanceof ApiError && e.status === 401) redirect("/login");
  return { error: e instanceof ApiError ? e.message : "Something went wrong. Try again." };
}

function refresh() {
  revalidatePath("/", "layout");
}

// ---- sign in ------------------------------------------------------------------------------
export async function login(_: FormState, fd: FormData): Promise<FormState> {
  let token: string;
  try {
    ({ token } = await api<{ token: string }>("/login", {
      method: "POST",
      token: null,
      body: { username: text(fd, "username"), password: String(fd.get("password") ?? "") },
    }));
  } catch (e) {
    return { error: e instanceof ApiError ? e.message : "Couldn't sign in. Try again." };
  }
  (await cookies()).set(COOKIE, token, {
    httpOnly: true,
    secure: process.env.NODE_ENV === "production",
    sameSite: "lax",
    path: "/",
    maxAge: 30 * 24 * 3600,
  });
  redirect("/");
}

export async function logout() {
  (await cookies()).delete(COOKIE);
  redirect("/login");
}

// ---- students -----------------------------------------------------------------------------
function studentBody(fd: FormData) {
  const mode = text(fd, "mode") === "batch" ? "batch" : "one_to_one";
  return {
    name: text(fd, "name"),
    fee_per_class: num(fd, "fee_per_class"),
    opening_due: text(fd, "opening_due") ? num(fd, "opening_due") : 0,
    grade: text(fd, "grade"),
    parent_name: text(fd, "parent_name"),
    phone: text(fd, "phone"),
    mode,
    batch: mode === "batch" ? text(fd, "batch") : "",
  };
}

export async function addStudent(_: FormState, fd: FormData): Promise<FormState> {
  const body = studentBody(fd);
  if (body.name.length < 2) return { error: "Please type the student's name." };
  if (!Number.isInteger(body.fee_per_class) || body.fee_per_class < 0)
    return { error: "Fee per class must be a number of rupees, e.g. 500." };
  if (!Number.isInteger(body.opening_due) || body.opening_due < 0)
    return { error: "Old fees due must be a number of rupees, e.g. 1500." };
  let id: string, warning: string | null;
  try {
    ({ id, warning } = await api<{ id: string; warning: string | null }>("/students", {
      method: "POST",
      body,
    }));
  } catch (e) {
    return fail(e);
  }
  refresh();
  const w = warning ? `&warning=${encodeURIComponent(warning)}` : "";
  if (fd.get("next") === "another") {
    // Keep the batch and fee: adding a whole batch is then just names.
    const keep = new URLSearchParams({ added: body.name, mode: body.mode,
      fee: String(body.fee_per_class) });
    if (body.batch) keep.set("batch", body.batch);
    redirect(`/students/new?${keep}${w}`);
  }
  redirect(`/students/${id}?added=1${w}`);
}

export async function editStudent(id: string, _: FormState, fd: FormData): Promise<FormState> {
  const body = studentBody(fd);
  if (body.name.length < 2) return { error: "Please type the student's name." };
  if (!Number.isInteger(body.fee_per_class) || body.fee_per_class < 0)
    return { error: "Fee per class must be a number of rupees, e.g. 500." };
  if (!Number.isInteger(body.opening_due) || body.opening_due < 0)
    return { error: "Old fees due must be a number of rupees, e.g. 1500." };
  try {
    await api(`/students/${id}`, { method: "PATCH", body });
  } catch (e) {
    return fail(e);
  }
  refresh();
  // Shown at the top: the details section may close when the page refreshes.
  redirect(`/students/${id}?saved=details`);
}

export async function setActive(id: string, active: boolean) {
  await api(`/students/${id}`, { method: "PATCH", body: { active } });
  refresh();
  if (!active) redirect("/students?archived=1");
}

// ---- payments, marks, next class ----------------------------------------------------------
export async function recordPayment(id: string, _: FormState, fd: FormData): Promise<FormState> {
  const amount = num(fd, "amount");
  if (!Number.isInteger(amount) || amount <= 0)
    return { error: "Amount must be a number of rupees, e.g. 2000." };
  try {
    await api(`/students/${id}/payments`, {
      method: "POST",
      body: { amount, paid_on: text(fd, "paid_on") || null, note: text(fd, "note") || null },
    });
  } catch (e) {
    return fail(e);
  }
  refresh();
  return { ok: `₹${amount.toLocaleString("en-IN")} recorded.` };
}

export async function cancelPayment(pid: string) {
  await api(`/payments/${pid}/cancel`, { method: "POST" });
  refresh();
}

export async function addMark(id: string, _: FormState, fd: FormData): Promise<FormState> {
  const score = num(fd, "score");
  const outOf = num(fd, "out_of");
  if (Number.isNaN(score) || Number.isNaN(outOf)) return { error: "Fill in the score and total." };
  try {
    await api(`/students/${id}/marks`, {
      method: "POST",
      body: {
        score,
        out_of: outOf,
        label: text(fd, "label") || null,
        taken_on: text(fd, "taken_on") || null,
      },
    });
  } catch (e) {
    return fail(e);
  }
  refresh();
  return { ok: "Mark saved." };
}

export async function cancelMark(mid: string) {
  await api(`/marks/${mid}/cancel`, { method: "POST" });
  refresh();
}

export async function setNext(id: string, _: FormState, fd: FormData): Promise<FormState> {
  if (!text(fd, "date")) return { error: "Pick a date." };
  try {
    await api(`/students/${id}/next`, {
      method: "POST",
      body: { date: text(fd, "date"), time: text(fd, "time") || null },
    });
  } catch (e) {
    return fail(e);
  }
  refresh();
  return { ok: "Next class saved." };
}

// ---- classes & attendance -----------------------------------------------------------------
export async function setAttendance(aid: string, status: "present" | "absent") {
  await api(`/attendance/${aid}`, { method: "POST", body: { status } });
  refresh();
}

export async function recordClass(_: FormState, fd: FormData): Promise<FormState> {
  const attendance: Record<string, string> = {};
  for (const [k, v] of fd.entries())
    if (k.startsWith("att:") && (v === "present" || v === "absent")) attendance[k.slice(4)] = v;
  if (!Object.keys(attendance).length) return { error: "Mark at least one student." };
  try {
    await api("/classes", {
      method: "POST",
      body: { held_on: text(fd, "held_on"), attendance },
    });
  } catch (e) {
    return fail(e);
  }
  refresh();
  const n = Object.values(attendance);
  const p = n.filter((x) => x === "present").length;
  redirect(`/?saved=${encodeURIComponent(`Class saved: ${p} present, ${n.length - p} absent.`)}`);
}
