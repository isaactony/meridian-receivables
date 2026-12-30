"""Writes the report as Power BI's own file format (PBIR): eight pages, a customer page to drill to, a tooltip and phone layouts."""
import json
from pathlib import Path

from model.build import HOME, parts
from model.measures import M
from report import specs

BASE = "https://developer.microsoft.com/json-schemas/fabric/item/report"
DENEB = "deneb7E15AEF80B9E4D4F8E12924291ECE89A"
INK, MUTED = "#1b2733", "#5d6b78"
HERE = Path(__file__).parent


def lit(v):
    if isinstance(v, bool):
        v = str(v).lower()
    elif isinstance(v, (int, float)):
        v = f"{v}D"
    else:
        v = "'" + v.replace("'", "''") + "'"
    return {"expr": {"Literal": {"Value": v}}}


def colour(v):
    return {"solid": {"color": lit(v) if isinstance(v, str) else v}}


NOTHING = {"fill": [{"properties": {"show": lit(False)}}], "outline": [{"properties": {"show": lit(False)}}]}         # a shape that only carries its title


SEGMENTS = ["Gyms and clubs", "Hotels and cafés", "Independent shops", "Offices", "Salons", "Schools and councils"]           # a Direct Lake slicer would offer an empty choice as well
TEAMS = ["Team Midlands and West", "Team North", "Team South and East"]


def field(ref):
    """'Customer.region' is a column, 'Overdue' is a measure."""
    if ref in M:
        return {"Measure": {"Expression": {"SourceRef": {"Entity": HOME}}, "Property": ref}}
    t, c = ref.split(".")
    return {"Column": {"Expression": {"SourceRef": {"Entity": t}}, "Property": c}}


def bound(measure):
    return {"expr": field(measure)}


def projection(ref, name=None):
    p = {"field": field(ref), "queryRef": f"{HOME}.{ref}" if ref in M else ref, "nativeQueryRef": ref if ref in M else ref.split(".")[1]}
    if name:
        p["displayName"] = name
    return p


def one_of(ref, values, number=False):
    """A filter: this column is one of these values."""
    t, c = ref.split(".")
    return {"Version": 2, "From": [{"Name": "t", "Entity": t, "Type": 0}], "Where": [{"Condition": {"In": {
        "Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "t"}}, "Property": c}}],
        "Values": [[{"Literal": {"Value": f"{v}L" if number else f"'{v}'"}}] for v in values]}}}]}


def keep(name, ref, values, number=False):
    return {"name": name, "field": field(ref), "type": "Categorical", "filter": one_of(ref, values, number), "howCreated": "User"}


def frame(title=None, sub=None, alt="", size=11, pad=0, bold=True):
    """Title, subtitle and alt text of a visual. A title can be fixed text or the name of a measure."""
    text = bound(title) if title in M else lit(title or "")
    out = {"title": [{"properties": {"show": lit(bool(title)), "text": text, "fontSize": lit(size), "bold": lit(bold), "fontColor": colour(INK), "titleWrap": lit(True)}}],
           "background": [{"properties": {"show": lit(False)}}], "border": [{"properties": {"show": lit(False)}}], "visualHeader": [{"properties": {"show": lit(False)}}],
           "padding": [{"properties": {k: lit(pad) for k in ("top", "bottom", "left", "right")}}], "general": [{"properties": {"altText": bound(alt) if alt in M else lit(alt)}}]}
    if sub:
        out["subTitle"] = [{"properties": {"show": lit(True), "text": bound(sub) if sub in M else lit(sub), "fontSize": lit(9), "fontColor": colour(MUTED), "titleWrap": lit(True)}}]
    return out


