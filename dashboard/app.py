"""Credit Card Customer & Lending Strategy Analytics - Streamlit dashboard.

Portfolio project using SYNTHETIC data. Results are illustrative and do NOT
represent Capital One customers, systems or policies.

Launch:  streamlit run dashboard/app.py
(Run the pipeline first:  python -m src.run_pipeline)
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

sys.path.append(str(Path(__file__).resolve().parents[1]))
from src import config  # noqa: E402

st.set_page_config(
    page_title="Credit Strategy Analytics",
    page_icon="💳",
    layout="wide",
)

SYNTHETIC_NOTE = (
    "**Portfolio project using synthetic data. Results are illustrative and do "
    "not represent Capital One customers, systems or policies.**"
)

PLOTLY_TEMPLATE = "plotly_white"
SEQ = px.colors.sequential.Blues


# --------------------------------------------------------------------------- #
# Data loading
# --------------------------------------------------------------------------- #
@st.cache_data
def load_data() -> dict:
    missing = [
        p.name for p in (config.CUSTOMER_ANALYTICS, config.CLEAN_TRANSACTIONS,
                         config.ANALYSIS_RESULTS, config.SCENARIO_RESULTS)
        if not p.exists()
    ]
    if missing:
        st.error(
            "Missing pipeline outputs: "
            + ", ".join(missing)
            + ". Run `python -m src.run_pipeline` first."
        )
        st.stop()

    customers = pd.read_csv(config.CUSTOMER_ANALYTICS)
    transactions = pd.read_csv(config.CLEAN_TRANSACTIONS, parse_dates=["transaction_date"])
    anomalies = pd.read_csv(config.PROCESSED_DIR / "transaction_anomalies.csv",
                            parse_dates=["transaction_date"])
    analysis = json.loads(config.ANALYSIS_RESULTS.read_text())
    scenario = json.loads(config.SCENARIO_RESULTS.read_text())
    recs = json.loads(config.RECOMMENDATIONS_JSON.read_text())
    return dict(customers=customers, transactions=transactions, anomalies=anomalies,
                analysis=analysis, scenario=scenario, recs=recs)


D = load_data()
customers: pd.DataFrame = D["customers"]
transactions: pd.DataFrame = D["transactions"]
anomalies: pd.DataFrame = D["anomalies"]
analysis: dict = D["analysis"]
scenario: dict = D["scenario"]
recs: list = D["recs"]


# --------------------------------------------------------------------------- #
# Sidebar - navigation + global filters
# --------------------------------------------------------------------------- #
st.sidebar.title("💳 Credit Strategy Analytics")
st.sidebar.caption("Synthetic-data portfolio project")

PAGE = st.sidebar.radio(
    "Section",
    [
        "Executive Overview",
        "Customer Segmentation",
        "Customer Value",
        "Credit & Risk",
        "Fraud / Anomaly Analysis",
        "Lending Scenario Analysis",
        "Strategic Recommendations",
    ],
)

st.sidebar.markdown("---")
st.sidebar.subheader("Filters")
regions = sorted(customers["region"].unique())
sel_regions = st.sidebar.multiselect("Region", regions, default=regions)
sel_bands = st.sidebar.multiselect(
    "Risk band", ["Low", "Medium", "High"], default=["Low", "Medium", "High"]
)
sel_status = st.sidebar.multiselect(
    "Account status", sorted(customers["account_status"].unique()),
    default=sorted(customers["account_status"].unique()),
)

mask = (
    customers["region"].isin(sel_regions)
    & customers["risk_band"].isin(sel_bands)
    & customers["account_status"].isin(sel_status)
)
cust_f = customers[mask].copy()
txn_f = transactions[transactions["customer_id"].isin(cust_f["customer_id"])]
anom_f = anomalies[anomalies["customer_id"].isin(cust_f["customer_id"])]

st.sidebar.caption(f"{len(cust_f):,} of {len(customers):,} customers in view")

st.warning(SYNTHETIC_NOTE)


def kpi_row(items: list[tuple[str, str, str | None]]) -> None:
    cols = st.columns(len(items))
    for col, (label, value, help_text) in zip(cols, items):
        col.metric(label, value, help=help_text)


# --------------------------------------------------------------------------- #
# 1. Executive Overview
# --------------------------------------------------------------------------- #
if PAGE == "Executive Overview":
    st.title("Executive Overview")
    st.write(
        "A single view of the synthetic credit-card book: size, engagement, "
        "credit exposure and risk. Every chart answers a portfolio question."
    )

    total_limit = cust_f["credit_limit"].sum()
    total_balance = cust_f["current_balance"].sum()
    kpi_row([
        ("Customers", f"{len(cust_f):,}", "Customers in the current filter"),
        ("Total credit limit", f"£{total_limit/1e6:,.1f}m", "Committed exposure"),
        ("Portfolio utilisation", f"{total_balance/total_limit:.1%}",
         "Total balance / total limit"),
        ("Avg monthly spend", f"£{cust_f['monthly_spend'].mean():,.0f}", None),
        ("High-risk customers", f"{(cust_f['risk_band']=='High').mean():.1%}",
         "Share in the High risk band"),
    ])

    st.markdown("---")
    c1, c2 = st.columns(2)
    with c1:
        st.subheader("Where are customers, and how much do they spend?")
        by_region = (
            cust_f.groupby("region")
            .agg(customers=("customer_id", "count"),
                 avg_spend=("monthly_spend", "mean"))
            .reset_index()
            .sort_values("customers", ascending=False)
        )
        fig = px.bar(by_region, x="customers", y="region", orientation="h",
                     color="avg_spend", color_continuous_scale=SEQ,
                     labels={"customers": "Customers", "region": "",
                             "avg_spend": "Avg spend £"},
                     template=PLOTLY_TEMPLATE)
        fig.update_layout(yaxis={"categoryorder": "total ascending"}, height=420)
        st.plotly_chart(fig, width='stretch')

    with c2:
        st.subheader("How is the book split by risk band?")
        band = (cust_f["risk_band"].value_counts()
                .reindex(["Low", "Medium", "High"]).reset_index())
        band.columns = ["risk_band", "customers"]
        fig = px.bar(band, x="risk_band", y="customers", color="risk_band",
                     color_discrete_map={"Low": "#4C9F70", "Medium": "#E9C46A",
                                         "High": "#E76F51"},
                     template=PLOTLY_TEMPLATE)
        fig.update_layout(showlegend=False, height=420, xaxis_title="")
        st.plotly_chart(fig, width='stretch')

    st.subheader("Monthly transaction value over the observation window")
    monthly = (
        txn_f[txn_f["transaction_type"] == "Purchase"]
        .assign(month=lambda d: d["transaction_date"].dt.to_period("M").astype(str))
        .groupby("month")["transaction_amount"].sum().reset_index()
    )
    fig = px.line(monthly, x="month", y="transaction_amount", markers=True,
                  labels={"transaction_amount": "Purchase value £", "month": ""},
                  template=PLOTLY_TEMPLATE)
    fig.update_layout(height=340)
    st.plotly_chart(fig, width='stretch')
    st.caption(
        "Note: the first/last month are partial - the synthetic window is "
        f"{analysis['portfolio_overview']['transaction_date_min']} to "
        f"{analysis['portfolio_overview']['transaction_date_max']}."
    )


# --------------------------------------------------------------------------- #
# 2. Customer Segmentation
# --------------------------------------------------------------------------- #
elif PAGE == "Customer Segmentation":
    st.title("Customer Segmentation")
    st.write(
        "Seven rule-based analytical segments (logic in `src/segmentation.py`). "
        "Each customer matches exactly one segment."
    )

    seg = (
        cust_f.groupby("analytical_segment")
        .agg(customers=("customer_id", "count"),
             avg_spend=("monthly_spend", "mean"),
             avg_utilisation=("credit_utilisation", "mean"),
             avg_late_payments=("late_payments", "mean"),
             avg_risk_score=("risk_score", "mean"),
             avg_value=("estimated_annual_value_gbp", "mean"),
             total_value=("estimated_annual_value_gbp", "sum"))
        .reset_index()
        .sort_values("customers", ascending=False)
    )

    c1, c2 = st.columns(2)
    with c1:
        st.subheader("Segment size")
        fig = px.bar(seg, x="customers", y="analytical_segment", orientation="h",
                     template=PLOTLY_TEMPLATE, color="customers",
                     color_continuous_scale=SEQ, labels={"analytical_segment": ""})
        fig.update_layout(yaxis={"categoryorder": "total ascending"},
                          showlegend=False, height=430)
        st.plotly_chart(fig, width='stretch')
    with c2:
        st.subheader("Risk vs value by segment")
        fig = px.scatter(seg, x="avg_risk_score", y="avg_value",
                         size="customers", color="analytical_segment",
                         template=PLOTLY_TEMPLATE, size_max=55,
                         labels={"avg_risk_score": "Avg risk score",
                                 "avg_value": "Avg estimated annual value £"})
        fig.update_layout(height=430)
        st.plotly_chart(fig, width='stretch')

    st.subheader("Segment profile")
    show = seg.copy()
    show["customers"] = show["customers"].map("{:,}".format)
    for col in ["avg_spend", "avg_value", "total_value"]:
        show[col] = show[col].map("£{:,.0f}".format)
    show["avg_utilisation"] = show["avg_utilisation"].map("{:.1%}".format)
    show["avg_late_payments"] = show["avg_late_payments"].round(2)
    show["avg_risk_score"] = show["avg_risk_score"].round(1)
    st.dataframe(show, width='stretch', hide_index=True)

    st.subheader("Utilisation distribution by segment")
    fig = px.box(cust_f, x="analytical_segment", y="credit_utilisation",
                 template=PLOTLY_TEMPLATE, points=False,
                 labels={"analytical_segment": "", "credit_utilisation": "Utilisation"})
    fig.update_layout(height=420, xaxis={"tickangle": -30})
    st.plotly_chart(fig, width='stretch')


# --------------------------------------------------------------------------- #
# 3. Customer Value
# --------------------------------------------------------------------------- #
elif PAGE == "Customer Value":
    st.title("Customer Value")
    st.write(
        "`estimated_annual_value_gbp` is a transparent revenue proxy: "
        "interchange on spend + interest on revolving balance - an expected-loss "
        "proxy - a servicing-cost assumption. It is a simplification, not P&L."
    )

    total_value = cust_f["estimated_annual_value_gbp"].sum()
    kpi_row([
        ("Total estimated value", f"£{total_value/1e6:,.1f}m", None),
        ("Avg per customer", f"£{cust_f['estimated_annual_value_gbp'].mean():,.0f}", None),
        ("Negative-value customers",
         f"{(cust_f['estimated_annual_value_gbp'] < 0).mean():.1%}",
         "Customers estimated to cost more than they earn"),
        ("Top-decile share",
         f"{analysis['customer_value']['top_decile_share_of_value_pct']}%",
         "Share of total value held by the top 10% (full base)"),
    ])

    st.markdown("---")
    c1, c2 = st.columns(2)
    with c1:
        st.subheader("How concentrated is value? (value deciles)")
        dec = cust_f.assign(
            decile=pd.qcut(cust_f["estimated_annual_value_gbp"].rank(method="first"),
                           10, labels=[f"D{i}" for i in range(1, 11)])
        ).groupby("decile", observed=True)["estimated_annual_value_gbp"].sum().reset_index()
        fig = px.bar(dec, x="decile", y="estimated_annual_value_gbp",
                     template=PLOTLY_TEMPLATE, color="estimated_annual_value_gbp",
                     color_continuous_scale=SEQ,
                     labels={"estimated_annual_value_gbp": "Total value £", "decile": ""})
        fig.update_layout(showlegend=False, height=400)
        st.plotly_chart(fig, width='stretch')
    with c2:
        st.subheader("Value vs monthly spend")
        samp = cust_f.sample(min(4000, len(cust_f)), random_state=1)
        fig = px.scatter(samp, x="monthly_spend", y="estimated_annual_value_gbp",
                         color="risk_band",
                         color_discrete_map={"Low": "#4C9F70", "Medium": "#E9C46A",
                                             "High": "#E76F51"},
                         template=PLOTLY_TEMPLATE, opacity=0.6,
                         labels={"monthly_spend": "Monthly spend £",
                                 "estimated_annual_value_gbp": "Estimated annual value £"})
        fig.update_layout(height=400)
        st.plotly_chart(fig, width='stretch')

    st.subheader("Average value by value tier")
    tier = (cust_f.groupby("value_tier")["estimated_annual_value_gbp"]
            .agg(["count", "mean"]).reindex(["Low", "Medium", "High"]).reset_index())
    fig = px.bar(tier, x="value_tier", y="mean", template=PLOTLY_TEMPLATE,
                 color="value_tier", text_auto=".0f",
                 labels={"mean": "Avg value £", "value_tier": ""})
    fig.update_layout(showlegend=False, height=360)
    st.plotly_chart(fig, width='stretch')


# --------------------------------------------------------------------------- #
# 4. Credit & Risk
# --------------------------------------------------------------------------- #
elif PAGE == "Credit & Risk":
    st.title("Credit & Risk")
    st.write(
        "The `risk_score` (0-100) is a **transparent rules-based heuristic** - "
        "see `src/risk_analysis.py`. It is not a credit score or a lending "
        "decision model."
    )

    kpi_row([
        ("Mean risk score", f"{cust_f['risk_score'].mean():.1f}", None),
        ("Portfolio utilisation",
         f"{cust_f['current_balance'].sum() / cust_f['credit_limit'].sum():.1%}", None),
        ("High utilisation (>80%)",
         f"{(cust_f['credit_utilisation'] > 0.8).mean():.1%}", None),
        ("Ever late (>=1)", f"{(cust_f['late_payments'] >= 1).mean():.1%}", None),
        ("High-risk share of balance",
         f"{cust_f.loc[cust_f['risk_band']=='High','current_balance'].sum() / cust_f['current_balance'].sum():.1%}",
         None),
    ])

    st.markdown("---")
    c1, c2 = st.columns(2)
    with c1:
        st.subheader("What drives the risk score? (avg points by component)")
        comp = pd.Series({
            "Utilisation": cust_f["risk_pts_utilisation"].mean(),
            "Late payments": cust_f["risk_pts_late_payments"].mean(),
            "Payment history": cust_f["risk_pts_payment_history"].mean(),
            "Income": cust_f["risk_pts_income"].mean(),
            "Balance / income": cust_f["risk_pts_balance_to_income"].mean(),
        }).sort_values().reset_index()
        comp.columns = ["component", "avg_points"]
        fig = px.bar(comp, x="avg_points", y="component", orientation="h",
                     template=PLOTLY_TEMPLATE, color="avg_points",
                     color_continuous_scale=SEQ, labels={"component": "", "avg_points": "Avg points"})
        fig.update_layout(showlegend=False, height=400)
        st.plotly_chart(fig, width='stretch')
    with c2:
        st.subheader("Late payments rise with utilisation")
        band = cust_f.assign(
            util_band=pd.cut(cust_f["credit_utilisation"],
                             [-0.01, 0.3, 0.6, 0.8, 0.9, 1.01],
                             labels=["<30%", "30-60%", "60-80%", "80-90%", ">90%"])
        ).groupby("util_band", observed=True).agg(
            avg_late=("late_payments", "mean"),
            pct_ever_late=("late_payments", lambda s: (s >= 1).mean() * 100),
        ).reset_index()
        fig = px.bar(band, x="util_band", y="avg_late", template=PLOTLY_TEMPLATE,
                     text_auto=".2f", color="avg_late", color_continuous_scale=SEQ,
                     labels={"util_band": "Utilisation band", "avg_late": "Avg late payments"})
        fig.update_layout(showlegend=False, height=400)
        st.plotly_chart(fig, width='stretch')

    st.subheader("Risk score distribution")
    fig = px.histogram(cust_f, x="risk_score", nbins=50, color="risk_band",
                       color_discrete_map={"Low": "#4C9F70", "Medium": "#E9C46A",
                                           "High": "#E76F51"},
                       template=PLOTLY_TEMPLATE, labels={"risk_score": "Risk score"})
    fig.update_layout(height=360, bargap=0.02)
    st.plotly_chart(fig, width='stretch')


# --------------------------------------------------------------------------- #
# 5. Fraud / Anomaly Analysis
# --------------------------------------------------------------------------- #
elif PAGE == "Fraud / Anomaly Analysis":
    st.title("Fraud / Anomaly Analysis")
    st.write(
        "A transparent rules engine (`src/fraud_analysis.py`) scores money-out "
        "transactions. Evaluated against a **synthetic** fraud flag - this is "
        "not production fraud detection."
    )

    fa = analysis["fraud_anomaly"]
    kpi_row([
        ("Transactions scored", f"{len(anom_f):,}", None),
        ("Flagged rate", f"{anom_f['anomaly_flag'].mean():.2%}", None),
        ("Precision", f"{fa['precision']:.0%}", "Full dataset (filters not applied)"),
        ("Recall", f"{fa['recall']:.0%}", "Full dataset (filters not applied)"),
        ("F1", f"{fa['f1']:.2f}", None),
    ])

    st.markdown("---")
    c1, c2 = st.columns(2)
    with c1:
        st.subheader("Which rules fire most often?")
        rule_rows = [
            ("Large amount for customer", "flag_large_amount"),
            ("Foreign location", "flag_foreign_location"),
            ("Odd hour (01:00-05:00)", "flag_odd_hour"),
            ("Elevated cash advance", "flag_elevated_cash_advance"),
            ("High-value online", "flag_high_value_online"),
        ]
        rr = pd.DataFrame(
            {"rule": [r[0] for r in rule_rows],
             "hit_rate_pct": [anom_f[r[1]].mean() * 100 for r in rule_rows]}
        ).sort_values("hit_rate_pct")
        fig = px.bar(rr, x="hit_rate_pct", y="rule", orientation="h",
                     template=PLOTLY_TEMPLATE, color="hit_rate_pct",
                     color_continuous_scale=SEQ,
                     labels={"rule": "", "hit_rate_pct": "% of scored transactions"})
        fig.update_layout(showlegend=False, height=380)
        st.plotly_chart(fig, width='stretch')
    with c2:
        st.subheader("Flag rate by merchant category")
        cat = (anom_f.groupby("merchant_category")["anomaly_flag"]
               .mean().mul(100).sort_values().reset_index())
        fig = px.bar(cat, x="anomaly_flag", y="merchant_category", orientation="h",
                     template=PLOTLY_TEMPLATE, color="anomaly_flag",
                     color_continuous_scale=SEQ,
                     labels={"merchant_category": "", "anomaly_flag": "% flagged"})
        fig.update_layout(showlegend=False, height=380)
        st.plotly_chart(fig, width='stretch')

    st.subheader("Flagged amount vs typical amount")
    box = anom_f.assign(group=anom_f["anomaly_flag"].map({True: "Flagged", False: "Not flagged"}))
    fig = px.box(box, x="group", y="amount_abs", template=PLOTLY_TEMPLATE,
                 log_y=True, labels={"group": "", "amount_abs": "Transaction amount £ (log)"})
    fig.update_layout(height=360)
    st.plotly_chart(fig, width='stretch')

    st.subheader("Sample of flagged transactions")
    st.dataframe(
        anom_f[anom_f["anomaly_flag"]]
        .sort_values("anomaly_score", ascending=False)
        [["transaction_id", "customer_id", "transaction_date", "amount_abs",
          "merchant_category", "location", "anomaly_score", "fraud_indicator"]]
        .head(200),
        width='stretch', hide_index=True,
    )


# --------------------------------------------------------------------------- #
# 6. Lending Scenario Analysis
# --------------------------------------------------------------------------- #
elif PAGE == "Lending Scenario Analysis":
    st.title("Lending Scenario Analysis")
    st.write(
        "Hypothetical credit-limit policy changes. **Elasticities are round-number "
        "assumptions, not estimates** - the output shows the shape of a trade-off, "
        "not a forecast. Full logic in `src/scenario_analysis.py`."
    )

    b = scenario["scenario_B_limit_increase"]
    c = scenario["scenario_C_limit_decrease"]
    a = scenario["scenario_A_baseline"]

    st.subheader("Scenario B - targeted limit increase (low-risk, high-value, util < 60%)")
    kpi_row([
        ("Customers affected", f"{b['customers_affected']:,}", None),
        ("Δ committed limit", f"£{b['delta_credit_limit_gbp']/1e6:,.1f}m", None),
        ("Δ annual revenue proxy", f"£{b['delta_annual_revenue_proxy_gbp']/1e3:,.0f}k", None),
        ("Δ expected-loss proxy", f"£{b['delta_expected_loss_proxy_gbp']/1e3:,.0f}k", None),
        ("Net value delta", f"£{b['net_value_delta_gbp']/1e3:,.0f}k", None),
    ])

    st.subheader("Scenario C - conservative limits (high-risk / vulnerable)")
    kpi_row([
        ("Customers affected", f"{c['customers_affected']:,}", None),
        ("Δ committed limit", f"£{c['delta_credit_limit_gbp']/1e6:,.1f}m", None),
        ("Δ annual revenue proxy", f"£{c['delta_annual_revenue_proxy_gbp']/1e3:,.0f}k", None),
        ("Δ expected-loss proxy", f"£{c['delta_expected_loss_proxy_gbp']/1e3:,.0f}k",
         "Negative = losses reduced"),
        ("Net value delta", f"£{c['net_value_delta_gbp']/1e3:,.0f}k", None),
    ])

    st.markdown("---")
    c1, c2 = st.columns(2)
    with c1:
        st.subheader("Revenue vs risk trade-off")
        trade = pd.DataFrame({
            "scenario": ["B: increase", "C: decrease"],
            "Δ revenue proxy": [b["delta_annual_revenue_proxy_gbp"],
                                c["delta_annual_revenue_proxy_gbp"]],
            "Δ expected loss": [b["delta_expected_loss_proxy_gbp"],
                                c["delta_expected_loss_proxy_gbp"]],
        }).melt("scenario", var_name="metric", value_name="gbp")
        fig = px.bar(trade, x="scenario", y="gbp", color="metric", barmode="group",
                     template=PLOTLY_TEMPLATE, labels={"gbp": "£", "scenario": ""})
        fig.update_layout(height=400)
        st.plotly_chart(fig, width='stretch')
    with c2:
        st.subheader("Scenario B net value vs spend-elasticity assumption")
        sens = scenario["scenario_B_sensitivity_to_spend_elasticity"]
        sdf = pd.DataFrame([
            {"elasticity": float(k.split("_")[1]),
             "net_value": v["net_value_delta_gbp"]}
            for k, v in sens.items()
        ])
        fig = px.line(sdf, x="elasticity", y="net_value", markers=True,
                      template=PLOTLY_TEMPLATE,
                      labels={"elasticity": "Spend per £1 of extra limit",
                              "net_value": "Net value delta £"})
        fig.update_layout(height=400)
        st.plotly_chart(fig, width='stretch')

    with st.expander("Assumptions"):
        st.json(scenario["assumptions"])
    st.caption(
        f"Baseline: £{a['total_credit_limit_gbp']/1e6:,.0f}m committed limit, "
        f"{a['portfolio_utilisation']:.1%} portfolio utilisation."
    )


# --------------------------------------------------------------------------- #
# 7. Strategic Recommendations
# --------------------------------------------------------------------------- #
elif PAGE == "Strategic Recommendations":
    st.title("Strategic Recommendations")
    st.write(
        "Generated from the calculated results (`src/recommendations.py`). "
        "Each is framed as a strategy analyst would: finding → implication → "
        "action → trade-off → what to test next."
    )
    for i, r in enumerate(recs, 1):
        with st.expander(f"{i}. {r['title']}", expanded=(i == 1)):
            st.markdown(f"**Finding.** {r['finding']}")
            st.markdown(f"**Business implication.** {r['business_implication']}")
            st.markdown(f"**Recommended action.** {r['recommended_action']}")
            st.markdown(f"**Risk / trade-off.** {r['risk_tradeoff']}")
            st.markdown("**What to test next.**")
            for t in r["what_to_test_next"]:
                st.markdown(f"- {t}")

st.sidebar.markdown("---")
st.sidebar.caption(SYNTHETIC_NOTE)
