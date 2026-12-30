"""How each customer tends to pay, learned from the ledger as it stood on a given morning.

The one question behind everything here: of the invoices that were still open this many days after the due date,
which share was paid on the next day? Answered for every day, this gives the chance that any open invoice is paid by any date.
Statisticians call it a hazard rate. Its strength is that open invoices count too, as "not paid so far".
"""
import numpy as np
import pandas as pd

EARLY, LATE = 60, 400                                          # days before and after the due date that a curve covers
SPAN = EARLY + LATE
OWN = 12                                                       # a customer's habit counts fully only with many invoices. Until then it is mixed with this many typical ones
DAY = pd.Timedelta(days=1)


class Ledger:
    """The facts as arrays of days, so that any past morning can be looked at quickly."""

    def __init__(self, facts):
        self.start = facts["invoice"]["invoiced_on"].min().normalize()
        self.customer, self.invoice = facts["customer"], facts["invoice"]
        n, never = len(self.invoice), 10**6
        self.never = never

        def day(x):
            return ((x - self.start) / DAY).fillna(never).astype(int).to_numpy()
        self.day = day
        self.e_payment = (facts["entry"]["what"] == "Payment").to_numpy()
        e = facts["entry"].merge(facts["payment"][["payment_id", "received_on"]], on="payment_id", how="left")
        self.e_invoice, self.e_day, self.e_amount = e["invoice_id"].to_numpy() - 1, day(e["applied_on"]), e["amount"].to_numpy()
        self.who, self.issued, self.due, self.gross = self.invoice["customer_id"].to_numpy() - 1, day(self.invoice["invoiced_on"]), day(self.invoice["due_on"]), self.invoice["gross"].to_numpy()
        first = e[e["what"] == "Payment"].sort_values("applied_on", kind="stable").drop_duplicates("invoice_id")
        self.paid, self.known, self.ended = (np.full(n, never) for _ in range(3))
        self.paid[first["invoice_id"].to_numpy() - 1] = day(first["received_on"])              # the day the money came
        self.known[first["invoice_id"].to_numpy() - 1] = day(first["applied_on"])               # the day the team knew what it was for
        other = e[e["what"] != "Payment"].groupby("invoice_id")["applied_on"].min()
        self.ended[other.index.to_numpy() - 1] = day(other)
        d = facts["dispute"]
        self.argued, self.settled = np.full(n, never), np.full(n, never)
        self.argued[d["invoice_id"].to_numpy() - 1], self.settled[d["invoice_id"].to_numpy() - 1] = day(d["opened_on"]), day(d["closed_on"])
        p = facts["payment"]
        self.p_who, self.p_day, self.p_amount = p["customer_id"].to_numpy() - 1, day(p["received_on"]), p["received"].to_numpy()
        self.broke = day(self.customer["administration_on"])
        self.segment = pd.Categorical(self.customer["segment"]).codes.astype(int)
        self.size = len(self.customer)

    def open(self, t):
        """What is left of every invoice on the morning of day t, and what has been received but not matched."""
        before = self.e_day < t
        left = np.where(self.issued < t, self.gross, 0.0) - np.bincount(self.e_invoice[before], self.e_amount[before], len(self.gross))
        cash = np.bincount(self.p_who[self.p_day < t], self.p_amount[self.p_day < t], self.size)
        paid = before & self.e_payment
        used = np.bincount(self.who[self.e_invoice[paid]], self.e_amount[paid], self.size)
        return left.round(2), (cash - used).round(2)


