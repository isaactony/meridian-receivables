"""Every measure of the model: name -> (folder, format, DAX).

Three ideas carry most of them.
- A balance must not be added up over time. [Receivables] therefore takes the last day of the period that is shown, and only that day.
- An invoice has several dates. The link to its invoice date is active, and a measure that needs the payment date switches to it with USERELATIONSHIP.
- All amounts include VAT, because that is what a customer owes. Days sales outstanding must then use sales with VAT as well.
"""
POUNDS, PCT, INT, ONE = "£#,0;-£#,0;£0", "0.0%", "#,0", "#,0.0"
HOT, INK, BAR, DARK = "%23c2410c", "%231b2733", "%238fa1b0", "%233d4f5f"
M = {}


def add(folder, name, dax, fmt=None, image=False):
    M[name] = {"folder": folder, "format": fmt, "dax": dax.strip("\n"), "image": image}


def gbp(v):
    """Money as text: £2.84m, £673k or £85."""
    return f'IF ( ABS ( {v} ) >= 999500, FORMAT ( {v} / 1000000, "£0.00" ) & "m", IF ( ABS ( {v} ) >= 1000, FORMAT ( {v} / 1000, "£#,0" ) & "k", FORMAT ( {v} + 0, "£#,0" ) ) )'


def pct(v, digits=0):
    return f'FORMAT ( {v}, "0.{"0" * digits}%" )' if digits else f'FORMAT ( {v}, "0%" )'


def count(v):
    return f'FORMAT ( {v} + 0, "#,0" )'


# ---- what is owed, on the last day of the period
add("Balance", "Last day", "CALCULATE ( MAX ( 'Date'[date] ), 'Date'[past] = 1 )", "dd mmm yyyy")
add("Balance", "Receivables", """
VAR lastDay = [Last day]
RETURN
    CALCULATE (
        SUM ( 'Balance'[amount] ),
        REMOVEFILTERS ( 'Date' ),
        'Date'[date] = lastDay
    )""", POUNDS)
add("Balance", "Overdue", "CALCULATE ( [Receivables], KEEPFILTERS ( 'Band'[is_overdue] = 1 ) )", POUNDS)
add("Balance", "Not yet due", "CALCULATE ( [Receivables], KEEPFILTERS ( 'Band'[is_overdue] = 0 ) )", POUNDS)
add("Balance", "Overdue share", "DIVIDE ( [Overdue], [Receivables] )", PCT)
add("Balance", "Over 60 days", "CALCULATE ( [Receivables], KEEPFILTERS ( 'Band'[band_id] >= 3 ) )", POUNDS)
for name in ("Receivables", "Overdue"):
    add("Year before", f"{name} a year before", f"""
VAR lastDay = [Last day] - 364
RETURN CALCULATE ( SUM ( 'Balance'[amount] ), REMOVEFILTERS ( 'Date' ), 'Date'[date] = lastDay{", KEEPFILTERS ( 'Band'[is_overdue] = 1 )" if name == "Overdue" else ""} )""", POUNDS)

# ---- days sales outstanding
add("Days", "Invoiced", "SUM ( 'Invoice'[gross] )", POUNDS)
add("Days", "Invoiced in 91 days", """
VAR lastDay = [Last day]
RETURN
    CALCULATE (
        [Invoiced],
        REMOVEFILTERS ( 'Date' ), REMOVEFILTERS ( 'Band' ),
        'Date'[date] > lastDay - 91 && 'Date'[date] <= lastDay
    )""", POUNDS)
