import { Legal, Section } from "@/components/legal";

export const metadata = { title: "Terms" };
export default function Page() {
  return (
    <Legal title="Terms of service">
      <Section title="What DealerDefense does"><p>It gives you research, calculations, draft messages and document checks for a vehicle purchase. You make every decision to buy, sign or pay.</p></Section>
      <Section title="What it is not" review="Whether any feature needs an auto broker, buyer agent, credit or other license in each state."><p>It is not a law firm, lender, credit repair service, vehicle broker or dealership. Nothing here is legal, tax or financial advice. Estimates can be wrong, and tax and fee rules change.</p></Section>
      <Section id="agent" title="The negotiation agent" review="Agency, authority to communicate for a consumer, automated-communication disclosure and consent rules, and liability.">
        <p>When you turn on bounded autonomy, you authorize DealerDefense to send messages to the dealerships you choose, through the channels you choose, until the date you set.</p>
        <p>It may ask for prices and itemized quotes, ask questions, make counteroffers up to your maximum, ask for optional products to be removed, compare offers and decline offers over your limit.</p>
        <p>It may not accept an agreement, sign, apply for credit, submit a financing application, pay, agree to a deposit, share Social Security or bank details, or misrepresent you. An offer in a message is an invitation to continue in writing. It is not acceptance of a contract.</p>
        <p>Each message tells the dealership that it comes from an automated assistant. When an offer nears your maximum, the agent stops and asks you. You can pause or cancel at any time, but a message already sent cannot be recalled.</p>
      </Section>
      <Section title="Your responsibilities"><p>Give accurate information, upload only documents you may share, and contact only dealerships you truly want to deal with. Do not use the service to harass anyone or to misstate who you are.</p></Section>
      <Section title="Vehicle and price information"><p>Listings come from data providers, from dealers or from you. Each value shows its source. Items marked Demo or Simulated are invented and must not be relied on.</p></Section>
      <Section title="Plans and payment" review="Automatic renewal disclosures, refunds, taxes and cancellation rules by state."><p>Paid plans renew monthly through Stripe until you cancel. You can cancel under Manage billing.</p></Section>
      <Section title="Warranties and liability" review="All wording."><p>[To be completed]</p></Section>
      <Section title="Disputes and governing law" review="All wording."><p>[To be completed]</p></Section>
      <Section title="Operator and contact" review="Legal name and address."><p>[To be completed]</p></Section>
    </Legal>
  );
}