def calendar(x, t, days):
    """How much more or less money comes in on each of the next days than on an average day.

    Many companies pay on the 15th and on the last working day of a month, hardly any at a weekend, and some close between Christmas and New Year.
    The size of each effect is learned from the two years before day t.
    """
    d = pd.date_range(x.start, periods=t + days + 40)
    work = pd.Series(np.flatnonzero(d.weekday < 5), d[d.weekday < 5])
    kind = np.where(d.weekday < 5, 1, 0)
    kind[work.groupby([work.index.year, work.index.month]).last()] = 3
    kind[work[work.index.day >= 15].groupby([work[work.index.day >= 15].index.year, work[work.index.day >= 15].index.month]).first()] = 2
    kind[((d.month == 12) & (d.day >= 24)) | ((d.month == 1) & (d.day == 1))] = np.where(d.weekday[((d.month == 12) & (d.day >= 24)) | ((d.month == 1) & (d.day == 1))] < 5, 4, 0)
    kind[(d.month == 1) & (d.day >= 2) & (d.day <= 6) & (d.weekday < 5)] = 5
    a = max(0, t - 728)
    cash = np.bincount(x.p_day[x.p_day < t], x.p_amount[x.p_day < t], t)[a:]
    usual = pd.Series(cash).rolling(91, center=True, min_periods=45).mean().to_numpy()
    share = np.bincount(kind[a:t], cash, 6) / np.maximum(np.bincount(kind[a:t], usual, 6), 1)
    return share[kind[t:t + days]]


def curves(x, t, years=1.0, own=OWN):
    """For each customer the chance, day by day from the due date, that an invoice still open is paid. Uses only what was known on the morning of day t."""
    use = np.flatnonzero((x.issued < t) & (x.issued >= t - 365 * years - 60) & (x.argued >= t))
    known = x.known[use] < t
    stop = np.where(known, x.paid[use], np.minimum(x.ended[use], t))
    at = np.clip(stop - x.due[use] + EARLY, 0, SPAN - 1)
    who = x.who[use]

    typical = np.bincount(who, x.gross[use], x.size) / np.maximum(np.bincount(who, minlength=x.size), 1)
    weight = np.clip(x.gross[use] / np.maximum(typical[who], 1), 0.1, 5)                       # large invoices are paid later, and they matter more for cash

    def count(key, groups):
        paid = np.bincount(key[known] * SPAN + at[known], weight[known], groups * SPAN).reshape(groups, SPAN)
        left = np.bincount(key * SPAN + at, weight, groups * SPAN).reshape(groups, SPAN)
        return paid, left[:, ::-1].cumsum(1)[:, ::-1] - (left - paid)                          # an invoice still open today was at risk up to yesterday
    paid, risk = count(np.zeros(len(use), int), 1)
    wide = np.ones(29) / 29
    everybody = np.convolve(paid[0], wide, "same") / np.maximum(np.convolve(risk[0], wide, "same"), 1)
    paid, risk = count(x.segment[who], x.segment.max() + 1)
    group = (paid + 60 * everybody) / (risk + 60)
    paid, risk = count(who, x.size)
    rate = np.clip((paid + own * group[x.segment]) / (risk + own), 0, 0.6)
    rate[x.broke < t] = 0                                      # a customer in administration does not pay
    return rate


def still_open(rate, who, late, pace):
    """The chance that an invoice is still open after each of the next days. pace is the calendar of those days, late how late the invoice is this morning."""
    at = np.clip(late[:, None] + EARLY + np.arange(len(pace)), 0, SPAN - 1)
    chance = np.clip(rate[who[:, None], at] * pace, 0, 0.95)
    return np.cumprod(1 - chance, 1)


def dispute_curve(x, t):
    """The same for invoices in dispute, counted from the day the customer objected."""
    use = np.flatnonzero(x.argued < t)
    known = x.known[use] < t
    stop = np.where(known, x.paid[use], np.minimum(x.ended[use], t)) - x.argued[use]
    at = np.clip(stop, 0, LATE - 1)
    paid, left = np.bincount(at[known], minlength=LATE), np.bincount(at, minlength=LATE)
    risk = left[::-1].cumsum()[::-1]
    wide = np.ones(9) / 9
    return np.clip(np.convolve(paid, wide, "same") / np.maximum(np.convolve(risk, wide, "same"), 1), 0, 0.6)
