"use client";
import { Badge, DataTable, integer, money, PriceStrip, sentence, type Tone } from "@dealerdefense/shared-ui";
import type { Market } from "@dealerdefense/shared-types";

const tone: Record<string, Tone> = { high: "good", medium: "accent", low: "warn", none: "neutral" };

export function MarketView({ market, price }: { market: Market; price: string | null }) {
  return (
    <div className="space-y-4">
      <div>
        <p className="font-head text-2xl leading-tight font-semibold">{market.headline}</p>
        <p className="mt-2 flex flex-wrap items-center gap-2"><Badge tone={tone[market.confidence.level]}>{sentence(market.confidence.level)} confidence</Badge><span className="text-sm text-muted">{market.sample_size} comparable {market.sample_size === 1 ? "listing" : "listings"}. Asking prices, not sale prices.</span></p>
      </div>
      {market.comparables.length > 0 && <PriceStrip dots={market.comparables.map((c) => ({ id: c.id, value: Number(c.adjusted_price), label: `${c.year} ${c.trim ?? ""}, ${integer(c.mileage)} mi${c.dealer ? `, ${c.dealer}` : ""}` }))} low={market.range_low} high={market.range_high} estimate={market.estimate} subject={price} />}
      <ul className="list-disc space-y-1 pl-5">{[...market.reasons, ...market.notes].map((r) => <li key={r}>{r}</li>)}</ul>
      <details>
        <summary className="link w-fit">How this was worked out</summary>
        <div className="mt-3 space-y-4">
          <ol className="list-decimal space-y-1 pl-5">{market.steps.map((s) => <li key={s}>{s}</li>)}</ol>
          <DataTable caption="What sets the confidence" showCaption rows={market.confidence.factors} rowKey={(f) => f.name} columns={[{ key: "n", header: "Factor", rowHeader: true, cell: (f) => f.name }, { key: "d", header: "Found", cell: (f) => f.detail }, { key: "s", header: "Score", align: "right", cell: (f) => `${Math.round(f.score * 100)}%` }, { key: "w", header: "Weight", align: "right", cell: (f) => `${Math.round(f.weight * 100)}%` }]} />
          {market.comparables.length > 0 && <DataTable caption="Comparable listings used" showCaption rows={market.comparables} rowKey={(c) => c.id} columns={[{ key: "y", header: "Vehicle", rowHeader: true, cell: (c) => `${c.year} ${c.trim ?? ""}` }, { key: "m", header: "Mileage", align: "right", cell: (c) => integer(c.mileage) }, { key: "p", header: "Asking", align: "right", cell: (c) => money(c.price) }, { key: "a", header: "Adjusted", align: "right", cell: (c) => money(c.adjusted_price) }, { key: "d", header: "Dealership", cell: (c) => c.dealer ?? "Unknown" }]} />}
        </div>
      </details>
    </div>
  );
}