add("Days", "Invoiced in 52 weeks", """
VAR lastDay = [Last day]
RETURN CALCULATE ( [Invoiced], REMOVEFILTERS ( 'Date' ), 'Date'[date] > lastDay - 364 && 'Date'[date] <= lastDay )""", POUNDS)
add("Days", "Days sales outstanding", "DIVIDE ( [Receivables], [Invoiced in 91 days] ) * 91", ONE)
add("Days", "Best possible days", "DIVIDE ( [Not yet due], [Invoiced in 91 days] ) * 91", ONE)
add("Days", "Days sales outstanding a year before", """
VAR lastDay = [Last day] - 364
RETURN CALCULATE ( [Days sales outstanding], REMOVEFILTERS ( 'Date' ), 'Date'[date] = lastDay )""", ONE)
add("Days", "One day of sales", "DIVIDE ( [Invoiced in 91 days], 91 )", POUNDS)
add("Days", "Average days late", """
CALCULATE (
    DIVIDE (
        SUMX ( 'Invoice', 'Invoice'[days_late] * 'Invoice'[gross] ),
        SUM ( 'Invoice'[gross] )
    ),
    USERELATIONSHIP ( 'Invoice'[paid_on], 'Date'[date] ),
    KEEPFILTERS ( NOT ISBLANK ( 'Invoice'[paid_on] ) )
)""", ONE)
add("Days", "Average days late in 52 weeks", """
VAR lastDay = [Last day]
RETURN CALCULATE ( [Average days late], REMOVEFILTERS ( 'Date' ), 'Date'[date] > lastDay - 364 && 'Date'[date] <= lastDay )""", ONE)
add("Days", "Invoices paid", "CALCULATE ( COUNTROWS ( 'Invoice' ), USERELATIONSHIP ( 'Invoice'[paid_on], 'Date'[date] ), KEEPFILTERS ( NOT ISBLANK ( 'Invoice'[paid_on] ) ) )", INT)
add("Days", "Paid on time", "DIVIDE ( CALCULATE ( [Invoices paid], KEEPFILTERS ( 'Invoice'[days_late] <= 0 ) ), [Invoices paid] )", "0%")

# ---- who owes it
add("Customers", "Customers with overdue invoices", "COUNTROWS ( FILTER ( VALUES ( 'Customer'[customer_id] ), [Overdue] > 0 ) )", INT)
add("Customers", "Customers that owe half", """
VAR owing = FILTER ( ADDCOLUMNS ( VALUES ( 'Customer'[customer_id] ), "@owed", [Overdue] ), [@owed] > 0 )
VAR half = SUMX ( owing, [@owed] ) / 2
VAR running = ADDCOLUMNS ( TOPN ( 400, owing, [@owed], DESC ), "@run", VAR own = [@owed] RETURN SUMX ( FILTER ( owing, [@owed] >= own ), [@owed] ) )
RETURN COUNTROWS ( FILTER ( running, [@run] - [@owed] < half ) )""", INT)
add("Customers", "Credit limit", "SUM ( 'Customer'[credit_limit] )", POUNDS)
add("Customers", "Over the limit", """
SUMX (
    VALUES ( 'Customer'[customer_id] ),
    VAR tooMuch = [Receivables] - [Credit limit]
    RETURN IF ( tooMuch > 0, tooMuch )
)""", POUNDS)
add("Customers", "Customers over the limit", "COUNTROWS ( FILTER ( VALUES ( 'Customer'[customer_id] ), [Over the limit] > 0 ) )", INT)
add("Customers", "Overdue at any age", "CALCULATE ( [Overdue], REMOVEFILTERS ( 'Band' ) )", POUNDS)
add("Customers", "Oldest invoice", "CALCULATE ( MAX ( 'Invoice'[days_overdue] ), 'Invoice'[is_open] = 1 )", INT)

