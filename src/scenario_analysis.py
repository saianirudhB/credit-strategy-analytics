"""Strategic lending-policy scenario analysis.

PURPOSE
-------
Demonstrate trade-off thinking: for a hypothetical change to credit-limit
policy, estimate the potential commercial upside and the potential risk, and
be explicit about the assumptions that drive the answer.

THIS IS NOT A FORECAST. The elasticities below are transparent, round-number
assumptions, not estimated from data. The output shows the *shape* of a
trade-off, not a predicted P&L.

SCENARIOS
---------
* **A - Baseline**: no policy change (reference point).
* **B - Targeted limit increase**: +25% credit limit for lower-risk, high-value
  customers with utilisation below 60% (i.e. customers with headroom and a
  strong track record).
* **C - Conservative limits for stressed customers**: -30% credit limit for
  customers in the High risk band or the "Potentially Vulnerable / High
  Utilisation" segment (subject to a floor of £500 and never below current
  balance).

IMPACT MODEL (assumptions labelled)
----------------------------------
1. Spend response to a limit *increase*: customers spend ``SPEND_ELASTICITY_UP``
   (10p) of each extra £1 of limit, and additional balance is capped so
   post-change utilisation does not exceed 90%.
2. Spend response to a limit *decrease*: affected customers reduce balances by
   ``PAYDOWN_ELASTICITY_DOWN`` (60%) of the amount their balance exceeds the
   new limit, plus a small voluntary reduction; balance can never exceed the
   new limit.
3. Revenue proxy = interchange on incremental annual spend
   (``INTERCHANGE_RATE``) + interest on incremental revolving balance
   (``REVOLVING_SHARE`` x ``ASSUMED_APR``).
4. Risk proxy = change in committed exposure (total limit) and change in an
   expected-loss proxy = Δbalance x ``EXPECTED_LOSS_RATE`` x risk_score/100.

Run::

    python -m src.scenario_analysis
"""

from __future__ import annotations

import json
from dataclasses import dataclass

import numpy as np
import pandas as pd

from src import config
from src.segmentation import (
    ASSUMED_APR,
    INTERCHANGE_RATE,
    REVOLVING_SHARE,
)

# --- Impact-model assumptions (illustrative) ------------------------------- #
SPEND_ELASTICITY_UP = 0.10        # extra spend per £1 of extra limit
PAYDOWN_ELASTICITY_DOWN = 0.60    # share of over-limit balance actively repaid
VOLUNTARY_PAYDOWN_DOWN = 0.05     # extra voluntary balance reduction on cut
MAX_POST_UTILISATION = 0.90
EXPECTED_LOSS_RATE = 0.12         # loss given a risk_score of 100, on balance
CARD_TURNOVER = 2.0               # times the incremental balance is spent and
                                  # (partly) repaid over a year -> converts an
                                  # incremental balance into incremental annual
                                  # purchase throughput for the interchange line


@dataclass
class ScenarioResult:
    name: str
    description: str
    customers_affected: int
    delta_credit_limit_gbp: float
    delta_balance_gbp: float
    delta_annual_spend_gbp: float
    delta_annual_revenue_proxy_gbp: float
    delta_expected_loss_proxy_gbp: float
    net_value_delta_gbp: float

    def as_dict(self) -> dict:
        return {k: (round(v, 0) if isinstance(v, float) else v)
                for k, v in self.__dict__.items()}


def _apply_limit_increase(df: pd.DataFrame, mask: pd.Series, pct: float) -> pd.DataFrame:
    out = df.copy()
    new_limit = np.where(mask, (df["credit_limit"] * (1 + pct)).round(-1), df["credit_limit"])
    delta_limit = new_limit - df["credit_limit"]

    # Incremental persistent balance from extra usage, capped at 90%
    # post-change utilisation.
    raw_extra_balance = SPEND_ELASTICITY_UP * delta_limit
    max_balance = MAX_POST_UTILISATION * new_limit
    new_balance = np.where(
        mask,
        np.minimum(df["current_balance"] + raw_extra_balance, max_balance),
        df["current_balance"],
    )
    out["new_credit_limit"] = new_limit
    out["new_current_balance"] = new_balance
    # Incremental annual purchase throughput = incremental balance x turnover.
    out["delta_annual_spend"] = (new_balance - df["current_balance"]) * CARD_TURNOVER
    return out


def _apply_limit_decrease(df: pd.DataFrame, mask: pd.Series, pct: float) -> pd.DataFrame:
    out = df.copy()
    floor = 500.0
    proposed = (df["credit_limit"] * (1 - pct)).round(-1)
    # Never below the current balance or the floor.
    new_limit = np.where(
        mask, np.maximum.reduce([proposed, df["current_balance"].to_numpy(), np.full(len(df), floor)]),
        df["credit_limit"],
    )
    over = np.clip(df["current_balance"].to_numpy() - new_limit, 0, None)
    reduced = (
        df["current_balance"].to_numpy()
        - PAYDOWN_ELASTICITY_DOWN * over
        - VOLUNTARY_PAYDOWN_DOWN * df["current_balance"].to_numpy()
    )
    new_balance = np.where(
        mask,
        np.clip(np.minimum(reduced, new_limit), 0, None),
        df["current_balance"],
    )
    out["new_credit_limit"] = new_limit
    out["new_current_balance"] = new_balance
    # Reduced headroom suppresses annual throughput proportionally to the
    # balance reduction (same turnover assumption as the increase case).
    out["delta_annual_spend"] = (new_balance - df["current_balance"]) * CARD_TURNOVER
    return out


