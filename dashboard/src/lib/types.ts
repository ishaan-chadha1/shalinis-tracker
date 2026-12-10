export type Mode = "batch" | "one_to_one";

export type StudentRow = {
  id: string;
  name: string;
  grade: string | null;
  parent_name: string | null;
  has_phone: boolean;
  phone_last4: string | null;
  mode: Mode;
  batch: string | null;
  fee_per_class: number;
  opening_due: number;
  active: boolean;
  due: number;
  present: number;
  absent: number;
  month_present: number;
  month_absent: number;
  last_class: string | null;
  next_class: string | null;
};

export type StudentDetail = StudentRow & {
  phone: string | null;
  classes: { id: string; date: string; status: "present" | "absent"; fee: number }[];
  marks: { id: string; date: string; score: number; out_of: number; label: string | null }[];
  payments: { id: string; date: string; amount: number; note: string | null; by_voice: boolean }[];
  charged: number;
  paid: number;
  drafts: { label: string; url: string; text: string }[];
};

export type Due = { id: string; name: string; amount: number; classes: number | null };

export type Overview = {
  today: string;
  students: number;
  classes_today: { name: string; at: string }[];
  due_total: number;
  dues: Due[];
  month: { classes: number; present: number; absent: number; charged: number; collected: number };
  recent: { id: string; date: string; by_voice: boolean; present: string[]; absent: string[] }[];
};

export type Fees = {
  due_total: number;
  dues: (Due & { fee_per_class: number })[];
  payments: { id: string; student_id: string; name: string; amount: number; date: string }[];
};

export type Grid = {
  month: string;
  prev: string;
  next: string | null;
  days: string[];
  students: {
    id: string;
    name: string;
    days: Record<string, "present" | "absent">;
    present: number;
    absent: number;
  }[];
};

export type FormState = { error?: string; ok?: string } | undefined;
