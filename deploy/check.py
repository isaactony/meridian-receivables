"""Asks the published model for its figures and compares them with a separate pandas calculation on the generated files.

    from deploy.check import check
    check("/tmp/meridian_receivables", "Receivables Model", "Meridian Receivables")
"""
import re
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

LAST = pd.Timestamp("2025-12-28")


def expected(folder):
    """The same figures, straight from the files: [(what, group column, {group: value}, measure, filters)]."""
    def read(n):
        t = pd.read_parquet(f"{folder}/{n}")
        for c in t:
            if t[c].dtype == object and c.endswith(("_on", "_start", "date")):
                t[c] = pd.to_datetime(t[c])
        return t
    who, date = read("customer")[["customer_id", "customer", "segment", "team", "credit_limit", "in_administration", "days_change", "active"]], read("date")
    out = []

    def add(what, column, values, measure, *filters):
        out.append((what, column, {k: float(v) for k, v in values.dropna().items()}, measure, filters))
    invoice, balance = read("invoice").merge(who, on="customer_id"), read("balance").merge(who, on="customer_id")
    now, before = balance[balance["date"] == LAST], balance[balance["date"] == LAST - pd.Timedelta(days=364)]
    recent, year = (invoice[invoice["invoiced_on"] > LAST - pd.Timedelta(days=d)] for d in (91, 364))
    paid = invoice[invoice["paid_on"] > LAST - pd.Timedelta(days=364)].assign(w=lambda t: t["days_late"].astype(float) * t["gross"])
    gone, call, action = read("write_off").merge(who, on="customer_id"), read("call").merge(who, on="customer_id"), read("action").merge(who, on="customer_id")
    open_ = invoice[invoice["is_open"] == 1]
    for key, column in (("segment", "'Customer'[segment]"), ("team", "'Customer'[team]")):
        owed, bill = open_.groupby(key)["open_amount"].sum(), recent.groupby(key)["gross"].sum()                      # from the invoices, while the model adds up the daily balances
        late = open_[open_["days_overdue"] > 0].groupby(key)["open_amount"].sum()
        add("owed", column, owed, "Receivables")
        add("overdue", column, late, "Overdue")
        add("overdue share", column, late / owed, "Overdue share")
        add("over 60 days", column, open_[open_["days_overdue"] > 60].groupby(key)["open_amount"].sum(), "Over 60 days")
        add("owed a year before", column, before.groupby(key)["amount"].sum(), "Receivables a year before")
        add("overdue a year before", column, before[before["band_id"] > 0].groupby(key)["amount"].sum(), "Overdue a year before")
        add("days outstanding", column, owed / bill * 91, "Days sales outstanding")
        add("best days", column, (owed - late) / bill * 91, "Best possible days")
        add("invoiced", column, year.groupby(key)["gross"].sum(), "Invoiced in 52 weeks")
        g = paid.groupby(key)
        add("days late", column, g["w"].sum() / g["gross"].sum(), "Average days late in 52 weeks")
        add("may be lost", column, invoice.groupby(key)["expected_loss"].sum(), "Expected loss")
        add("written off", column, gone[gone["written_off_on"] > LAST - pd.Timedelta(days=364)].groupby(key)["lost_amount"].sum(), "Written off in 52 weeks")
        said = call[call["state"].isin(["Kept", "Broken"])]
        add("promises kept", column, said.groupby(key)["state"].agg(lambda s: (s == "Kept").mean()), "Promises kept")
        add("calls", column, action[action["action"] == "Call today"].groupby(key).size(), "Calls today")
        add("chased", column, action[action["action"] == "Call today"].groupby(key)["to_chase"].sum(), "To chase today")
        add("stays", column, action[action["action"] == "Call today"].groupby(key)["stays_open"].sum(), "Stays open today")
        each = now.groupby([key, "customer_id"]).agg(owed=("amount", "sum"), limit=("credit_limit", "max")).reset_index()
        each["more"] = (each["owed"] - each["limit"]).clip(lower=0)
        add("over the limit", column, each.groupby(key)["more"].sum(), "Over the limit")
        add("customers over the limit", column, each[each["more"] > 0].groupby(key).size(), "Customers over the limit")
        debt = open_[open_["days_overdue"] > 0].groupby([key, "customer_id"])["open_amount"].sum().sort_values(ascending=False)
        add("owe half", column, debt.groupby(level=0).apply(lambda s: int((s.cumsum() - s < s.sum() / 2).sum())), "Customers that owe half")
        slow = who[(who["days_change"] >= 12) & (who["active"] == 1)]
        add("pay later", column, slow.groupby(key).size(), "Customers that pay later")
        add("owed by those", column, now[now["customer_id"].isin(slow["customer_id"])].groupby(key)["amount"].sum(), "Owed by customers that pay later")
    add("owed by age", "'Band'[band]", now.merge(read("band"), on="band_id").groupby("band")["amount"].sum(), "Receivables")
    lost = read("loss_rate").set_index("band")
    add("loss rate", "'Band'[band]", lost["lost"] / lost["reached"], "Loss rate")
    add("loss by age", "'Band'[band]", open_[open_["in_administration"] == 0].groupby("band_id")["open_amount"].sum().rename(lost.reset_index().set_index("band_id")["band"]) * lost["loss_rate"], "Expected loss, by age")
    add("next step", "'Action'[action]", action.groupby("action")["overdue_amount"].sum(), "Overdue on the list")
    add("customer owes", "'Customer'[customer]", now.groupby("customer")["amount"].sum().nlargest(200), "Receivables")

    month = invoice.dropna(subset=["paid_on"]).merge(date[["date", "month"]], left_on="paid_on", right_on="date").assign(w=lambda t: t["days_late"].astype(float) * t["gross"], ok=lambda t: t["days_late"] <= 0)
    g = month.groupby("month")
    add("days late by month", "'Date'[month]", g["w"].sum() / g["gross"].sum(), "Average days late")
    add("paid on time by month", "'Date'[month]", g["ok"].mean(), "Paid on time")
    p = read("payment")
    add("cash by month", "'Date'[month]", p.merge(date[["date", "month"]], left_on="received_on", right_on="date").groupby("month")["received"].sum(), "Cash received")
    ends = date[(date["date"] <= LAST) & (date["reported"] == 1)].groupby("month")["date"].max()
    add("owed at month end", "'Date'[month]", balance[balance["date"].isin(ends)].merge(ends.rename("date").reset_index(), on="date").groupby("month")["amount"].sum(), "Receivables", "TREATAS ( { 1 }, 'Date'[reported] )")
    e = read("expected").merge(read("source"), on="source_id")
    add("cash expected", "'Date'[week_start]", e.groupby("week_start")["expected"].sum(), "Cash expected")
    add("by source", "'Source'[source]", e.groupby("source")["expected"].sum(), "Cash expected")
    r = read("cash_range").set_index("week_start")
    add("low", "'Date'[week_start]", r["all_expected"] * r["low_ratio"], "Cash low")
    add("high", "'Date'[week_start]", r["all_expected"] * r["high_ratio"], "Cash high")
    b = read("backtest").assign(off=lambda t: (t["forecast_cash"] - t["real_cash"]).abs())
    for ahead in (1, 4, 13):
        g = b[b["ahead"] == ahead].groupby("method")
        add(f"error {ahead}", "'Backtest'[method]", g["off"].sum() / g["real_cash"].sum(), "Forecast error", f"TREATAS ( {{ {ahead} }}, 'Backtest'[ahead] )")
    add("choice", "'Choice'[choice]", read("choice").groupby("choice")["missing"].mean(), "Missing after two weeks")
    d = read("dispute")
    add("disputes", "'Dispute'[reason]", d.groupby("reason")["blocked"].sum(), "In dispute")
    add("dispute by invoice", "'Dispute'[invoice_no]", d[d["is_open"] == 1].groupby("invoice_no")["blocked"].sum(), "In dispute")
    add("not matched", "'Customer'[segment]", p.merge(who, on="customer_id").groupby("segment")["not_matched"].sum(), "Not matched")
    return out


