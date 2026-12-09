const TZ = "Asia/Kolkata";

export const rupees = (n: number) =>
  `₹${Math.abs(n).toLocaleString("en-IN", { maximumFractionDigits: 0 })}`;

/** "2026-12-09" → "Wed 9 Dec" (a calendar date, no timezone shift). */
export function day(iso: string, opts: Intl.DateTimeFormatOptions = {}) {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d)).toLocaleDateString("en-IN", {
    weekday: "short",
    day: "numeric",
    month: "short",
    timeZone: "UTC",
    ...opts,
  });
}

/** A moment (ISO with zone) → "Thu 10 Dec, 5:00 pm" in India time; date only at midnight. */
export function moment(iso: string) {
  const d = new Date(iso);
  const time = d.toLocaleTimeString("en-IN", { hour: "numeric", minute: "2-digit", timeZone: TZ });
  const date = d.toLocaleDateString("en-IN", {
    weekday: "short",
    day: "numeric",
    month: "short",
    timeZone: TZ,
  });
  return /^12:00\s*am$/i.test(time) ? date : `${date}, ${time}`;
}

export function timeOnly(iso: string) {
  const t = new Date(iso).toLocaleTimeString("en-IN", {
    hour: "numeric",
    minute: "2-digit",
    timeZone: TZ,
  });
  return /^12:00\s*am$/i.test(t) ? "" : t;
}

export function todayIso() {
  return new Date().toLocaleDateString("en-CA", { timeZone: TZ });
}

export const plural = (n: number, word: string, many = `${word}s`) =>
  `${n} ${n === 1 ? word : many}`;

export function initials(name: string) {
  return name
    .split(/\s+/)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase() ?? "")
    .join("");
}
