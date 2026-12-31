import { buttonClass } from "@dealerdefense/shared-ui";
import Link from "next/link";
import { Wordmark } from "@/components/wordmark";

export default function NotFound() {
  return <main className="mx-auto max-w-lg px-5 py-20"><Wordmark /><h1 className="mt-10 text-4xl">There is no page here</h1><p className="mt-2 text-muted">The address may be mistyped, or the page may have moved.</p><Link className={buttonClass("primary", "mt-6")} href="/dashboard">Go to your dashboard</Link></main>;
}