# ---- what to do today
TODAYS = "KEEPFILTERS ( 'Action'[action] = \"Call today\" )"
add("Calls", "Accounts", "COUNTROWS ( 'Action' )", INT)
add("Calls", "Overdue on the list", "SUM ( 'Action'[overdue_amount] )", POUNDS)
add("Calls", "To chase", "SUM ( 'Action'[to_chase] )", POUNDS)
add("Calls", "Stays open without a call", "SUM ( 'Action'[stays_open] )", POUNDS)
add("Calls", "Calls today", f"CALCULATE ( [Accounts], {TODAYS} )", INT)
add("Calls", "To chase today", f"CALCULATE ( [To chase], {TODAYS} )", POUNDS)
add("Calls", "Stays open today", f"CALCULATE ( [Stays open without a call], {TODAYS} )", POUNDS)
add("Calls", "Place in the queue", "SELECTEDVALUE ( 'Action'[queue] )", INT)
add("Calls", "Days late now", "SELECTEDVALUE ( 'Action'[oldest_days] )", INT)
add("Calls", "Usual days late", "SELECTEDVALUE ( 'Action'[usual_late] )", INT)
add("Calls", "Upper days late", "SELECTEDVALUE ( 'Action'[upper_late] )", INT)
add("Calls", "Why", "SELECTEDVALUE ( 'Action'[reason] )")
add("Calls", "Last contact", """
VAR lastDay = SELECTEDVALUE ( 'Action'[last_call] )
RETURN
    IF (
        COUNTROWS ( 'Action' ) = 1,
        IF ( ISBLANK ( lastDay ), "Never called", FORMAT ( lastDay, "d mmm" ) & ", " & SWITCH ( SELECTEDVALUE ( 'Action'[last_outcome] ), "No answer", "no answer", "Promised a date", "promised", "next run" ) )
    )""")
add("Calls", "Colour of why", "IF ( [Why] IN { \"Broke a promise\", \"Late even for them\" }, \"#c2410c\", \"#1b2733\" )")

# ---- promises, and what a call achieves
add("Promises", "Calls made", "COUNTROWS ( 'Call' )", INT)
add("Promises", "Promises kept", "DIVIDE ( CALCULATE ( [Calls made], 'Call'[state] = \"Kept\" ), CALCULATE ( [Calls made], 'Call'[state] IN { \"Kept\", \"Broken\" } ) )", "0%")
add("Promises", "Promises open", "CALCULATE ( SUM ( 'Call'[promised] ), 'Call'[state] = \"Open\" )", POUNDS)
add("Promises", "Paid without a call", "AVERAGE ( 'Call effect'[not_called] )", "0%")
add("Promises", "Paid after a call", "AVERAGE ( 'Call effect'[called] )", "0%")
add("Promises", "Accounts called in the test", "SUM ( 'Call effect'[accounts_called] )", INT)
add("Promises", "Missing after two weeks", "DIVIDE ( SUM ( 'Choice'[missing] ), DISTINCTCOUNT ( 'Choice'[made_on] ) )", POUNDS)
add("Promises", "Amount picked", "DIVIDE ( SUM ( 'Choice'[picked] ), DISTINCTCOUNT ( 'Choice'[made_on] ) )", POUNDS)
add("Promises", "Share of all that stays open", "DIVIDE ( SUM ( 'Choice'[missing] ), SUM ( 'Choice'[all_missing] ) )", "0%")

