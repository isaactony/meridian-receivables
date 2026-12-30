"""Builds every table of the semantic model from the ledger."""
import numpy as np
import pandas as pd

from receivables.calls import ACTIONS, effect_of_a_call, promises, test_of_choices, today, usual
from receivables.cash import SOURCES, WEEKS, average_delay, came, forecast, simple
from receivables.habits import EARLY, Ledger, curves
from receivables.losses import BANDS, FROM, band, loss_rates
from sim.world import FIRST_REPORT, TODAY

BACK = 52                                                       # Mondays of the backtest


def dates(x, t):
    d = pd.DataFrame({"date": pd.date_range(x.start, periods=t + 7 * WEEKS)})
    d["week_start"] = d["date"] - pd.to_timedelta(d["date"].dt.weekday, unit="D")
    d["month_start"] = d["date"].dt.to_period("M").dt.start_time
    d["month"], d["month_sort"] = d["month_start"].dt.strftime("%b %Y"), d["month_start"].dt.year * 100 + d["month_start"].dt.month
    d["year_name"] = d["date"].dt.year.astype(str)
    d["past"], d["reported"] = (d["date"] < TODAY).astype(int), ((d["date"] >= FIRST_REPORT) & (d["date"] < TODAY)).astype(int)
    d["is_sunday"] = (d["date"].dt.weekday == 6).astype(int)
    return d


