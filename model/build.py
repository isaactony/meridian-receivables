"""The semantic model as one definition: Direct Lake tables, relationships and measures."""
import base64
import json

from model.measures import M

S, D, I, N = "string", "dateTime", "int64", "double"
HOME = "Invoice"
TABLES = {  # model table: (delta table, {column: type})
    "Date": ("date", {"date": D, "week_start": D, "month_start": D, "month": S, "month_sort": I, "year_name": S, "past": I, "reported": I, "is_sunday": I}),
    "Customer": ("customer", {"customer_id": I, "account": S, "customer": S, "segment": S, "region": S, "team": S, "terms": I, "credit_limit": N, "opened_on": D, "administration_on": D, "usual_days": N, "days_before": N, "days_lately": N, "days_change": N, "promises_kept": N, "in_administration": I, "active": I}),
    "Band": ("band", {"band_id": I, "band": S, "is_overdue": I}),
    "Invoice": ("invoice", {"invoice_id": I, "invoice_no": S, "customer_id": I, "invoiced_on": D, "due_on": D, "paid_on": D, "net": N, "gross": N, "paid": N, "credited": N, "written_off": N, "open_amount": N, "days_late": I, "days_overdue": I, "band_id": I, "is_open": I, "in_dispute": I, "state": S, "expected_loss": N}),
    "Balance": ("balance", {"date": D, "customer_id": I, "band_id": I, "amount": N}),
    "Payment": ("payment", {"payment_id": I, "customer_id": I, "received_on": D, "received": N, "not_matched": N, "days_waiting": I}),
    "Dispute": ("dispute", {"invoice_id": I, "invoice_no": S, "opened_on": D, "closed_on": D, "reason": S, "customer_id": I, "gross": N, "days_open": I, "is_open": I, "credited": N, "blocked": N}),
    "Write-off": ("write_off", {"invoice_id": I, "customer_id": I, "written_off_on": D, "lost_amount": N}),
    "Call": ("call", {"called_on": D, "customer_id": I, "outcome": S, "promised_on": D, "promised": N, "overdue": N, "came": N, "state": S}),
    "Action": ("action", {"customer_id": I, "action": S, "action_sort": I, "queue": I, "place_in_team": I, "overdue_amount": N, "disputed_amount": N, "to_chase": N, "stays_open": N, "oldest_days": I, "usual_late": N, "upper_late": N, "invoices": I, "unmatched_amount": N, "reason": S, "last_call": D,
                          "last_outcome": S, "promised_on": D, "promise_state": S}),
    "Expected": ("expected", {"week_start": D, "customer_id": I, "source_id": I, "expected": N}),
    "Source": ("source", {"source_id": I, "source": S}),
    "Cash range": ("cash_range", {"week_start": D, "low_ratio": N, "high_ratio": N, "all_expected": N}),
    "Backtest": ("backtest", {"made_on": D, "week_start": D, "ahead": I, "method": S, "forecast_cash": N, "real_cash": N}),
    "Choice": ("choice", {"made_on": D, "choice": S, "picked": N, "missing": N, "all_missing": N}),
    "Call effect": ("call_effect", {"how_late": S, "how_late_sort": I, "not_called": N, "called": N, "accounts_not_called": I, "accounts_called": I}),
    "Loss rate": ("loss_rate", {"band_id": I, "band": S, "reached": N, "lost": N, "loss_rate": N}),
    "Habit": ("habit", {"customer_id": I, "days_after": I, "paid_own": N, "paid_typical": N}),
}
SORT = {("Date", "month"): "month_sort", ("Band", "band"): "band_id", ("Source", "source"): "source_id", ("Action", "action"): "action_sort", ("Call effect", "how_late"): "how_late_sort"}
KEYS = {"customer_id", "band_id", "source_id", "invoice_id", "payment_id", "month_sort", "action_sort", "how_late_sort", "past", "reported", "is_sunday", "is_open", "is_overdue"}
SHOWN = {("Invoice", "gross"), ("Invoice", "open_amount"), ("Invoice", "days_overdue"), ("Payment", "not_matched"), ("Payment", "days_waiting"), ("Dispute", "days_open"), ("Dispute", "blocked"), ("Backtest", "ahead"), ("Habit", "days_after"), ("Call", "promised"), ("Call", "came")}
FACTS = {"Invoice", "Balance", "Payment", "Dispute", "Write-off", "Call", "Action", "Expected", "Cash range", "Backtest", "Choice", "Call effect", "Loss rate", "Habit"}      # their numbers are read through measures only
LINKS = [("Balance", "date", "Date", "date"), ("Balance", "customer_id", "Customer", "customer_id"), ("Balance", "band_id", "Band", "band_id"),
         ("Invoice", "customer_id", "Customer", "customer_id"), ("Invoice", "invoiced_on", "Date", "date"), ("Invoice", "band_id", "Band", "band_id"),
         ("Payment", "customer_id", "Customer", "customer_id"), ("Payment", "received_on", "Date", "date"), ("Dispute", "customer_id", "Customer", "customer_id"), ("Write-off", "customer_id", "Customer", "customer_id"), ("Write-off", "written_off_on", "Date", "date"),
         ("Call", "customer_id", "Customer", "customer_id"), ("Call", "called_on", "Date", "date"), ("Action", "customer_id", "Customer", "customer_id"), ("Expected", "customer_id", "Customer", "customer_id"), ("Expected", "week_start", "Date", "date"),
         ("Expected", "source_id", "Source", "source_id"), ("Cash range", "week_start", "Date", "date"), ("Backtest", "week_start", "Date", "date"), ("Loss rate", "band_id", "Band", "band_id"), ("Habit", "customer_id", "Customer", "customer_id")]
