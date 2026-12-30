"""The Vega-Lite charts that Deneb draws. Field names are the names in the model."""
HOT, INK, DARK, BAR, MUTED, GRID = "#c2410c", "#1b2733", "#3d4f5f", "#8fa1b0", "#5d6b78", "#dfe4e8"
FONT = "Segoe UI, wf_segoe-ui_normal, Helvetica Neue, Helvetica, Arial, sans-serif"
CONFIG = {"view": {"stroke": None}, "font": FONT, "background": None, "text": {"font": FONT, "fontSize": 12, "color": INK}, "title": {"font": FONT},
          "axis": {"labelFont": FONT, "titleFont": FONT, "labelFontSize": 12, "labelColor": MUTED, "titleFontSize": 12, "titleColor": MUTED, "titleFontWeight": "normal", "grid": False, "domain": False, "ticks": False}}


def money(v, plus=False):
    """A Vega expression that writes -55465 as −£55k."""
    a = f"abs({v})"
    sign = f"({v} <= -0.5 ? '−' : {v} < 0.5 ? '' : '{'+' if plus else ''}')"
    return f"{sign} + '£' + ({a} >= 1e6 ? format({a} / 1e6, '.2f') + 'm' : {a} >= 1e3 ? format({a} / 1e3, {a} < 1e4 ? '.1f' : '.0f') + 'k' : format({a}, '.0f'))"


def calc(**k):
    return [{"calculate": v, "as": n} for n, v in k.items()]


def chart(**k):
    return {"data": {"name": "dataset"}, "width": "container", "height": "container", "autosize": {"type": "fit", "contains": "padding"}, **k}


def q(field, **k):
    return {"field": field, "type": "quantitative", **k}


def o(field, **k):
    return {"field": field, "type": "ordinal", **k}


def when(test, yes, no):
    return {"condition": {"test": test, "value": yes}, "value": no}


def tip(field, title, **k):
    return {"field": field, "title": title, **k}


MONTHS = {"field": "month_start", "type": "ordinal", "timeUnit": "yearmonth", "axis": {"labelAngle": 0, "title": None, "labelPadding": 5, "labelOverlap": True, "labelExpr": "month(datum.value) == 0 ? [timeFormat(datum.value, '%b'), timeFormat(datum.value, '%Y')] : timeFormat(datum.value, '%b')"}}
WEEK = {"field": "week_start", "type": "temporal", "title": None, "axis": {"format": "%b %Y", "tickCount": 6, "labelOverlap": True, "labelFlush": True, "labelPadding": 8}}
SHARE = {"title": None, "axis": {"format": ".0%", "grid": True, "gridColor": GRID, "tickCount": 4}}

BANDS = ["Not yet due", "1 to 30 days", "31 to 60 days", "61 to 90 days", "91 to 180 days", "Over 180 days"]
AGES = ["#cdd6dc", "#f4cdb3", "#e8a077", "#d5703c", "#a83c0a", "#6b2405"]
SOURCES, FLOWS = ["Overdue", "Not yet due", "In dispute", "Not yet invoiced"], [HOT, DARK, "#e8a077", "#c5ced5"]
YEARS = {"field": "week_start", "type": "temporal", "axis": {"title": None, "tickCount": 8, "labelExpr": "month(datum.value) == 0 ? timeFormat(datum.value, '%Y') : timeFormat(datum.value, '%b')", "labelOverlap": True}}
WEEKLY = {"field": "week_start", "type": "temporal", "axis": {"title": None, "format": "%e %b", "labelOverlap": True, "tickCount": 9}}
POUND_AXIS = {"title": None, "grid": True, "gridColor": GRID, "tickCount": 5, "labelExpr": "datum.value >= 1e6 ? '£' + format(datum.value / 1e6, '.1f') + 'm' : datum.value == 0 ? '£0' : '£' + format(datum.value / 1000, ',.0f') + 'k'"}
WEEK_TIP = tip("week_start", "Week of", type="temporal", format="%d %b %Y")


def legend(words, **k):
    return {"title": None, "orient": "top", "labelFontSize": 12, "labelColor": INK, "symbolType": "square", "symbolSize": 90, "columnPadding": 14, "offset": 4, "labelLimit": 260, "columns": 0, "values": words, **k}


def by(field, words, colours, **k):
    return {"field": field, "type": "nominal", "scale": {"domain": words, "range": colours}, "legend": legend(words, **k)}


