"use client";
import { Alert, applyTheme, Badge, Button, cx, date, Loading, setTheme } from "@dealerdefense/shared-ui";
import type { NotificationItem } from "@dealerdefense/shared-types";
import { Bell, Calculator, Car, FileSearch, FileText, Gauge, Handshake, LayoutDashboard, Menu, Repeat, Settings, Shield, Store, Tag, UserRound, X } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { mutate } from "swr";
import { post, useApi } from "@/lib/api";
import { useConfig, useMe } from "@/lib/hooks";
import { Wordmark } from "./wordmark";

const NAV = [
  { title: "Find", items: [["/dashboard", "Dashboard", LayoutDashboard], ["/discover", "Find a vehicle", Car], ["/pricing", "Price check", Tag], ["/dealerships", "Dealerships", Store]] },
  { title: "Deal", items: [["/negotiations", "Negotiations", Handshake], ["/documents", "Document auditor", FileSearch], ["/financing", "Financing", Calculator], ["/trade-in", "Trade-in", Repeat], ["/reports", "Reports", FileText]] },
  { title: "You", items: [["/settings", "Settings", Settings], ["/account", "Account and plan", UserRound]] },
] as const;

function Nav({ admin, onNavigate }: { admin: boolean; onNavigate?: () => void }) {
  const path = usePathname();
  const link = (href: string, label: string, Icon: typeof Gauge) => {
    const on = path === href || path.startsWith(`${href}/`) || (href === "/discover" && path.startsWith("/vehicles"));
    return (
      <li key={href}>
        <Link href={href} onClick={onNavigate} aria-current={on ? "page" : undefined} className={cx("flex min-h-10 items-center gap-3 rounded-md px-3 font-medium", on ? "bg-accent-soft text-ink" : "text-muted hover:bg-raised hover:text-ink")}>
          <Icon aria-hidden className={cx("size-[1.15rem]", on && "text-accent")} />{label}
        </Link>
      </li>
    );
  };
  return (
    <nav aria-label="Main" className="space-y-5">
      {NAV.map((g) => (
        <div key={g.title}>
          <p className="mb-1 px-3 text-sm text-muted" id={`nav-${g.title}`}>{g.title}</p>
          <ul aria-labelledby={`nav-${g.title}`} className="space-y-0.5">
            {g.items.map(([h, l, I]) => link(h, l, I))}
            {g.title === "You" && admin && link("/admin", "Administration", Shield)}
          </ul>
        </div>
      ))}
    </nav>
  );
}

