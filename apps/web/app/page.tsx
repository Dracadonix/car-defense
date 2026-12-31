import { buttonClass, DealRail, DemoTag, PriceSheet } from "@dealerdefense/shared-ui";
import Link from "next/link";
import { Wordmark } from "@/components/wordmark";

const STEPS = [
  ["Check the price", "Compare the asking price with similar cars for sale. You see every car used, every step of the math and how sure the result is."],
  ["Ask for the full price in writing", "DealerDefense writes to the dealerships you choose and asks for an itemized out-the-door price, so you compare totals instead of monthly payments."],
  ["Negotiate inside your limits", "Approve each message yourself, or let it negotiate up to a maximum you set. It can never accept a deal, pay a deposit or apply for credit."],
  ["Check the contract before you sign", "Upload the purchase agreement. Each charge is compared with the written quote, with the page and wording for every difference."],
];

export default function Home() {
  return (
    <div className="flex min-h-dvh flex-col">
      <header className="mx-auto flex w-full max-w-6xl items-center justify-between gap-4 p-5">
        <Wordmark />
        <nav aria-label="Account" className="flex gap-2"><Link href="/login" className={buttonClass("quiet")}>Sign in</Link><Link href="/register" className={buttonClass("primary", "max-sm:hidden")}>Create account</Link></nav>
      </header>
      <main className="mx-auto w-full max-w-6xl flex-1 px-5">
        <section className="grid items-center gap-10 py-12 lg:grid-cols-[1.1fr_1fr] lg:py-20">
          <div>
            <h1 className="text-5xl leading-[1.05] sm:text-6xl">Know the deal.<br />Control the deal.</h1>
            <p className="mt-5 max-w-[46ch] text-xl text-muted">Buy your next car with the numbers on your side. DealerDefense researches the price, negotiates in writing and checks the contract before you sign.</p>
            <div className="mt-8 flex flex-wrap gap-3"><Link href="/register" className={buttonClass()}>Create a free account</Link><Link href="/login" className={buttonClass("secondary")}>Sign in</Link></div>
          </div>
          <figure className="rounded-lg border border-line bg-surface p-5">
            <figcaption className="mb-3 flex items-center justify-between gap-3"><span className="font-head text-lg font-semibold">A dealer&apos;s quote, line by line</span><DemoTag>Example</DemoTag></figcaption>
            <PriceSheet caption="Example quote" total={33812} lines={[
              { label: "Vehicle price", amount: 29900 }, { label: "Documentation fee", amount: 349, charge_class: "dealer_imposed" }, { label: "Paint protection", amount: 899, charge_class: "optional_product" },
              { label: "VIN etching", amount: 299, charge_class: "optional_product" }, { label: "Sales tax", amount: 1965, charge_class: "legally_required" }, { label: "Title and registration", amount: 400, charge_class: "legally_required" },
            ]} />
            <div className="mt-4"><DealRail caption="Example negotiation" marks={[{ label: "First quote", value: 33812, kind: "first" }, { label: "Offer now", value: 31950, kind: "offer" }, { label: "Your target", value: 31500, kind: "target" }, { label: "Your maximum", value: 32800, kind: "max" }]} /></div>
          </figure>
        </section>
        <section aria-labelledby="how" className="border-t border-line py-12">
          <h2 id="how" className="text-3xl">From first search to signature</h2>
          <ol className="mt-8 grid gap-x-10 gap-y-8 sm:grid-cols-2">
            {STEPS.map(([t, d], i) => <li key={t} className="flex gap-4"><span aria-hidden className="num font-head text-3xl leading-none font-semibold text-accent">{i + 1}</span><div><h3 className="text-xl">{t}</h3><p className="mt-1 max-w-[50ch] text-muted">{d}</p></div></li>)}
          </ol>
        </section>
        <section className="border-t border-line py-12">
          <h2 className="text-3xl">Facts and estimates stay apart</h2>
          <p className="mt-3 max-w-[68ch] text-muted">Every figure says where it comes from: verified, reported by a data provider, advertised by the dealer, estimated or unknown. When there is not enough data to judge a price, DealerDefense tells you so. It gives information, not legal or financial advice.</p>
        </section>
      </main>
      <footer className="mx-auto flex w-full max-w-6xl gap-5 p-5 text-sm text-muted"><Link href="/privacy" className="hover:text-ink">Privacy</Link><Link href="/terms" className="hover:text-ink">Terms</Link></footer>
    </div>
  );
}