def balances(x, t):
    """What every customer owed at the end of every day, by age. A photograph of each day, so that any day can be looked at later.

    An invoice that is not paid by the end of its due day counts as one day late from that evening on, just as it does on the call list of the next morning.
    """
    first = (FIRST_REPORT - x.start).days
    n, bands = len(x.gross), len(BANDS)
    delta = np.zeros((x.size * bands, t + 1))
    key = x.who * bands
    order = np.lexsort((x.e_day, x.e_invoice))
    ei, ed, ea = x.e_invoice[order], x.e_day[order], x.e_amount[order]

    def left_on(day):
        """What was open on every invoice at the end of the given day (one day for each invoice)."""
        m = ed <= day[ei]
        return x.gross - np.bincount(ei[m], ea[m], n)
    np.add.at(delta, (key, np.minimum(x.issued, t)), x.gross)
    for b in range(1, bands):                                     # an invoice moves to the next age: out of one band, into the other
        when = x.due + FROM[b] - 1
        m = when < t
        amount = left_on(when - 1)
        np.add.at(delta, (key[m] + b - 1, when[m]), -amount[m])
        np.add.at(delta, (key[m] + b, when[m]), amount[m])
    at = band(ed + 1 - x.due[ei])
    np.add.at(delta, (key[ei] + at, ed), -ea)
    run = delta[:, :t].cumsum(1).round(2)[:, first:]
    k, day = np.nonzero(np.abs(run) > 0.004)
    return pd.DataFrame({"date": x.start + pd.to_timedelta(day + first, unit="D"), "customer_id": (k // bands + 1).astype(np.int32), "band_id": (k % bands).astype(np.int32), "amount": run[k, day]})


def tables(facts):
    x = Ledger(facts)
    t = (TODAY - x.start).days
    d = lambda v, never=x.never: (x.start + pd.to_timedelta(pd.Series(np.where(v < never, v, 0)), unit="D")).where(pd.Series(v < never))  # noqa: E731
    out = {"date": dates(x, t), "band": pd.DataFrame({"band_id": range(len(BANDS)), "band": BANDS, "is_overdue": [0] + [1] * (len(BANDS) - 1)})}
    rate = curves(x, t)
    left, unmatched = x.open(t)

    habits = usual(x, t)
    said = promises(x, facts, t)
    year = said[said["day"] >= t - 365]
    kept = year[year["state"].isin(["Kept", "Broken"])].groupby("c")["state"].agg(lambda s: (s == "Kept").mean())
    c = facts["customer"].copy()
    c["usual_days"], c["days_before"], c["days_lately"], c["days_change"] = (habits[k].to_numpy() for k in ("usual", "before", "lately", "change"))
    c["promises_kept"] = kept.reindex(np.arange(x.size)).to_numpy()
    c["in_administration"] = c["administration_on"].notna().astype(int)
    c["active"] = (np.bincount(x.who[x.issued >= t - 182], minlength=x.size) > 0).astype(int)
    out["customer"] = c

    late = np.where(left > 0, t - x.due, 0)
    argued = (x.argued < t) & (x.settled >= t)
    off = facts["entry"].pivot_table(index="invoice_id", columns="what", values="amount", aggfunc="sum").reindex(np.arange(1, len(left) + 1)).fillna(0).round(2)
    out["invoice"] = pd.DataFrame({
        "invoice_id": facts["invoice"]["invoice_id"], "invoice_no": "INV" + (100000 + facts["invoice"]["invoice_id"]).astype(str), "customer_id": facts["invoice"]["customer_id"], "invoiced_on": facts["invoice"]["invoiced_on"], "due_on": facts["invoice"]["due_on"],
        "paid_on": d(x.paid).where(pd.Series(x.known < t)), "net": x.invoice["net"], "gross": x.gross, "paid": off["Payment"].to_numpy(), "credited": off["Credit note"].to_numpy(), "written_off": off["Write-off"].to_numpy(), "open_amount": left,
        "days_late": pd.Series(x.paid - x.due).where(x.known < t).astype("Int64"), "days_overdue": late, "band_id": pd.Series(band(late)).where(left > 0).astype("Int64"), "is_open": (left > 0).astype(int), "in_dispute": (argued & (left > 0)).astype(int),
        "state": np.select([left <= 0, x.broke[x.who] < t, argued, late > 0], ["Closed", "In administration", "In dispute", "Overdue"], "Not yet due")})
    gone = facts["entry"][facts["entry"]["what"] == "Write-off"].merge(facts["invoice"][["invoice_id", "customer_id"]], on="invoice_id")
    out["write_off"] = gone.rename(columns={"applied_on": "written_off_on", "amount": "lost_amount"})[["invoice_id", "customer_id", "written_off_on", "lost_amount"]]
    out["balance"] = balances(x, t)
    used = facts["entry"][facts["entry"]["what"] == "Payment"].groupby("payment_id")["amount"].sum()
    p = facts["payment"].copy()
    p["not_matched"] = (p["received"] - p["payment_id"].map(used).fillna(0)).round(2)
    p["days_waiting"] = ((TODAY - p["received_on"]).dt.days).where(p["not_matched"] > 0, 0)
    out["payment"] = p
    q = facts["dispute"].merge(facts["invoice"][["invoice_id", "customer_id", "gross"]], on="invoice_id")
    q["invoice_no"] = "INV" + (100000 + q["invoice_id"]).astype(str)
    q["days_open"] = (q["closed_on"].fillna(TODAY) - q["opened_on"]).dt.days
    q["is_open"] = (q["closed_on"].isna() & (left[q["invoice_id"] - 1] > 0)).astype(int)
    q["credited"] = off["Credit note"].to_numpy()[q["invoice_id"] - 1]
    q["blocked"] = np.where(q["is_open"] == 1, left[q["invoice_id"] - 1], 0.0)
    out["dispute"] = q.reset_index(drop=True)
    out["call"] = facts["call"].assign(came=said["came"], state=said["state"].replace("", "No promise"))

    a = today(x, facts, t, rate)
    extra = pd.DataFrame(effect_of_a_call(x, facts, t))
    w = extra.pivot(index="how_late", columns="called", values=["paid_share", "accounts", "spread"])
    out["call_effect"] = pd.DataFrame({"how_late": w.index, "how_late_sort": [["6 to 15 days", "16 to 30 days", "31 to 60 days", "Over 60 days"].index(v) for v in w.index], "not_called": w["paid_share"][False].to_numpy(), "called": w["paid_share"][True].to_numpy(),
                                       "accounts_not_called": w["accounts"][False].to_numpy().astype(int), "accounts_called": w["accounts"][True].to_numpy().astype(int)})
    out["action"] = pd.DataFrame({
        "customer_id": a["c"] + 1, "action": a["action"], "action_sort": a["action"].map(ACTIONS.index), "queue": a["queue"].astype("Int64"), "place_in_team": a["place"].astype("Int64"), "overdue_amount": a["overdue"].round(2), "disputed_amount": a["disputed"].round(2), "to_chase": a["chaseable"].round(2),
        "stays_open": a["stays"].round(2), "oldest_days": a["oldest"], "usual_late": a["usual"], "upper_late": a["upper"], "invoices": a["invoices"], "unmatched_amount": a["unmatched"], "reason": a["reason"], "last_call": d(a["called"].fillna(x.never).astype(int).to_numpy()), "last_outcome": a["outcome"],
        "promised_on": d(a["promised"].fillna(x.never).astype(int).to_numpy()), "promise_state": a["state"]})

    i, kind, cash, later = forecast(x, t, rate, detail=True)
    rows = []
    for k in range(3):
        m = kind == k
        by = np.stack([np.bincount(x.who[i][m], cash[m, w], x.size) for w in range(WEEKS)], 1)
        rows.append(by)
    rows.append(later)
    full = np.stack(rows)
    s, g, w = np.nonzero(full > 0.5)
    out["expected"] = pd.DataFrame({"week_start": TODAY + pd.to_timedelta(7 * w, unit="D"), "customer_id": g + 1, "source_id": s, "expected": full[s, g, w].round(2)})
    out["source"] = pd.DataFrame({"source_id": range(4), "source": SOURCES})

    test = []
    for k in range(BACK, 0, -1):
        m = t - 7 * k
        ahead = min(WEEKS, k)
        real = came(x, m)
        for name, v in {"Payment habits": forecast(x, m), "Due date plus average delay": simple(x, m, average_delay(x, m)), "Due date": simple(x, m)}.items():
            test += [(m, m + 7 * h, h + 1, name, v[h].round(2), real[h].round(2)) for h in range(ahead)]
    test = pd.DataFrame(test, columns=["made", "week", "ahead", "method", "forecast_cash", "real_cash"])
    test["made_on"], test["week_start"] = d(test.pop("made").to_numpy()), d(test.pop("week").to_numpy())
    out["backtest"] = test
    own = test[test["method"] == "Payment habits"]
    ratio = own.assign(r=own["real_cash"] / own["forecast_cash"]).groupby("ahead")["r"].quantile([0.1, 0.9]).unstack()
    total = np.where(full > 0.5, full.round(2), 0).sum((0, 1)).round(2)
    out["cash_range"] = pd.DataFrame({"week_start": TODAY + pd.to_timedelta(7 * np.arange(WEEKS), unit="D"), "low_ratio": ratio[0.1].to_numpy(), "high_ratio": ratio[0.9].to_numpy(), "all_expected": total})

    choice = test_of_choices(x, facts, t)
    choice["made_on"] = d(choice.pop("day").to_numpy())
    out["choice"] = choice
    lost = loss_rates(x, facts, t)
    out["loss_rate"] = lost
    broke = x.broke[x.who] < t
    v = np.where(broke, left, left * lost["loss_rate"].to_numpy()[band(late)])
    out["invoice"]["expected_loss"] = np.where(left > 0, v, 0)

    grid = np.arange(-10, 91)
    run = np.cumprod(1 - rate[:, :EARLY + 91], 1)[:, EARLY - 10:]
    typical = np.stack([run[(x.segment == s) & (x.broke >= t)].mean(0) for s in range(x.segment.max() + 1)])
    keep = np.flatnonzero(np.bincount(x.who[left > 0], minlength=x.size) > 0)
    out["habit"] = pd.DataFrame({"customer_id": np.repeat(keep + 1, len(grid[::5])), "days_after": np.tile(grid[::5], len(keep)), "paid_own": (1 - run[keep][:, ::5]).ravel(), "paid_typical": (1 - typical[x.segment[keep]][:, ::5]).ravel()})
    return out