def ageing(small=False):
    """What was owed at the end of every week, split by age."""
    return chart(transform=[{"filter": "datum.Receivables > 0"}] + calc(words=money("datum.Receivables")), mark={"type": "area", "interpolate": "linear"}, encoding={
        "x": {**YEARS, "scale": {"nice": False}}, "y": q("Receivables", stack="zero", axis=POUND_AXIS), "order": {"field": "band_id", "type": "quantitative"},
        "color": by("band", BANDS, AGES, columns=3 if small else {"expr": "width < 350 ? 3 : 6"}, labelFontSize=11, columnPadding=9), "tooltip": [WEEK_TIP, tip("band", "Days late"), tip("words", "Owed")]})


def days():
    """Days sales outstanding, and what it would be if every customer paid on time."""
    y = {"scale": {"zero": True, "nice": True}, "axis": {"title": None, "grid": True, "gridColor": GRID, "tickCount": 5}}
    a, b = "Days sales outstanding", "Best possible days"
    last = [{"window": [{"op": "row_number", "as": "n"}], "sort": [{"field": "week_start", "order": "descending"}]}, {"filter": "datum.n == 1"}]
    x = {**YEARS, "scale": {"nice": False}}

    def end(field, words, colour, dy=-10):
        return {"transform": last + calc(words=f"format(datum['{field}'], '.0f') + '{words}'"), "mark": {"type": "text", "align": "right", "dy": dy, "color": colour, "fontWeight": 600}, "encoding": {"x": x, "y": q(field, **y), "text": {"field": "words"}}}
    return chart(transform=[{"filter": f"isValid(datum['{a}'])"}], layer=[
        {"mark": {"type": "area", "color": HOT, "opacity": 0.14}, "encoding": {"x": x, "y": q(b, **y), "y2": {"field": a}}},
        {"mark": {"type": "line", "color": DARK, "strokeWidth": 2}, "encoding": {"x": x, "y": q(a, **y)}},
        {"mark": {"type": "line", "color": BAR, "strokeWidth": 2}, "encoding": {"x": x, "y": q(b, **y)}},
        end(a, " days", DARK), end(b, " if all paid on time", MUTED, 18),
        {"mark": {"type": "point", "size": 120, "opacity": 0}, "encoding": {"x": x, "y": q(a, **y), "tooltip": [WEEK_TIP, q(a, title="Days to get paid", format=".1f"), q(b, title="If all paid on time", format=".1f")]}}])


def owing():
    """The customers with the largest overdue amounts, by age."""
    y = {"field": "customer", "type": "nominal", "sort": {"field": "n", "op": "min"}, "title": None, "axis": {"labelColor": INK, "labelLimit": 210, "labelPadding": 6}, "scale": {"paddingInner": 0.3}}
    x = {"axis": None, "scale": {"nice": False, "range": [0, {"expr": "width - 50"}]}}
    return chart(transform=[{"filter": "datum.band_id > 0 && datum.Receivables > 0"}, {"joinaggregate": [{"op": "sum", "field": "Receivables", "as": "late"}], "groupby": ["customer"]},
                            {"window": [{"op": "dense_rank", "as": "n"}], "sort": [{"field": "late", "order": "descending"}, {"field": "customer"}]}, {"filter": "datum.n <= 20"}] + calc(words=money("datum.Receivables"), whole=money("datum.late")), layer=[
        {"mark": {"type": "bar"}, "encoding": {"y": y, "x": q("Receivables", stack="zero", **x), "order": {"field": "band_id", "type": "quantitative"}, "color": by("band", BANDS[1:], AGES[1:], labelExpr="replace(datum.label, ' days', '')", title="Days late", titleOrient="left", titleFontWeight="normal", titleColor=MUTED),
                                               "tooltip": [tip("customer", "Customer"), tip("band", "Days late"), tip("words", "Owed"), tip("whole", "Overdue in all")]}},
        {"transform": [{"aggregate": [{"op": "max", "field": "late", "as": "late"}, {"op": "min", "field": "n", "as": "n"}, {"op": "min", "field": "whole", "as": "whole"}], "groupby": ["customer"]}],
         "mark": {"type": "text", "align": "left", "dx": 5, "color": INK}, "encoding": {"y": y, "x": q("late", **x), "text": {"field": "whole"}}}])


