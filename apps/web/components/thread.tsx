"use client";
import { Alert, Badge, Button, cx, date, DealRail, DemoTag, Dialog, FindingList, MoneyField, money, PriceSheet, SelectField, sentence, TextArea, TextField, type RailMark, type Tone } from "@dealerdefense/shared-ui";
import type { Message, Negotiation, Thread } from "@dealerdefense/shared-types";
import { useState, type FormEvent } from "react";
import { post } from "@/lib/api";
import { amount, formValues, useAction } from "@/lib/hooks";
import { ErrorNote } from "./common";

const THREAD: Record<string, { label: string; tone: Tone }> = {
  not_contacted: { label: "Not contacted", tone: "neutral" }, awaiting_dealer: { label: "Waiting for the dealer", tone: "neutral" }, awaiting_user: { label: "Waiting for you", tone: "warn" }, dealer_replied: { label: "Dealer replied", tone: "accent" },
  offer_acceptable: { label: "Meets your target", tone: "good" }, declined: { label: "Declined", tone: "neutral" }, closed: { label: "Closed", tone: "neutral" },
};
const STATUS: Record<string, { label: string; tone: Tone }> = {
  draft: { label: "Draft, not sent", tone: "neutral" }, pending_approval: { label: "Needs your approval", tone: "warn" }, approved: { label: "Approved", tone: "accent" }, ready_to_send: { label: "Ready for you to send", tone: "warn" }, queued: { label: "Sending", tone: "accent" }, sending: { label: "Sending", tone: "accent" },
  sent: { label: "Sent", tone: "good" }, failed: { label: "Not delivered", tone: "bad" }, rejected: { label: "Not sent", tone: "neutral" }, blocked: { label: "Blocked by your limits", tone: "bad" }, received: { label: "Received", tone: "neutral" },
};
const WHO: Record<string, string> = { claude: "Written by Claude", rules: "Written by the rules engine", user: "Written by you" };

