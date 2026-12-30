"""Unit tests for pricing, tax, finance, lease, market, fees and trade-in. Expected values are worked by hand."""

from datetime import UTC, date, datetime
from decimal import Decimal as D

import pytest
from pydantic import ValidationError

from dealerdefense.services import finance as fin
from dealerdefense.services.detection import compare_prices, scan_charges, scan_text
from dealerdefense.services.fees import classify_charge
from dealerdefense.services.market import Comp, Subject, analyze_market
from dealerdefense.services.pricing import ChargeIn, OtdInput, calculate_otd
from dealerdefense.services.state_rules import check_doc_fee, rules, trade_in_tax_credit
from dealerdefense.services.tradein import TradeOffer, evaluate_trade_in


class TestOtd:
    def test_full_example(self):
        r = calculate_otd(OtdInput(vehicle_price=30000, doc_fee=200, registration=300, state="TX", local_tax_rate=0, trade_in_allowance=10000, charges=[ChargeIn(label="Nitrogen", amount=199)]))
        # (30000 + 200 + 199 - 10000) x 6.25% = 1274.94 (half up); 30000 + 200 + 199 + 300 + 1274.94
        assert r["tax"] == D("1274.94")
        assert r["otd_price"] == D("31973.94")
        assert r["balance_due"] == D("21973.94")
        assert r["optional_or_negotiable_total"] == D("199.00")

    def test_lines_always_sum_to_total(self):
        r = calculate_otd(OtdInput(vehicle_price="28431.17", dealer_discount="500.10", manufacturer_incentives=1000, doc_fee="85", registration="411.33", state="CA", local_tax_rate="0.0225", delivery=99))
        assert sum(line["amount"] for line in r["lines"]) == r["otd_price"]

    def test_california_taxes_full_price_with_trade(self):
        with_trade = calculate_otd(OtdInput(vehicle_price=20000, state="CA", trade_in_allowance=5000))
        assert with_trade["tax"] == D("1450.00")
        assert with_trade["trade_in_tax_credit"] == 0

    def test_michigan_credit_cap(self):
        assert trade_in_tax_credit("MI", D(20000), date(2026, 5, 1))[0] == D(12000)
        credit, note = trade_in_tax_credit("MI", D(20000), date(2027, 5, 1))
        assert credit == D(12000) and "not in our data" in note

    def test_south_carolina_tax_cap(self):
        assert calculate_otd(OtdInput(vehicle_price=40000, state="SC"))["tax"] == D("500.00")

    def test_connecticut_higher_rate(self):
        assert calculate_otd(OtdInput(vehicle_price=50000, state="CT"))["tax"] == D("3175.00")
        assert calculate_otd(OtdInput(vehicle_price=60000, state="CT"))["tax"] == D("4650.00")

    def test_unknown_rate_is_not_zero_tax(self):
        r = calculate_otd(OtdInput(vehicle_price=30000, state="DC"))
        assert r["tax_included"] is False
        assert any("NOT included" in a for a in r["assumptions"])
        assert calculate_otd(OtdInput(vehicle_price=30000, state="DC", tax_rate_override="0.08"))["tax"] == D("2400.00")

    def test_incentives_do_not_reduce_tax_by_default(self):
        a = calculate_otd(OtdInput(vehicle_price=30000, manufacturer_incentives=2000, state="TX"))
        b = calculate_otd(OtdInput(vehicle_price=30000, manufacturer_incentives=2000, incentives_reduce_tax=True, state="TX"))
        assert a["tax"] - b["tax"] == D("125.00")

    def test_negative_equity(self):
        r = calculate_otd(OtdInput(vehicle_price=30000, state="OR", trade_in_allowance=8000, trade_in_payoff=11000))
        assert r["trade_in"]["negative_equity"] == D("3000.00")
        assert r["balance_due"] == D("33000.00")

    def test_rejects_bad_input(self):
        for bad in ({"vehicle_price": 0}, {"vehicle_price": 1, "doc_fee": -1}, {"vehicle_price": "NaN"}, {"vehicle_price": 1, "tax_rate_override": 7}):
            with pytest.raises(ValidationError):
                OtdInput(**bad)

    def test_every_state_present_with_sources(self):
        assert len(rules()["states"]) == 51
        assert rules()["sources"] and rules()["as_of"]


class TestDocFee:
    @pytest.mark.parametrize(("state", "amount", "status"), [("CA", 85, "within_cap"), ("CA", 86, "over_cap"), ("NY", 175, "within_cap"), ("FL", 999, "no_cap"), ("MN", 200, "uncertain"), ("MN", 351, "over_cap"), ("OH", 387, "uncertain"), (None, 85, "unknown")])
    def test_status(self, state, amount, status):
        assert check_doc_fee(state, D(amount))["status"] == status


