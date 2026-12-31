export function Wordmark({ large }: { large?: boolean }) {
  return (
    <span className={`inline-flex items-center gap-2.5 font-head font-semibold whitespace-nowrap ${large ? "text-2xl" : "text-xl"}`}>
      <svg aria-hidden viewBox="0 0 20 20" className={large ? "size-7" : "size-6"}><path d="M1 3h18M1 10h11M1 17h18" stroke="currentColor" strokeWidth="2.4" /><path d="M16 6v8" stroke="var(--series-1)" strokeWidth="3.4" /></svg>
      DealerDefense
    </span>
  );
}