def few():
    """Customers from the largest debt to the smallest, and the share of all overdue money that the first ones owe together."""
    x = {"scale": {"nice": False, "zero": True}, "axis": {"title": "Customers, largest debt first", "tickCount": 6}}
    y = {"scale": {"domain": [0, 1]}, "axis": {"title": None, "format": ".0%", "grid": True, "gridColor": GRID, "tickCount": 5}}
    mark = [{"filter": "datum.half || datum.most"}] + calc(words="format(datum.n, ',.0f') + ' customers owe ' + (datum.half ? 'half' : '80%')")
    return chart(transform=[{"filter": "datum.Overdue > 0"}, {"window": [{"op": "row_number", "as": "n"}, {"op": "sum", "field": "Overdue", "as": "run"}], "sort": [{"field": "Overdue", "order": "descending"}]},
                            {"joinaggregate": [{"op": "sum", "field": "Overdue", "as": "all"}]}] + calc(share="datum.run / datum.all") + calc(half="datum.share >= 0.5 && (datum.run - datum.Overdue) / datum.all < 0.5", most="datum.share >= 0.8 && (datum.run - datum.Overdue) / datum.all < 0.8"), layer=[
        {"mark": {"type": "line", "color": DARK, "strokeWidth": 2.5}, "encoding": {"x": q("n", **x), "y": q("share", **y)}},
        {"transform": mark, "mark": {"type": "point", "filled": True, "size": 70, "color": HOT, "opacity": 1}, "encoding": {"x": q("n", **x), "y": q("share", **y)}},
        {"transform": mark, "mark": {"type": "text", "align": "left", "dx": 9, "dy": 8, "color": INK, "fontWeight": 600}, "encoding": {"x": q("n", **x), "y": q("share", **y), "text": {"field": "words"}}}])


def late():
    """The oldest invoice of each account to call, against the delay that is normal for this customer."""
    y = {"field": "customer", "type": "nominal", "sort": {"field": "n", "op": "min"}, "title": None, "scale": {"paddingInner": 0.55, "paddingOuter": 0.35}, "axis": None}
    x = {"axis": {"title": "Days after the due date", "orient": "bottom", "grid": True, "gridColor": GRID, "tickCount": 6}, "scale": {"nice": False, "zero": True, "padding": 12}}
    tips = [tip("customer", "Customer"), tip("segment", "Kind"), tip("chase", "To chase"), tip("stay", "Open in two weeks without a call"), tip("Days late now", "Oldest invoice, days late"), tip("Usual days late", "Usual days late"), tip("Why", "Why")]
    return chart(transform=[{"window": [{"op": "row_number", "as": "n"}], "sort": [{"field": "Place in the queue"}]}, {"filter": "datum.n <= 14"}] + calc(
        chase=money("datum['To chase']"), stay=money("datum['Stays open without a call']"), top="datum['Days late now']", a="max(0, datum['Usual days late'])", b="max(0, datum['Upper days late'])", zero="0") + calc(words="datum.chase + ' to chase'", odd="datum.top > datum.b && isValid(datum['Upper days late'])"), layer=[
        {"transform": [{"filter": "isValid(datum['Upper days late'])"}], "mark": {"type": "bar", "color": "#c5ced5", "height": {"band": 1}}, "encoding": {"y": y, "x": q("a", **x), "x2": {"field": "b"}, "tooltip": tips}},
        {"mark": {"type": "point", "filled": True, "size": 110, "opacity": 1}, "encoding": {"y": y, "x": q("top", **x), "color": {"condition": {"test": "datum.odd", "value": HOT}, "value": DARK}, "tooltip": tips}},
        {"mark": {"type": "text", "align": "left", "baseline": "bottom", "yOffset": {"expr": "-bandwidth('y') / 2 - 2"}, "color": INK, "fontWeight": 600}, "encoding": {"y": y, "x": {"value": 0}, "text": {"field": "customer"}}},
        {"mark": {"type": "text", "align": "right", "baseline": "bottom", "yOffset": {"expr": "-bandwidth('y') / 2 - 2"}, "color": MUTED}, "encoding": {"y": y, "x": {"value": "width"}, "text": {"field": "words"}}}])