# ---- cash
add("Cash", "Cash received", "CALCULATE ( SUM ( 'Payment'[received] ), 'Date'[past] = 1 )", POUNDS)
add("Cash", "Cash expected", "SUM ( 'Expected'[expected] )", POUNDS)
add("Cash", "Cash low", "[Cash expected] * MIN ( 'Cash range'[low_ratio] )", POUNDS)
add("Cash", "Cash high", "[Cash expected] * MAX ( 'Cash range'[high_ratio] )", POUNDS)
add("Cash", "Cash in the next four weeks", "CALCULATE ( [Cash expected], REMOVEFILTERS ( 'Date' ), 'Date'[date] >= DATE ( 2025, 12, 29 ) && 'Date'[date] < DATE ( 2025, 12, 29 ) + 28 )", POUNDS)
add("Cash", "Cash in the next 13 weeks", "CALCULATE ( [Cash expected], REMOVEFILTERS ( 'Date' ) )", POUNDS)
add("Cash", "Cash from open invoices", "CALCULATE ( [Cash in the next 13 weeks], 'Source'[source_id] < 3 )", POUNDS)
add("Cash", "Forecast error", "DIVIDE ( SUMX ( 'Backtest', ABS ( 'Backtest'[forecast_cash] - 'Backtest'[real_cash] ) ), SUM ( 'Backtest'[real_cash] ) )", PCT)
add("Cash", "Forecast four weeks before", "CALCULATE ( SUM ( 'Backtest'[forecast_cash] ), 'Backtest'[ahead] = 4, 'Backtest'[method] = \"Payment habits\" )", POUNDS)
add("Cash", "Spreadsheet four weeks before", "CALCULATE ( SUM ( 'Backtest'[forecast_cash] ), 'Backtest'[ahead] = 4, 'Backtest'[method] = \"Due date plus average delay\" )", POUNDS)
add("Cash", "Cash that came", "CALCULATE ( SUM ( 'Backtest'[real_cash] ), 'Backtest'[ahead] = 4, 'Backtest'[method] = \"Payment habits\" )", POUNDS)

# ---- habits
add("Habits", "Days late before", "SELECTEDVALUE ( 'Customer'[days_before] )", ONE)
add("Habits", "Days late lately", "SELECTEDVALUE ( 'Customer'[days_lately] )", ONE)
add("Habits", "Days slower", "SELECTEDVALUE ( 'Customer'[days_change] )", "+#,0;-#,0;0")
add("Habits", "Customers that pay later", "CALCULATE ( COUNTROWS ( 'Customer' ), KEEPFILTERS ( 'Customer'[days_change] >= 12 ), KEEPFILTERS ( 'Customer'[active] = 1 ) )", INT)
add("Habits", "Owed by customers that pay later", "CALCULATE ( [Receivables], KEEPFILTERS ( 'Customer'[days_change] >= 12 ), KEEPFILTERS ( 'Customer'[active] = 1 ) )", POUNDS)
add("Habits", "Paid by now", "AVERAGE ( 'Habit'[paid_own] )", "0%")
add("Habits", "Paid by now, typical", "AVERAGE ( 'Habit'[paid_typical] )", "0%")
add("Habits", "Days late of the invoice", "IF ( SELECTEDVALUE ( 'Invoice'[is_open] ) = 1, SELECTEDVALUE ( 'Invoice'[days_overdue] ), SELECTEDVALUE ( 'Invoice'[days_late] ) )", INT)

# ---- what holds a payment up
add("Held up", "In dispute", "SUM ( 'Dispute'[blocked] )", POUNDS)
add("Held up", "Open disputes", "SUM ( 'Dispute'[is_open] )", INT)
add("Held up", "Dispute days", "CALCULATE ( MAX ( 'Dispute'[days_open] ), 'Dispute'[is_open] = 1 )", INT)
add("Held up", "Days to settle a dispute", "CALCULATE ( AVERAGE ( 'Dispute'[days_open] ), NOT ISBLANK ( 'Dispute'[closed_on] ) )", ONE)
add("Held up", "Disputes", "COUNTROWS ( 'Dispute' )", INT)
add("Held up", "Credited after a dispute", "DIVIDE ( CALCULATE ( SUM ( 'Dispute'[credited] ), NOT ISBLANK ( 'Dispute'[closed_on] ) ), CALCULATE ( SUM ( 'Dispute'[gross] ), NOT ISBLANK ( 'Dispute'[closed_on] ) ) )", "0%")
add("Held up", "Not matched", "SUM ( 'Payment'[not_matched] )", POUNDS)
add("Held up", "Payments not matched", "CALCULATE ( COUNTROWS ( 'Payment' ), 'Payment'[not_matched] > 0 )", INT)
add("Held up", "Days waiting", "MAX ( 'Payment'[days_waiting] )", INT)