function Bubble({ m, dealer, live, reload }: { m: Message; dealer: string; live: boolean; reload: () => Promise<unknown> }) {
  const a = useAction();
  const [editing, setEditing] = useState(false);
  const [copied, setCopied] = useState(false);
  const inbound = m.direction === "inbound";
  const s = STATUS[m.status] ?? { label: sentence(m.status), tone: "neutral" as Tone };
  const act = (name: string, path: string, body?: unknown) => a.run(name, async () => { await post(path, body); setEditing(false); await reload(); });
  const save = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const v = formValues(e.currentTarget);
    void act("approve", `/messages/${m.id}/approve`, { subject: v.subject, body: v.body, ...(m.offer_otd !== null ? { offer_otd: amount(v.offer) } : {}) });
  };
  const muted = ["rejected", "blocked"].includes(m.status);
  const text = m.full_text ?? m.body;
  return (
    <li className={cx("rounded-md border p-4", inbound ? "border-line bg-raised" : "border-line", m.status === "pending_approval" && "border-warn")}>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-muted">
        <span className="font-medium text-ink">{inbound ? dealer : "To the dealer"}</span>
        {m.is_simulated && <DemoTag>Simulated</DemoTag>}
        <Badge tone={s.tone}>{s.label}</Badge>
        {m.offer_otd && <span>Offers <strong className="num text-ink">{money(m.offer_otd)}</strong></span>}
        <time dateTime={m.sent_at ?? m.created_at} className="ml-auto">{date(m.sent_at ?? m.created_at, true)}</time>
      </div>
      {editing ? (
        <form onSubmit={save} className="mt-3 space-y-3">
          <TextField label="Subject" name="subject" required maxLength={300} defaultValue={m.subject ?? ""} />
          <TextArea label="Message" name="body" required maxLength={6000} rows={9} defaultValue={m.body} hint="Your signature and the assistant notice are added when it is sent." />
          {m.offer_otd !== null && <MoneyField label="Offer, out the door" name="offer" required defaultValue={m.offer_otd} hint="Keep this the same as the amount in the message." />}
          <ErrorNote error={a.error} />
          <div className="flex flex-wrap gap-2"><Button type="submit" busy={a.busy === "approve"}>Approve and send</Button><Button variant="secondary" onClick={() => setEditing(false)}>Cancel</Button></div>
        </form>
      ) : (
        <>
          {m.subject && <p className={cx("mt-2 font-medium", muted && "text-muted")}>{m.subject}</p>}
          {muted ? <details className="mt-1"><summary className="link w-fit text-sm">Show the message</summary><p className="mt-1 whitespace-pre-line text-muted">{m.body}</p></details> : <p className="mt-1 max-w-[75ch] break-words whitespace-pre-line">{["pending_approval", "ready_to_send"].includes(m.status) ? text : m.body}</p>}
          {!inbound && (m.policy.reason || m.policy.reasons?.length) && (
            <div className="mt-3 border-l-2 border-line-strong pl-3 text-[0.95rem] text-muted">
              {m.policy.reason && <p>Why: {m.policy.reason}</p>}
              {m.status !== "sent" && m.policy.reasons?.map((r) => <p key={r}>{r}</p>)}
              <p className="text-sm">{WHO[m.author] ?? m.author}{m.policy.edited ? ", edited by you" : ""}</p>
            </div>
          )}
          {inbound && !m.analysis.processed && <p className="mt-2 text-sm text-muted">Being analyzed.</p>}
          {inbound && m.analysis.sender_mismatch && <div className="mt-3"><Alert tone="warn">This came from an address that is not the dealership&apos;s. Check who sent it.</Alert></div>}
          {inbound && !!m.analysis.injection_signals?.length && <div className="mt-3"><Alert tone="warn">This contains wording aimed at an AI assistant. It was ignored, and automatic sending stopped.</Alert></div>}
          {inbound && !!m.analysis.findings?.length && <details className="mt-3"><summary className="link w-fit">{m.analysis.findings.length} {m.analysis.findings.length === 1 ? "point" : "points"} worth checking</summary><div className="mt-3"><FindingList findings={m.analysis.findings} /></div></details>}
          {m.error && m.status !== "rejected" && <p className="mt-2 text-bad">{m.error}</p>}
          <div className="mt-3 space-y-3 empty:hidden">
            <ErrorNote error={a.error} />
            {m.status === "pending_approval" && (live ? <div className="flex flex-wrap gap-2"><Button busy={a.busy === "approve"} onClick={() => act("approve", `/messages/${m.id}/approve`, {})}>Approve and send</Button><Button variant="secondary" onClick={() => { a.setError(null); setEditing(true); }}>Edit first</Button><Button variant="quiet" busy={a.busy === "reject"} onClick={() => act("reject", `/messages/${m.id}/reject`)}>Do not send</Button></div> : <p className="text-sm text-muted">Start the negotiation to send this.</p>)}
            {m.status === "ready_to_send" && <div className="flex flex-wrap gap-2"><Button variant="secondary" onClick={() => a.run("copy", async () => { await navigator.clipboard.writeText(`${m.subject ?? ""}\n\n${text}`); setCopied(true); })}>{copied ? "Copied" : "Copy message"}</Button><Button busy={a.busy === "sent"} onClick={() => act("sent", `/messages/${m.id}/sent`)}>I sent it</Button><Button variant="quiet" busy={a.busy === "reject"} onClick={() => act("reject", `/messages/${m.id}/reject`)}>Discard</Button></div>}
          </div>
        </>
      )}
    </li>
  );
}

export function railMarks(n: Pick<Negotiation, "target_otd" | "max_otd">, t: Pick<Thread, "initial_otd" | "current_otd" | "requested_otd">): RailMark[] {
  const same = Number(t.initial_otd) === Number(t.current_otd);
  return [
    ...(same ? [] : [{ label: "First quote", value: t.initial_otd, kind: "first" as const }]),
    { label: "Offer now", value: t.current_otd, kind: "offer" }, ...(t.current_otd ? [{ label: "Your last offer", value: t.requested_otd, kind: "counter" as const }] : []),
    { label: "Your target", value: n.target_otd, kind: "target" }, { label: "Your maximum", value: n.max_otd, kind: "max" },
  ];
}

function WriteDialog({ n, t, onClose, reload }: { n: Negotiation; t: Thread; onClose: () => void; reload: () => Promise<unknown> }) {
  const a = useAction();
  const [type, setType] = useState("ask_clarification");
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const v = formValues(e.currentTarget);
    void a.run("write", async () => { await post(`/negotiations/${n.id}/threads/${t.id}/messages`, { action_type: type, subject: v.subject, body: v.body, offer_otd: type === "counter_offer" ? amount(v.offer) : null }); await reload(); onClose(); });
  };
  return (
    <Dialog open onClose={onClose} title={`Write to ${t.dealership.name}`}>
      <form onSubmit={submit} className="space-y-4">
        <SelectField label="Purpose" value={type} onChange={(e) => setType(e.target.value)}><option value="ask_clarification">Ask a question</option><option value="request_quote">Ask for a written price</option><option value="request_removal">Ask to remove charges</option><option value="counter_offer">Make a counteroffer</option><option value="decline_offer">Decline</option></SelectField>
        {type === "counter_offer" && <MoneyField label="Offer, out the door" name="offer" required />}
        <TextField label="Subject" name="subject" required maxLength={300} defaultValue={n.title} />
        <TextArea label="Message" name="body" required maxLength={6000} rows={8} hint="You approve it once more before it goes out." />
        <ErrorNote error={a.error} />
        <div className="flex justify-end"><Button type="submit" busy={a.busy === "write"}>Save for approval</Button></div>
      </form>
    </Dialog>
  );
}