class TestFinance:
    def test_payment_reference_values(self):
        assert fin.payment(D(30000), D(6), 60) == D("579.98")
        assert fin.payment(D(25000), D("4.5"), 48) == D("570.09")
        assert fin.payment(D(12000), D(0), 48) == D("250.00")

    def test_schedule_ends_at_zero_and_balances(self):
        rows, interest = fin.amortize(D("27850.55"), D("7.24"), 72)
        assert rows[-1]["balance"] == 0
        assert sum(r["principal"] for r in rows) == D("27850.55")
        assert sum(r["interest"] for r in rows) == interest

    def test_implied_apr_round_trip(self):
        assert abs(fin.implied_apr(D(30000), fin.payment(D(30000), D("8.9"), 72), 72) - D("8.9")) <= D("0.02")
        assert fin.implied_apr(D(30000), D(100), 60) is None

    def test_packed_payment_is_flagged(self):
        r = fin.analyze_loan(fin.LoanInput(purchase_total=30000, apr=6, term_months=60, quoted_payment="625"))
        c = r["payment_check"]
        assert c["difference_per_month"] == D("45.02")
        assert D(2300) < c["implied_extra_principal"] < D(2360)
        assert c["implied_apr"] > 6

    def test_negative_equity_adds_to_loan(self):
        r = fin.analyze_loan(fin.LoanInput(purchase_total=30000, trade_equity=-2500, down_payment=1000, apr=5, term_months=60))
        assert r["amount_financed"] == D("31500.00")
        assert any("rolled into" in w for w in r["warnings"])

    def test_lease(self):
        r = fin.analyze_lease(fin.LeaseInput(msrp=40000, negotiated_price=38000, residual_percent=60, money_factor="0.00125", term_months=36, acquisition_fee=0, expected_miles_per_year=15000, disposition_fee=395))
        assert r["residual_value"] == D("24000.00")
        assert r["monthly_depreciation"] == D("388.89")
        assert r["monthly_rent_charge"] == D("77.50")
        assert r["monthly_payment"] == D("466.39")
        assert r["apr_equivalent"] == D("3.00")
        assert r["excess_miles"] == 9000 and r["mileage_penalty"] == D("2250.00")
        assert r["total_cost"] == D("466.39") * 36 + 395 + 2250

    def test_money_factor_conversion(self):
        assert fin.money_factor_to_apr(D("0.0025")) == D(6)
        assert fin.apr_to_money_factor(D(6)) == D("0.0025")

    def test_comparison_ranks_by_total_not_payment(self):
        r = fin.compare([fin.LoanInput(label="Short", purchase_total=30000, apr=5, term_months=36), fin.LoanInput(label="Long", purchase_total=30000, apr=7, term_months=84)])
        assert r["ranking"] == ["Short", "Long"]
        assert any("lowest payment but costs" in n for n in r["notes"])

    def test_refinance_that_costs_more(self):
        r = fin.analyze_refinance(fin.RefinanceInput(balance=15000, current_apr=6, remaining_months=30, new_apr="5.5", new_term_months=72))
        assert r["monthly_payment"] < r["current_payment"]
        assert r["lifetime_saving"] < 0 and r["warnings"]

    def test_nothing_to_finance(self):
        with pytest.raises(ValidationError):
            fin.LoanInput(purchase_total=10000, down_payment=10000, apr=5, term_months=36)


class TestFees:
    @pytest.mark.parametrize(("label", "cls"), [
        ("Sales Tax", "legally_required"), ("Title & Registration", "legally_required"), ("Destination charge", "manufacturer_required"), ("Dealer Doc Fee", "dealer_imposed"),
        ("VIN Etching", "optional_product"), ("Nitrogen Tire Fill", "optional_product"), ("Paint Protection Film", "optional_product"), ("Interior Protection", "optional_product"),
        ("LoJack", "optional_product"), ("Extended Service Contract", "optional_product"), ("Platinum Package", "negotiable_product"), ("Additional Dealer Markup", "dealer_imposed"), ("Quantum fee", "unverified"),
    ])
    def test_class(self, label, cls):
        assert classify_charge(label)["charge_class"] == cls

    def test_legitimate_charges_raise_nothing(self):
        items = [{"label": "Sales tax", "amount": 1800}, {"label": "Title fee", "amount": 33}, {"label": "Registration", "amount": 150}, {"label": "Destination", "amount": 1395}, {"label": "Documentation fee", "amount": 85}]
        assert scan_charges(items, "CA") == []

    def test_duplicates(self):
        f = scan_charges([{"label": "Doc fee", "amount": 85}, {"label": "Processing fee", "amount": 200}], "CA")
        dup = next(x for x in f if x["code"] == "duplicate_charge")
        assert dup["impact"] == 200 and len(dup["evidence"]) == 2

    def test_unknown_charge_is_a_question_not_an_accusation(self):
        f = scan_charges([{"label": "Quantum fee", "amount": 50}])[0]
        assert f["uncertain"] and "not as improper" in f["explanation"]