def actions():
    """What should happen next with all overdue accounts."""
    y = {"field": "action", "type": "nominal", "sort": {"field": "action_sort", "op": "min"}, "title": None, "axis": {"labelColor": INK, "labelLimit": 180, "labelPadding": 6}, "scale": {"paddingInner": 0.25}}
    x = {"axis": None, "scale": {"nice": False, "range": [0, {"expr": "width - 180"}]}}
    return chart(transform=calc(words=money("datum['Overdue on the list']") + " + ' in ' + format(datum.Accounts, ',.0f') + ' accounts'"), layer=[
        {"mark": {"type": "bar"}, "encoding": {"y": y, "x": q("Overdue on the list", **x), "color": {"condition": {"test": "datum.action == 'Call today'", "value": HOT}, "value": BAR}}},
        {"mark": {"type": "text", "align": "left", "dx": 5, "color": INK}, "encoding": {"y": y, "x": q("Overdue on the list", **x), "text": {"field": "words"}}}])


def choice():
    """The money that 33 calls reach, for four ways of choosing whom to call."""
    y = {"field": "choice", "type": "nominal", "sort": {"field": "Missing after two weeks", "op": "max", "order": "descending"}, "title": None, "scale": {"paddingInner": 0.6, "paddingOuter": 0.4}, "axis": None}
    x = {"axis": None, "scale": {"nice": False}}
    names = {"Next on the list": "Next on the list (how the team works now)", "Oldest invoice": "Oldest invoice first", "Largest amount overdue": "Largest amount first", "Expected to stay open": "Largest amount that would stay open (this report)"}
    label = " : ".join(f"datum.choice == '{k}' ? '{v}'" for k, v in names.items()) + " : datum.choice"
    return chart(transform=calc(name=label, a=money("datum['Amount picked']"), b=money("datum['Missing after two weeks']")) + calc(words="datum.b + ' still missing two weeks later, of ' + datum.a"), layer=[
        {"mark": {"type": "bar", "color": "#c5ced5"}, "encoding": {"y": y, "x": q("Amount picked", **x)}},
        {"mark": {"type": "bar"}, "encoding": {"y": y, "x": q("Missing after two weeks", **x), "color": {"condition": {"test": "datum.choice == 'Expected to stay open'", "value": HOT}, "value": DARK}}},
        {"mark": {"type": "text", "align": "left", "baseline": "bottom", "yOffset": {"expr": "-bandwidth('y') / 2 - 4"}, "fontWeight": 600, "color": INK}, "encoding": {"y": y, "x": {"value": 0}, "text": {"field": "name"}}},
        {"mark": {"type": "text", "align": "left", "baseline": "top", "yOffset": {"expr": "bandwidth('y') / 2 + 4"}, "color": MUTED}, "encoding": {"y": y, "x": {"value": 0}, "text": {"field": "words"}}}])


def effect():
    """Share of the overdue amount that came within two weeks, with and without a call."""
    y = {"field": "how_late", "type": "ordinal", "sort": {"field": "how_late_sort", "op": "min"}, "title": None, "axis": {"labelColor": INK, "labelPadding": 8}}
    x = {"axis": {"title": None, "format": ".0%", "grid": True, "gridColor": GRID, "tickCount": 5}, "scale": {"zero": False, "padding": 26}}
    a, b = "Paid without a call", "Paid after a call"
    names = ["Without a call", "After a call"]
    return chart(layer=[
        {"mark": {"type": "rule", "strokeWidth": 5, "color": "#d5dce1"}, "encoding": {"y": y, "x": q(a, **x), "x2": {"field": b}}},
        *({"transform": calc(who=f"'{n}'", words=f"format(datum['{f}'], '.0%')"), "layer": [
            {"mark": {"type": "point", "filled": True, "size": 130, "opacity": 1}, "encoding": {"y": y, "x": q(f, **x), "color": by("who", names, [BAR, HOT]), "tooltip": [tip("how_late", "Oldest invoice"), q(a, title=a, format=".1%"), q(b, title=b, format=".1%"), q("Accounts called in the test", title="Accounts called", format=",.0f")]}},
            {"mark": {"type": "text", "dy": -14, "color": INK}, "encoding": {"y": y, "x": q(f, **x), "text": {"field": "words"}}}]} for n, f in zip(names, (a, b)))])