# ---- losses
add("Losses", "Loss rate", "DIVIDE ( SUM ( 'Loss rate'[lost] ), SUM ( 'Loss rate'[reached] ) )", "0.0%")
add("Losses", "Expected loss", "SUM ( 'Invoice'[expected_loss] )", POUNDS)
add("Losses", "Expected loss, administration", "CALCULATE ( [Expected loss], KEEPFILTERS ( 'Customer'[in_administration] = 1 ) )", POUNDS)
add("Losses", "Expected loss, by age", "CALCULATE ( [Expected loss], KEEPFILTERS ( 'Customer'[in_administration] = 0 ) )", POUNDS)
add("Losses", "Open, not in administration", "CALCULATE ( SUM ( 'Invoice'[open_amount] ), KEEPFILTERS ( 'Customer'[in_administration] = 0 ) )", POUNDS)
add("Losses", "Expected loss in percent", "DIVIDE ( [Expected loss], [Receivables] )", PCT)
add("Losses", "Written off", "SUM ( 'Write-off'[lost_amount] )", POUNDS)
add("Losses", "Written off in 52 weeks", """
VAR lastDay = [Last day]
RETURN CALCULATE ( [Written off], REMOVEFILTERS ( 'Date' ), 'Date'[date] > lastDay - 364 && 'Date'[date] <= lastDay )""", POUNDS)
add("Losses", "Written off per £1,000 invoiced", "DIVIDE ( [Written off in 52 weeks], [Invoiced in 52 weeks] ) * 1000", "£0.00")

# ---- small pictures
URI = "data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='{w}' height='24' viewBox='0 0 {w} 24'>"


def number(v):
    return f'FORMAT ( {v}, "0.0", "en-US" )'


add("Pictures", "Overdue line", f"""
VAR monthly = FILTER ( ADDCOLUMNS ( SUMMARIZE ( FILTER ( ALL ( 'Date' ), 'Date'[reported] = 1 ), 'Date'[month_sort] ), "@v", CALCULATE ( [Overdue share], ALLEXCEPT ( 'Date', 'Date'[month_sort] ) ) ), NOT ISBLANK ( [@v] ) )
VAR numbered = ADDCOLUMNS ( monthly, "@x", 4 + 142 * DIVIDE ( RANKX ( monthly, 'Date'[month_sort],, ASC ) - 1, COUNTROWS ( monthly ) - 1 ), "@y", 22 - 20 * MIN ( 1, MAX ( 0, DIVIDE ( [@v] - 0.15, 0.5 ) ) ) )
VAR pathText = CONCATENATEX ( numbered, {number("[@x]")} & "," & {number("[@y]")}, " ", 'Date'[month_sort], ASC )
VAR lastPoint = TOPN ( 1, numbered, 'Date'[month_sort], DESC )
RETURN
    IF (
        COUNTROWS ( monthly ) > 1,
        "{URI.format(w=150)}<polyline fill='none' stroke='{DARK}' stroke-width='1.5' points='" & pathText & "'/><circle r='2.6' cx='" & {number("MAXX ( lastPoint, [@x] )")} & "' cy='" & {number("MAXX ( lastPoint, [@y] )")} & "' fill='{DARK}'/></svg>"
    )""", image=True)


# ---- cards: a large number and a line below it
def card(name, big, note):
    add("Cards", name, big)
    add("Cards", f"{name} note", note)


