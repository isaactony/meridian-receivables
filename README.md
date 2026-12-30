# Accounts receivable in Microsoft Fabric and Power BI

A credit control report for a retailer that also sells to 2,400 business customers on account. It shows who owes money and how late they are, whom the three teams should call today, and how much cash should arrive in each of the next 13 weeks. Every method in it is tested on past Mondays, next to the simple rule it would replace.

The retailer, Meridian Retail Co, is fictional and all data is generated. The ledger, the planning logic, the semantic model, the report and the deployment are written as code.

![Overview](images/overview.png)

## The pages

| Page | Question |
|---|---|
| Overview | How much are we owed, how much of it is late, and what would a day less be worth? |
| Who owes | Which customers owe most of it, and who is over the credit limit? |
| Call today | Which 33 accounts should be called, and what should happen with the others? |
| Call test | Is this list better than other lists, and does a call help at all? |
| Cash | How much should arrive each week, and how far off were such forecasts before? |
| Habits | When do customers really pay, and who pays later than before? |
| Held up | Which money waits for us, because of a dispute or a payment without a reference? |
| Losses | How much will never come? |
| Customer | Every invoice and call of one customer. Opens with Drill through. |

![Call today](images/calls.png)

![Call test](images/call_test.png)

![Cash](images/cash.png)

![Who owes](images/owes.png)

Hovering over a customer shows how the debt has grown. Drill through opens every invoice and call.

![Tooltip](images/tooltip.png)

![Customer](images/customer.png)

![Habits](images/habits.png)

![Held up](images/held_up.png)

![Losses](images/losses.png)

Overview and Call today also have a layout for phones.

![Phone layout](images/phone.png)

## What the report found

- Customers owe £9.03m, and £3.84m of it is overdue. It takes 53 days to get paid. If everybody paid on time it would take 30.
- 92 of the 1,334 customers with overdue invoices owe half of the overdue money.
- The 33 calls of today are for £855k. Without them, about £536k would still be open in two weeks.
- On 49 past Mondays the list reached £467k that really stayed open. Calling the largest amounts first reached £447k, and working through the account numbers £41k. Most of the gain comes from sorting by money at all.
- After a call, more of the overdue amount is paid within two weeks. The difference is 13 points for invoices that are 6 to 15 days late, and 8 points over 60 days.
- £5.50m should arrive in four weeks and £16.24m in thirteen. A single week was about 6% off in the test, against about 15% for a spreadsheet that works with due dates.
- 157 customers pay at least 12 days later than they used to. They owe £762k.
- £193k will probably never come. £108k of that is owed by six customers in administration.

## How it works

```mermaid
flowchart LR
    A[sim<br/>the trade ledger, day by day] --> B[receivables<br/>habits, cash, calls, losses]
    B --> C[(Lakehouse<br/>Delta tables)]
    C --> D[Semantic model<br/>Direct Lake]
    D --> E[Power BI report]
    B --> F[check.py<br/>pandas]
    D --> F
```

**The company.** `sim` writes 207,515 invoices, 141,990 payments, 4,745 disputes and 29,338 calls from July 2022 to 28 December 2025. Customers differ in how late they pay, some get slower, some fail, some object to an invoice, and some pay without saying what for.

**What a planner can know.** `receivables` sees only the ledger. It never sees how the simulation made a customer behave, and each test on a past Monday uses only what was known that morning.

| Step | Method |
|---|---|
| Payment habit | For each customer and each day after the due date, the chance that an invoice still open is paid that day. Open invoices count as not paid so far |
| Few invoices | A customer's own habit is mixed with 12 typical invoices of its segment |
| Calendar | More money comes on the 15th and at month end, hardly any at weekends or between Christmas and New Year |
| Cash forecast | Open amount × chance to be paid in each week, plus the invoices that will be written meanwhile |
| Call list | Ranked by the amount that would still be open in 14 days without a call. Nobody is chased in the first five days or for a disputed amount |
| Effect of a call | The team calls in account number order, so a call is as good as a draw of lots. Accounts that were called are compared with those that were not |
| Expected loss | Share of the money that ever reached an age and was written off. Customers in administration count in full |

**The model** has 18 tables in Direct Lake mode, 23 relationships and 115 measures. `Balance` holds what every customer owed at the end of every day by age, which is 3.2 million rows. It must not be added up over time, so the measures take the last day of the period shown.

![Model](images/model.png)

**The report** is generated in Power BI's own file format (PBIR). Most charts are written in Vega-Lite with the Deneb visual.

## How it is checked

- `tests` runs on every push. It checks that every penny of an invoice is paid, credited, written off or open, that a forecast never uses the future, that every field in the report exists and is linked to the others in its visual, and that nothing overlaps.
- `deploy/check.py` runs after a deployment. It evaluates all measures in the published model, looks for keys without a match, and compares 834 figures with a separate pandas calculation on the same files. The last run found no differences.

## Run it

In a Fabric notebook, on a capacity:

```python
import requests
exec(requests.get("https://raw.githubusercontent.com/isaactony/meridian-receivables/main/deploy/deploy.py").text)
deploy()

from deploy.check import check
check(FOLDER, MODEL, WORKSPACE)
```

It creates the workspace, generates the ledger, writes the tables and publishes the model and the report in about a minute and a half. Running it again updates the same items. `deploy(data=False)` publishes only the model and the report.

On your own computer:

```bash
pip install -r requirements-dev.txt
pytest
```

| Folder | Content |
|---|---|
| `sim` | The customers and their ledger |
| `receivables` | Payment habits, cash forecast, call list, loss rates and the tables |
| `model` | Tables, relationships and measures |
| `report` | Pages and charts |
| `deploy` | Publishing and the check against pandas |
| `tests` | Tests that need no Fabric |

## Limits

- The forecast error belongs to this generated ledger. Real customers are less regular, so a real company should run its own backtest first.
- Over all 13 weeks together, a spreadsheet with due dates and the usual delay is 3.0% off, against 1.6% here. The gain is mainly in knowing which week.
- The effect of a call can be measured only because the team calls in account number order. Once the new list is in use, some calls would have to be drawn by lot to keep measuring it.
- Everything is in pounds and in one company. Several currencies would need more than this.
- The report uses Deneb, which has to be allowed in the tenant.