def cash():
    """Cash of the last 13 weeks, and what is expected in the next 13."""
    x = {"field": "week_start", "type": "ordinal", "timeUnit": "yearmonthdate", "axis": {"title": None, "labelAngle": 0, "labelOverlap": True, "labelExpr": "timeFormat(datum.value, '%e %b')"}, "scale": {"paddingInner": 0.22}}
    start = "time(datetime(2025, 11, 29))"
    return chart(transform=[{"filter": f"time(datum.week_start) >= {start} - 13.3 * 7 * 864e5"}] + calc(words=money("datum['Cash expected']"), came=money("datum['Cash received']")), layer=[
        {"transform": [{"filter": f"time(datum.week_start) < {start} - 36e5 && datum['Cash received'] > 0"}, {"aggregate": [{"op": "max", "field": "Cash received", "as": "got"}, {"op": "min", "field": "came", "as": "came"}], "groupby": ["week_start"]}],
         "mark": {"type": "bar", "color": BAR}, "encoding": {"x": x, "y": q("got", axis=POUND_AXIS), "tooltip": [WEEK_TIP, tip("came", "Received")]}},
        {"transform": [{"filter": "datum['Cash expected'] > 0"}] + calc(place="indexof(['Overdue', 'Not yet due', 'In dispute', 'Not yet invoiced'], datum.source)"), "mark": {"type": "bar"}, "encoding": {
            "x": x, "y": q("Cash expected", stack="zero", axis=POUND_AXIS), "order": {"field": "place", "type": "quantitative"}, "color": by("source", SOURCES, FLOWS), "tooltip": [WEEK_TIP, tip("source", "From invoices that are"), tip("words", "Expected")]}},
        {"transform": [{"filter": "datum['Cash expected'] > 0"}, {"aggregate": [{"op": "sum", "field": "Cash low", "as": "low"}, {"op": "sum", "field": "Cash high", "as": "high"}], "groupby": ["week_start"]}] + calc(l=money("datum.low"), h=money("datum.high")) + calc(range="datum.l + ' to ' + datum.h"), "mark": {"type": "rule", "color": INK, "strokeWidth": 1.6}, "encoding": {
            "x": x, "y": q("low", axis=POUND_AXIS), "y2": {"field": "high"}, "tooltip": [WEEK_TIP, tip("range", "8 of 10 weeks")]}}])


def errors():
    """How far a weekly forecast was off, by how many weeks ahead it was made."""
    names = ["Payment habits", "Due date plus average delay", "Due date"]
    words = " : ".join(f"datum.method == '{a}' ? '{b}'" for a, b in zip(names, ["This report", "Due date + usual delay", "Due date only"])) + " : ''"
    x = o("ahead", axis={"title": "Weeks ahead", "labelAngle": 0})
    y = {"scale": {"domainMax": 0.4, "domainMin": 0, "clamp": True}, "axis": {"title": None, "format": ".0%", "grid": True, "gridColor": GRID, "tickCount": 4}}
    colour = {"field": "name", "type": "nominal", "scale": {"domain": ["This report", "Due date + usual delay", "Due date only"], "range": [HOT, DARK, BAR]}, "legend": legend(["This report", "Due date + usual delay", "Due date only"], labelFontSize=11, columnPadding=9)}
    first = [{"filter": "datum.ahead == 1 && datum['Forecast error'] > 0.4"}, {"window": [{"op": "row_number", "as": "k"}], "sort": [{"field": "Forecast error", "order": "descending"}]}] + calc(words="datum.name + ', one week ahead: ' + format(datum['Forecast error'], '.0%')")
    return chart(transform=calc(name=words), layer=[
        {"mark": {"type": "line", "strokeWidth": 2.2}, "encoding": {"x": x, "y": q("Forecast error", **y), "color": colour}},
        {"mark": {"type": "point", "filled": True, "size": 34, "opacity": 1}, "encoding": {"x": x, "y": q("Forecast error", **y), "color": colour, "tooltip": [tip("name", "Method"), tip("ahead", "Weeks ahead"), q("Forecast error", title="Off by", format=".1%")]}},
        {"transform": first, "mark": {"type": "text", "align": "right", "fontSize": 11, "color": MUTED, "yOffset": {"expr": "datum.k * 15"}}, "encoding": {"x": {"value": "width"}, "y": {"value": 0}, "text": {"field": "words"}}}])