class Page:
    def __init__(self, name, title, width=1280, height=720, **more):
        self.name, self.visuals, self.mobile = name, {}, {}
        self.page = {"$schema": f"{BASE}/definition/page/2.1.0/schema.json", "name": name, "displayName": title, "displayOption": "FitToPage", "height": height, "width": width,
                     "objects": {"background": [{"properties": {"color": colour("#ffffff"), "transparency": lit(0)}}], "outspace": [{"properties": {"color": colour("#f4f6f7"), "transparency": lit(0)}}]}, **more}

    def add(self, name, kind, box, query=None, objects=None, container=None, filters=None, phone=None, sync=None, sort=None):
        x, y, w, h = box
        n = len(self.visuals)
        v = {"visualType": kind, "drillFilterOtherVisuals": True, "objects": objects or {}, "visualContainerObjects": container or frame()}
        if query:
            v["query"] = {"queryState": {role: {"projections": ps} for role, ps in query.items()}}
            if sort:
                v["query"]["sortDefinition"] = {"sort": [{"field": field(sort[0]), "direction": sort[1]}]}
        if sync:
            v["syncGroup"] = {"groupName": sync, "fieldChanges": True, "filterChanges": True}
        full = f"{self.name}_{name}"
        out = {"$schema": f"{BASE}/definition/visualContainer/2.15.0/schema.json", "name": full,
               "position": {"x": x, "y": y, "z": n, "width": w, "height": h, "tabOrder": n}, "visual": v}
        if filters:
            out["filterConfig"] = {"filters": filters}
        self.visuals[full] = out
        if phone:
            px, py, pw, ph = phone
            self.mobile[full] = {"$schema": f"{BASE}/definition/visualContainerMobileState/2.8.0/schema.json", "position": {"x": px, "y": py, "z": n, "width": pw, "height": ph, "tabOrder": n}}
        return full

    def deneb(self, name, box, fields, spec, title, sub, alt, **k):
        objects = {"vega": [{"properties": {"provider": lit("vegaLite"), "jsonSpec": lit(json.dumps(spec, ensure_ascii=False)), "jsonConfig": lit(json.dumps(specs.CONFIG)), "version": lit("6.4.1"),
                                            "enableTooltips": lit(True), "enableContextMenu": lit(True), "enableSelection": lit(False), "enableHighlight": lit(False)}}]}
        return self.add(name, DENEB, box, {"dataset": [projection(f) for f in fields]}, objects, frame(title, sub, alt), **k)

    def slicer(self, name, box, ref, values=None, label="", mode="Dropdown", sync=None, single=True, filters=None, phone=None, number=False):
        general = [{"properties": {"filter": {"filter": one_of(ref, values, number)}}}] if values else []
        objects = {"data": [{"properties": {"mode": lit(mode)}}], "selection": [{"properties": {"singleSelect": lit(single), "strictSingleSelect": lit(single and bool(values))}}],
                   "header": [{"properties": {"show": lit(False)}}], "items": [{"properties": {"textSize": lit(10), "fontColor": colour(INK)}}]}
        if general:
            objects["general"] = general
        return self.add(name, "slicer", box, {"Values": [{**projection(ref), "active": True}]}, objects, frame(alt=label), sync=sync, filters=filters, phone=phone)

    def top(self, headline, sub, phone=False, slicers=True):
        """What every page starts with: page tabs, slicers and a headline written by a measure."""
        on = {"id": "selected"}
        self.add("tabs", "pageNavigator", (22, 8, 872, 34), objects={
            "pages": [{"properties": {"showHiddenPages": lit(False), "showTooltipPages": lit(False)}}],
            "layout": [{"properties": {"cellPadding": lit(4)}}],
            "text": [{"properties": {"fontColor": colour(MUTED), "fontSize": lit(10)}, "selector": {"id": "default"}}, {"properties": {"fontColor": colour(INK), "bold": lit(True), "fontSize": lit(10)}, "selector": on}],
            "fill": [{"properties": {"show": lit(False)}}], "outline": [{"properties": {"show": lit(False)}}],
            "accentBar": [{"properties": {"show": lit(False)}}, {"properties": {"show": lit(True), "color": colour(INK), "position": lit("Bottom"), "width": lit(3)}, "selector": on}]},
            container=frame(alt="Page tabs"))
        self.add("headline", "shape", (28, 48, 1224, 66), objects=NOTHING, container=frame(headline, sub, headline, size=16), phone=(0, 0, 324, 142) if phone else None)
        if slicers:
            self.slicer("segment", (900, 6, 172, 38), "Customer.segment", None, "Kind of customer", sync="segment", single=False, filters=[keep("kinds", "Customer.segment", SEGMENTS)], phone=(0, 146, 158, 44) if phone else None)
            self.slicer("team", (1080, 6, 172, 38), "Customer.team", None, "Team that calls the customer", sync="team", single=False, filters=[keep("teams", "Customer.team", TEAMS)], phone=(166, 146, 158, 44) if phone else None)

    def label(self, name, box, text, size=10, bold=True):
        self.add(name, "shape", box, objects=NOTHING, container=frame(text, alt=text, size=size, bold=bold))

    def table(self, name, box, columns, title=None, sub=None, alt="", sort=None, row=3, image=(20, 140), text=10, colours=(), bars=(), wrap=False, filters=None, phone=None, tip=None):
        """columns is [(field, heading, width)]. colours maps a column to the measure that gives its text colour."""
        ref = {c: (f"{HOME}.{c}" if c in M else c) for c, _, _ in columns}
        rows = {"data": [{"dataViewWildcard": {"matchingOption": 1}}]}
        values = [{"properties": {"backColorPrimary": colour("#ffffff"), "backColorSecondary": colour("#ffffff"), "fontColorPrimary": colour(INK), "fontColorSecondary": colour(INK), "wordWrap": lit(wrap)}}]
        for c in ref:
            more = {}
            if c in dict(colours):
                more["fontColor"] = colour(bound(dict(colours)[c]))
            if more:
                values.append({"properties": more, "selector": {**rows, "metadata": ref[c]}})
        objects = {"grid": [{"properties": {"imageHeight": lit(image[0]), "imageWidth": lit(image[1]), "rowPadding": lit(row), "gridVertical": lit(False), "gridHorizontal": lit(True), "gridHorizontalColor": colour("#e9edf0"),
                                            "outlineColor": colour("#dfe4e8"), "textSize": lit(text)}}],
                   "columnHeaders": [{"properties": {"fontColor": colour(MUTED), "backColor": colour("#ffffff"), "fontSize": lit(9), "autoSizeColumnWidth": lit(False), "wordWrap": lit(True)}}],
                   "values": values, "total": [{"properties": {"totals": lit(False)}}],
                   "columnWidth": [{"properties": {"value": lit(w)}, "selector": {"metadata": ref[c]}} for c, _, w in columns]}
        if bars:
            objects["columnFormatting"] = [{"properties": {"dataBars": {"positiveColor": colour("#c5ced5"), "negativeColor": colour("#c2410c"), "axisColor": colour("#ffffff"), "reverseDirection": lit(False), "hideText": lit(False)}}, "selector": {"metadata": ref[c]}} for c in bars]
        look = frame(title, sub, alt or title)
        if tip:
            look["visualTooltip"] = [{"properties": {"show": lit(True), "type": lit("Canvas"), "section": lit(tip)}}]
        return self.add(name, "tableEx", box, {"Values": [projection(c, n) for c, n, _ in columns]}, objects, look, sort=sort, filters=filters, phone=phone)

    def ignore(self, source, target):
        self.page.setdefault("visualInteractions", []).append({"source": source, "target": target, "type": "NoFilter"})

    def files(self):
        out = {f"definition/pages/{self.name}/page.json": self.page}
        for n, v in self.visuals.items():
            out[f"definition/pages/{self.name}/visuals/{n}/visual.json"] = v
            if n in self.mobile:
                out[f"definition/pages/{self.name}/visuals/{n}/mobile.json"] = self.mobile[n]
        return out


