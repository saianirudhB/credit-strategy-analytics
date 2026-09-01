"""Turn the calculated analysis results into structured strategic recommendations.

Each recommendation is built from numbers in ``reports/analysis_results.json``
and ``reports/scenario_results.json`` - the findings are not hand-written.
Output: ``reports/recommendations.json`` and a console summary.

Run::

    python -m src.recommendations
"""

from __future__ import annotations

import json
from typing import Any

from src import config


def _load(path) -> dict[str, Any]:
    return json.loads(path.read_text())


def build_recommendations(analysis: dict, scenario: dict) -> list[dict]:
    ov = analysis["portfolio_overview"]
    cu = analysis["credit_and_utilisation"]
    pb = analysis["payment_behaviour"]
    rp = analysis["risk_profile"]
    cv = analysis["customer_value"]
    fr = analysis["fraud_anomaly"]
    segments = {s["analytical_segment"]: s for s in analysis["segments"]}

    recs: list[dict] = []

    # 1. Targeted limit increases for High Value / Low Risk.
    b = scenario["scenario_B_limit_increase"]
    hvlr = segments.get("High Value / Low Risk", {})
    recs.append({
        "title": "Test targeted credit-limit increases for High Value / Low Risk customers",
        "finding": (
            f"{hvlr.get('customers', 0):,} customers ({hvlr.get('pct_of_base', 0)}% of the "
            f"base) are in the High Value / Low Risk segment: average estimated value "
            f"£{hvlr.get('avg_estimated_value_gbp', 0):,.0f}, average utilisation "
            f"{hvlr.get('avg_utilisation', 0):.0%}, average risk score "
            f"{hvlr.get('avg_risk_score', 0)}. Scenario B (+25% limit for low-risk, "
            f"high-value, sub-60% utilisation customers) models "
            f"£{b['delta_annual_revenue_proxy_gbp']:,.0f} of incremental annual revenue "
            f"proxy against £{b['delta_expected_loss_proxy_gbp']:,.0f} of incremental "
            f"expected-loss proxy (net £{b['net_value_delta_gbp']:,.0f})."
        ),
        "business_implication": (
            "These customers have spare capacity and a strong repayment record; a "
            "portion of any extra headroom is likely to convert into incremental "
            "spend and revolving balances."
        ),
        "recommended_action": (
            "Run a controlled limit-increase test on a random subset of this segment "
            "with a hold-out control group; monitor spend, balances, delinquency and "
            "attrition for 6-12 months before any broader roll-out."
        ),
        "risk_tradeoff": (
            f"Committed exposure rises by ~£{b['delta_credit_limit_gbp']:,.0f} in the "
            "modelled scenario. If spend elasticity or loss rates are higher than "
            "assumed, the net benefit shrinks (see the sensitivity table). Affordability "
            "rules must still gate every increase."
        ),
        "what_to_test_next": [
            "Actual spend/balance elasticity to limit increases (vs the 10p assumption)",
            "Delinquency-roll rates in the treated group vs control",
            "Attrition / competitor-switching in the control group (cost of inaction)",
        ],
    })

    # 2. Financial Pressure / vulnerability.
    fp = segments.get("Financial Pressure", {})
    vuln = segments.get("Potentially Vulnerable / High Utilisation", {})
    c = scenario["scenario_C_limit_decrease"]
    recs.append({
        "title": "Proactively support customers showing financial-pressure signals",
        "finding": (
            f"{fp.get('customers', 0):,} customers are in Financial Pressure "
            f"(avg utilisation {fp.get('avg_utilisation', 0):.0%}, avg "
            f"{fp.get('avg_late_payments', 0)} late payments, avg risk score "
            f"{fp.get('avg_risk_score', 0)}) and a further {vuln.get('customers', 0):,} "
            f"are Potentially Vulnerable / High Utilisation (avg utilisation "
            f"{vuln.get('avg_utilisation', 0):.0%}). The High risk band holds "
            f"{rp['high_risk_share_of_balance_pct']}% of total balances while being "
            f"{rp['risk_band_pct'].get('High', 0)}% of customers."
        ),
        "business_implication": (
            "This group concentrates credit risk and potential harm. Scenario C "
            "(-30% limits for stressed customers) reduces committed exposure by "
            f"~£{abs(c['delta_credit_limit_gbp']):,.0f} and the expected-loss proxy by "
            f"~£{abs(c['delta_expected_loss_proxy_gbp']):,.0f}, at a revenue-proxy cost of "
            f"~£{abs(c['delta_annual_revenue_proxy_gbp']):,.0f}."
        ),
        "recommended_action": (
            "Prioritise pre-arrears outreach, tailored repayment options and spending "
            "tools for this group before considering blanket limit cuts; reserve "
            "limit reductions for the highest-utilisation, highest-risk tail."
        ),
        "risk_tradeoff": (
            "Aggressive limit cuts can themselves push a customer into difficulty "
            "(a sudden drop in available credit) and damage the relationship. The "
            "revenue foregone is real; the benefit (lower losses, better outcomes) is "
            "less immediately visible."
        ),
        "what_to_test_next": [
            "Whether early outreach reduces roll-to-arrears vs a control group",
            "Customer response to limit reductions (paydown vs distress vs attrition)",
            "Which signals best predict the transition into arrears in this data",
        ],
    })

    # 3. Utilisation / payment behaviour link.
    util_late = pb["late_payments_by_utilisation_band"]
    recs.append({
        "title": "Use utilisation as an early-warning trigger for payment stress",
        "finding": (
            "Average late payments rise monotonically with utilisation: "
            + ", ".join(f"{band} -> {val}" for band, val in util_late.items())
            + f". Overall {pb['late_payment_rate_ge1_pct']}% of customers have at least "
            f"one late payment and {pb['late_payment_rate_ge3_pct']}% have three or more. "
            f"{cu['high_utilisation_rate_gt80_pct']}% of customers sit above 80% "
            "utilisation."
        ),
        "business_implication": (
            "Rising utilisation is a leading indicator of payment difficulty and can be "
            "acted on before a missed payment occurs."
        ),
        "recommended_action": (
            "Build a utilisation-trend trigger (e.g. crossing 80% for two consecutive "
            "statements) that routes customers to budgeting prompts, payment reminders "
            "and, where appropriate, a proactive affordability check."
        ),
        "risk_tradeoff": (
            "Over-triggering creates operational cost and can annoy customers who are "
            "managing fine; under-triggering misses the window to help. Thresholds "
            "need calibration against observed arrears."
        ),
        "what_to_test_next": [
            "Optimal utilisation threshold / trend window against arrears outcomes",
            "Uplift from intervention vs a no-contact control",
            "Channel effectiveness (in-app nudge vs email vs SMS)",
        ],
    })

    # 4. Value concentration.
    recs.append({
        "title": "Protect the concentrated value in the top customer decile",
        "finding": (
            f"The top 10% of customers by estimated value account for "
            f"{cv['top_decile_share_of_value_pct']}% of total estimated annual value "
            f"(£{cv['total_estimated_annual_value_gbp']:,.0f}). "
            f"{cv['negative_value_customer_share_pct']}% of customers have a negative "
            "estimated value under the current proxy."
        ),
        "business_implication": (
            "Value is highly concentrated. Losing a small number of top customers has a "
            "disproportionate impact; conversely, modest improvements to the long tail "
            "add up."
        ),
        "recommended_action": (
            "Define a retention watch-list for the top value decile (servicing SLAs, "
            "proactive relationship management, competitive pricing checks) and a "
            "separate 'path to profitability' programme for persistently negative-value "
            "accounts (engagement, product fit, or managed exit)."
        ),
        "risk_tradeoff": (
            "Focusing on high-value customers must not come at the expense of fair "
            "treatment of the wider base; the value proxy is a simplification and "
            "should not be the only input to servicing decisions."
        ),
        "what_to_test_next": [
            "Replace the value proxy with observed revenue and cost-to-serve",
            "Attrition drivers in the top decile",
            "Whether targeted engagement moves long-tail accounts to positive value",
        ],
    })

    # 5. Fraud / anomaly.
    recs.append({
        "title": "Stand up a transparent transaction-anomaly triage layer",
        "finding": (
            f"The rules-based anomaly detector flags {fr['flagged_rate']:.2%} of "
            f"money-out transactions and, against the synthetic fraud flag, achieves "
            f"precision {fr['precision']:.0%} and recall {fr['recall']:.0%} "
            f"(F1 {fr['f1']:.2f}). Flagged transactions average "
            f"£{fr['avg_amount_flagged']:,.0f} vs £{fr['avg_amount_not_flagged']:,.0f} "
            "for unflagged."
        ),
        "business_implication": (
            "Even simple, explainable rules concentrate risk into a small, reviewable "
            "queue - useful as a triage layer and as a benchmark for any model."
        ),
        "recommended_action": (
            "Use the anomaly score to prioritise a manual review / step-up "
            "authentication queue; track precision, recall and customer friction, and "
            "use it as the baseline a supervised model must beat."
        ),
        "risk_tradeoff": (
            f"At {fr['recall']:.0%} recall the method misses a meaningful share of "
            "fraud, and false positives create customer friction. It is a triage aid, "
            "not production fraud prevention."
        ),
        "what_to_test_next": [
            "Precision/recall against genuine labelled fraud outcomes",
            "Add device, merchant-history and velocity features",
            "Cost-weighted threshold (fraud loss vs review cost vs friction)",
        ],
    })

    return recs


def main() -> list[dict]:
    config.ensure_dirs()
    analysis = _load(config.ANALYSIS_RESULTS)
    scenario = _load(config.SCENARIO_RESULTS)
    recs = build_recommendations(analysis, scenario)

    config.RECOMMENDATIONS_JSON.write_text(json.dumps(recs, indent=2))
    print(f"{len(recs)} recommendations written to "
          f"{config.RECOMMENDATIONS_JSON.relative_to(config.PROJECT_ROOT)}\n")
    for i, r in enumerate(recs, 1):
        print(f"{i}. {r['title']}")
        print(f"   Finding: {r['finding'][:160]}...")
    return recs


if __name__ == "__main__":
    main()
