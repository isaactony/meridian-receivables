"""Whom to call today, why, and whether that choice is better than the ways teams usually choose."""
import numpy as np
import pandas as pd

from receivables.habits import calendar, curves, still_open
from sim.ledger import CALLS

WAIT = 14                                                        # a call is worth making for money that would otherwise still be missing in two weeks
GRACE = 5                                                        # nobody is chased in the first days after the due date
ACTIONS = ["Call today", "Call next", "Send a reminder", "Wait for the promise", "Match the payment first", "Settle the dispute", "File a claim"]


def accounts(x, t, rate=None):
    """Every customer with something overdue on the morning of day t: how much, how late, and what would probably still be open in two weeks without a call."""
    rate = curves(x, t) if rate is None else rate
    left, unmatched = x.open(t)
    i = np.flatnonzero((left > 0) & (x.due < t))
    who, late = x.who[i], t - x.due[i]
    argued = (x.argued[i] < t) & (x.settled[i] >= t)
    keep = still_open(rate, who, late, calendar(x, t, WAIT))[:, -1]
    keep[x.broke[who] < t] = 1
    chase = (late > GRACE) & ~argued

    def total(v, m=None):
        v = np.broadcast_to(v, len(i))
        return np.bincount(who if m is None else who[m], v if m is None else v[m], x.size)
    a = pd.DataFrame({"c": np.arange(x.size), "overdue": total(left[i]), "disputed": total(left[i], argued), "chaseable": total(left[i], chase), "stays": total(left[i] * keep, chase), "invoices": total(1.0, chase).astype(int), "unmatched": unmatched})
    a["oldest"] = pd.Series(late).groupby(who).max().reindex(a["c"]).fillna(0).astype(int)
    a["oldest_chaseable"] = pd.Series(late[chase]).groupby(who[chase]).max().reindex(a["c"]).fillna(0).astype(int)
    a["broke"] = x.broke < t
    return a[a["overdue"] > 0].reset_index(drop=True)


def usual(x, t):
    """The days late that are normal for each customer: median and upper edge of the last year, and the last 90 days on their own."""
    m = (x.known < t) & (x.known >= t - 365)
    late, who, recent = (x.paid - x.due)[m], x.who[m], x.known[m] >= t - 90
    g = pd.Series(late).groupby(who)
    old, new = pd.Series(late[~recent]).groupby(who[~recent]), pd.Series(late[recent]).groupby(who[recent])
    out = pd.DataFrame({"usual": g.median(), "upper": g.quantile(0.9), "paid_invoices": g.size(), "before": old.mean().where(old.size() >= 5), "lately": new.mean().where(new.size() >= 3)}).reindex(np.arange(x.size))
    out["change"] = out["lately"] - out["before"]
    return out


def promises(x, facts, t):
    """Every promise made before day t, and whether nine tenths of it had arrived three days after the promised day."""
    c = facts["call"]
    c = c.assign(c=c["customer_id"] - 1, day=x.day(c["called_on"]), promise=x.day(c["promised_on"]))
    c = c[c["day"] < t].reset_index(drop=True)
    p = pd.DataFrame({"c": x.p_who, "p": x.p_day, "v": x.p_amount}).sort_values(["c", "p"], kind="stable")
    edge = np.searchsorted(p["c"].to_numpy(), np.arange(x.size + 1))
    day, run = p["p"].to_numpy(), np.concatenate([[0], p["v"].cumsum()])
    got = np.zeros(len(c))
    for k, (g, a, b) in enumerate(zip(c["c"], c["day"], c["promise"])):
        if b < x.never:
            s = slice(edge[g], edge[g + 1])
            got[k] = run[edge[g] + np.searchsorted(day[s], min(b + 4, t))] - run[edge[g] + np.searchsorted(day[s], a)]
    c["came"] = got.round(2)
    c["state"] = np.select([c["promise"] == x.never, c["came"] >= 0.9 * c["promised"], c["promise"] + 3 >= t], ["", "Kept", "Open"], "Broken")
    return c