def at_least(name, measure, value=0):
    """Keeps the rows where a measure is larger than a value."""
    return {"name": name, "field": field(measure), "type": "Advanced", "howCreated": "User", "filter": {"Version": 2, "From": [{"Name": "l", "Entity": HOME, "Type": 0}], "Where": [{"Condition": {"Comparison": {
        "ComparisonKind": 1, "Left": {"Measure": {"Expression": {"SourceRef": {"Source": "l"}}, "Property": measure}}, "Right": {"Literal": {"Value": f"{value}D"}}}}}]}}


def cards(p, names, y=122, phone=None):
    w = 1224 // len(names)
    for i, name in enumerate(names):
        spot = (0, phone + i * 84, 324, 80) if phone else None
        p.add(f"card{i}", "shape", (28 + i * w, y, w - 12, 74), objects=NOTHING, container=frame(name, f"{name} note", name, size=17), phone=spot)


REPORTED = [keep("reported", "Date.reported", [1], True)]
NAME = "Customer.customer"


def overview():
    p = Page("overview", "Overview")
    p.top("Headline 1", "Headline 1 note", phone=True)
    cards(p, ["Card owed", "Card overdue", "Card days", "Card cash", "Card loss"], phone=198)
    p.deneb("ageing", (28, 208, 700, 262), ["Date.week_start", "Band.band", "Band.band_id", "Receivables"], specs.ageing(), "Owed to us at the end of every week, by days late", None, "Receivables at the end of each week since 2023, split by age", filters=REPORTED, phone=(0, 624, 324, 250))
    p.deneb("days", (756, 208, 496, 262), ["Date.week_start", "Days sales outstanding", "Best possible days"], specs.days(), "Days to get paid", "Receivables divided by the sales of one day, over the last 91 days", "Days sales outstanding by week, and what it would be if everybody paid on time", filters=REPORTED, phone=(0, 882, 324, 230))
    p.table("segments", (28, 480, 1224, 232), [("Customer.segment", "Customers", 160), ("Invoiced in 52 weeks", "Invoiced in a year", 116), ("Receivables", "Owed to us", 104), ("Overdue", "Overdue", 190), ("Overdue share", "Overdue in %", 80), ("Overdue line", "Overdue in %, since 2023", 170), ("Days sales outstanding", "Days to get paid", 90),
                                               ("Average days late in 52 weeks", "Paid days late", 90), ("In dispute", "In dispute", 84), ("Expected loss", "May be lost", 90)], None, None, "Sales, receivables, overdue amounts, days and expected loss for each kind of customer", sort=("Overdue", "Descending"), row=4, image=(22, 150), bars=["Overdue"])
    return p