card("Card owed", f"VAR owed = [Receivables] RETURN {gbp('owed')} & \" owed to us\"", f"VAR lastYear = [Receivables a year before] VAR billed = DIVIDE ( [Invoiced in 91 days], CALCULATE ( [Invoiced in 91 days], REMOVEFILTERS ( 'Date' ), 'Date'[date] = DATE ( 2024, 12, 29 ) ) ) - 1 RETURN {gbp('lastYear')} & \" a year ago. Invoicing grew by \" & {pct('billed')}")
card("Card overdue", f"VAR late = [Overdue] RETURN {gbp('late')} & \" overdue\"", f"VAR oldDebt = [Over 60 days] RETURN {pct('[Overdue share]')} & \" of the total, \" & {gbp('oldDebt')} & \" of it over 60 days\"")
card("Card days", "FORMAT ( [Days sales outstanding], \"0\" ) & \" days to get paid\"", "FORMAT ( [Days sales outstanding a year before], \"0\" ) & \" a year ago. \" & FORMAT ( [Best possible days], \"0\" ) & \" if nobody paid late\"")
card("Card cash", f"VAR soon = [Cash in the next four weeks] RETURN {gbp('soon')} & \" coming in\"", f"VAR later = [Cash in the next 13 weeks] RETURN \"expected in four weeks, \" & {gbp('later')} & \" in thirteen\"")
card("Card loss", f"VAR lossTotal = [Expected loss] RETURN {gbp('lossTotal')} & \" may be lost\"", f"VAR broke = [Expected loss, administration] + 0 RETURN {gbp('broke')} & \" of it with customers in administration\"")

