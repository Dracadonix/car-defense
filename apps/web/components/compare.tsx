"use client";
import { Alert, DemoTag, Dialog, integer, Loading, money, sentence } from "@dealerdefense/shared-ui";
import type { Listing, Market } from "@dealerdefense/shared-types";
import Link from "next/link";
import { useEffect, useState, type ReactNode } from "react";
import { errorText, post } from "@/lib/api";
import { carName } from "./common";

type Row = { listing: Listing; market: Omit<Market, "comparables" | "steps"> };

export function CompareDialog({ ids, onClose }: { ids: string[]; onClose: () => void }) {
  const [rows, setRows] = useState<Row[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const key = ids.join(",");
  useEffect(() => { post<Row[]>("/vehicles/compare", { listing_ids: key.split(",") }).then(setRows, (e: unknown) => setError(errorText(e))); }, [key]);
  const line = (label: string, cell: (r: Row) => ReactNode) => <tr key={label} className="border-t border-line"><th scope="row" className="sticky left-0 bg-surface py-2 pr-4 text-left font-normal text-muted">{label}</th>{rows!.map((r) => <td key={r.listing.id} className="min-w-40 py-2 pr-4 align-top">{cell(r)}</td>)}</tr>;
  return (
    <Dialog open onClose={onClose} title="Compare vehicles" wide>
      {error && <Alert tone="bad" live>{error}</Alert>}
      {!rows && !error && <Loading label="Comparing with similar cars" />}
      {rows && (
        <div className="overflow-x-auto" tabIndex={0} role="region" aria-label="Vehicle comparison">
          <table className="w-full">
            <thead><tr><td />{rows.map((r) => <th key={r.listing.id} scope="col" className="py-2 pr-4 text-left align-top"><Link className="link" href={`/vehicles/${r.listing.id}`}>{carName(r.listing)}</Link> {r.listing.is_demo && <DemoTag />}</th>)}</tr></thead>
            <tbody>
              {line("Asking price", (r) => <strong className="num">{money(r.listing.price)}</strong>)}
              {line("Middle of similar cars", (r) => <span className="num">{money(r.market.estimate, { empty: "Not enough data" })}</span>)}
              {line("Finding", (r) => r.market.headline)}
              {line("Confidence", (r) => `${sentence(r.market.confidence.level)}, ${r.market.sample_size} cars`)}
              {line("Mileage", (r) => <span className="num">{integer(r.listing.mileage)}</span>)}
              {line("Condition", (r) => sentence(r.listing.condition))}
              {line("Transmission", (r) => r.listing.transmission ?? "Unknown")}
              {line("Drivetrain", (r) => r.listing.drivetrain ?? "Unknown")}
              {line("Days listed", (r) => <span className="num">{integer(r.listing.days_on_market)}</span>)}
              {line("Dealership", (r) => r.listing.dealership?.name ?? "Unknown")}
              {line("Distance", (r) => (r.listing.distance != null ? `${r.listing.distance} mi` : "Unknown"))}
            </tbody>
          </table>
        </div>
      )}
    </Dialog>
  );
}