def owes():
    p = Page("owes", "Who owes")
    p.top("Headline 2", "Headline 2 note")
    p.deneb("owing", (28, 122, 650, 586), [NAME, "Band.band", "Band.band_id", "Receivables"], specs.owing(), "The twenty largest overdue amounts, by days late", None, "Customers with the largest overdue amounts, split by age", filters=[at_least("large", "Overdue", 4000)])
    p.deneb("few", (706, 122, 546, 262), ["Customer.account", "Overdue"], specs.few(), "A few customers owe most of it", "Share of all overdue money", "Cumulative share of the overdue amount, from the largest debt to the smallest", filters=[at_least("some", "Overdue")])
    p.table("limit", (706, 396, 546, 312), [(NAME, "Customer", 200), ("Credit limit", "Limit", 70), ("Receivables", "Owed", 70), ("Over the limit", "Over the limit", 120), ("Oldest invoice", "Days late", 54)], "Over their credit limit", "Hover over a customer to see how the debt has grown", "Customers above their credit limit",
            sort=("Over the limit", "Descending"), row=2, text=9, bars=["Over the limit"], filters=[at_least("over", "Over the limit")], tip="customertip")
    return p


def calls():
    p = Page("calls", "Call today")
    p.top("Headline 3", "Headline 3 note", phone=True)
    only = [keep("now", "Action.action", ["Call today"])]
    p.deneb("late", (28, 122, 500, 586), [NAME, "Customer.segment", "Place in the queue", "To chase", "Stays open without a call", "Days late now", "Usual days late", "Upper days late", "Why"], specs.late(), "How late they are, and how late they usually are",
            "The dot is the oldest invoice. The bar covers their usual delay, up to the slowest tenth. Orange is later than that", "Oldest overdue invoice of the first accounts to call against their usual delay", filters=only, phone=(0, 200, 324, 600))
    p.deneb("actions", (548, 122, 704, 196), ["Action.action", "Action.action_sort", "Overdue on the list", "Accounts"], specs.actions(), "What should happen with every overdue account", "Everything overdue. Amounts in dispute or less than a week late are not worth a call yet", "Overdue amount and number of accounts for each next step")
    p.table("list", (548, 330, 704, 378), [("Place in the queue", "No.", 32), (NAME, "Customer", 180), ("To chase", "To chase", 60), ("Stays open without a call", "Would stay open", 100), ("Days late now", "Days late", 44), ("Why", "Why", 142), ("Last contact", "Last contact", 114)], "The calls of today, eleven for each team",
            "Right-click a customer and choose Drill through for every invoice", "The accounts to call today with amounts and the reason", sort=("Place in the queue", "Ascending"), row=3, text=9, bars=["Stays open without a call"], colours=[("Why", "Colour of why")], filters=only, tip="customertip", phone=(0, 808, 324, 480))
    return p


