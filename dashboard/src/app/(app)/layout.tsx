import { Nav } from "@/components/Nav";
import { me } from "@/lib/api";

export default async function AppLayout({ children }: { children: React.ReactNode }) {
  const { username } = await me();
  return (
    <div className="shell">
      <Nav username={username} />
      <main className="main">{children}</main>
    </div>
  );
}