def replay():
    """Cash of every week of 2025, and what was expected four weeks earlier."""
    names = ["Came", "Expected four weeks before", "Due date + usual delay"]
    fields = ["Cash that came", "Forecast four weeks before", "Spreadsheet four weeks before"]
    y = {"axis": POUND_AXIS, "scale": {"zero": True}}
    lines = [{"transform": [{"filter": f"isValid(datum['{f}'])"}] + calc(who=f"'{n}'"), "mark": {"type": "line", "strokeWidth": w, "strokeDash": d}, "encoding": {"x": WEEKLY, "y": q(f, **y), "color": by("who", names, ["#b4c0c9", HOT, DARK])}} for n, f, w, d in zip(names, fields, (5, 2, 1.4), ([1, 0], [1, 0], [3, 3]))]
    return chart(transform=[{"filter": "datum['Cash that came'] > 0"}], layer=[*lines, {"mark": {"type": "point", "size": 120, "opacity": 0}, "encoding": {"x": WEEKLY, "y": q("Cash that came", **y), "tooltip": [WEEK_TIP, *(q(f, title=n, format=",.0f") for n, f in zip(names, fields))]}}])


def spread():
    """All money paid in the last 52 weeks, by how many days before or after the due date it came."""
    x = {"axis": {"title": "Days after the due date", "values": [-30, -15, 0, 15, 30, 45, 60, 75, 90], "grid": False}, "scale": {"domain": [-30, 96], "nice": False}}
    return chart(transform=[{"filter": "isValid(datum.days_late) && datum.Invoiced > 0"}] + calc(d="clamp(datum.days_late, -29, 91)") + calc(a="floor((datum.d - 1) / 5) * 5 + 0.5") + [{"aggregate": [{"op": "sum", "field": "Invoiced", "as": "v"}], "groupby": ["a"]}, {"joinaggregate": [{"op": "sum", "field": "v", "as": "all"}]}] + calc(
        share="datum.v / datum.all", late="datum.a > 0", b="datum.a + 5", zero="0", words="datum.a > 90 ? '91 days or more' : datum.a < -29 ? '25 days before or earlier' : (datum.a + 0.5) + ' to ' + (datum.a + 4.5) + ' days'"), layer=[
        {"mark": {"type": "bar", "xOffset": 0.5, "x2Offset": -0.5}, "encoding": {"x": q("a", **x), "x2": {"field": "b"}, "y": q("share", axis={"title": None, "format": ".0%", "grid": True, "gridColor": GRID, "tickCount": 4}), "y2": {"field": "zero"}, "color": {"condition": {"test": "datum.late", "value": HOT}, "value": BAR},
                                                                               "tooltip": [tip("words", "After the due date"), q("share", title="Share of the money", format=".1%")]}},
        {"transform": [{"aggregate": [{"op": "sum", "field": "share", "as": "s"}], "groupby": ["late"]}] + calc(words="format(datum.s, '.0%') + (datum.late ? ' late' : ' on time')", at="datum.late ? 40 : -29"), "mark": {"type": "text", "align": "left", "fontWeight": 600, "fontSize": 13, "color": INK, "baseline": "top"},
         "encoding": {"x": q("at", **x), "y": {"value": 6}, "text": {"field": "words"}}}])


def months():
    """Average days late of the money that came in, by kind of customer and month."""
    y = {"field": "segment", "type": "nominal", "title": None, "sort": {"field": "Average days late", "op": "mean", "order": "descending"}, "axis": {"labelColor": INK, "labelPadding": 6, "labelLimit": 150}}
    x = {"field": "month_start", "type": "ordinal", "timeUnit": "yearmonth", "axis": {"title": None, "labelAngle": 0, "labelOverlap": True, "labelExpr": "month(datum.value) == 0 ? timeFormat(datum.value, '%Y') : month(datum.value) % 3 == 0 ? timeFormat(datum.value, '%b') : ''"}}
    return chart(transform=[{"filter": "isValid(datum['Average days late'])"}], mark={"type": "rect", "stroke": "#ffffff", "strokeWidth": 1}, encoding={
        "x": x, "y": y, "color": q("Average days late", scale={"range": ["#eef1f3", "#f4cdb3", "#d5703c", "#8a2f06"], "zero": True, "interpolate": "rgb"}, legend={"title": "Days late", "orient": "right", "gradientLength": 90, "titleFontSize": 11, "titleFontWeight": "normal", "titleColor": MUTED, "labelFontSize": 11}),
        "tooltip": [tip("segment", "Kind"), tip("month_start", "Month", type="temporal", format="%b %Y"), q("Average days late", title="Days late", format=".1f"), q("Paid on time", title="Invoices paid on time", format=".0%")]})