def proof():
    p = Page("proof", "Call test")
    p.top("Headline 4", "Headline 4 note")
    p.deneb("choice", (28, 122, 600, 330), ["Choice.choice", "Amount picked", "Missing after two weeks"], specs.choice(), "What 33 calls reach, by the way they are chosen", "Dark is money that really was still missing two weeks later. Light had been paid by then", "Overdue amount reached by 33 calls for four ways of choosing")
    p.deneb("effect", (656, 122, 596, 330), ["Call effect.how_late", "Call effect.how_late_sort", "Paid without a call", "Paid after a call", "Accounts called in the test"], specs.effect(), "Share of the overdue amount paid within two weeks", "By age of the oldest invoice. The team calls in account number order, so both groups are alike", "Share paid within two weeks with and without a call")
    p.table("promises", (28, 464, 1224, 248), [("Customer.segment", "Customers", 220), ("Calls made", "Calls since 2022", 160), ("Promises kept", "Promises kept", 160), ("Promises open", "Promised and not yet due", 200), ("Average days late in 52 weeks", "Paid days late", 160)], "What customers promise on the telephone", "A promise is kept when nine tenths of the amount arrive within three days of the date",
            "Calls and kept promises for each kind of customer", sort=("Promises kept", "Ascending"), row=4)
    return p


def cash():
    p = Page("cash", "Cash")
    p.top("Headline 5", "Headline 5 note")
    p.deneb("cash", (28, 122, 780, 330), ["Date.week_start", "Source.source", "Source.source_id", "Cash expected", "Cash received", "Cash low", "Cash high"], specs.cash(), "Cash received in the last 13 weeks, and expected in the next 13", "The line on each bar is the range in which 8 of 10 weeks fell in the test", "Weekly cash received and expected, split by the state of the invoices")
    p.deneb("errors", (836, 122, 416, 330), ["Backtest.ahead", "Backtest.method", "Forecast error"], specs.errors(), "How far off a week was, by method", "52 forecasts of 2025, whole company", "Forecast error by weeks ahead for three methods")
    p.deneb("replay", (28, 464, 780, 246), ["Date.week_start", "Cash that came", "Forecast four weeks before", "Spreadsheet four weeks before"], specs.replay(), "Every week of 2025, and what was expected four weeks earlier", None, "Weekly cash of 2025 against the forecast made four weeks before")
    p.table("largest", (836, 464, 416, 246), [(NAME, "Customer", 190), ("Cash in the next four weeks", "In 4 weeks", 110), ("Overdue", "Overdue", 70)], "Largest amounts expected", None, "Customers with the most cash expected in four weeks", sort=("Cash in the next four weeks", "Descending"), row=2, text=9, bars=["Cash in the next four weeks"],
            filters=[at_least("big", "Cash in the next four weeks", 8000)], tip="customertip")
    return p


def habits():
    p = Page("habits", "Habits")
    p.top("Headline 6", "Headline 6 note")
    year = [keep("lastyear", "Date.year_name", ["2025"])]
    p.deneb("spread", (28, 122, 600, 276), ["Invoice.days_late", "Invoiced"], specs.spread(), "When the money comes, in days after the due date", "Invoices of 2025 that are paid, by amount", "Distribution of days late, weighted by amount", filters=year)
    p.deneb("months", (656, 122, 596, 276), ["Customer.segment", "Date.month_start", "Average days late", "Paid on time"], specs.months(), "Average days late, by month of payment", None, "Average days late for each kind of customer and month", filters=REPORTED)
    p.table("slower", (28, 410, 1224, 300), [(NAME, "Customer", 270), ("Customer.segment", "Kind", 150), ("Days late before", "Days late before", 110), ("Days late lately", "Days late lately", 110), ("Days slower", "Change in days", 100), ("Receivables", "Owed to us", 190), ("Overdue", "Overdue", 100), ("Why", "Reason to call", 150)], "Who pays later than before",
            "A change of habit is an early sign of trouble, or of a new person in accounts", "Customers whose payments have become slower", sort=("Receivables", "Descending"), row=2, text=9, bars=["Receivables"], filters=[at_least("slow", "Days slower", 11.99), at_least("owes", "Receivables", 500)], tip="customertip")
    return p


