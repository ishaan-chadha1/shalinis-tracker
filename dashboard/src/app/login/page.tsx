import type { Metadata } from "next";

import { LoginForm } from "./LoginForm";

export const metadata: Metadata = { title: "Sign in" };

export default function LoginPage() {
  return (
    <main className="login">
      <div className="card stack">
        <div className="brand" style={{ padding: 0 }}>
          <span className="brand-mark">∑</span>
          <span>Shalini&apos;s Tracker</span>
        </div>
        <p className="sub">Attendance, marks and fees for your students.</p>
        <LoginForm />
      </div>
    </main>
  );
}