class TestTextDetection:
    @pytest.mark.parametrize(("text", "code"), [
        ("What monthly payment are you looking for?", "payment_focus"), ("I can get you into it for $399/mo", "payment_focus"), ("We don't give prices over email.", "written_quote_refusal"),
        ("The protection package is mandatory.", "mandatory_addon_claim"), ("That price requires financing with us.", "financing_condition"), ("This deal is today only!", "pressure"),
        ("A deposit is required to hold it.", "deposit_request"), ("Please send your social security number", "sensitive_info_request"), ("Your trade is already included in the price", "trade_unclear"),
    ])
    def test_detects(self, text, code):
        found = scan_text(text)
        assert code in {f["code"] for f in found}
        assert all(f["evidence"][0]["quote"] for f in found)

    def test_plain_quote_is_clean(self):
        assert scan_text("Hello, the out-the-door price is $31,250. It includes tax, title and our $85 doc fee. The car is available.") == []

    def test_advertised_mismatch(self):
        assert compare_prices(D(25000), D(26200))[0]["impact"] == D(1200)
        assert compare_prices(D(25000), D(24000)) == []


def comps(prices, *, year=2024, trim="EX", miles=None, condition="used"):
    now = datetime.now(UTC)
    return [Comp(str(i), D(p), year, trim, miles[i] if miles else 20000, condition, now) for i, p in enumerate(prices)]


class TestMarket:
    def test_insufficient(self):
        r = analyze_market(Subject(D(20000), 2024, "EX", 20000, "used"), comps([20000, 21000]))
        assert r["verdict"] == "insufficient_data" and r["estimate"] is None

    @pytest.mark.parametrize(("price", "verdict"), [(20100, "fair"), (22500, "overpriced"), (18000, "underpriced"), (14000, "potentially_misleading"), (29000, "inconsistent")])
    def test_verdicts(self, price, verdict):
        r = analyze_market(Subject(D(price), 2024, "EX", 20000, "used"), comps([19000, 19500, 19800, 20000, 20200, 20500, 21000]))
        assert r["verdict"] == verdict and r["reasons"]

    def test_above_msrp_can_be_fair(self):
        r = analyze_market(Subject(D(36000), 2027, "GT", 10, "new", msrp=D(34000)), comps([35500, 35800, 36000, 36200, 36500], year=2027, trim="GT", condition="new"))
        assert r["verdict"] == "fair"

    def test_mileage_adjustment_is_measured(self):
        miles = [10000, 15000, 20000, 25000, 30000, 35000, 40000, 45000, 50000]
        r = analyze_market(Subject(D(20000), 2024, "EX", 30000, "used"), comps([24000 - (m - 10000) // 10 for m in miles], miles=miles))
        assert r["estimate"] == D("22000.00")
        assert any("per mile" in s for s in r["steps"])

    def test_new_and_used_never_mix(self):
        assert analyze_market(Subject(D(30000), 2024, "EX", 5, "new"), comps([20000] * 9))["sample_size"] == 0

    def test_outlier_is_dropped(self):
        r = analyze_market(Subject(D(20000), 2024, "EX", 20000, "used"), comps([19800, 19900, 20000, 20100, 20200, 20300, 90000]))
        assert r["sample_size"] == 6

    def test_confidence_grows_with_data(self):
        small = analyze_market(Subject(D(20000), 2024, "EX", 20000, "used"), comps([19000, 20000, 21000]))
        big = analyze_market(Subject(D(20000), 2024, "EX", 20000, "used"), comps([20000 + i * 10 for i in range(20)]))
        assert small["confidence"]["score"] < big["confidence"]["score"]


class TestTradeIn:
    def test_price_shift_is_exposed(self):
        r = evaluate_trade_in([TradeOffer(source="Dealer", amount=12000, purchase_price_with_trade=31500, purchase_price_without_trade=30000), TradeOffer(source="Buyer", kind="instant_offer", amount=11000)], D(0), None)
        assert r["alerts"][0]["code"] == "price_shift" and r["alerts"][0]["impact"] == 1500
        assert r["best_offer"]["source"] == "Buyer"

    def test_negative_equity(self):
        r = evaluate_trade_in([TradeOffer(source="A", amount=9000)], D(12500), None)
        assert r["negative_equity"] == D("3500.00")