def held():
    p = Page("held", "Held up")
    p.top("Headline 7", "Headline 7 note")
    p.deneb("reasons", (28, 122, 500, 300), ["Dispute.reason", "In dispute", "Open disputes", "Dispute days"], specs.disputes(), "Open disputes, by reason", None, "Amount in dispute by reason", filters=[keep("live", "Dispute.is_open", [1], True)])
    p.table("list", (556, 122, 696, 586), [(NAME, "Customer", 220), ("Dispute.invoice_no", "Invoice", 80), ("Dispute.reason", "Reason", 190), ("In dispute", "Amount", 80), ("Dispute days", "Days", 50)], "Every open dispute", "The oldest first", "Open disputes with reason, amount and age", sort=("Dispute days", "Descending"), row=2, text=9, filters=[keep("live", "Dispute.is_open", [1], True)], tip="customertip")
    p.table("loose", (28, 434, 500, 274), [(NAME, "Customer", 210), ("Not matched", "Received", 80), ("Days waiting", "Days waiting", 60), ("Overdue", "Overdue", 80)], "Payments without an invoice number", "Find out what they are for before anybody calls", "Payments that are not matched to an invoice", sort=("Not matched", "Descending"), row=2, text=9, filters=[at_least("loose", "Not matched")])
    return p


def losses():
    p = Page("losses", "Losses")
    p.top("Headline 8", "Headline 8 note")
    p.table("matrix", (28, 122, 620, 270), [("Band.band", "Days late", 150), ("Open, not in administration", "Owed, without administrations", 170), ("Loss rate", "Lost in the past", 110), ("Expected loss, by age", "Expected loss", 150)], "Loss rate by age, and what it means for today", "Lost in the past is the share of all money that ever reached this age and was written off", "Receivables, loss rate and expected loss for each age",
            sort=("Loss rate", "Ascending"), row=3, bars=["Open, not in administration", "Expected loss, by age"], filters=[keep("bands", "Band.band_id", [0, 1, 2, 3, 4, 5], True)])
    p.deneb("written", (676, 122, 576, 270), ["Date.month_start", "Written off"], specs.written(), "Written off, by month", None, "Invoices written off in each month", filters=REPORTED)
    p.table("broke", (28, 404, 620, 306), [(NAME, "Customer", 230), ("Customer.administration_on", "In administration since", 130), ("Receivables", "Owed to us", 90), ("Expected loss", "Expected loss", 90)], "Customers in administration", "Counted as lost in full. File a claim, and stop deliveries", "Customers in administration with what they owe",
            sort=("Receivables", "Descending"), row=3, text=9, filters=[keep("broke", "Customer.in_administration", [1], True), at_least("owes", "Receivables")], tip="customertip")
    p.table("risk", (676, 404, 576, 306), [("Customer.segment", "Customers", 160), ("Receivables", "Owed to us", 90), ("Expected loss", "Expected loss", 120), ("Expected loss in percent", "In %", 60), ("Written off per £1,000 invoiced", "Lost per £1,000", 90)], "By kind of customer", None, "Expected loss for each kind of customer", sort=("Expected loss", "Descending"), row=5, bars=["Expected loss"])
    return p


