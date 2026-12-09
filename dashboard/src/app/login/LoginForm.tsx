"use client";

import { useActionState } from "react";

import { login } from "@/app/actions";
import { Notice, Submit } from "@/components/Submit";

export function LoginForm() {
  const [state, action] = useActionState(login, undefined);
  return (
    <form action={action} className="form">
      <Notice state={state} />
      <div className="field">
        <label htmlFor="username">Username</label>
        <input id="username" name="username" className="input" autoComplete="username"
          autoCapitalize="none" required />
      </div>
      <div className="field">
        <label htmlFor="password">Password</label>
        <input id="password" name="password" type="password" className="input"
          autoComplete="current-password" required />
      </div>
      <Submit className="btn primary block" pendingText="Signing in…">Sign in</Submit>
    </form>
  );
}
