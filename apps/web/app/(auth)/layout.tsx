import Link from "next/link";
import type { ReactNode } from "react";
import { Wordmark } from "@/components/wordmark";

export default function Layout({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-dvh flex-col">
      <header className="p-5"><Link href="/"><Wordmark /></Link></header>
      <main className="mx-auto w-full max-w-md flex-1 px-5 pt-[6vh] pb-12">{children}</main>
      <footer className="flex gap-5 p-5 text-sm text-muted"><Link href="/privacy" className="hover:text-ink">Privacy</Link><Link href="/terms" className="hover:text-ink">Terms</Link></footer>
    </div>
  );
}