def customer():
    f = {"name": "drillcustomer", "field": field(NAME), "type": "Categorical", "howCreated": "Drillthrough"}
    p = Page("customer", "Customer", type="Drillthrough", filterConfig={"filters": [f]}, visibility="HiddenInViewMode",
             pageBinding={"name": "customerbinding", "type": "Drillthrough", "acceptsFilterContext": "None", "parameters": [{"name": "Param_drillcustomer", "boundFilter": "drillcustomer", "fieldExpr": field(NAME)}]})
    p.add("back", "actionButton", (28, 8, 90, 32), objects={"icon": [{"properties": {"shapeType": lit("back"), "lineColor": colour(INK)}, "selector": {"id": "default"}}], "fill": [{"properties": {"show": lit(False)}}], "outline": [{"properties": {"show": lit(False)}}]},
          container={**frame(alt="Back to the page you came from"), "visualLink": [{"properties": {"show": lit(True), "type": lit("Back")}}]})
    p.add("headline", "shape", (28, 48, 1224, 66), objects=NOTHING, container=frame("Headline 9", "Headline 9 note", "Headline 9", size=16))
    p.deneb("story", (28, 122, 700, 330), ["Invoice.invoice_no", "Invoice.due_on", "Invoice.is_open", "Days late of the invoice", "Invoiced"], specs.story(), "Every invoice, and how late it was paid", "Each dot is an invoice, larger for more money. The line is the trend", "Days late of every invoice of this customer over time")
    p.deneb("habit", (756, 122, 496, 330), ["Habit.days_after", "Paid by now", "Paid by now, typical"], specs.habit(), "How soon invoices are paid", "Share of invoices paid by each day. The cash forecast is made from this line", "Share of invoices paid by days after the due date")
    p.table("open", (28, 464, 700, 246), [("Invoice.invoice_no", "Invoice", 100), ("Invoice.invoiced_on", "Written", 100), ("Invoice.due_on", "Due", 100), ("Invoice.days_overdue", "Days late", 70), ("Invoice.open_amount", "Open", 90), ("Invoice.state", "State", 130)], "Open invoices", None, "Open invoices of this customer", sort=("Invoice.due_on", "Ascending"), row=2, text=9,
            filters=[keep("open", "Invoice.is_open", [1], True)])
    p.table("said", (756, 464, 496, 246), [("Call.called_on", "Called", 90), ("Call.outcome", "What they said", 150), ("Call.promised_on", "Promised for", 90), ("Call.state", "Promise", 90)], "Calls", None, "Calls to this customer and what was promised", sort=("Call.called_on", "Descending"), row=2, text=9)
    return p


def tip():
    p = Page("customertip", "Customer tooltip", 440, 290, type="Tooltip", visibility="HiddenInViewMode", pageBinding={"name": "customertipbinding", "type": "Tooltip", "parameters": []})
    p.page["displayOption"] = "ActualSize"
    p.deneb("ageing", (10, 8, 420, 274), ["Date.week_start", "Band.band", "Band.band_id", "Receivables"], specs.ageing(small=True), "Headline 9", None, "Headline 9", filters=REPORTED)
    return p


def files(model_id):
    pages = [overview(), owes(), calls(), proof(), cash(), habits(), held(), losses(), customer(), tip()]
    at = {"visual": "2.15.0", "report": "3.4.0", "page": "2.3.1"}
    out = {
        "definition.pbir": {"$schema": f"{BASE}/definitionProperties/2.0.0/schema.json", "version": "4.0", "datasetReference": {"byConnection": {"connectionString": f"semanticmodelid={model_id}"}}},
        "definition/version.json": {"$schema": f"{BASE}/definition/versionMetadata/1.0.0/schema.json", "version": "2.0.0"},
        "definition/report.json": {
            "$schema": f"{BASE}/definition/report/3.4.0/schema.json", "publicCustomVisuals": [DENEB],
            "themeCollection": {"baseTheme": {"name": "Fluent2-CY26SU11", "reportVersionAtImport": at, "type": "SharedResources"}, "customTheme": {"name": "Meridian.json", "reportVersionAtImport": at, "type": "RegisteredResources"}},
            "resourcePackages": [{"name": "SharedResources", "type": "SharedResources", "items": [{"name": "Fluent2-CY26SU11", "path": "BaseThemes/Fluent2-CY26SU11.json", "type": "BaseTheme"}]},
                                 {"name": "RegisteredResources", "type": "RegisteredResources", "items": [{"name": "Meridian.json", "path": "Meridian.json", "type": "CustomTheme"}]}],
            "objects": {"outspacePane": [{"properties": {"expanded": lit(False), "visible": lit(False)}}]},
            "settings": {"useStylableVisualContainerHeader": True, "exportDataMode": "AllowSummarized", "defaultDrillFilterOtherVisuals": True, "allowChangeFilterTypes": True, "useEnhancedTooltips": True}},
        "definition/pages/pages.json": {"$schema": f"{BASE}/definition/pagesMetadata/1.1.0/schema.json", "pageOrder": [p.name for p in pages], "activePageName": pages[0].name},
        "StaticResources/SharedResources/BaseThemes/Fluent2-CY26SU11.json": (HERE / "Fluent2-CY26SU11.json").read_bytes(),
        "StaticResources/RegisteredResources/Meridian.json": (HERE / "theme.json").read_bytes()}
    for p in pages:
        out.update(p.files())
    return out


def definition(model_id):
    return {"format": "PBIR", "parts": parts(files(model_id))}
