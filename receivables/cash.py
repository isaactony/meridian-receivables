"""The cash that should arrive in each of the next 13 weeks, and how such a forecast would have done in the past."""
import numpy as np

from receivables.habits import LATE, calendar, curves, dispute_curve, still_open

WEEKS = 13
SOURCES = ["Not yet due", "Overdue", "In dispute", "Not yet invoiced"]


def new_invoices(x, t):
    """What each customer will probably be invoiced on each day of the next 13 weeks: its last half year, moved by the season of its segment."""
    def billed(a, b, by, n):
        m = (x.issued >= a) & (x.issued < b)
        return np.bincount(by[x.who[m]], x.gross[m], n)
    n = x.segment.max() + 1
    recent = billed(t - 182, t, np.arange(x.size), x.size)
    recent[x.broke < t] = 0
    out = np.zeros((x.size, WEEKS))
    for w in range(WEEKS):
        a = t - 364 + 7 * w
        same = billed(a - 7, a + 14, x.segment, n) / 3            # the same weeks a year ago, smoothed over three
        season = same / np.maximum(billed(t - 364 - 182, t - 364, x.segment, n) / 26, 1)
        out[:, w] = recent / 26 * season[x.segment]
    return out


def forecast(x, t, rate=None, detail=False):
    """Expected cash of every week, from the invoices that are open and from those that will be written meanwhile."""
    rate = curves(x, t) if rate is None else rate
    pace = calendar(x, t, 7 * WEEKS)
    left, _ = x.open(t)
    i = np.flatnonzero(left > 0)
    who, late = x.who[i], t - x.due[i]
    keep = still_open(rate, who, late, pace)
    argued = (x.argued[i] < t) & (x.settled[i] >= t)
    since = np.clip(t - x.argued[i][argued, None] + np.arange(7 * WEEKS), 0, LATE - 1)
    keep[argued] = np.cumprod(1 - np.clip(dispute_curve(x, t)[since] * pace, 0, 0.95), 1)
    keep[x.broke[who] < t] = 1
    keep = np.concatenate([np.ones((len(i), 1)), keep[:, 6::7]], 1)
    cash = left[i, None] * -np.diff(keep, axis=1)
    bill, terms = new_invoices(x, t), x.customer["terms"].to_numpy()
    later = np.zeros((x.size, WEEKS))
    everyone = np.arange(x.size)
    for v in range(WEEKS):                                        # the invoices of week v, all written on its Thursday
        gone = still_open(rate, everyone, -terms, pace[7 * v + 3:])
        gone = np.concatenate([np.ones((x.size, 1)), gone[:, 3::7]], 1)
        later[:, v:] += bill[:, [v]] * -np.diff(gone, axis=1)
    if not detail:
        return cash.sum(0) + later.sum(0)
    return i, np.where(argued, 2, np.where(late > 0, 1, 0)), cash, later


def simple(x, t, delay=0):
    """What a spreadsheet does: every invoice is paid on its due date plus the average delay, and what is overdue already comes next week."""
    left, _ = x.open(t)
    i = np.flatnonzero(left > 0)
    week = np.clip((x.due[i] + delay - t) // 7, 0, 99)
    out = np.bincount(week, left[i], 100)[:WEEKS]
    bill, terms = new_invoices(x, t), x.customer["terms"].to_numpy()
    for v in range(WEEKS):
        w = (7 * v + 3 + terms + delay) // 7
        out += np.bincount(np.minimum(w, 99), bill[:, v], 100)[:WEEKS]
    return out


def average_delay(x, t):
    m = (x.known < t) & (x.known >= t - 365)
    return int(round(np.average((x.paid - x.due)[m], weights=x.gross[m])))


def came(x, t):
    """The cash that really arrived in each of the 13 weeks after day t."""
    m = (x.p_day >= t) & (x.p_day < t + 7 * WEEKS)
    return np.bincount((x.p_day[m] - t) // 7, x.p_amount[m], WEEKS)
