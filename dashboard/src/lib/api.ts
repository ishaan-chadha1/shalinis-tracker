// Calls to the tracker's API. Server-side only: the token lives in an httpOnly cookie and is
// never visible to the browser's scripts.
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { cache } from "react";

export const COOKIE = "st_session";
const BASE = (process.env.TRACKER_API_URL ?? "http://localhost:8000").replace(/\/$/, "");

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

export async function api<T>(
  path: string,
  init: { method?: string; body?: unknown; token?: string | null } = {},
): Promise<T> {
  const token = init.token === undefined ? await getToken() : init.token;
  const headers: Record<string, string> = { Accept: "application/json" };
  if (init.body !== undefined) headers["Content-Type"] = "application/json";
  if (token) headers.Authorization = `Bearer ${token}`;
  let response: Response;
  try {
    response = await fetch(`${BASE}/api/v1${path}`, {
      method: init.method ?? "GET",
      headers,
      body: init.body === undefined ? undefined : JSON.stringify(init.body),
      cache: "no-store",
    });
  } catch {
    throw new ApiError(503, "Can't reach the server. Check your internet and try again.");
  }
  if (!response.ok) {
    let detail = "Something went wrong. Try again.";
    try {
      const data = await response.json();
      if (typeof data?.detail === "string") detail = data.detail;
      else if (Array.isArray(data?.detail)) detail = friendly(data.detail);
    } catch {
      // not JSON: keep the generic message
    }
    throw new ApiError(response.status, detail);
  }
  return (await response.json()) as T;
}

function friendly(errors: { loc?: string[]; msg?: string }[]): string {
  const field = errors[0]?.loc?.at(-1);
  const names: Record<string, string> = {
    name: "Name needs at least 2 letters.",
    fee_per_class: "Fee per class must be a number of rupees.",
    opening_due: "Old fees due must be a number of rupees.",
    amount: "Amount must be a number of rupees.",
    score: "Score must be a number.",
    out_of: "\"Out of\" must be more than 0.",
  };
  return (field && names[field]) || "Please check the form and try again.";
}

export async function getToken(): Promise<string | undefined> {
  return (await cookies()).get(COOKIE)?.value;
}

/** For pages: data from the API, or straight to the login page when signed out. */
export async function load<T>(path: string): Promise<T> {
  try {
    return await api<T>(path);
  } catch (e) {
    if (e instanceof ApiError && e.status === 401) redirect("/login");
    throw e;
  }
}

export const me = cache(() => load<{ username: string }>("/me"));