def today(x, facts, t, rate=None):
    """One line for every customer with something overdue: what to do, in which order, and why."""
    a = accounts(x, t, rate).merge(usual(x, t), left_on="c", right_index=True, how="left")
    said = promises(x, facts, t)
    last = said.drop_duplicates("c", keep="last").set_index("c")[["day", "outcome", "promise", "state"]].rename(columns={"day": "called", "promise": "promised"})
    a = a.merge(last, left_on="c", right_index=True, how="left")
    a["state"], a["outcome"] = a["state"].fillna(""), a["outcome"].fillna("Never called")
    ago = t - a["called"].fillna(-999)
    chance = 1 - a["stays"] / a["chaseable"].where(a["chaseable"] > 0)
    a["chance"] = chance
    waits = (a["state"] == "Open") | ((a["outcome"] == "Will pay in the next run") & (ago <= 7))
    a["action"] = np.select([a["broke"], a["unmatched"] >= 0.5 * a["overdue"], (a["chaseable"] <= 0) & (a["disputed"] > 0), waits, (a["chaseable"] <= 0) | (chance >= 0.75)],
                            ["File a claim", "Match the payment first", "Settle the dispute", "Wait for the promise", "Send a reminder"], "Call next")
    calls = a["action"] == "Call next"
    a["team"] = x.customer["team"].to_numpy()[a["c"]]
    a["place"] = a[calls].groupby("team")["stays"].rank(ascending=False, method="first")
    a.loc[a["place"] <= CALLS, "action"] = "Call today"
    a["queue"] = a["stays"].where(calls).rank(ascending=False, method="first")
    a["reason"] = np.select([~calls, (a["state"] == "Broken") & (ago <= 45), a["paid_invoices"].fillna(0) < 3, a["change"] >= 12, a["oldest_chaseable"] > a["upper"] + 5, a["oldest_chaseable"] > 60],
                            ["", "Broke a promise", "New, no habit yet", "Pays later than before", "Late even for them", "Over 60 days late"], "Always pays late")
    return a


def test_of_choices(x, facts, t, weeks=50):
    """On every Monday of the last year each way of choosing picks as many accounts as the team can call. How much of what they owed was still missing two weeks later?"""
    out, n = [], 3 * CALLS
    for m in range(t - 7 * weeks, t - WAIT + 1, 7):
        a = accounts(x, m)
        a = a[(a["chaseable"] > 0) & ~a["broke"] & (a["unmatched"] < 0.5 * a["overdue"])]
        later, _ = x.open(m + WAIT)
        now, _ = x.open(m)
        i = np.flatnonzero((now > 0) & (x.due < m - GRACE) & ~((x.argued < m) & (x.settled >= m)))
        a["real"] = np.bincount(x.who[i], np.minimum(now[i], later[i]), x.size)[a["c"]]
        for name, pick in {"Expected to stay open": a.nlargest(n, "stays"), "Largest amount overdue": a.nlargest(n, "chaseable"), "Oldest invoice": a.nlargest(n, "oldest_chaseable"), "Next on the list": a}.items():
            share = n / len(a) if name == "Next on the list" else 1            # the list goes round, so on average it picks an average account
            out.append((m, name, pick["chaseable"].sum() * share, pick["real"].sum() * share, a["real"].sum()))
    return pd.DataFrame(out, columns=["day", "choice", "picked", "missing", "all_missing"])


EDGES = {"6 to 15 days": (6, 15), "16 to 30 days": (16, 30), "31 to 60 days": (31, 60), "Over 60 days": (61, 9999)}


def effect_of_a_call(x, facts, t, days=480):
    """The team goes through its list in account number order, so a call is as good as a draw of lots. Accounts called on a day are compared with those that were not."""
    c = facts["call"]
    called, who = x.day(c["called_on"]), c["customer_id"].to_numpy() - 1
    last = np.full(x.size, -999)
    rows, k = [], 0
    for m in range(0, t - WAIT):
        now = who[(called == m)]
        if m >= t - days and len(now) and k % 3 == 0:                          # every third working day is enough
            left, _ = x.open(m)
            later, _ = x.open(m + WAIT)
            i = np.flatnonzero((left > 0) & (x.due < m - GRACE) & ~((x.argued < m) & (x.settled >= m)))
            g = pd.DataFrame({"owes": np.bincount(x.who[i], left[i], x.size), "missing": np.bincount(x.who[i], np.minimum(left[i], later[i]), x.size), "late": pd.Series(m - x.due[i]).groupby(x.who[i]).max().reindex(np.arange(x.size)).to_numpy()})
            g["called"] = np.isin(np.arange(x.size), now)
            rows.append(g[(g["owes"] > 0) & (x.broke >= m) & (last < m - WAIT)])
        k += len(now) > 0
        last[now] = m
    a = pd.concat(rows)
    a["paid"] = 1 - a["missing"] / a["owes"]
    a["how_late"] = np.select([a["late"].between(*v) for v in EDGES.values()], list(EDGES), "")
    return a.groupby(["how_late", "called"], as_index=False).agg(accounts=("paid", "size"), paid_share=("paid", "mean"), spread=("paid", "std"))
