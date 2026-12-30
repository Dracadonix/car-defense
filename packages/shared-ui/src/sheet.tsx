import type { ReactNode } from "react";
import { chargeClass } from "./display";
import { cx, money, signedMoney, type Num } from "./format";

export interface SheetLine { label: string; amount: Num; group?: string; formula?: string; charge_class?: string | null; note?: ReactNode }

/** An itemized price laid out like the window sticker: every line, then one total. */
export function PriceSheet({ caption, lines, total, totalLabel = "Out-the-door price", footer }: { caption: string; lines: SheetLine[]; total: Num; totalLabel?: string; footer?: ReactNode }) {
  return (
    <div>
      <table className="w-full">
        <caption className="sr-only">{caption}</caption>
        <thead className="sr-only"><tr><th scope="col">Item</th><th scope="col">Amount</th></tr></thead>
        <tbody>
          {lines.map((l, i) => (
            <tr key={`${l.label}-${i}`} className="border-b border-line">
              <th scope="row" className="py-2 pr-4 text-left font-normal">
                {l.label}
                {(chargeClass(l.charge_class) || l.formula) && <span className="block text-sm text-muted">{[chargeClass(l.charge_class), l.formula && l.formula !== "As entered" ? l.formula : null].filter(Boolean).join(". ")}</span>}
                {l.note}
              </th>
              <td className="num py-2 text-right align-top whitespace-nowrap">{i === 0 ? money(l.amount, { cents: true }) : signedMoney(l.amount, { cents: true })}</td>
            </tr>
          ))}
        </tbody>
        <tfoot>
          <tr className="border-t-2 border-ink">
            <th scope="row" className="py-3 pr-4 text-left font-head text-lg font-semibold">{totalLabel}</th>
            <td className={cx("num py-3 text-right font-head text-2xl font-semibold whitespace-nowrap")}>{money(total, { cents: true })}</td>
          </tr>
        </tfoot>
      </table>
      {footer}
    </div>
  );
}
