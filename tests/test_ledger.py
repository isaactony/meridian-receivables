"""The ledger adds up, the tables agree with it, and no forecast looks into the future."""
import numpy as np
import pandas as pd
import pytest

from receivables.calls import ACTIONS, accounts, today
from receivables.cash import WEEKS, came, forecast
from receivables.habits import Ledger, calendar, curves, still_open
from receivables.losses import FROM, band
from receivables.tables import balances, tables
from sim.ledger import CALLS, run
from sim.world import TODAY


@pytest.fixture(scope="module")
def world():
    facts, customers = run(n=700)
    x = Ledger(facts)
    return facts, customers, x, (TODAY - x.start).days


@pytest.fixture(scope="module")
def made(world):
    return tables(world[0])


def cut(facts, day):
    """The ledger as it was on an earlier morning, without anything that happened later."""
    f = {k: v.copy() for k, v in facts.items()}
    f["invoice"] = f["invoice"][f["invoice"]["invoiced_on"] < day]
    f["payment"], f["entry"] = f["payment"][f["payment"]["received_on"] < day], f["entry"][f["entry"]["applied_on"] < day]
    f["dispute"] = f["dispute"][f["dispute"]["opened_on"] < day]
    f["dispute"]["closed_on"] = f["dispute"]["closed_on"].where(f["dispute"]["closed_on"] < day)
    f["call"] = f["call"][f["call"]["called_on"] < day]
    f["customer"]["administration_on"] = f["customer"]["administration_on"].where(f["customer"]["administration_on"] < day)
    return {k: v.reset_index(drop=True) for k, v in f.items()}


def test_no_invoice_is_settled_twice(world):
    facts = world[0]
    used = facts["entry"].groupby("invoice_id")["amount"].sum()
    gross = facts["invoice"].set_index("invoice_id")["gross"]
    assert (used <= gross.reindex(used.index) + 0.005).all() and (facts["entry"]["amount"] > 0).all()


def test_no_payment_is_used_for_more_than_it_is_worth(world):
    e, p = world[0]["entry"], world[0]["payment"].set_index("payment_id")
    used = e[e["what"] == "Payment"].groupby("payment_id")["amount"].sum()
    assert (used <= p["received"].reindex(used.index) + 0.005).all()
    m = e[e["what"] == "Payment"].merge(p.reset_index(), on="payment_id").merge(world[0]["invoice"], on="invoice_id", suffixes=("", "_i"))
    assert (m["customer_id"] == m["customer_id_i"]).all() and (m["applied_on"] >= m["received_on"]).all() and (m["received_on"] > m["invoiced_on"]).all()


def test_money_moves_on_working_days_only(world):
    assert (world[0]["payment"]["received_on"].dt.dayofweek < 5).all() and (world[0]["call"]["called_on"].dt.dayofweek < 5).all()


@pytest.mark.parametrize("day", ["2023-03-31", "2024-02-29", "2025-06-30", "2025-12-28"])
def test_the_daily_balance_is_right(world, day):
    """Counted again the slow way: every invoice less everything booked against it up to that evening."""
    facts, _, x, t = world
    day = pd.Timestamp(day)
    i, e = facts["invoice"], facts["entry"]
    done = e[e["applied_on"] <= day].groupby("invoice_id")["amount"].sum()
    i = i[i["invoiced_on"] <= day].assign(left=lambda v: v["gross"] - v["invoice_id"].map(done).fillna(0))
    i["band_id"] = band(((day - i["due_on"]).dt.days + 1).to_numpy())
    slow = i.groupby(["customer_id", "band_id"])["left"].sum()
    b = balances(x, t)
    fast = b[b["date"] == day].set_index(["customer_id", "band_id"])["amount"]
    both = pd.concat([slow[slow > 0.004], fast], axis=1).fillna(0)
    assert np.allclose(both.iloc[:, 0], both.iloc[:, 1], atol=0.02)


def test_balance_invoices_and_call_list_agree(made):
    b, i, a = made["balance"], made["invoice"], made["action"]
    now = b[b["date"] == b["date"].max()]
    assert now["amount"].sum() == pytest.approx(i["open_amount"].sum(), abs=0.05)
    late = now[now["band_id"] > 0].groupby("customer_id")["amount"].sum()
    assert np.allclose(late.sort_index(), a.set_index("customer_id")["overdue_amount"].sort_index(), atol=0.02)


def test_bands_have_no_gap():
    assert list(band(np.array([-5, 0, 1, 30, 31, 60, 61, 90, 91, 180, 181, 999]))) == [0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5] and (np.diff(FROM) > 0).all()


@pytest.mark.parametrize("weeks", [40, 20])
def test_the_forecast_does_not_know_the_future(world, weeks):
    facts, _, x, t = world
    m = t - 7 * weeks
    then = Ledger(cut(facts, x.start + pd.Timedelta(days=m)))
    assert np.allclose(forecast(x, m), forecast(then, m), rtol=1e-9)
    assert np.allclose(accounts(x, m)["stays"], accounts(then, m)["stays"], rtol=1e-9)


def test_the_forecast_is_close_and_has_no_lean(world):
    _, _, x, t = world
    done = [(forecast(x, m), came(x, m)) for m in range(t - 7 * 48, t - 7 * WEEKS, 28)]
    f, r = (np.array(v) for v in zip(*done))
    assert abs(f.sum() / r.sum() - 1) < 0.06 and np.abs(f - r).sum() / r.sum() < 0.2


def test_the_chance_to_stay_open_only_falls(world):
    _, _, x, t = world
    keep = still_open(curves(x, t), np.arange(x.size), np.zeros(x.size, int), calendar(x, t, 60))
    assert (np.diff(keep, axis=1) <= 1e-12).all() and (keep >= 0).all() and (keep <= 1).all()


def test_a_weekend_brings_almost_nothing_and_month_end_a_lot(world):
    _, _, x, t = world
    pace = calendar(x, t, 35)                                  # from Monday 29 December
    assert pace[5] < 0.01 and pace[6] < 0.01 and pace[32] > 1.5


def test_every_overdue_account_has_exactly_one_next_step(world):
    facts, _, x, t = world
    a = today(x, facts, t)
    assert a["c"].is_unique and set(a["action"]) <= set(ACTIONS)
    calls = a[a["action"] == "Call today"]
    assert (calls.groupby("team").size() <= CALLS).all() and (calls["reason"] != "").all() and not calls["broke"].any()
    rest = a[a["action"] == "Call next"]
    for team, g in calls.groupby("team"):
        assert g["stays"].min() >= rest[rest["team"] == team]["stays"].max()


def test_customers_with_a_running_promise_are_left_alone(world):
    facts, _, x, t = world
    a = today(x, facts, t)
    assert not a[a["action"].str.startswith("Call") & (a["state"] == "Open")].shape[0]


def test_expected_loss_is_never_more_than_the_debt(made):
    i = made["invoice"]
    assert (i["expected_loss"] <= i["open_amount"] + 0.01).all() and (i.loc[i["is_open"] == 0, "expected_loss"] == 0).all()
    assert made["loss_rate"]["loss_rate"].iloc[:5].is_monotonic_increasing                 # with 700 customers hardly anything gets older than 180 days


def test_columns_match_the_model(made):
    from model.build import TABLES
    for name, (source, columns) in TABLES.items():
        assert set(columns) == set(made[source].columns), name
