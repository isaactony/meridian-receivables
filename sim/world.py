"""The business customers of Meridian Retail Co, and how each of them tends to pay.

Everything in here is hidden from the report. The planning code sees only the ledger that `sim.ledger` writes.
"""
import numpy as np
import pandas as pd

SEED = 20260112
START, FIRST_REPORT = pd.Timestamp("2022-07-04"), pd.Timestamp("2023-01-02")       # half a year to fill the ledger before the report begins
TODAY = pd.Timestamp("2025-12-29")                                               # a Monday morning. The ledger holds everything up to Sunday evening
DAYS = (TODAY - START).days
CUSTOMERS, NEVER = 2400, 10**6

# segment: (share of customers, invoices a month, usual invoice in pounds, extra days late, chance to fail in a year, busy months)
SEGMENTS = {
    "Offices": (0.27, 2.3, 430, 0, 0.007, (9, 1)), "Hotels and cafés": (0.20, 3.0, 520, 6, 0.022, (4, 5, 11)), "Gyms and clubs": (0.13, 1.7, 780, 3, 0.014, (1, 9)),
    "Schools and councils": (0.14, 2.1, 690, 9, 0.0, (7, 8, 9)), "Independent shops": (0.18, 3.1, 460, 5, 0.030, (10, 11, 12)), "Salons": (0.08, 1.8, 240, 2, 0.016, (11, 12)),
}
REGIONS = {"North": 0.29, "Central": 0.21, "South": 0.24, "East": 0.13, "West": 0.13}
TERMS = {14: 0.10, 30: 0.62, 45: 0.10, 60: 0.18}
CONTROLLERS = {"North": "Team North", "Central": "Team Midlands and West", "West": "Team Midlands and West", "South": "Team South and East", "East": "Team South and East"}
PLACES = {"North": ["Leeds", "Hexham", "Ripon", "Kendal", "Durham", "Skipton", "Whitby", "Bolton"], "Central": ["Rugby", "Stafford", "Lichfield", "Oakham", "Kettering", "Derby"], "South": ["Lewes", "Winchester", "Arundel", "Reigate", "Romsey", "Horsham", "Gosport"],
          "East": ["Ely", "Thetford", "Cromer", "Ipswich", "Maldon"], "West": ["Frome", "Totnes", "Stroud", "Wells", "Bideford"]}
FIRST = ["Alder", "Amberley", "Ashdown", "Beacon", "Birch", "Blackthorn", "Bramble", "Calder", "Cedar", "Copper", "Curlew", "Dovecote", "Elmwood", "Fallow", "Fernhill", "Foxglove", "Gable", "Greenway", "Harbour", "Hawthorn", "Hazel", "Heron", "Hollow", "Ivy",
         "Juniper", "Kestrel", "Kingfisher", "Lantern", "Larch", "Linden", "Lark", "Maple", "Meadow", "Millstone", "Moorland", "Nightingale", "Oakfield", "Old Mill", "Orchard", "Otter", "Pebble", "Pennine", "Plover", "Quarry", "Redwood", "Riverside", "Rookery", "Rowan",
         "Saltmarsh", "Sandpiper", "Silver Birch", "Skylark", "Starling", "Stonebridge", "Sycamore", "Tannery", "Thistle", "Tidewater", "Wharf", "Willow", "Windmill", "Woodpecker", "Wren", "Yew Tree"]
LAST = {"Offices": ["Accountants", "Architects", "Consulting", "Design", "Insurance Services", "Lettings", "Surveyors", "Software", "Print Works", "Engineering"], "Hotels and cafés": ["Hotel", "Café", "Guest House", "Inn", "Kitchen", "Coffee House", "Tea Rooms"],
        "Gyms and clubs": ["Fitness", "Sports Club", "Gym", "Tennis Club", "Leisure Centre", "Climbing"], "Schools and councils": ["Primary School", "Academy", "College", "Community Trust", "Parish Council", "Nursery"],
        "Independent shops": ["Gifts", "Homeware", "Stores", "Hardware", "Trading", "Interiors", "Electrical"], "Salons": ["Hair", "Beauty", "Spa", "Barbers", "Skin Clinic"]}


