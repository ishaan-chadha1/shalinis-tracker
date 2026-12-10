"use client";

import { useActionState, useState } from "react";

import { Notice, Submit } from "@/components/Submit";
import type { FormState, Mode } from "@/lib/types";

type Initial = {
  name?: string;
  fee_per_class?: number;
  opening_due?: number;
  grade?: string | null;
  parent_name?: string | null;
  phone?: string | null;
  mode?: Mode;
  batch?: string | null;
};

export function StudentForm({
  action,
  initial = {},
  adding = false,
  batches = [],
}: {
  action: (s: FormState, fd: FormData) => Promise<FormState>;
  initial?: Initial;
  adding?: boolean;
  batches?: string[];
}) {
  const [state, formAction] = useActionState(action, undefined);
  const [mode, setMode] = useState<Mode>(initial.mode ?? "one_to_one");
  const [batch, setBatch] = useState(initial.batch ?? "");
  const [more, setMore] = useState(!adding);
  return (
    <form action={formAction} className="form">
      <Notice state={state} />
      <div className="form-grid">
        <div className="field">
          <label htmlFor="name">Student&apos;s name</label>
          <input
            id="name"
            name="name"
            className="input"
            required
            minLength={2}
            autoComplete="off"
            autoFocus={adding}
            defaultValue={initial.name ?? ""}
            placeholder="e.g. Riya Sharma"
          />
        </div>
        <div className="field">
          <label htmlFor="fee">Fee per class</label>
          <div className="prefix">
            <span>₹</span>
            <input
              id="fee"
              name="fee_per_class"
              className="input"
              required
              inputMode="numeric"
              pattern="[0-9,]*"
              defaultValue={initial.fee_per_class ?? ""}
              placeholder="500"
            />
          </div>
          <span className="help">Charged for each class they attend.</span>
        </div>
      </div>

      <div className="field">
        <label>Classes</label>
        <input type="hidden" name="mode" value={mode} />
        <div className="seg" role="group" aria-label="Batch or one-to-one">
          <button type="button" aria-pressed={mode === "one_to_one"}
            onClick={() => setMode("one_to_one")}>
            👤 One-to-one
          </button>
          <button type="button" aria-pressed={mode === "batch"} onClick={() => setMode("batch")}>
            👥 In a batch
          </button>
        </div>
      </div>
      {mode === "batch" && (
        <div className="field">
          <label htmlFor="batch">Which batch?</label>
          {batches.length > 0 && (
            <div className="row" style={{ gap: 8 }}>
              {batches.map((b) => (
                <button key={b} type="button" className={`pill${batch === b ? " accent" : ""}`}
                  style={{ border: 0, cursor: "pointer", padding: "6px 12px", fontSize: "0.85rem" }}
                  aria-pressed={batch === b} onClick={() => setBatch(b)}>
                  {batch === b ? "✓ " : ""}{b}
                </button>
              ))}
            </div>
          )}
          <input id="batch" name="batch" className="input" autoComplete="off" value={batch}
            onChange={(e) => setBatch(e.target.value)}
            placeholder={batches.length ? "…or type a new batch" : "e.g. Mon-Wed-Fri 5pm"} />
        </div>
      )}

      {more ? (
        <div className="form-grid">
          <div className="field">
            <label htmlFor="grade">Class / board</label>
            <input id="grade" name="grade" className="input" autoComplete="off"
              defaultValue={initial.grade ?? ""} placeholder="e.g. 9 CBSE" />
          </div>
          <div className="field">
            <label htmlFor="parent">Parent&apos;s name</label>
            <input id="parent" name="parent_name" className="input" autoComplete="off"
              defaultValue={initial.parent_name ?? ""} placeholder="e.g. Meena Sharma" />
          </div>
          <div className="field">
            <label htmlFor="phone">Parent&apos;s WhatsApp number</label>
            <input id="phone" name="phone" className="input" type="tel" inputMode="tel"
              autoComplete="off" defaultValue={initial.phone ?? ""}
              placeholder="e.g. 98765 43210" />
            <span className="help">For reminder drafts. Kept encrypted.</span>
          </div>
          <div className="field">
            <label htmlFor="opening">Old fees due</label>
            <div className="prefix">
              <span>₹</span>
              <input id="opening" name="opening_due" className="input" inputMode="numeric"
                autoComplete="off" defaultValue={initial.opening_due || ""} placeholder="0" />
            </div>
            <span className="help">Owed from before you started using this tracker.</span>
          </div>
        </div>
      ) : (
        <button type="button" className="btn ghost sm" style={{ alignSelf: "flex-start",
          paddingLeft: 0, color: "var(--accent)" }} onClick={() => setMore(true)}>
          + Class, parent, phone, old fees due (optional)
        </button>
      )}

      <div className="row">
        <Submit>{adding ? "Save student" : "Save changes"}</Submit>
        {adding && (
          <Submit className="btn" name="next" value="another">
            Save and add another
          </Submit>
        )}
      </div>
    </form>
  );
}
