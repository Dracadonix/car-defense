import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { buttonClass, DataTable, DealRail, FindingList, integer, LineChart, money, MoneyField, PriceSheet, SourceTag, sentence, signedMoney, spread, toNumber } from "../src";

describe("formatting", () => {
  it("never turns a missing amount into zero", () => {
    expect(money(null)).toBe("Unknown");
    expect(money("", { empty: "No price" })).toBe("No price");
    expect(toNumber("abc")).toBeNull();
    expect(integer(undefined)).toBe("Unknown");
  });
  it("formats amounts", () => {
    expect(money("31250.5")).toBe("$31,251");
    expect(money("31250.5", { cents: true })).toBe("$31,250.50");
    expect(signedMoney(-300)).toBe("-$300");
    expect(signedMoney(300)).toBe("+$300");
    expect(sentence("bounded_autonomy")).toBe("Bounded autonomy");
  });
});

it("spreads crowded chart labels without changing their order", () => {
  const out = spread([10, 11, 12], 12);
  expect(out[1]! - out[0]!).toBeGreaterThanOrEqual(12 - 1e-9);
  expect(out[2]! - out[1]!).toBeGreaterThanOrEqual(12 - 1e-9);
});

it("lists every line and the total of a price sheet", () => {
  render(<PriceSheet caption="Quote" total="31000" lines={[{ label: "Vehicle price", amount: "30000" }, { label: "Paint protection", amount: "1000", charge_class: "optional_product" }]} />);
  const table = screen.getByRole("table", { name: "Quote" });
  expect(within(table).getByRole("rowheader", { name: /Paint protection/ }).textContent).toContain("Optional product");
  expect(within(table).getByText("$31,000.00")).toBeTruthy();
});

it("shows the evidence and the question behind a warning", () => {
  render(<FindingList findings={[{ code: "x", severity: "medium", title: "VIN etching", explanation: "Optional.", evidence: [{ quote: "VIN etch $299", page: 2 }], question: "Please remove it.", uncertain: true }]} />);
  expect(screen.getByText(/VIN etch \$299/).textContent).toContain("Page 2");
  expect(screen.getByText("Please remove it.")).toBeTruthy();
  expect(screen.getByText("Sources disagree")).toBeTruthy();
});

it("treats an unknown source as unknown, not verified", () => {
  render(<SourceTag level="made_up" />);
  expect(screen.getByText("Unknown")).toBeTruthy();
});

it("draws nothing when a chart has too little data", () => {
  expect(render(<DealRail caption="c" marks={[{ label: "Offer", value: null, kind: "offer" }, { label: "Max", value: 100, kind: "max" }]} />).container.textContent).toBe("");
  expect(render(<LineChart caption="c" xLabel="Month" series={[{ name: "a", points: [{ x: 1, y: 1 }] }]} />).container.textContent).toBe("");
});

it("links hints and errors to their field", () => {
  render(<MoneyField label="Price" hint="Out the door" error="Too high" />);
  const input = screen.getByLabelText("Price");
  expect(input.getAttribute("aria-invalid")).toBe("true");
  for (const id of input.getAttribute("aria-describedby")!.split(" ")) expect(document.getElementById(id)).toBeTruthy();
});

it("keeps table rows reachable by header", () => {
  const click = vi.fn();
  render(<DataTable caption="Offers" rows={[{ d: "A", p: 1 }]} rowKey={(r) => r.d} columns={[{ key: "d", header: "Dealer", rowHeader: true, cell: (r) => r.d }, { key: "p", header: "Price", cell: (r) => <button type="button" onClick={click}>{r.p}</button> }]} />);
  fireEvent.click(screen.getByRole("button", { name: "1" }));
  expect(click).toHaveBeenCalled();
  expect(screen.getByRole("columnheader", { name: "Price" })).toBeTruthy();
  expect(buttonClass("danger")).toContain("text-bad");
});
