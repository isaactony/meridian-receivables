"""Runs the ledger day by day: invoices go out, customers pay, argue or fail, and the team telephones.

The team works the way many teams do. Each morning it carries on through the list of overdue accounts in account number order,
from the place where it stopped the day before. Who gets a call today therefore has nothing to do with how that customer pays,
and that is what makes it possible to measure later what a call achieves.
"""
import numpy as np
import pandas as pd

from sim.world import DAYS, NEVER, SEED, SEGMENTS, START, customers, pay_days

CALLS = 11                                                     # calls of one team in a day
REASONS = {"Price is not as agreed": 0.30, "Goods missing or damaged": 0.27, "No order number on the invoice": 0.23, "Goods were returned": 0.12, "Invoiced twice": 0.08}


def invoices(c, r):
    """Every invoice of the period, before anybody has paid."""
    d = pd.date_range(START, periods=DAYS)
    weekday = np.array([1.15, 1.2, 1.1, 1.0, 0.55, 0, 0])[d.weekday] / 21.7 * 7 / 7
    growth = 1.0 + 0.075 * np.arange(DAYS) / 365
    parts = []
    for s, look in SEGMENTS.items():
        who = np.flatnonzero(c["segment"] == s)
        season = np.array([1.45 if m in look[5] else 0.9 for m in d.month]) * np.where((d.month == 12) & (d.day > 23), 0.15, 1)
        n = r.poisson(c["rate"].to_numpy()[who, None] * (weekday * growth * season)[None])
        t = np.arange(DAYS)[None]
        n[(t < c["opened"].to_numpy()[who, None]) | (t > c["fails"].to_numpy()[who, None] - 12)] = 0
        i, day = np.nonzero(n)
        k = n[i, day]
        parts.append(pd.DataFrame({"c": np.repeat(who[i], k), "day": np.repeat(day, k)}))
    v = pd.concat(parts).sort_values(["day", "c"], kind="stable").reset_index(drop=True)
    net = np.maximum(12, c["size"].to_numpy()[v["c"]] * r.lognormal(-0.32, 0.8, len(v)))
    v["net"] = net.round(2)
    v["vat"] = (v["net"] * 0.2).round(2)
    v["gross"] = (v["net"] + v["vat"]).round(2)
    v["due"] = v["day"] + c["terms"].to_numpy()[v["c"]]
    return v


