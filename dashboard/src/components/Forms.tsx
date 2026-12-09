"use client";

import { useActionState, useEffect, useRef, useTransition } from "react";

import { Notice, Submit } from "@/components/Submit";
import type { FormState } from "@/lib/types";

type Action = (s: FormState, fd: FormData) => Promise<FormState>;

function useResetOnOk(state: FormState) {
  const ref = useRef<HTMLFormElement>(null);
  useEffect(() => {
    if (state?.ok) ref.current?.reset();
  }, [state]);
  return ref;
}

export function PaymentForm({ action, today, suggest }: {
  action: Action; today: string; suggest?: number;
}) {
  const [state, formAction] = useActionState(action, undefined);
  const ref = useResetOnOk(state);
  return (
    <form ref={ref} action={formAction} className="form">
      <Notice state={state} />
      <div className="form-grid">
        <div className="field">
          <label htmlFor="amount">Amount received</label>
          <div className="prefix">
            <span>₹</span>
            <input id="amount" name="amount" className="input" inputMode="numeric" required
              placeholder={suggest ? String(suggest) : "2000"} />
          </div>
        </div>
        <div className="field">
          <label htmlFor="paid_on">Date</label>
          <input id="paid_on" name="paid_on" type="date" className="input" defaultValue={today}
            max={today} />
        </div>
      </div>
      <div className="field">
        <label htmlFor="note">Note (optional)</label>
        <input id="note" name="note" className="input" placeholder="e.g. cash, UPI" />
      </div>
      <div><Submit>Record payment</Submit></div>
    </form>
  );
}

export function MarkForm({ action, today }: { action: Action; today: string }) {
  const [state, formAction] = useActionState(action, undefined);
  const ref = useResetOnOk(state);
  return (
    <form ref={ref} action={formAction} className="form">
      <Notice state={state} />
      <div className="row" style={{ alignItems: "flex-end" }}>
        <div className="field" style={{ width: 110 }}>
          <label htmlFor="score">Score</label>
          <input id="score" name="score" className="input" inputMode="decimal" required
            placeholder="18" />
        </div>
        <span style={{ paddingBottom: 12 }} className="sub">out of</span>
        <div className="field" style={{ width: 110 }}>
          <label htmlFor="out_of">Total</label>
          <input id="out_of" name="out_of" className="input" inputMode="decimal" required
            placeholder="25" />
        </div>
      </div>
      <div className="form-grid">
        <div className="field">
          <label htmlFor="label">Test (optional)</label>
          <input id="label" name="label" className="input" placeholder="e.g. Chapter 4 test" />
        </div>
        <div className="field">
          <label htmlFor="taken_on">Date</label>
          <input id="taken_on" name="taken_on" type="date" className="input" defaultValue={today}
            max={today} />
        </div>
      </div>
      <div><Submit>Save mark</Submit></div>
    </form>
  );
}

export function NextForm({ action, today }: { action: Action; today: string }) {
  const [state, formAction] = useActionState(action, undefined);
  return (
    <form action={formAction} className="form">
      <Notice state={state} />
      <div className="form-grid">
        <div className="field">
          <label htmlFor="date">Date</label>
          <input id="date" name="date" type="date" className="input" min={today} required />
        </div>
        <div className="field">
          <label htmlFor="time">Time (optional)</label>
          <input id="time" name="time" type="time" className="input" />
        </div>
      </div>
      <div><Submit>Save next class</Submit></div>
    </form>
  );
}

/** A small button that runs a server action after the user confirms. */
export function ConfirmButton({ run, ask, children, className = "btn ghost sm danger" }: {
  run: () => Promise<void>; ask: string; children: React.ReactNode; className?: string;
}) {
  const [pending, start] = useTransition();
  return (
    <button type="button" className={className} disabled={pending}
      onClick={() => { if (window.confirm(ask)) start(() => run()); }}>
      {pending ? "…" : children}
    </button>
  );
}

export function AttendanceToggle({ status, run }: {
  status: "present" | "absent"; run: (s: "present" | "absent") => Promise<void>;
}) {
  const [pending, start] = useTransition();
  return (
    <div className="seg att" role="group" aria-label="Attendance" style={{ opacity: pending ? 0.6 : 1 }}>
      <button type="button" className="p" aria-pressed={status === "present"} disabled={pending}
        onClick={() => status !== "present" && start(() => run("present"))}>Present</button>
      <button type="button" className="a" aria-pressed={status === "absent"} disabled={pending}
        onClick={() => status !== "absent" && start(() => run("absent"))}>Absent</button>
    </div>
  );
}
