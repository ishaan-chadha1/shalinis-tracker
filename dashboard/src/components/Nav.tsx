"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { logout } from "@/app/actions";

const LINKS = [
  { href: "/", label: "Today", icon: "☀️" },
  { href: "/students", label: "Students", icon: "👥" },
  { href: "/class", label: "Record class", short: "Class", icon: "＋", add: true },
  { href: "/attendance", label: "Attendance", icon: "📅" },
  { href: "/fees", label: "Fees", icon: "💰" },
];

function active(path: string, href: string) {
  return href === "/" ? path === "/" : path === href || path.startsWith(`${href}/`);
}

export function Nav({ username }: { username: string }) {
  const path = usePathname();
  return (
    <>
      <nav className="side" aria-label="Main">
        <div className="brand">
          <span className="brand-mark">∑</span>
          <span>Shalini&apos;s Tracker</span>
        </div>
        {LINKS.map((l) => (
          <Link
            key={l.href}
            href={l.href}
            className="nav-link"
            aria-current={active(path, l.href) ? "page" : undefined}
          >
            <span aria-hidden>{l.icon}</span>
            {l.label}
          </Link>
        ))}
        <Link
          href="/students/new"
          className="btn primary"
          style={{ marginTop: 14 }}
        >
          + Add student
        </Link>
        <div className="side-foot">
          <div className="small">Signed in as {username}</div>
          <form action={logout}>
            <button className="btn ghost sm" style={{ paddingLeft: 0 }}>
              Sign out
            </button>
          </form>
        </div>
      </nav>
      <nav className="tabs" aria-label="Main">
        {LINKS.map((l) => (
          <Link
            key={l.href}
            href={l.href}
            className={`tab${l.add ? " tab-add" : ""}`}
            aria-current={active(path, l.href) ? "page" : undefined}
          >
            <span className="icon" aria-hidden>
              {l.icon}
            </span>
            {l.short ?? l.label}
          </Link>
        ))}
      </nav>
    </>
  );
}