# ---- headlines
add("Headlines", "Headline 1", f"""
VAR late = [Overdue]
VAR perDay = [One day of sales]
VAR extraDays = [Days sales outstanding] - [Best possible days]
RETURN {gbp("late")} & " should have been paid by now. That is " & FORMAT ( extraDays, "0" ) & " days of sales, and each day less would bring in " & {gbp("perDay")} & "." """.rstrip())
add("Headlines", "Headline 1 note", "\"Sunday 28 December 2025, after the last entry. Amounts include VAT. Overdue means not paid by the end of the day on which it was due.\"")
add("Headlines", "Headline 2", f"""
VAR few = [Customers that owe half]
VAR everyone = [Customers with overdue invoices]
RETURN {count("few")} & " of " & {count("everyone")} & " customers with overdue invoices owe half of the overdue money." """.rstrip())
add("Headlines", "Headline 2 note", f"""
VAR tooMuch = [Over the limit]
RETURN {count("[Customers over the limit]")} & " customers have gone over their credit limit, by " & {gbp("tooMuch")} & " in total." """.rstrip())
add("Headlines", "Headline 3", f"""
VAR chased = [To chase today]
VAR stays = [Stays open today]
RETURN {count("[Calls today]")} & " calls today, about " & {gbp("chased")} & ". Without them, " & {gbp("stays")} & " of it would probably still be missing in two weeks." """.rstrip())
add("Headlines", "Headline 3 note", f"""
VAR reminders = CALCULATE ( [Accounts], 'Action'[action] = "Send a reminder" )
VAR waiting = CALCULATE ( [Accounts], 'Action'[action] = "Wait for the promise" )
VAR ours = CALCULATE ( [Accounts], 'Action'[action] IN {{ "Match the payment first", "Settle the dispute" }} )
RETURN {count("reminders")} & " accounts will most likely pay by themselves and get a reminder, " & {count("waiting")} & " have promised a date, and with " & {count("ours")} & " the next step is ours." """.rstrip())
add("Headlines", "Headline 4", f"""
VAR best = CALCULATE ( [Missing after two weeks], 'Choice'[choice] = "Expected to stay open" )
VAR old = CALCULATE ( [Missing after two weeks], 'Choice'[choice] = "Next on the list" )
RETURN "The same 33 calls would reach " & {gbp("best")} & " that really stayed open, instead of " & {gbp("old")} & " when the team follows the account numbers." """.rstrip())
add("Headlines", "Headline 4 note", f"""
VAR plain = CALCULATE ( [Missing after two weeks], 'Choice'[choice] = "Largest amount overdue" )
RETURN "Most of the gain comes from sorting by money at all. Calling the largest amounts first reaches " & {gbp("plain")} & ". Averages of 49 Mondays in 2025, for the whole company." """.rstrip())
add("Headlines", "Headline 5", f"""
VAR soon = [Cash in the next four weeks]
VAR later = [Cash in the next 13 weeks]
RETURN {gbp("soon")} & " should arrive in the next four weeks and " & {gbp("later")} & " in the next thirteen." """.rstrip())
add("Headlines", "Headline 5 note", f"""
VAR fromOpen = DIVIDE ( [Cash from open invoices], [Cash in the next 13 weeks] )
VAR miss = CALCULATE ( [Forecast error], 'Backtest'[method] = "Payment habits" )
RETURN {pct("fromOpen")} & " of it comes from invoices that are already written. A single week was " & {pct("miss")} & " off on average when the same method was tried on every Monday of 2025." """.rstrip())
add("Headlines", "Headline 6", f"""
VAR slow = [Customers that pay later]
VAR owed = [Owed by customers that pay later]
RETURN {count("slow")} & " customers pay at least 12 days later than they used to. They owe " & {gbp("owed")} & "." """.rstrip())
add("Headlines", "Headline 6 note", """
"Invoices paid in the last 52 weeks came " & FORMAT ( [Average days late in 52 weeks], "0" ) & " days late on average, weighted by amount. Lately means the last 90 days, before means the nine months before that." """.rstrip())
add("Headlines", "Headline 7", f"""
VAR blocked = [In dispute]
VAR loose = [Not matched]
RETURN {gbp("blocked")} & " is held up by " & {count("[Open disputes]")} & " disputes, and " & {gbp("loose")} & " has arrived but nobody knows for which invoice." """.rstrip())
add("Headlines", "Headline 7 note", f"""
"No call will bring this money in. A dispute took " & FORMAT ( [Days to settle a dispute], "0" ) & " days to settle, and " & {pct("[Credited after a dispute]")} & " of the disputed amounts was credited in the end." """.rstrip())
add("Headlines", "Headline 8", f"""
VAR lossTotal = [Expected loss]
VAR broke = [Expected loss, administration] + 0
RETURN {gbp("lossTotal")} & " of the " & {gbp("[Receivables]")} & " will probably never come, and " & {gbp("broke")} & " of that is owed by customers in administration." """.rstrip())
add("Headlines", "Headline 8 note", f"""
VAR gone = [Written off in 52 weeks]
RETURN {gbp("gone")} & " was written off in the last 52 weeks, " & FORMAT ( [Written off per £1,000 invoiced], "£0.00" ) & " for every £1,000 invoiced. The rates come from invoices of 2022 to 2024 whose end is known." """.rstrip())
add("Headlines", "Headline 9", f"""
VAR owed = [Receivables]
VAR late = [Overdue] + 0
RETURN SELECTEDVALUE ( 'Customer'[customer], "Pick one customer" ) & " owes " & {gbp("owed")} & ", " & IF ( late > 0, {gbp("late")} & " of it overdue. " & SELECTEDVALUE ( 'Action'[action], "" ) & ".", "nothing overdue." )""")
add("Headlines", "Headline 9 note", f"""
VAR limitTotal = [Credit limit]
VAR kept = SELECTEDVALUE ( 'Customer'[promises_kept] )
RETURN SELECTEDVALUE ( 'Customer'[account] ) & ", " & SELECTEDVALUE ( 'Customer'[segment] ) & ", " & SELECTEDVALUE ( 'Customer'[team] ) & ". Terms " & SELECTEDVALUE ( 'Customer'[terms] ) & " days, credit limit " & {gbp("limitTotal")} & ". Usually pays "
    & FORMAT ( ABS ( SELECTEDVALUE ( 'Customer'[usual_days] ) ), "0" ) & " days " & IF ( SELECTEDVALUE ( 'Customer'[usual_days] ) < 0, "early", "late" ) & IF ( ISBLANK ( kept ), ".", " and kept " & {pct("kept")} & " of its promises." )""")
