import { Alert, Badge } from "@dealerdefense/shared-ui";
import Link from "next/link";
import type { ReactNode } from "react";
import { Wordmark } from "./wordmark";

export function Legal({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="mx-auto max-w-3xl px-5 py-6">
      <header className="flex items-center justify-between gap-4"><Link href="/"><Wordmark /></Link><nav aria-label="Legal" className="flex gap-4"><Link className="link" href="/privacy">Privacy</Link><Link className="link" href="/terms">Terms</Link></nav></header>
      <main className="py-10">
        <h1 className="text-4xl">{title}</h1>
        <div className="mt-6"><Alert tone="warn" title="Draft, not yet reviewed by an attorney">This text describes how the software works. Sections marked for legal review must be completed by an attorney before DealerDefense is offered to the public.</Alert></div>
        <div className="mt-8 space-y-8">{children}</div>
      </main>
    </div>
  );
}
export function Section({ id, title, review, children }: { id?: string; title: string; review?: string; children: ReactNode }) {
  return <section id={id} className="scroll-mt-6"><h2 className="flex flex-wrap items-center gap-3 text-2xl">{title}{review && <Badge tone="warn">Legal review</Badge>}</h2><div className="mt-2 space-y-3">{children}</div>{review && <p className="mt-3 border-l-2 border-warn pl-3 text-muted">To review: {review}</p>}</section>;
}