def run(seed=SEED, n=None):
    c = customers(seed, n) if n else customers(seed)
    r = np.random.default_rng(seed + 1)
    v = invoices(c, r)
    size, who, day, due, gross = len(v), v["c"].to_numpy(), v["day"].to_numpy(), v["due"].to_numpy(), v["gross"].to_numpy()
    runs, kind = pay_days(), c["run"].to_numpy()
    col = {k: c[k].to_numpy() for k in ("late", "spread", "slower", "better", "fails", "keeps_word", "no_reference", "argues")}

    late = col["late"][who] + np.clip((due - col["slower"][who]) * 0.17, 0, 38) - np.clip((due - col["better"][who]) * 0.1, 0, 0.75 * np.maximum(col["late"][who], 0))
    late = late + r.normal(0, 1, size) * (col["spread"][who] + 0.1 * np.maximum(late, 0)) + np.where(r.random(size) < 0.05, r.exponential(45, size), 0) + 1.6 * np.log(gross / 500).clip(-2, 3)
    want = np.maximum(day + 3, due + late.round().astype(int)).clip(0, runs.shape[1] - 1)
    plan = runs[kind[who], want]
    argued = r.random(size) < col["argues"][who] * 1.0
    opened = np.where(argued, np.maximum(day + 2, np.minimum(plan, due + 20) - r.integers(0, 12, size)), NEVER)
    closed = np.where(argued, opened + np.maximum(3, r.lognormal(3.35, 0.7, size)).astype(int), NEVER)
    given = np.where(argued, r.choice([0, 1, 2], size, p=[0.40, 0.35, 0.25]), 0)
    given = np.select([given == 1, given == 2], [r.uniform(0.08, 0.6, size), 1.0], 0.0)
    reason = r.choice(list(REASONS), size, p=list(REASONS.values()))
    plan[argued] = NEVER
    part = np.where(r.random(size) < 0.012, r.uniform(0.4, 0.92, size), 1.0)
    stops, known = col["fails"] - 25, col["fails"] + 18
    left, applied, payments, calls, waiting = gross.copy(), [], [], [], []
    order = np.argsort(c["account"].to_numpy())                 # the team's list
    rank = np.empty(len(c), int)
    rank[order] = np.arange(len(c))
    teams, stopped = [np.flatnonzero(c["team"] == t) for t in sorted(c["team"].unique())], [-1, -1, -1]
    from_, to = np.searchsorted(day, np.arange(DAYS + 1)), None
    by_customer = np.argsort(who, kind="stable")
    edge = np.searchsorted(who[by_customer], np.arange(len(c) + 1))

    def settle(i, amount, t, what, payment=0):
        amount = np.round(amount, 2)
        left[i] = np.round(left[i] - amount, 2)
        applied.append(pd.DataFrame({"i": i, "amount": amount, "day": t, "what": what, "payment": payment}))

    def carry_on(i, t):
        """What happens to invoices whose first payment left something open."""
        rest = i[left[i] > 0]
        plan[rest] = runs[kind[who[rest]], np.minimum(t + r.integers(25, 60, len(rest)), runs.shape[1] - 1)]
        part[rest] = 1.0

    for t in range(DAYS):
        to = from_[t + 1]
        live = np.flatnonzero(left[:to] > 0)
        done = live[closed[live] == t]                          # disputes that end today
        if len(done):
            credit = done[given[done] > 0]
            settle(credit, np.where(given[credit] == 1, left[credit], left[credit] * given[credit]), t, "Credit note")
            plan[done] = runs[kind[who[done]], np.minimum(t + r.integers(3, 16, len(done)), runs.shape[1] - 1)]
        weekday = (START + pd.Timedelta(days=t)).weekday()
        if weekday < 5:
            pay = live[(plan[live] == t) & (left[live] > 0) & (stops[who[live]] > t)]
            if len(pay):
                groups = np.unique(who[pay])
                number = {int(g): len(payments) + k + 1 for k, g in enumerate(groups)}
                hidden = {int(g) for g in groups[r.random(len(groups)) < col["no_reference"][groups]]}
                amount = np.round(left[pay] * part[pay], 2)
                payer = who[pay]
                for g in groups:
                    payments.append((int(g), t, round(float(amount[payer == g].sum()), 2)))
                unclear = np.isin(payer, list(hidden))
                pid = np.array([number[int(g)] for g in payer])
                settle(pay[~unclear], amount[~unclear], t, "Payment", pid[~unclear])
                carry_on(pay[~unclear], t)
                plan[pay[unclear]] = NEVER
                for g in hidden:                                # the money is here, but nobody knows yet for what
                    m = payer == g
                    waiting.append((t + 2 + int(r.exponential(17)), pay[m], amount[m], pid[m]))
            for w in [w for w in waiting if w[0] <= t]:
                settle(w[1], np.minimum(w[2], left[w[1]]), t, "Payment", w[3])
                carry_on(w[1], t)
            waiting = [w for w in waiting if w[0] > t]
            gone = live[(known[who[live]] + 75 <= t) & (left[live] > 0)]
            if len(gone):
                settle(gone, left[gone], t, "Write-off")
            overdue = live[(due[live] < t - 5) & (left[live] > 0) & ~((opened[live] <= t) & (closed[live] > t)) & (known[who[live]] > t)]
            chase = np.zeros(len(c), bool)
            chase[who[overdue]] = True
            for k, team in enumerate(teams):
                listed = team[chase[team]]
                listed = listed[np.argsort(rank[listed])]
                if not len(listed):
                    continue
                at = np.searchsorted(rank[listed], stopped[k], side="right")
                todo = np.roll(listed, -at)[:CALLS]
                stopped[k] = rank[todo[-1]]
                for g in todo:
                    mine = by_customer[edge[g]:edge[g + 1]]
                    mine = mine[(due[mine] < t) & (left[mine] > 0) & (day[mine] <= t) & ~((opened[mine] <= t) & (closed[mine] > t))]
                    u, owes = r.random(), round(float(left[mine].sum()), 2)
                    if u < 0.34:
                        calls.append((t, g, "No answer", -1, 0.0, owes))
                    elif u < 0.52:
                        calls.append((t, g, "Will pay in the next run", -1, 0.0, owes))
                        if r.random() < 0.35:
                            soon = runs[kind[g], t + 1]
                            plan[mine] = np.where(plan[mine] < NEVER, np.minimum(plan[mine], soon), plan[mine])
                    else:
                        when = int(runs[0, t + r.integers(2, 11)])
                        calls.append((t, g, "Promised a date", when, owes, owes))
                        if r.random() < col["keeps_word"][g]:
                            plan[mine] = np.where(plan[mine] < NEVER, np.minimum(plan[mine], when), plan[mine])

    date = lambda x: pd.to_datetime(START) + pd.to_timedelta(x, unit="D")  # noqa: E731
    ids = np.arange(1, size + 1)
    open_account = c["opened"].to_numpy()
    facts = {
        "customer": pd.DataFrame({"customer_id": c["customer_id"], "account": c["account"], "customer": c["customer"], "segment": c["segment"], "region": c["region"], "team": c["team"], "terms": c["terms"], "credit_limit": c["credit_limit"], "opened_on": date(open_account),
                                  "administration_on": date(np.where(known < DAYS, known, 0)).where(known < DAYS)}),
        "invoice": pd.DataFrame({"invoice_id": ids, "customer_id": who + 1, "invoiced_on": date(day), "due_on": date(due), "net": v["net"], "vat": v["vat"], "gross": gross}),
        "payment": pd.DataFrame(payments, columns=["c", "day", "received"]).assign(payment_id=lambda x: np.arange(1, len(x) + 1), customer_id=lambda x: x["c"] + 1, received_on=lambda x: date(x["day"]))[["payment_id", "customer_id", "received_on", "received"]],
        "dispute": pd.DataFrame({"invoice_id": ids, "opened_on": date(np.where(opened < DAYS, opened, 0)), "closed_on": pd.Series(date(np.where(closed < DAYS, closed, 0))).where(closed < DAYS), "reason": reason})[opened < DAYS],
        "call": pd.DataFrame(calls, columns=["day", "c", "outcome", "promise", "promised", "overdue"]).assign(called_on=lambda x: date(x["day"]), customer_id=lambda x: x["c"] + 1, promised_on=lambda x: date(x["promise"].clip(lower=0)).where(x["promise"] >= 0))[
            ["called_on", "customer_id", "outcome", "promised_on", "promised", "overdue"]]}
    a = pd.concat(applied, ignore_index=True)
    a["invoice_id"], a["applied_on"] = a["i"] + 1, date(a["day"])
    facts["entry"] = a[["invoice_id", "applied_on", "what", "amount", "payment"]].rename(columns={"payment": "payment_id"})
    return {k: x.reset_index(drop=True) for k, x in facts.items()}, c
