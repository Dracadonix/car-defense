"use client";
import { Button, Dialog, MoneyField, SelectField, TextField } from "@dealerdefense/shared-ui";
import type { DealerRow, Listing } from "@dealerdefense/shared-types";
import { useRouter } from "next/navigation";
import type { FormEvent } from "react";
import { post, refresh, useApi } from "@/lib/api";
import { amount, compact, formValues, int, useAction } from "@/lib/hooks";
import { ErrorNote } from "./common";

export function AddVehicle({ open, onClose }: { open: boolean; onClose: () => void }) {
  const router = useRouter();
  const a = useAction();
  const dealers = useApi<DealerRow[]>(open ? "/dealerships" : null);
  const mine = dealers.data?.filter((d) => d.editable) ?? [];
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const v = formValues(e.currentTarget);
    void a.run("add", async () => {
      const l = await post<Listing>("/vehicles", compact({ ...v, vin: v.vin?.toUpperCase(), year: int(v.year), mileage: int(v.mileage), price: amount(v.price), msrp: amount(v.msrp) }));
      await refresh("/saved-vehicles");
      router.push(`/vehicles/${l.id}`);
    });
  };
  return (
    <Dialog open={open} onClose={onClose} title="Add a vehicle">
      <form onSubmit={submit} className="space-y-4">
        <p className="text-muted">Copy the details from any listing or window sticker. They are marked as entered by you.</p>
        <div className="grid grid-cols-2 gap-3">
          <TextField label="Year" name="year" required inputMode="numeric" pattern="\d{4}" />
          <TextField label="Make" name="make" required maxLength={60} />
          <TextField label="Model" name="model" required maxLength={80} />
          <TextField label="Trim" name="trim" maxLength={120} />
          <SelectField label="Condition" name="condition" defaultValue="used"><option value="new">New</option><option value="used">Used</option><option value="certified">Certified</option></SelectField>
          <TextField label="Mileage" name="mileage" inputMode="numeric" />
          <MoneyField label="Advertised price" name="price" />
          <MoneyField label="MSRP" name="msrp" />
          <TextField label="VIN" name="vin" pattern="[A-HJ-NPR-Za-hj-npr-z0-9]{17}" title="17 letters and digits, without I, O or Q" className="col-span-2" />
          <TextField label="Link to the listing" name="listing_url" type="url" pattern="https?://.+" className="col-span-2" />
          <SelectField label="Dealership" name="dealership_id" className="col-span-2" hint="Add a dealership on the Dealerships page to link it here."><option value="">Not linked</option>{mine.map((d) => <option key={d.dealership.id} value={d.dealership.id}>{d.dealership.name}</option>)}</SelectField>
        </div>
        <ErrorNote error={a.error} />
        <div className="flex justify-end gap-2"><Button variant="secondary" onClick={onClose}>Cancel</Button><Button type="submit" busy={a.busy === "add"}>Add vehicle</Button></div>
      </form>
    </Dialog>
  );
}