def check(folder, model, workspace):
    import sempy.fabric as fabric

    from model.build import LINKS
    from model.measures import M
    problems, done = [], 0

    def ask(dax):
        try:
            return fabric.evaluate_dax(model, dax, workspace=workspace)
        except Exception as e:
            return "ERROR " + re.sub(r"^.*?AdomdCommandActivityId: '[^']*'", "", " ".join(str(e).split()))[:400]
    first = "'Customer'[customer] = MINX ( FILTER ( ALL ( 'Action' ), 'Action'[queue] = 1 ), RELATED ( 'Customer'[customer] ) )"
    wants = expected(folder)
    with ThreadPoolExecutor(6) as pool:                  # does every measure calculate at all, for everything and for one customer?
        jobs = [(n, d) for n in M for d in (f'EVALUATE ROW ( "v", [{n}] )', f'EVALUATE CALCULATETABLE ( ROW ( "v", [{n}] ), {first} )')]
        for (n, _), got in zip(jobs, pool.map(lambda j: ask(j[1]), jobs)):
            if isinstance(got, str):
                problems.append(f"{n}: {got[:300]}")
        links = [x for x in LINKS if x[:3] != ("Invoice", "band_id", "Band")]        # a closed invoice has no age
        for (a, b, c, d), got in zip(links, pool.map(ask, [f"EVALUATE ROW ( \"v\", COUNTROWS ( EXCEPT ( DISTINCT ( '{a}'[{b}] ), DISTINCT ( '{c}'[{d}] ) ) ) + 0 )" for a, b, c, d in links])):
            if isinstance(got, str) or got.iloc[0, 0] != 0:
                problems.append(f"{a}[{b}] has values that {c}[{d}] does not know: {got if isinstance(got, str) else got.iloc[0, 0]}")
        queries = [f"EVALUATE SUMMARIZECOLUMNS ( {column}, {''.join(x + ', ' for x in filters)}\"v\", [{measure}] )" for _, column, _, measure, filters in wants]
        for (what, column, values, _, _), got in zip(wants, pool.map(ask, queries)):
            if isinstance(got, str):
                problems.append(f"{what}: {got}")
                continue
            have = {row[0]: row[1] for row in got.itertuples(index=False)}
            for k, v in values.items():
                done += 1
                g = have.get(k)
                g = 0.0 if g is None or g != g else float(g)
                if abs(g - v) > max(1e-6 * abs(v), 0.02 if abs(v) > 50 else 1e-4):
                    problems.append(f"{what} by {column} {k}: {g} should be {v}")
    print("\n".join(problems[:30]))
    print(len(M), "measures,", len(links), "links,", done, "figures checked,", len(problems), "problems")
    return problems