function ReplyDialog({ n, t, onClose, reload }: { n: Negotiation; t: Thread; onClose: () => void; reload: () => Promise<unknown> }) {
  const a = useAction();
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const v = formValues(e.currentTarget);
    void a.run("reply", async () => { await post(`/negotiations/${n.id}/threads/${t.id}/replies`, { body: v.body }); await reload(); onClose(); });
  };
  return <Dialog open onClose={onClose} title={`Reply from ${t.dealership.name}`}><form onSubmit={submit} className="space-y-4"><TextArea label="Paste the reply" name="body" required maxLength={20000} rows={10} hint="Email, text message or notes from a call. Prices and charges are picked out for you." /><ErrorNote error={a.error} /><div className="flex justify-end"><Button type="submit" busy={a.busy === "reply"}>Add reply</Button></div></form></Dialog>;
}

export function ThreadView({ n, t, reload }: { n: Negotiation; t: Thread; reload: () => Promise<unknown> }) {
  const a = useAction();
  const [dialog, setDialog] = useState<"write" | "reply" | null>(null);
  const s = THREAD[t.status] ?? { label: sentence(t.status), tone: "neutral" as Tone };
  const quote = t.quotes.filter((q) => q.otd_price).at(-1);
  const live = n.status === "active";
  const open = live || n.status === "paused";
  const lines = quote ? [...(quote.vehicle_price ? [{ label: "Vehicle price", amount: quote.vehicle_price }] : []), ...quote.line_items] : [];
  const pending = t.messages.some((m) => ["pending_approval", "ready_to_send"].includes(m.status));
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center gap-3"><Badge tone={s.tone}>{s.label}</Badge>{t.dealership.is_demo && <DemoTag>Simulated dealership</DemoTag>}<span className="text-muted">Advertised at {money(t.advertised_price)}</span></div>
      <DealRail caption={`${t.dealership.name} against your limits`} marks={railMarks(n, t)} />
      {quote && lines.length > 0 && <details><summary className="link w-fit">Latest written quote, line by line</summary><div className="mt-2 max-w-xl"><PriceSheet caption={`Quote from ${t.dealership.name}`} lines={lines} total={quote.otd_price} /></div></details>}
      {t.dealer_claims.length > 0 && <details><summary className="link w-fit">What the dealer has claimed</summary><ul className="mt-2 space-y-2">{t.dealer_claims.map((c, i) => <li key={i}>{c.claim}<blockquote className="border-l-2 border-line-strong pl-3 text-[0.95rem] text-muted">{c.quote}</blockquote></li>)}</ul></details>}
      {t.outstanding_questions.length > 0 && <Alert tone="neutral" title="The dealer is asking"><ul className="list-disc pl-5">{t.outstanding_questions.map((q) => <li key={q}>{q}</li>)}</ul></Alert>}
      {t.messages.length ? <ol className="space-y-3">{t.messages.map((m) => <Bubble key={m.id} m={m} dealer={t.dealership.name} live={live} reload={reload} />)}</ol> : <p className="text-muted">No messages yet.{n.status === "draft" ? " Start the negotiation to prepare the first one." : ""}</p>}
      <ErrorNote error={a.error} />
      {open && (
        <div className="flex flex-wrap gap-2 border-t border-line pt-4">
          {live && !pending && <Button variant="secondary" busy={a.busy === "next"} onClick={() => a.run("next", async () => { await post(`/negotiations/${n.id}/threads/${t.id}/advance`); await reload(); })}>Prepare the next step</Button>}
          <Button variant="secondary" onClick={() => setDialog("write")}>Write a message</Button>
          {!t.dealership.is_demo && <Button variant="secondary" onClick={() => setDialog("reply")}>Add a dealer reply</Button>}
        </div>
      )}
      {dialog === "write" && <WriteDialog n={n} t={t} onClose={() => setDialog(null)} reload={reload} />}
      {dialog === "reply" && <ReplyDialog n={n} t={t} onClose={() => setDialog(null)} reload={reload} />}
    </div>
  );
}