def customers(seed=SEED, n=CUSTOMERS):
    r = np.random.default_rng(seed)
    segment = r.choice(list(SEGMENTS), n, p=[s[0] for s in SEGMENTS.values()])
    look = pd.DataFrame(SEGMENTS, index=["share", "rate", "size", "extra", "fails", "busy"]).T.loc[segment]
    region = r.choice(list(REGIONS), n, p=list(REGIONS.values()))
    names, used = [], set()
    for s, g in zip(segment, region):
        while True:
            name = f"{r.choice(FIRST)} {r.choice(LAST[s])}, {r.choice(PLACES[g])}"
            if name not in used:
                break
        used.add(name)
        names.append(name)
    big = r.lognormal(-0.5, 1.0, n)
    terms = np.where(segment == "Schools and councils", 30, r.choice(list(TERMS), n, p=list(TERMS.values())))
    kind = r.choice(4, n, p=[0.50, 0.29, 0.14, 0.07])
    late = np.array([-12.0, 1.0, 21.0, 60.0])[kind] + look["extra"].to_numpy(float) + r.normal(0, 2.5, n)
    opened = np.where(r.random(n) < 0.68, 0, r.integers(20, DAYS - 60, n))
    fails = np.where(r.random(n) < 1 - (1 - look["fails"].to_numpy(float) * np.array([0.6, 1.0, 1.7, 2.5])[kind]) ** (DAYS / 365), r.integers(260, DAYS + 40, n), NEVER)
    fails = np.where(fails > opened + 200, fails, NEVER)
    drift = r.random(n)                                       # some get slower, a few get better, and a business that fails nearly always gets slower first
    slower = np.where((fails < NEVER) & (drift < 0.85), fails - r.integers(130, 280, n), np.where((fails == NEVER) & (drift < 0.09), r.integers(300, DAYS - 40, n), NEVER))
    better = np.where((fails == NEVER) & (drift > 0.95), r.integers(300, DAYS - 200, n), NEVER)
    rate, size = look["rate"].to_numpy(float) * np.clip(big, 0.25, 9) ** 0.55, look["size"].to_numpy(float) * np.clip(big, 0.2, 14) ** 0.75
    limit = np.ceil(rate * size * 1.2 * (terms + 30) / 30 * r.uniform(1.3, 3.2, n) / 500) * 500 + 1000
    return pd.DataFrame({
        "customer_id": np.arange(1, n + 1), "account": [f"M{10000 + i}" for i in r.permutation(n)], "customer": names, "segment": segment, "region": region, "team": pd.Series(region).map(CONTROLLERS),
        "terms": terms, "credit_limit": limit.astype(int), "rate": rate, "size": size, "opened": opened, "late": late, "spread": 2.0 + 0.30 * np.maximum(late, 0),
        "run": r.choice(8, n, p=[0.36, 0.06, 0.07, 0.08, 0.11, 0.17, 0.09, 0.06]) + 8 * (r.random(n) < 0.7), "slower": slower, "better": better, "fails": fails, "keeps_word": np.clip(0.80 - 0.0095 * np.maximum(late, 0) + r.normal(0, 0.08, n), 0.08, 0.95),
        "no_reference": np.clip(r.gamma(0.5, 0.034, n), 0, 0.4), "argues": np.clip(r.gamma(0.8, 0.03, n), 0, 0.3)})


def pay_days(run_days=DAYS + 400):
    """For every kind of payment run, the first day on or after a date on which money can go out.

    0 is any weekday, 1 to 5 once a week, 6 twice a month and 7 once a month. Eight more are the same but closed from 24 December to 1 January.
    """
    d = pd.date_range(START, periods=run_days)
    week, open_ = d.weekday.to_numpy(), d.weekday.to_numpy() < 5
    work = pd.Series(open_, d)
    month_end = np.zeros(run_days, bool)
    middle = np.zeros(run_days, bool)
    for _, g in work[work].groupby([work[work].index.year, work[work].index.month]):
        month_end[d.get_loc(g.index[-1])] = True
        if len(later := g.index[g.index.day >= 15]):
            middle[d.get_loc(later[0])] = True
    closed = ((d.month == 12) & (d.day >= 24)) | ((d.month == 1) & (d.day == 1))
    goes = [open_, *[week == k for k in range(5)], middle | month_end, month_end]
    out = np.full((16, run_days), run_days - 1)
    for k in range(16):
        ok = goes[k % 8] & ~closed if k >= 8 else goes[k % 8]
        if k == 15 or k == 14:                                 # a month-end run that falls into the closed days happens on the first open day
            ok = ok | (open_ & (d.month == 1) & (d.day >= 2) & (d.day <= 4))
        nxt = run_days - 1
        for t in range(run_days - 1, -1, -1):
            nxt = t if ok[t] else nxt
            out[k, t] = nxt
    return out
