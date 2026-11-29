# Credit Card Customer and Lending Analysis

In this project I looked at a credit card business from a strategy point of view: who the customers are, where risk is building up, and what would happen if the company raised or lowered credit limits for different groups.

All the data is synthetic. I wrote a script that generates 50,000 customers, about 57,000 accounts and about 200,000 transactions, with a fixed random seed so the results can be reproduced. I built in realistic patterns, for example higher income means higher limits, and higher credit use means more late payments. No real customer data is used.

## Questions

1. What kinds of customers does the business have, and which ones bring in the most value?
2. Where is credit risk building up?
3. Can simple rules catch suspicious transactions?
4. What would happen to revenue and losses if credit limits were raised for low risk customers or cut for customers under pressure?

## Tools

Python (pandas, NumPy), SQL (SQLite), Streamlit, Plotly, pytest

## What I did

- **Data quality:** the generator adds 233 deliberate problems (duplicate IDs, missing values, impossible ages, negative amounts, future dates and so on). I wrote 23 checks to find them, cleaned the data, then added 32 tests to confirm the cleaned data is correct.
- **Risk score:** a simple 0 to 100 score based on credit use, late payments, payment history, income and balance compared to income. It's a rule based score, not a trained credit model.
- **Customer groups:** 7 groups such as High Value / Low Risk, Financial Pressure and Potentially Vulnerable.
- **Customer value:** an estimate of yearly value from spending and interest, minus expected losses and running costs.
- **Suspicious transactions:** 5 simple rules (like unusually large, foreign, late at night or online) that flag transactions for review.
- **Scenarios:** what happens if limits go up 25% for low risk, high value customers, or down 30% for customers under pressure.
- **Dashboard:** a Streamlit app with 7 pages and filters for region, risk band and account status.

## What I found

- Average credit use is 44.8%. The 11.3% of customers in the high risk band hold 15.1% of all balances and default at 1.5% compared to 0.5% for everyone else.
- Late payments go up with credit use, from 0.17 on average for customers using under 30% of their limit to 1.06 for those over 90%. The lowest income group uses 56% of their limit on average, against 39% for the highest.
- The top 10% of customers bring in 27% of the estimated value, and 1.8% of customers cost more than they bring in.
- The suspicious transaction rules flag 0.91% of transactions and catch about 70% of the fraud in the data, with about 70% of flags being real fraud.
- Raising limits by 25% for about 6,300 low risk, high value customers adds an estimated £204k net value a year (between £102k and £408k depending on how much extra customers spend).
- Cutting limits by 30% for about 5,400 customers under pressure reduces risk exposure by £5.0m but loses about £64k net value, so it's about reducing risk rather than making money.

![Executive overview](docs/screenshots/01_executive_overview.png)

![Lending scenarios](docs/screenshots/06_lending_scenarios.png)

## What I would suggest

1. Test limit increases for High Value / Low Risk customers with a proper trial and a control group before rolling out.
2. Offer support early to customers under financial pressure, instead of just cutting their limits.
3. Flag customers whose credit use goes over 80% for two statements in a row for a check in.
4. Keep a close eye on the top 10% of customers, and look at ways to make loss making accounts profitable.
5. Use the suspicious transaction rules as a review queue.

## How to run it

```bash
pip install -r requirements.txt
python -m src.run_pipeline      # generate, check, clean, analyse and build the database
pytest -q                       # run the tests
streamlit run dashboard/app.py  # open the dashboard
```

The SQL queries in `sql/` can be run against `data/processed/credit_strategy.db` once the pipeline has run.

## Folders

```
src/         Python scripts for each step
sql/         customer, risk, fraud and scenario queries
dashboard/   Streamlit app
tests/       data quality and analysis tests
notebooks/   exploratory analysis
reports/     written strategy report
```

## Limitations

- The data is synthetic, so the findings only show what the generator was built to produce.
- The risk score and value figures are simple estimates, not real models or real profit and loss.
- The scenario results depend on assumptions about how customers react.

Saianirudh Boorla
[LinkedIn](https://www.linkedin.com/in/sai-anirudh-boorla-17a110142/)
