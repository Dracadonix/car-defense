import { Legal, Section } from "@/components/legal";

export const metadata = { title: "Privacy" };
export default function Page() {
  return (
    <Legal title="Privacy policy">
      <Section title="What is collected"><ul className="list-disc space-y-1 pl-5"><li>Your email, name, state and ZIP code, and a one-way hash of your password.</li><li>The cars, searches, buying profiles, negotiations, financing comparisons and trade-ins you save.</li><li>Messages sent to and received from dealerships through DealerDefense.</li><li>Documents you upload and the text read from them. Both are encrypted when stored.</li><li>Sign-in times, the type of device, and security events.</li></ul><p>DealerDefense does not ask for your Social Security number, bank login or card number. Please do not upload a document that shows them. If you do, the parts that look like those numbers are masked before text is sent for AI analysis.</p></Section>
      <Section title="How it is used"><p>To research cars, calculate prices, write and send the messages you allow, check documents, secure your account and keep a record of what was done for you. It is not used for advertising.</p></Section>
      <Section title="Who receives it" review="Service provider agreements, and whether any sharing counts as a sale under state law."><ul className="list-disc space-y-1 pl-5"><li><strong>Dealerships you choose</strong> receive your messages and the name you sign with. They are never told your maximum price.</li><li><strong>Anthropic</strong> processes dealer replies and document text when Claude is turned on. The default model keeps requests for 30 days.</li><li><strong>Stripe</strong> handles payments and holds your card details. DealerDefense does not.</li><li><strong>Vehicle data providers</strong> receive VINs and search terms, not your name.</li><li><strong>The email provider and hosting company</strong> chosen by the operator of this service.</li></ul></Section>
      <Section title="How long it is kept" review="Retention periods for billing and security records."><p>Until you delete it. You can set uploaded documents to be deleted automatically in Settings. Deleting your account removes your data from the live database and file storage. Backups expire on the operator&apos;s schedule.</p></Section>
      <Section title="Your choices"><p>In Account you can download everything held about you or delete your account. In Settings you can correct your details and set document retention.</p></Section>
      <Section title="State privacy rights" review="Notices required by California and other state privacy laws, and by the federal Gramm-Leach-Bliley Act if it applies."><p>[To be completed]</p></Section>
      <Section title="Children" review="Minimum age and wording."><p>DealerDefense is for adults who are buying a vehicle.</p></Section>
      <Section title="Contact" review="Legal name, address and privacy contact of the operator."><p>[To be completed]</p></Section>
    </Legal>
  );
}
