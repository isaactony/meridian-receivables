"""How much of what is owed will never come: a loss rate for each age, learned from invoices whose end is known."""
import numpy as np
import pandas as pd

BANDS = ["Not yet due", "1 to 30 days", "31 to 60 days", "61 to 90 days", "91 to 180 days", "Over 180 days"]
FROM = np.array([-9999, 1, 31, 61, 91, 181])                      # the first day late that belongs to each band


def band(late):
    return np.searchsorted(FROM, late, side="right") - 1


def loss_rates(x, facts, t):
    """Of all money that was ever open at this age, which share was written off in the end? Only invoices that are at least a year old, because younger ones have not had the time to fail."""
    e = facts["entry"]
    off = e[(e["what"] == "Write-off") & (x.day(e["applied_on"]) < t)].groupby("invoice_id")["amount"].sum()
    lost = np.zeros(len(x.gross))
    lost[off.index.to_numpy() - 1] = off.to_numpy()
    end = np.full(len(x.gross), x.never)
    left, _ = x.open(t)
    last = np.zeros(len(x.gross), int)
    m = x.e_day < t
    np.maximum.at(last, x.e_invoice[m], x.e_day[m])
    end[left <= 0] = last[left <= 0]
    old = x.issued < t - 365
    rows = []
    for b, name in enumerate(BANDS):
        reached = old & (end > (x.issued if b == 0 else x.due + FROM[b]))
        rows.append((b, name, x.gross[reached].sum().round(2), lost[reached].sum().round(2)))
    out = pd.DataFrame(rows, columns=["band_id", "band", "reached", "lost"])
    out["loss_rate"] = out["lost"] / out["reached"]
    return out