function Notifications() {
  const { data, mutate: reload } = useApi<NotificationItem[]>("/notifications", { refreshInterval: 20_000 });
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const unread = data?.filter((n) => !n.read_at).length ?? 0;
  useEffect(() => {
    if (!open) return;
    const close = (e: Event) => { if (e instanceof KeyboardEvent ? e.key === "Escape" : !box.current?.contains(e.target as Node)) setOpen(false); };
    document.addEventListener("pointerdown", close);
    document.addEventListener("keydown", close);
    return () => { document.removeEventListener("pointerdown", close); document.removeEventListener("keydown", close); };
  }, [open]);
  return (
    <div ref={box} className="relative">
      <button type="button" aria-expanded={open} aria-label={unread ? `Notifications, ${unread} unread` : "Notifications"} onClick={() => setOpen(!open)} className="relative rounded-md p-2.5 hover:bg-raised">
        <Bell aria-hidden className="size-5" />
        {unread > 0 && <span aria-hidden className="num absolute top-0.5 right-0.5 min-w-4 rounded-full bg-accent-fill px-1 text-center text-[0.7rem] leading-4 font-semibold text-white">{unread > 9 ? "9+" : unread}</span>}
      </button>
      {open && (
        <div className="absolute right-0 z-30 mt-2 max-h-[70dvh] w-[min(24rem,calc(100vw-2rem))] overflow-y-auto rounded-lg border border-line-strong bg-surface">
          <div className="flex items-center justify-between border-b border-line px-4 py-2">
            <p className="font-head text-lg font-semibold">Notifications</p>
            {unread > 0 && <Button variant="quiet" onClick={async () => { await post("/notifications/read"); await reload(); }}>Mark all read</Button>}
          </div>
          {!data?.length && <p className="p-4 text-muted">Dealer replies, price drops and messages to approve show up here.</p>}
          <ul className="divide-y divide-line">
            {data?.map((n) => (
              <li key={n.id}>
                <Link href={n.link ?? "/dashboard"} onClick={() => setOpen(false)} className="block px-4 py-3 hover:bg-raised">
                  <span className="flex items-start justify-between gap-3"><span className={cx(!n.read_at && "font-semibold")}>{n.title}</span>{n.needs_action && !n.read_at && <Badge tone="warn">To do</Badge>}</span>
                  <span className="block text-sm text-muted">{n.body}</span>
                  <span className="block text-sm text-muted">{date(n.created_at, true)}</span>
                </Link>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

export function AppShell({ children }: { children: ReactNode }) {
  const me = useMe();
  const config = useConfig();
  const router = useRouter();
  const path = usePathname();
  const [menu, setMenu] = useState(false);
  const { data: note } = useApi<{ text: string }>(me.data ? "/announcement" : null);
  const theme = me.data?.user.preferences.theme;
  useEffect(() => { if (theme) setTheme(theme); }, [theme]);
  useEffect(() => {
    const mq = matchMedia("(prefers-color-scheme: light)");
    const onChange = () => { if (theme === "system") applyTheme("system"); };
    mq.addEventListener("change", onChange);
    return () => mq.removeEventListener("change", onChange);
  }, [theme]);
  useEffect(() => { if (me.error?.status === 401) router.replace(`/login?next=${encodeURIComponent(path)}`); }, [me.error, router, path]);

  if (!me.data) {
    return <main className="mx-auto max-w-lg p-6">{me.error && me.error.status !== 401 ? <Alert tone="bad" live title="DealerDefense could not be reached" action={<Button variant="secondary" onClick={() => me.mutate()}>Try again</Button>}>{me.error.message}</Alert> : <Loading label="Opening DealerDefense" />}</main>;
  }
  const signOut = async () => {
    await post("/auth/logout").catch(() => undefined);
    await mutate(() => true, undefined, { revalidate: false });
    window.location.assign("/login");
  };
  const admin = me.data.user.role === "admin";
  return (
    <div className="lg:grid lg:min-h-dvh lg:grid-cols-[15rem_minmax(0,1fr)]">
      <a href="#main" className="sr-only z-50 rounded-md bg-accent-fill px-4 py-2 text-white focus:not-sr-only focus:fixed focus:top-3 focus:left-3">Skip to content</a>
      <aside className="hidden border-r border-line bg-surface lg:block">
        <div className="sticky top-0 flex h-dvh flex-col gap-6 overflow-y-auto p-3 pt-5">
          <Link href="/dashboard" className="px-3"><Wordmark /></Link>
          <Nav admin={admin} />
        </div>
      </aside>
      <div className="min-w-0">
        <header className="sticky top-0 z-20 flex h-14 items-center gap-2 border-b border-line bg-bg px-3 sm:px-6">
          <button type="button" className="rounded-md p-2.5 hover:bg-raised lg:hidden" aria-expanded={menu} aria-controls="mobile-menu" aria-label={menu ? "Close menu" : "Open menu"} onClick={() => setMenu(!menu)}>{menu ? <X aria-hidden className="size-5" /> : <Menu aria-hidden className="size-5" />}</button>
          <Link href="/dashboard" className="lg:hidden"><Wordmark /></Link>
          <div className="ml-auto flex items-center gap-1">
            <Notifications />
            <Button variant="quiet" onClick={signOut}>Sign out</Button>
          </div>
        </header>
        {menu && <div id="mobile-menu" className="fixed inset-x-0 top-14 bottom-0 z-20 overflow-y-auto bg-bg p-4 lg:hidden"><Nav admin={admin} onNavigate={() => setMenu(false)} /></div>}
        <main id="main" tabIndex={-1} className="mx-auto w-full max-w-[100rem] p-4 outline-none sm:p-6 xl:p-8">
          {note?.text && <div className="mb-4"><Alert tone="accent">{note.text}</Alert></div>}
          {config?.demo_data && !config.real_inventory && <p className="mb-5 text-sm text-muted">This server uses demonstration data. Cars and dealerships marked <Badge tone="warn">Demo</Badge> are invented, and their replies are simulated.</p>}
          {children}
        </main>
      </div>
    </div>
  );
}