def disputes():
    y = {"field": "reason", "type": "nominal", "sort": {"field": "In dispute", "op": "sum", "order": "descending"}, "title": None, "axis": None, "scale": {"paddingInner": 0.6, "paddingOuter": 0.5}}
    x = {"axis": None, "scale": {"nice": False}}
    return chart(transform=[{"filter": "datum['In dispute'] > 0"}] + calc(words=money("datum['In dispute']") + " + ' in ' + datum['Open disputes'] + ' disputes, oldest ' + datum['Dispute days'] + ' days'"), layer=[
        {"mark": {"type": "bar", "color": DARK}, "encoding": {"y": y, "x": q("In dispute", **x)}},
        {"mark": {"type": "text", "align": "left", "baseline": "bottom", "yOffset": {"expr": "-bandwidth('y') / 2 - 3"}, "fontWeight": 600, "color": INK}, "encoding": {"y": y, "x": {"value": 0}, "text": {"field": "reason"}}},
        {"mark": {"type": "text", "align": "right", "baseline": "bottom", "yOffset": {"expr": "-bandwidth('y') / 2 - 3"}, "color": MUTED}, "encoding": {"y": y, "x": {"value": "width"}, "text": {"field": "words"}}}])


def written():
    """Invoices written off, by month."""
    return chart(transform=[{"filter": "datum['Written off'] > 0"}] + calc(words=money("datum['Written off']")), mark={"type": "bar", "color": DARK}, encoding={
        "x": {**MONTHS, "scale": {"paddingInner": 0.25}}, "y": q("Written off", axis=POUND_AXIS), "tooltip": [tip("month_start", "Month", type="temporal", format="%b %Y"), tip("words", "Written off")]})


def story():
    """Every invoice of one customer: when it was due and how late it was paid, or how late it is now."""
    names = ["Paid", "Still open"]
    x = {"field": "due_on", "type": "temporal", "axis": {"title": "Due date", "format": "%b %Y", "labelOverlap": True, "tickCount": 8}}
    y = {"axis": {"title": "Days late", "grid": True, "gridColor": GRID, "tickCount": 6}, "scale": {"zero": True}}
    return chart(transform=[{"filter": "isValid(datum['Days late of the invoice']) && (datum.is_open == 0 || datum['Days late of the invoice'] > 0)"}] + calc(kind="datum.is_open == 1 ? 'Still open' : 'Paid'", words=money("datum.Invoiced")), layer=[
        {"mark": {"type": "rule", "color": INK, "strokeWidth": 1}, "encoding": {"y": {"datum": 0, "type": "quantitative"}}},
        {"mark": {"type": "point", "filled": True, "opacity": 0.7}, "encoding": {"x": x, "y": q("Days late of the invoice", **y), "size": q("Invoiced", scale={"range": [18, 320], "zero": True}, legend=None), "color": by("kind", names, [BAR, HOT]),
                                                                                "tooltip": [tip("invoice_no", "Invoice"), tip("due_on", "Due", type="temporal", format="%d %b %Y"), tip("words", "Amount"), tip("Days late of the invoice", "Days late")]}},
        {"transform": [{"filter": "datum.is_open == 0"}, {"loess": "Days late of the invoice", "on": "due_on", "bandwidth": 0.45}], "mark": {"type": "line", "color": INK, "strokeWidth": 2}, "encoding": {"x": x, "y": q("Days late of the invoice", **y)}}])


def habit():
    """The share of invoices that are paid by each day after the due date, for this customer and for customers like it."""
    names = ["This customer", "Typical for this kind"]
    x = {"axis": {"title": "Days after the due date", "tickCount": 8}, "scale": {"nice": False}}
    y = {"axis": {"title": None, "format": ".0%", "grid": True, "gridColor": GRID, "tickCount": 4}, "scale": {"domain": [0, 1]}}
    return chart(layer=[{"transform": calc(who=f"'{n}'"), "mark": {"type": "line", "strokeWidth": 2.4}, "encoding": {"x": q("days_after", **x), "y": q(f, **y), "color": by("who", names, [HOT, BAR]), "tooltip": [tip("who", "Who"), tip("days_after", "Days after the due date"), q(f, title="Paid by then", format=".0%")]}}
                        for n, f in zip(names, ("Paid by now", "Paid by now, typical"))])