def _score_scenario(df: pd.DataFrame, mask: pd.Series, name: str, desc: str) -> ScenarioResult:
    delta_limit = (df["new_credit_limit"] - df["credit_limit"]).sum()
    delta_balance = (df["new_current_balance"] - df["current_balance"]).sum()
    delta_spend = df["delta_annual_spend"].sum()

    interchange = df["delta_annual_spend"] * INTERCHANGE_RATE
    interest = (df["new_current_balance"] - df["current_balance"]) * REVOLVING_SHARE * ASSUMED_APR
    delta_revenue = (interchange + interest).sum()

    delta_el = (
        (df["new_current_balance"] - df["current_balance"])
        * EXPECTED_LOSS_RATE
        * (df["risk_score"] / 100)
    ).sum()

    return ScenarioResult(
        name=name,
        description=desc,
        customers_affected=int(mask.sum()),
        delta_credit_limit_gbp=float(delta_limit),
        delta_balance_gbp=float(delta_balance),
        delta_annual_spend_gbp=float(delta_spend),
        delta_annual_revenue_proxy_gbp=float(delta_revenue),
        delta_expected_loss_proxy_gbp=float(delta_el),
        net_value_delta_gbp=float(delta_revenue - delta_el),
    )


def run_scenarios(customers: pd.DataFrame) -> dict:
    df = customers.copy()

    # Scenario B target.
    b_mask = (
        (df["risk_band"] == "Low")
        & (df["value_tier"] == "High")
        & (df["credit_utilisation"] < 0.60)
        & (df["account_status"].isin(["Active", "Dormant"]))
    )
    b_df = _apply_limit_increase(df, b_mask, pct=0.25)
    b = _score_scenario(
        b_df, b_mask, "B - Targeted limit increase",
        "+25% limit for Low-risk, high-value customers with utilisation < 60%",
    )

    # Scenario C target.
    c_mask = (
        (df["risk_band"] == "High")
        | (df["analytical_segment"] == "Potentially Vulnerable / High Utilisation")
    ) & (df["account_status"].isin(["Active", "Dormant"]))
    c_df = _apply_limit_decrease(df, c_mask, pct=0.30)
    c = _score_scenario(
        c_df, c_mask, "C - Conservative limits for stressed customers",
        "-30% limit for High-risk band or high-utilisation vulnerable customers "
        "(floored at £500 and current balance)",
    )

    # Sensitivity: Scenario B net value across a range of spend elasticities.
    sensitivity = {}
    global SPEND_ELASTICITY_UP
    base_elasticity = SPEND_ELASTICITY_UP
    for e in (0.05, 0.10, 0.15, 0.20):
        SPEND_ELASTICITY_UP = e
        s_df = _apply_limit_increase(df, b_mask, pct=0.25)
        s = _score_scenario(s_df, b_mask, "B", "sensitivity")
        sensitivity[f"elasticity_{e:.2f}"] = {
            "delta_annual_revenue_proxy_gbp": round(s.delta_annual_revenue_proxy_gbp, 0),
            "delta_expected_loss_proxy_gbp": round(s.delta_expected_loss_proxy_gbp, 0),
            "net_value_delta_gbp": round(s.net_value_delta_gbp, 0),
        }
    SPEND_ELASTICITY_UP = base_elasticity

    return {
        "_notice": "Synthetic data. Illustrative trade-off analysis, not a forecast.",
        "assumptions": {
            "spend_elasticity_up": SPEND_ELASTICITY_UP,
            "paydown_elasticity_down": PAYDOWN_ELASTICITY_DOWN,
            "voluntary_paydown_down": VOLUNTARY_PAYDOWN_DOWN,
            "max_post_utilisation": MAX_POST_UTILISATION,
            "interchange_rate": INTERCHANGE_RATE,
            "revolving_share": REVOLVING_SHARE,
            "assumed_apr": ASSUMED_APR,
            "expected_loss_rate_at_max_risk": EXPECTED_LOSS_RATE,
        },
        "scenario_A_baseline": {
            "name": "A - Baseline (no change)",
            "total_credit_limit_gbp": round(float(df["credit_limit"].sum()), 0),
            "total_current_balance_gbp": round(float(df["current_balance"].sum()), 0),
            "portfolio_utilisation": round(
                float(df["current_balance"].sum() / df["credit_limit"].sum()), 4
            ),
        },
        "scenario_B_limit_increase": b.as_dict(),
        "scenario_C_limit_decrease": c.as_dict(),
        "scenario_B_sensitivity_to_spend_elasticity": sensitivity,
    }


def main() -> dict:
    config.ensure_dirs()
    customers = pd.read_csv(config.CUSTOMER_ANALYTICS)
    results = run_scenarios(customers)
    config.SCENARIO_RESULTS.write_text(json.dumps(results, indent=2))

    print("Scenario analysis (synthetic, illustrative)\n")
    for key in ("scenario_B_limit_increase", "scenario_C_limit_decrease"):
        s = results[key]
        print(f"  {s['name']}")
        print(f"    customers affected        : {s['customers_affected']:,}")
        print(f"    Δ committed limit         : £{s['delta_credit_limit_gbp']:,.0f}")
        print(f"    Δ balance                 : £{s['delta_balance_gbp']:,.0f}")
        print(f"    Δ annual revenue proxy    : £{s['delta_annual_revenue_proxy_gbp']:,.0f}")
        print(f"    Δ expected-loss proxy     : £{s['delta_expected_loss_proxy_gbp']:,.0f}")
        print(f"    net value delta           : £{s['net_value_delta_gbp']:,.0f}\n")
    print(f"Written to {config.SCENARIO_RESULTS.relative_to(config.PROJECT_ROOT)}")
    return results


if __name__ == "__main__":
    main()