SLEEPING = [("Invoice", "paid_on", "Date", "date"), ("Invoice", "due_on", "Date", "date")]             # used only by measures that name them


def measure(name, m):
    out = {"name": name, "expression": m["dax"].splitlines(), "displayFolder": m["folder"]}
    if m["format"]:
        out["formatString"] = m["format"]
    if m["image"]:
        out["dataCategory"] = "ImageUrl"
    return out


def table(name):
    source, columns = TABLES[name]
    out = {"name": name, "columns": [], "partitions": [{"name": name, "mode": "directLake", "source": {"type": "entity", "entityName": source, "expressionSource": "Lake"}}]}
    for c, kind in columns.items():
        col = {"name": c, "dataType": kind, "sourceColumn": c, "summarizeBy": "none"}
        if kind == D:
            col["formatString"] = "dd mmm yyyy"
        elif kind == I:
            col["formatString"] = "#,0"
        elif kind == N:
            col["formatString"] = "#,0"
        if (name, c) in SORT:
            col["sortByColumn"] = SORT[name, c]
        if c in KEYS or (name in FACTS and kind in (I, N) and (name, c) not in SHOWN):
            col["isHidden"] = True
        out["columns"].append(col)
    if name == HOME:
        out["measures"] = [measure(n, m) for n, m in M.items()]
    return out


def model(lake):
    """lake is the OneLake address of the lakehouse, https://onelake.dfs.fabric.microsoft.com/<workspace>/<lakehouse>."""
    return {"compatibilityLevel": 1604, "model": {
        "culture": "en-GB", "defaultPowerBIDataSourceVersion": "powerBI_V3", "discourageImplicitMeasures": True,
        "expressions": [{"name": "Lake", "kind": "m", "expression": f'let Source = AzureStorage.DataLake("{lake}", [HierarchicalNavigation=true]) in Source'}],
        "tables": [table(t) for t in TABLES],
        "relationships": [{"name": f"{a}_{b}_{c}".replace(" ", ""), "fromTable": a, "fromColumn": b, "toTable": c, "toColumn": d} for a, b, c, d in LINKS]
        + [{"name": f"{a}_{b}_{c}", "fromTable": a, "fromColumn": b, "toTable": c, "toColumn": d, "isActive": False} for a, b, c, d in SLEEPING]}}


def parts(files):
    return [{"path": p, "payloadType": "InlineBase64", "payload": base64.b64encode(v if isinstance(v, bytes) else json.dumps(v).encode()).decode()} for p, v in files.items()]


def definition(lake):
    return {"format": "TMSL", "parts": parts({"model.bim": model(lake), "definition.pbism": {"version": "4.0", "settings": {}}})}
